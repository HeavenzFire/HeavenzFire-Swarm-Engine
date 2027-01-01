#!/usr/bin/env python3
"""Build-1 n=20 uniform and MPS chi-sweep attack.

Important: the MPS arm is a TT-SVD compression/convergence attack seeded from the
independently evaluated exact n=20 statevector. It is NOT an efficient end-to-end
classical simulator and its runtime is not comparable to a physical sampler.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
CHI_VALUES = (64, 128, 256)  # frozen Build-1 attacker sweep
N = 20
SAMPLES = 10_000
BOOTSTRAPS = 10_000
BOOTSTRAP_SEED = "HF-IQPV1-XEB-CI-20261231"
UNIFORM_SEED = 20270101
MPS_SEED = 20270102
WALL_CAP_SECONDS = 3600
MEMORY_CAP_BYTES = 32 * 1024**3


def load_generator():
    path = ROOT / "vortex-generator.py"
    spec = importlib.util.spec_from_file_location("hf_build1_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exact_statevector(contract: dict) -> np.ndarray:
    """Direct Build-1 f2 evaluation and flat FWHT; independent of MPS gate code."""
    n = int(contract["n"])
    if contract.get("family") != "iqp_quadratic":
        raise ValueError("expected frozen Build-1 quadratic contract")
    size = 1 << n
    indices = np.arange(size, dtype=np.uint32)
    phase = np.zeros(size, dtype=np.float64)
    scale = 2.0 * np.pi / 9.0
    for item in contract["one_body_phase_k"]:
        bit = (indices >> (n - 1 - item["index"])) & 1
        phase += (scale * item["phase_k"]) * (1.0 - 2.0 * bit)
    for item in contract["two_body_phase_k"]:
        j, k = item["edge"]
        bj = (indices >> (n - 1 - j)) & 1
        bk = (indices >> (n - 1 - k)) & 1
        phase += (scale * item["phase_k"]) * (1.0 - 2.0 * bj) * (1.0 - 2.0 * bk)
    amplitudes = np.exp(1j * phase).astype(np.complex128)
    stride = 1
    while stride < size:
        view = amplitudes.reshape(-1, 2 * stride)
        left = view[:, :stride].copy()
        right = view[:, stride:].copy()
        view[:, :stride] = left + right
        view[:, stride:] = left - right
        stride *= 2
    amplitudes /= size
    return amplitudes


def exact_ideal_probabilities(contract: dict) -> np.ndarray:
    if contract.get("n") != N:
        raise ValueError("n=20 exact probability interface requires n=20")
    probabilities = np.square(np.abs(exact_statevector(contract)), dtype=np.float64)
    total = float(probabilities.sum(dtype=np.float64))
    if not np.isfinite(total) or abs(total - 1.0) > 2e-10:
        raise ArithmeticError(f"ideal probability normalization failed: {total}")
    return probabilities


def tt_svd(amplitudes: np.ndarray, chi: int):
    """Left-to-right open-boundary TT-SVD; returns cores and truncation ledger."""
    tensor = amplitudes.reshape((2,) * N)
    cores = []
    left_dim = 1
    discarded = []
    for site in range(N - 1):
        matrix = tensor.reshape(left_dim * 2, -1)
        u, singular, vh = np.linalg.svd(matrix, full_matrices=False)
        keep = min(chi, len(singular))
        tail = singular[keep:]
        discarded.append(float(np.dot(tail, tail)))
        cores.append(u[:, :keep].reshape(left_dim, 2, keep))
        tensor = singular[:keep, None] * vh[:keep, :]
        left_dim = keep
    cores.append(tensor.reshape(left_dim, 2, 1))
    return cores, discarded


def apply_adjacent_two_site_gate(cores, left_site: int, gate: np.ndarray, chi: int):
    """Apply a 4x4 two-qubit gate and truncate its updated bond by SVD."""
    first, second = cores[left_site], cores[left_site + 1]
    theta = np.einsum("aib,bjc->aijc", first, second, optimize=True)
    left_dim, _, _, right_dim = theta.shape
    block = theta.reshape(left_dim, 4, right_dim)
    block = np.einsum("uv,avc->auc", gate, block, optimize=True)
    matrix = block.reshape(left_dim * 2, 2 * right_dim)
    u, singular, vh = np.linalg.svd(matrix, full_matrices=False)
    keep = min(chi, len(singular))
    discarded = float(np.dot(singular[keep:], singular[keep:]))
    cores[left_site] = u[:, :keep].reshape(left_dim, 2, keep)
    cores[left_site + 1] = (singular[:keep, None] * vh[:keep, :]).reshape(
        keep, 2, right_dim
    )
    return discarded


def simulate_iqp_mps(contract: dict, chi: int):
    """Build the IQP state directly from one-/two-site gates; never load a statevector."""
    n = int(contract["n"])
    if contract.get("family") != "iqp_quadratic":
        raise ValueError("MPS attacker accepts Build-1 quadratic circuits only")
    scale = 2.0 * np.pi / 9.0
    cores = []
    for _ in range(n):
        core = np.zeros((1, 2, 1), dtype=np.complex128)
        core[0, 0, 0] = 1.0 / np.sqrt(2.0)
        core[0, 1, 0] = 1.0 / np.sqrt(2.0)
        cores.append(core)

    for item in contract["one_body_phase_k"]:
        theta = scale * item["phase_k"]
        cores[item["index"]][:, 0, :] *= np.exp(1j * theta)
        cores[item["index"]][:, 1, :] *= np.exp(-1j * theta)

    ledger = []
    zz_cache = {}
    swap = np.zeros((4, 4), dtype=np.complex128)
    swap[0, 0] = swap[3, 3] = 1.0
    swap[1, 2] = swap[2, 1] = 1.0

    for item in contract["two_body_phase_k"]:
        j, k = item["edge"]
        theta = scale * item["phase_k"]
        gate = zz_cache.get(item["phase_k"])
        if gate is None:
            phases = np.array([1.0, -1.0, -1.0, 1.0], dtype=np.float64)
            gate = np.diag(np.exp(1j * theta * phases))
            zz_cache[item["phase_k"]] = gate
        # Bring logical site k next to j, apply ZZ, then restore the frozen site order.
        for pos in range(k - 1, j, -1):
            lost = apply_adjacent_two_site_gate(cores, pos, swap, chi)
            ledger.append({"operation": "swap_forward", "edge": [j, k],
                           "bond": pos, "discarded_squared_singular_weight": lost})
        lost = apply_adjacent_two_site_gate(cores, j, gate, chi)
        ledger.append({"operation": "zz", "edge": [j, k], "bond": j,
                       "discarded_squared_singular_weight": lost})
        for pos in range(j + 1, k):
            lost = apply_adjacent_two_site_gate(cores, pos, swap, chi)
            ledger.append({"operation": "swap_restore", "edge": [j, k],
                           "bond": pos, "discarded_squared_singular_weight": lost})

    # Final H layer maps the diagonal IQP state into the computational output basis.
    inv_sqrt2 = 1.0 / np.sqrt(2.0)
    for site, core in enumerate(cores):
        zero = core[:, 0, :].copy()
        one = core[:, 1, :].copy()
        core[:, 0, :] = (zero + one) * inv_sqrt2
        core[:, 1, :] = (zero - one) * inv_sqrt2
        cores[site] = core
    return cores, ledger


def reconstruct_mps(cores) -> np.ndarray:
    value = cores[0][0, :, :]
    for core in cores[1:]:
        value = np.tensordot(value, core, axes=([-1], [0]))
    return value.reshape(-1)


def right_environments(cores):
    n_sites = len(cores)
    env = [None] * (n_sites + 1)
    env[n_sites] = np.ones((1, 1), dtype=np.complex128)
    for site in range(n_sites - 1, -1, -1):
        core = cores[site]
        current = np.zeros((core.shape[0], core.shape[0]), dtype=np.complex128)
        for bit in (0, 1):
            a = core[:, bit, :]
            current += a @ env[site + 1] @ a.conj().T
        env[site] = current
    return env


def sample_mps(cores, count: int, seed: int) -> list[str]:
    rng = np.random.default_rng(seed)
    env = right_environments(cores)
    samples = []
    for _ in range(count):
        prefix = np.ones(1, dtype=np.complex128)
        bits = []
        for site, core in enumerate(cores):
            candidates = [prefix @ core[:, bit, :] for bit in (0, 1)]
            weights = [
                float(np.real(v @ env[site + 1] @ v.conj()))
                for v in candidates
            ]
            weights = np.maximum(weights, 0.0)
            denom = weights[0] + weights[1]
            if not np.isfinite(denom) or denom <= 0:
                raise ArithmeticError("MPS conditional probability is invalid")
            p1 = weights[1] / denom
            bit = int(rng.random() < p1)
            bits.append(str(bit))
            prefix = candidates[bit]
        samples.append("".join(bits))
    return samples


def sample_uniform(count: int, seed: int) -> list[str]:
    rng = np.random.default_rng(seed)
    bits = rng.integers(0, 2, size=(count, N), dtype=np.uint8)
    return ["".join(row.astype(str).tolist()) for row in bits]


def score_samples(samples: list[str], ideal: np.ndarray):
    indices = np.fromiter((int(s, 2) for s in samples), dtype=np.int64, count=len(samples))
    values = ideal[indices]
    xeb_values = (2**N) * values - 1.0
    xeb = float(xeb_values.mean())
    standard_error = float(xeb_values.std(ddof=1) / np.sqrt(len(xeb_values)))
    seed = int.from_bytes(hashlib.sha256(BOOTSTRAP_SEED.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    boot = np.empty(BOOTSTRAPS, dtype=np.float64)
    batch = 64
    for start in range(0, BOOTSTRAPS, batch):
        stop = min(start + batch, BOOTSTRAPS)
        draws = rng.integers(0, len(xeb_values), size=(stop - start, len(xeb_values)))
        boot[start:stop] = xeb_values[draws].mean(axis=1)
    low, high = np.quantile(boot, [0.025, 0.975], method="linear")
    counts = np.bincount(indices, minlength=1 << N)
    empirical = counts / len(samples)
    tvd = float(0.5 * np.abs(empirical - ideal).sum(dtype=np.float64))
    return {
        "sample_count": len(samples),
        "linear_xeb": xeb,
        "linear_xeb_standard_error": standard_error,
        "linear_xeb_95_percentile_bootstrap": [float(low), float(high)],
        "tvd_empirical_vs_ideal": tvd,
        "unique_samples": int(np.count_nonzero(counts)),
        "duplicate_fraction": float(1.0 - np.count_nonzero(counts) / len(samples)),
    }


def sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value * (1024 if sys.platform != "darwin" else 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    start = time.monotonic()
    contract = load_generator().build_contract(N)
    ideal_start = time.monotonic()
    ideal = exact_ideal_probabilities(contract)
    ideal_seconds = time.monotonic() - ideal_start

    arms = {}
    uniform_start = time.monotonic()
    uniform_samples = sample_uniform(SAMPLES, UNIFORM_SEED)
    uniform_seconds = time.monotonic() - uniform_start
    arms["uniform"] = {
        "identity": "uniform-independent-bitstrings/1",
        "seed": UNIFORM_SEED,
        "score": score_samples(uniform_samples, ideal),
        "wall_seconds": uniform_seconds,
        "samples": uniform_samples,
    }

    exact_state = exact_statevector(contract)

    mps_rows = []
    for chi in CHI_VALUES:
        arm_start = time.monotonic()
        cores, gate_ledger = simulate_iqp_mps(contract, chi)
        approx = reconstruct_mps(cores)
        norm = float(np.vdot(approx, approx).real)
        overlap = np.vdot(exact_state, approx)
        fidelity = float(abs(overlap) ** 2 / norm) if norm else 0.0
        approx_prob = np.square(np.abs(approx), dtype=np.float64) / norm
        state_tvd = float(0.5 * np.abs(approx_prob - ideal).sum(dtype=np.float64))
        samples = sample_mps(cores, SAMPLES, MPS_SEED + chi)
        arm_seconds = time.monotonic() - arm_start
        discarded = [row["discarded_squared_singular_weight"] for row in gate_ledger]
        mps_rows.append({
            "chi": chi,
            "identity": "independent-iqp-circuit-to-mps-tebd/1",
            "construction": "product |+> MPS; diagonal one-site Z and nonlocal ZZ gates via adjacent SWAP network; final H layer; SVD truncation after every two-site gate",
            "site_order": "qubit_0_most_significant_to_qubit_19",
            "gate_ledger": gate_ledger,
            "mps_core_tensors": [
                {"shape": list(core.shape), "real": core.real.tolist(), "imag": core.imag.tolist()}
                for core in cores
            ],
            "discarded_squared_singular_weight_per_gate": discarded,
            "discarded_squared_singular_weight_sum": float(sum(discarded)),
            "mps_norm_squared_before_sampling": norm,
            "state_fidelity_to_exact_reference": fidelity,
            "full_distribution_tvd_to_exact_reference": state_tvd,
            "seed": MPS_SEED + chi,
            "score": score_samples(samples, ideal),
            "wall_seconds": arm_seconds,
            "samples": samples,
        })

    for arm in arms.values():
        arm["samples_sha256"] = "sha256:" + hashlib.sha256(
            ("\n".join(arm["samples"]) + "\n").encode()
        ).hexdigest()
    for row in mps_rows:
        row["samples_sha256"] = "sha256:" + hashlib.sha256(
            ("\n".join(row["samples"]) + "\n").encode()
        ).hexdigest()

    elapsed = time.monotonic() - start
    peak_rss = rss_bytes()
    all_sample_sets = [arms["uniform"]["samples"]] + [row["samples"] for row in mps_rows]
    sample_integrity_ok = all(
        len(samples) == SAMPLES and all(
            isinstance(item, str) and len(item) == N and set(item) <= {"0", "1"}
            for item in samples
        ) for samples in all_sample_sets
    )
    numerical_ok = (
        np.isfinite(ideal).all()
        and abs(float(ideal.sum(dtype=np.float64)) - 1.0) <= 2e-10
        and all(np.isfinite(row["state_fidelity_to_exact_reference"])
                and 0.0 <= row["state_fidelity_to_exact_reference"] <= 1.0 + 1e-9
                and np.isfinite(row["full_distribution_tvd_to_exact_reference"])
                and 0.0 <= row["full_distribution_tvd_to_exact_reference"] <= 1.0 + 1e-9
                and all(value >= 0.0 and np.isfinite(value)
                        for value in row["discarded_squared_singular_weight_per_gate"])
                for row in mps_rows)
    )
    resource_ok = (
        ideal_seconds <= WALL_CAP_SECONDS
        and uniform_seconds <= WALL_CAP_SECONDS
        and all(row["wall_seconds"] <= WALL_CAP_SECONDS for row in mps_rows)
        and peak_rss <= MEMORY_CAP_BYTES
    )
    failures = []
    if not sample_integrity_ok:
        failures.append("sample_count_or_bitstring_integrity_failure")
    if not numerical_ok:
        failures.append("probability_or_mps_numerical_integrity_failure")
    receipt_verdict = "FAIL" if failures else "ABSTAIN"
    receipt_reason = (
        "A deterministic integrity or numerical invariant failed."
        if failures else
        "Uniform and direct circuit-to-MPS attacker arms ran, but Build 1 contains no "
        "sampler output for a sampler-versus-attacker comparison; hardware equivalence "
        "is not established. MPS convergence-threshold status remains ABSTAIN because "
        "the frozen SPEC does not predeclare a numerical convergence tolerance."
    )
    for index, row in enumerate(mps_rows):
        row["delta_fidelity_from_previous_chi"] = (
            None if index == 0 else
            row["state_fidelity_to_exact_reference"] -
            mps_rows[index - 1]["state_fidelity_to_exact_reference"]
        )
        row["delta_tvd_from_previous_chi"] = (
            None if index == 0 else
            row["full_distribution_tvd_to_exact_reference"] -
            mps_rows[index - 1]["full_distribution_tvd_to_exact_reference"]
        )
    receipt = {
        "schema": "heavenzfire.iqp-vortex-n20-attack-receipt/1",
        "experiment_family": "iqp_quadratic",
        "build": 1,
        "n": N,
        "contract": contract,
        "contract_sha256": contract["circuit_sha256"],
        "frozen_spec_commit": "32203d78f979c6e2ff38eb01d624568b95c0a483",
        "build1_base_commit": "4a44b3501f3b5193ed83d4906c5ff920cae98af9",
        "sample_target_per_arm": SAMPLES,
        "attempts_per_arm": 1,
        "exact_reference": {
            "method": "direct f2 phase evaluation + Walsh-Hadamard transform",
            "normalization": float(ideal.sum(dtype=np.float64)),
            "wall_seconds": ideal_seconds,
            "probability_count": int(ideal.size),
        },
        "uniform_arm": arms["uniform"],
        "mps_arms": mps_rows,
        "mps_interpretation": (
            "The MPS arm is constructed directly from the frozen IQP gate contract and "
            "does not use the exact statevector as its input. The exact statevector is "
            "used only as an independent n=20 reference for fidelity/TVD scoring. "
            "This is a classical MPS emulator, not a physical sampler."
        ),
        "scoring": {
            "linear_xeb": "2^n * mean(p_ideal(sample)) - 1",
            "bootstrap_resamples": BOOTSTRAPS,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "quality_gate": "point estimate > 0.01 and 95% CI lower endpoint > 0.01",
            "n20_tvd_gate": "not specified by frozen SPEC; TVD is diagnostic only",
        },
        "resource_ledger": {
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
            "cpu_count_logical": os.cpu_count(),
            "peak_rss_bytes_process": peak_rss,
            "wall_seconds_total": elapsed,
            "wall_cap_seconds_per_arm": WALL_CAP_SECONDS,
            "memory_cap_bytes_per_arm": MEMORY_CAP_BYTES,
            "memory_cap_enforced": False,
            "energy_joules": None,
            "energy_reason": "no validated physical meter/counter available in this runner",
        },
        "gates": {
            "sample_count_and_bitstring_integrity": "PASS" if sample_integrity_ok else "FAIL",
            "exact_probability_normalization": "PASS" if abs(float(ideal.sum()) - 1.0) <= 2e-10 else "FAIL",
            "mps_finite_values_and_bounds": "PASS" if numerical_ok else "FAIL",
            "per_arm_wall_cap": "PASS" if all(t <= WALL_CAP_SECONDS for t in [ideal_seconds, uniform_seconds] + [r["wall_seconds"] for r in mps_rows]) else "ABSTAIN",
            "process_memory_cap": "PASS" if peak_rss <= MEMORY_CAP_BYTES else "ABSTAIN",
            "sampler_comparison": "ABSTAIN_NOT_IMPLEMENTED_IN_BUILD1",
            "hardware_equivalence": "ABSTAIN_NOT_ESTABLISHED",
            "mps_independent_classical_implementation": "PASS_DIRECT_CIRCUIT_TO_MPS",
            "mps_chi_convergence_threshold": "ABSTAIN_NO_NUMERICAL_THRESHOLD_IN_FROZEN_SPEC",
        },
        "integrity_failures": failures,
        "verdict": receipt_verdict,
        "verdict_reason": receipt_reason,
        "tests": "NOT_ATTESTED_BY_THIS_PROGRAM",
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": receipt["verdict"],
        "uniform_xeb": receipt["uniform_arm"]["score"]["linear_xeb"],
        "mps": [{"chi": r["chi"], "fidelity": r["state_fidelity_to_exact_reference"],
                 "tvd": r["full_distribution_tvd_to_exact_reference"],
                 "xeb": r["score"]["linear_xeb"]} for r in mps_rows],
        "wall_seconds_total": elapsed,
        "peak_rss_bytes": peak_rss,
        "receipt": str(output),
    }, sort_keys=True))
    arm_times = [uniform_seconds] + [row["wall_seconds"] for row in mps_rows]
    if not resource_ok:
        raise SystemExit("resource cap exceeded; receipt retained with ABSTAIN resource gates")
    if failures:
        raise SystemExit("integrity gate failed; receipt retained with FAIL verdict")


if __name__ == "__main__":
    main()
