#!/usr/bin/env python3
"""Independent receipt checker for the Build-1 n=20 attacker experiment.

This file does not import attack_n20.py or vortex-generator.py. The ideal
probability transform uses an axis-wise tensor FWHT rather than the attacker's
flat-vector butterfly implementation.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
N = 20
SAMPLES = 10_000


def load_independent_contract_verifier():
    path = ROOT / "independent-verifier.py"
    spec = importlib.util.spec_from_file_location("hf_independent_contract_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def independent_probabilities(contract):
    if contract.get("family") != "iqp_quadratic" or contract.get("n") != N:
        raise ValueError("receipt does not contain the frozen quadratic n=20 circuit")
    z = np.arange(1 << N, dtype=np.uint32)
    phase = np.zeros(1 << N, dtype=np.float64)
    unit = 2.0 * np.pi / 9.0
    for term in contract["one_body_phase_k"]:
        b = (z >> (N - 1 - term["index"])) & 1
        phase += unit * term["phase_k"] * (1.0 - 2.0 * b)
    for term in contract["two_body_phase_k"]:
        j, k = term["edge"]
        bj = (z >> (N - 1 - j)) & 1
        bk = (z >> (N - 1 - k)) & 1
        phase += unit * term["phase_k"] * (1.0 - 2.0 * bj) * (1.0 - 2.0 * bk)
    tensor = np.exp(1j * phase).reshape((2,) * N)
    for axis in range(N):
        moved = np.moveaxis(tensor, axis, 0)
        zero = moved[0].copy()
        one = moved[1].copy()
        moved[0] = zero + one
        moved[1] = zero - one
        tensor = np.moveaxis(moved, 0, axis)
    amplitudes = tensor.reshape(-1) / (1 << N)
    probabilities = np.abs(amplitudes) ** 2
    total = float(probabilities.sum(dtype=np.float64))
    if not np.isfinite(total) or abs(total - 1.0) > 2e-10:
        raise ArithmeticError(f"independent probability normalization failed: {total}")
    return probabilities


def sample_hash(samples):
    return "sha256:" + hashlib.sha256(
        ("\n".join(samples) + "\n").encode("utf-8")
    ).hexdigest()


def verify_samples(samples, ideal):
    if len(samples) != SAMPLES:
        raise ValueError(f"expected {SAMPLES} samples, got {len(samples)}")
    if any(not isinstance(s, str) or len(s) != N or set(s) - {"0", "1"} for s in samples):
        raise ValueError("sample width/alphabet invalid")
    indices = np.fromiter((int(s, 2) for s in samples), dtype=np.int64, count=len(samples))
    xeb_values = (1 << N) * ideal[indices] - 1.0
    xeb = float(xeb_values.mean())
    counts = np.bincount(indices, minlength=1 << N)
    tvd = float(0.5 * np.abs(counts / len(samples) - ideal).sum(dtype=np.float64))
    return {"sample_count": len(samples), "linear_xeb_recomputed": xeb,
            "tvd_recomputed": tvd, "samples_sha256_recomputed": sample_hash(samples)}


def verify_receipt(receipt):
    contract_verifier = load_independent_contract_verifier()
    contract_verifier.verify_contract(receipt["contract"])
    if receipt.get("experiment_family") != "iqp_quadratic" or receipt.get("n") != N:
        raise ValueError("wrong experiment family or size")
    if receipt.get("contract_sha256") != receipt["contract"].get("circuit_sha256"):
        raise ValueError("contract hash reference mismatch")
    ideal = independent_probabilities(receipt["contract"])
    checks = {}
    arms = [("uniform", receipt["uniform_arm"])] + [
        (f"mps_chi_{row['chi']}", row) for row in receipt["mps_arms"]
    ]
    for name, arm in arms:
        samples = arm["samples"]
        computed = verify_samples(samples, ideal)
        if computed["samples_sha256_recomputed"] != arm.get("samples_sha256"):
            raise ValueError(f"{name}: sample digest mismatch")
        reported = arm["score"]
        if abs(computed["linear_xeb_recomputed"] - reported["linear_xeb"]) > 1e-12:
            raise ValueError(f"{name}: XEB mismatch")
        if abs(computed["tvd_recomputed"] - reported["tvd_empirical_vs_ideal"]) > 1e-12:
            raise ValueError(f"{name}: TVD mismatch")
        checks[name] = {k: v for k, v in computed.items() if k != "samples_sha256_recomputed"}
    return {
        "schema": "heavenzfire.iqp-vortex-n20-independent-receipt/1",
        "experiment_family": "iqp_quadratic",
        "n": N,
        "contract_sha256": receipt["contract_sha256"],
        "independent_probability_normalization": float(ideal.sum(dtype=np.float64)),
        "independently_recomputed_arms": checks,
        "contract_independent_verifier": "PASS",
        "sample_hash_xeb_tvd_recomputation": "PASS",
        "mps_tensor_convergence_recomputed": "NOT_VERIFIABLE_TENSOR_ARTIFACTS_NOT_INCLUDED",
        "sampler_comparison": "ABSTAIN_NO_BUILD1_SAMPLER_OUTPUT",
        "hardware_equivalence": "ABSTAIN_NOT_ESTABLISHED",
        "overall_verdict": "ABSTAIN",
        "reason": (
            "The sample and score fields independently verify, but the receipt contains "
            "no independent sampler output, no MPS core tensors for independent "
            "reconstruction, and no hardware-equivalence evidence."
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    source = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    verified = verify_receipt(source)
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(verified, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": verified["overall_verdict"],
                      "arms_independently_recomputed": len(verified["independently_recomputed_arms"]),
                      "contract_verifier": verified["contract_independent_verifier"],
                      "sample_score_verification": verified["sample_hash_xeb_tvd_recomputation"]},
                     sort_keys=True))


if __name__ == "__main__":
    main()
