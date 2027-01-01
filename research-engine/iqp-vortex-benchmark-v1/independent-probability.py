#!/usr/bin/env python3
"""Independent spin-phase probability oracle and preregistered linear-XEB scorer."""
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
N_EXACT_MAX = 20
XEB_THRESHOLD = 0.01
REQUIRED_SAMPLES = 10_000
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED_TEXT = "HF-IQPV1|XEB-BOOTSTRAP|20270101"


def _load_verifier():
    spec = importlib.util.spec_from_file_location(
        "iqp_probability_independent_verifier", ROOT / "independent-verifier.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verifier = _load_verifier()


def sha256(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def independent_probabilities(contract):
    """Independent mask-based phase construction and 2-D butterfly transform."""
    verifier.verify_contract(contract)
    n = contract["n"]
    if n > N_EXACT_MAX:
        raise ValueError("independent exact probability oracle is capped at n<=20")
    count = 1 << n
    basis = np.arange(count, dtype=np.uint32)
    phase = np.zeros(count, dtype=np.float64)
    unit = (2.0 * np.pi) / 9.0

    for term in contract["one_body_phase_k"]:
        mask = np.uint32(1 << (n - 1 - term["index"]))
        spin = np.where((basis & mask) == 0, 1.0, -1.0)
        phase += (unit * term["phase_k"]) * spin

    for term in contract["two_body_phase_k"]:
        left, right = term["edge"]
        left_mask = np.uint32(1 << (n - 1 - left))
        right_mask = np.uint32(1 << (n - 1 - right))
        left_spin = np.where((basis & left_mask) == 0, 1.0, -1.0)
        right_spin = np.where((basis & right_mask) == 0, 1.0, -1.0)
        phase += (unit * term["phase_k"]) * left_spin * right_spin

    amplitudes = np.exp(1j * phase).astype(np.complex128, copy=False)
    width = 1
    while width < count:
        rows = amplitudes.reshape(-1, 2 * width)
        first = rows[:, :width].copy()
        second = rows[:, width:].copy()
        rows[:, :width] = first + second
        rows[:, width:] = first - second
        width <<= 1
    amplitudes /= count
    probabilities = amplitudes.real * amplitudes.real + amplitudes.imag * amplitudes.imag
    if not np.all(np.isfinite(probabilities)) or np.any(probabilities < 0.0):
        raise ArithmeticError("independent oracle produced invalid probabilities")
    return np.asarray(probabilities, dtype=np.float64)


def _cpu_seconds():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return float(usage.ru_utime + usage.ru_stime)


def _resource_snapshot(started, cpu_started):
    usage = resource.getrusage(resource.RUSAGE_SELF)
    peak = int(usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024))
    cpu = float(usage.ru_utime + usage.ru_stime) - cpu_started
    host_memory = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                host_memory = int(line.split()[1]) * 1024
                break
    except (OSError, ValueError, IndexError):
        pass
    cpu_model = None
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "wall_seconds_hex": float(time.perf_counter() - started).hex(),
        "cpu_seconds_hex": cpu.hex(),
        "peak_host_ram_bytes": peak,
        "host_memory_bytes": host_memory,
        "cpu_model": cpu_model or platform.processor() or None,
        "cpu_threads": os.cpu_count(),
        "accelerator_count": 0,
        "runner_os": os.environ.get("RUNNER_OS", platform.system()),
        "runner_arch": os.environ.get("RUNNER_ARCH", platform.machine()),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "energy_joules": None,
        "energy_unavailable_reason": "No validated physical energy meter is exposed by this GitHub Actions runner."
    }


