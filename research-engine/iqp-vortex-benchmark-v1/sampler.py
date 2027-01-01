#!/usr/bin/env python3
"""Exact n=20 IQP distribution sampler; uses the frozen spin-variable circuit evaluator."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
N_EXACT = 20
STATEVECTOR_ALGORITHM = "spin-phase-complex128-fwht/1"
RNG_ALGORITHM = "numpy.random.PCG64"


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verifier = _load("iqp_sampler_independent_verifier", "independent-verifier.py")
circuit = _load("iqp_sampler_circuit_evaluator", "iqp-circuit.py")


def sha256(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def draw_samples(probabilities, seed, sample_count, n):
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < (1 << 64):
        raise ValueError("seed must be an unsigned 64-bit integer")
    if (isinstance(sample_count, bool) or not isinstance(sample_count, int)
            or not 1 <= sample_count <= 1_000_000):
        raise ValueError("sample_count must be an integer in [1,1000000]")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError("n must be a positive integer")
    p = np.asarray(probabilities, dtype=np.float64)
    if p.ndim != 1 or p.shape[0] != (1 << n):
        raise ValueError("probability vector length must equal 2^n")
    if not np.all(np.isfinite(p)) or np.any(p < 0.0):
        raise ValueError("probabilities must be finite and nonnegative")
    total = float(np.sum(p, dtype=np.float64))
    if abs(total - 1.0) > 5e-10:
        raise ValueError(f"probability normalization outside tolerance: {total!r}")
    rng = np.random.Generator(np.random.PCG64(seed))
    indices = rng.choice(1 << n, size=sample_count, replace=True, p=p)
    return [format(int(index), f"0{n}b") for index in indices]


def sample_exact(contract, seed, sample_count):
    if not isinstance(contract, dict) or contract.get("n") != N_EXACT:
        raise ValueError("exact sampler is resource-capped to n=20")
    verifier.verify_contract(contract)
    probabilities = circuit.exact_probabilities(contract)
    normalization = float(np.sum(probabilities, dtype=np.float64))
    samples = draw_samples(probabilities, seed, sample_count, N_EXACT)
    probability_bytes = np.asarray(probabilities, dtype="<f8").tobytes(order="C")
    sample_bytes = ("\n".join(samples) + "\n").encode("ascii")
    unsigned = {
        "schema": "heavenzfire.iqp-vortex-exact-sampler-receipt/1",
        "experiment_family": "iqp_quadratic",
        "n": N_EXACT,
        "bit_order": "qubit_0_most_significant; exactly_n_bits",
        "circuit_sha256": contract["circuit_sha256"],
        "statevector_algorithm": STATEVECTOR_ALGORITHM,
        "arithmetic": "IEEE-754 complex128 amplitudes / float64 probabilities",
        "probability_dtype": "little-endian-float64",
        "probability_count": 1 << N_EXACT,
        "probability_vector_sha256": sha256(probability_bytes),
        "normalization_observed_hex": normalization.hex(),
        "normalization_tolerance": "5e-10",
        "rng_algorithm": RNG_ALGORITHM,
        "seed_u64": seed,
        "sample_count": sample_count,
        "sample_encoding": "ASCII binary strings, exactly n bits, one per line",
        "samples_sha256": sha256(sample_bytes),
        "samples": samples
    }
    canonical = verifier.canonical(unsigned)
    return {**unsigned, "receipt_sha256": sha256(canonical),
            "receipt_canonical_bytes": len(canonical)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--samples", required=True, type=int)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    contract = verifier.strict_json_loads(Path(args.contract).read_bytes())
    receipt = sample_exact(contract, args.seed, args.samples)
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    print(json.dumps({"verdict": "PASS", "n": N_EXACT,
                      "sample_count": receipt["sample_count"],
                      "normalization_observed_hex": receipt["normalization_observed_hex"],
                      "probability_vector_sha256": receipt["probability_vector_sha256"],
                      "samples_sha256": receipt["samples_sha256"],
                      "receipt_sha256": receipt["receipt_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