def score_receipt(contract, sampler_receipt, bootstrap_resamples=BOOTSTRAP_RESAMPLES):
    started = time.perf_counter()
    cpu_started = _cpu_seconds()
    verifier.verify_contract(contract)
    n = contract["n"]
    if not isinstance(sampler_receipt, dict):
        raise ValueError("sampler receipt must be an object")
    if sampler_receipt.get("schema") not in {
        "heavenzfire.iqp-vortex-exact-sampler-receipt/1",
        "heavenzfire.iqp-vortex-mps-sampler-receipt/1",
        "heavenzfire.iqp-vortex-uniform-sampler-receipt/1"
    }:
        raise ValueError("unknown sampler receipt schema")
    if sampler_receipt.get("circuit_sha256") != contract["circuit_sha256"]:
        raise ValueError("sampler receipt circuit identity mismatch")
    if sampler_receipt.get("n") != n or sampler_receipt.get("bit_order") != contract.get("bit_order"):
        raise ValueError("sampler receipt size/bit-order mismatch")
    sampler_kind = sampler_receipt.get("sampler_kind", "exact_statevector")
    if sampler_kind not in {"exact_statevector", "mps_approximation", "uniform_baseline"}:
        raise ValueError("unsupported sampler_kind")
    sampling_distribution_hash = sampler_receipt.get(
        "sampling_distribution_sha256", sampler_receipt.get("probability_vector_sha256")
    )
    if (not isinstance(sampling_distribution_hash, str) or
            sampler_receipt.get("probability_vector_sha256") != sampling_distribution_hash):
        raise ValueError("sampling distribution hash fields do not reconcile")
    unsigned_receipt = {key: value for key, value in sampler_receipt.items()
                        if key not in {"receipt_sha256", "receipt_canonical_bytes"}}
    canonical_receipt = verifier.canonical(unsigned_receipt)
    if sampler_receipt.get("receipt_sha256") != sha256(canonical_receipt):
        raise ValueError("sampler receipt canonical hash mismatch")
    if sampler_receipt.get("receipt_canonical_bytes") != len(canonical_receipt):
        raise ValueError("sampler receipt canonical byte length mismatch")
    samples = sampler_receipt.get("samples")
    sample_count = sampler_receipt.get("sample_count")
    if (not isinstance(samples, list) or isinstance(sample_count, bool) or
            not isinstance(sample_count, int) or sample_count < 1 or len(samples) != sample_count):
        raise ValueError("sampler sample list/count mismatch")
    ledger = sampler_receipt.get("resource_ledger")
    if not isinstance(ledger, dict):
        raise ValueError("sampler resource ledger missing")
    if (ledger.get("requested_samples") != sample_count or
            ledger.get("emitted_samples") != sample_count or
            ledger.get("retained_samples") != sample_count or
            ledger.get("rejected_samples") != 0 or ledger.get("attempts") != 1):
        raise ValueError("sampler resource-ledger counts do not reconcile")
    for sample in samples:
        if not isinstance(sample, str) or len(sample) != n or set(sample) - {"0", "1"}:
            raise ValueError("sample must be an exact-width binary string")
    sample_bytes = ("\n".join(samples) + "\n").encode("ascii")
    if sampler_receipt.get("samples_sha256") != sha256(sample_bytes):
        raise ValueError("sampler sample hash mismatch")

    probabilities = independent_probabilities(contract)
    probability_sum = float(np.sum(probabilities, dtype=np.float64))
    if abs(probability_sum - 1.0) > 5e-10:
        raise ArithmeticError(f"independent oracle normalization outside tolerance: {probability_sum!r}")
    probability_bytes = np.asarray(probabilities, dtype="<f8").tobytes(order="C")
    probability_hash = sha256(probability_bytes)
    if sampler_kind == "exact_statevector" and sampling_distribution_hash != probability_hash:
        raise ValueError("exact sampler probability hash differs from independent oracle")
    indices = np.fromiter((int(sample, 2) for sample in samples), dtype=np.uint32,
                          count=sample_count)
    observed = (float(1 << n) * probabilities[indices]) - 1.0
    point = float(np.mean(observed, dtype=np.float64))

    seed = int.from_bytes(hashlib.sha256(BOOTSTRAP_SEED_TEXT.encode("ascii")).digest()[:8], "big")
    rng = np.random.Generator(np.random.PCG64(seed))
    if bootstrap_resamples < 1:
        raise ValueError("bootstrap_resamples must be positive")
    bootstrap = np.empty(bootstrap_resamples, dtype=np.float64)
    # Bootstrap resamples the already-scaled per-sample XEB observations directly.
    for index in range(bootstrap_resamples):
        chosen = rng.integers(0, sample_count, size=sample_count, dtype=np.int64)
        bootstrap[index] = float(np.mean(observed[chosen], dtype=np.float64))
    lower, upper = np.quantile(bootstrap, [0.025, 0.975], method="linear")
    enough_samples = sample_count >= REQUIRED_SAMPLES
    passed = enough_samples and point > XEB_THRESHOLD and float(lower) > XEB_THRESHOLD
    verdict = "PASS" if passed else ("ABSTAIN" if not enough_samples else "FAIL")
    resources = _resource_snapshot(started, cpu_started)
    unsigned_xeb = {
        "schema": "heavenzfire.iqp-vortex-independent-xeb-receipt/1",
        "experiment_family": "iqp_quadratic",
        "n": n,
        "circuit_sha256": contract["circuit_sha256"],
        "sampler_receipt_sha256": sampler_receipt.get("receipt_sha256"),
        "sampler_kind": sampler_kind,
        "sampling_distribution_sha256": sampling_distribution_hash,
        "sampling_distribution_hash_status": (
            "matched_independent_oracle" if sampler_kind == "exact_statevector"
            else "sampler_receipt_only_not_independently_reconstructed"
        ),
        "independent_oracle_algorithm": "spin-mask-phase+2d-walsh-hadamard/1",
        "independent_probability_vector_sha256": probability_hash,
        "sample_count": sample_count,
        "samples_sha256": sampler_receipt["samples_sha256"],
        "linear_xeb_point_hex": point.hex(),
        "linear_xeb_ci95_lower_hex": float(lower).hex(),
        "linear_xeb_ci95_upper_hex": float(upper).hex(),
        "bootstrap_resamples": bootstrap_resamples,
        "bootstrap_rng": "numpy.random.PCG64",
        "bootstrap_seed_text": BOOTSTRAP_SEED_TEXT,
        "threshold_decimal": "0.01",
        "required_sample_count": REQUIRED_SAMPLES,
        "quality_gate": {
            "point_exceeds_threshold": point > XEB_THRESHOLD,
            "ci95_lower_exceeds_threshold": float(lower) > XEB_THRESHOLD,
            "sample_count_sufficient": enough_samples
        },
        "resource_ledger": resources,
        "verdict": verdict,
        "verdict_reason": (
            "Independent probability vector matched the sampler hash and the XEB point and 95% bootstrap lower bound exceed 0.01."
            if verdict == "PASS" else
            "The sample count is below the preregistered 10,000-sample requirement." if verdict == "ABSTAIN" else
            "The preregistered XEB quality threshold was not met."
        )
    }
    xeb_bytes = verifier.canonical(unsigned_xeb)
    return {**unsigned_xeb, "receipt_sha256": sha256(xeb_bytes),
            "receipt_canonical_bytes": len(xeb_bytes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--sampler-receipt", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--bootstrap-resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    parser.add_argument("--allow-nonpass", action="store_true",
                        help="write FAIL/ABSTAIN receipts without failing the process (for attacker arms)")
    args = parser.parse_args()
    contract = verifier.strict_json_loads(Path(args.contract).read_bytes())
    sampler_receipt = verifier.strict_json_loads(Path(args.sampler_receipt).read_bytes())
    receipt = score_receipt(contract, sampler_receipt, args.bootstrap_resamples)
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    print(json.dumps({"verdict": receipt["verdict"], "n": receipt["n"],
                      "sample_count": receipt["sample_count"],
                      "xeb_point_hex": receipt["linear_xeb_point_hex"],
                      "xeb_ci95_lower_hex": receipt["linear_xeb_ci95_lower_hex"],
                      "oracle_hash": receipt["independent_probability_vector_sha256"]},
                     sort_keys=True))
    if receipt["verdict"] != "PASS" and not args.allow_nonpass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
