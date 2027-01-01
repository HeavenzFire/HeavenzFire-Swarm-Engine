#!/usr/bin/env python3
"""Deterministic n=20 exact-statevector sampler for the frozen quadratic IQP contract.

"Exact" denotes full statevector evaluation (no approximation to the distribution);
arithmetic is IEEE-754 complex128/float64 and its normalization error is reported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import unicodedata
from pathlib import Path

import numpy as np

N_EXACT = 20
STATEVECTOR_ALGORITHM = "iqp-diagonal-phase+walsh-hadamard/1"
RNG_ALGORITHM = "numpy.random.PCG64"
MAX_SAFE_INTEGER = (1 << 53) - 1


def jcs_bytes(value: object) -> bytes:
    """RFC 8785 canonical bytes for the contract/receipt safe-integer JSON subset."""
    def visit(node):
        if isinstance(node, float):
            raise TypeError("canonical identity forbids floating-point JSON values")
        if isinstance(node, str):
            if unicodedata.normalize("NFC", node) != node:
                raise ValueError("canonical strings must be NFC")
            if any(0xD800 <= ord(ch) <= 0xDFFF for ch in node):
                raise ValueError("canonical strings cannot contain unpaired surrogates")
            return node
        if isinstance(node, dict):
            if not all(isinstance(key, str) for key in node):
                raise TypeError("canonical object keys must be strings")
            ordered = {}
            for key in sorted(node, key=lambda item: item.encode("utf-16-be")):
                visit(key)
                ordered[key] = visit(node[key])
            return ordered
        if isinstance(node, list):
            return [visit(item) for item in node]
        if isinstance(node, int) and not isinstance(node, bool):
            if abs(node) > MAX_SAFE_INTEGER:
                raise ValueError("canonical integer outside interoperable safe range")
            return node
        if node is None or isinstance(node, bool):
            return node
        raise TypeError("unsupported canonical JSON value")
    normalized = visit(value)
    return json.dumps(normalized, ensure_ascii=False, sort_keys=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def verify_contract_identity(contract: dict) -> None:
    if not isinstance(contract, dict):
        raise TypeError("contract must be a JSON object")
    if contract.get("family") != "iqp_quadratic":
        raise ValueError("sampler accepts only the frozen quadratic family")
    if contract.get("schema") != "heavenzfire.iqp-quadratic-circuit/1":
        raise ValueError("unsupported circuit schema")
    if contract.get("n") != N_EXACT:
        raise ValueError("exact sampler is resource-capped to n=20")
    forbidden = {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract)
    if forbidden:
        raise ValueError("cubic/Build-2 fields are forbidden in the n=20 sampler")
    claimed = contract.get("circuit_sha256")
    unsigned = dict(contract)
    unsigned.pop("circuit_sha256", None)
    actual = sha256(jcs_bytes(unsigned))
    if claimed != actual:
        raise ValueError("circuit SHA-256 identity mismatch")
    one = contract.get("one_body_phase_k")
    two = contract.get("two_body_phase_k")
    edges = contract.get("edges")
    if not isinstance(one, list) or len(one) != N_EXACT:
        raise ValueError("one-body phase vector must contain exactly 20 entries")
    if not isinstance(two, list) or not isinstance(edges, list) or len(two) != len(edges):
        raise ValueError("two-body phases must correspond one-to-one with edges")
    for index, row in enumerate(one):
        if not isinstance(row, dict) or row.get("index") != index:
            raise ValueError("one-body phase indices must be ordered and contiguous")
        phase = row.get("phase_k")
        if isinstance(phase, bool) or not isinstance(phase, int) or not 0 <= phase < 9:
            raise ValueError("one-body phase_k must be an integer in [0,8]")
    previous = None
    for row, edge in zip(two, edges):
        if (not isinstance(edge, list) or len(edge) != 2 or
                any(isinstance(v, bool) or not isinstance(v, int) for v in edge)):
            raise ValueError("edge must contain two integer indices")
        left, right = edge
        if not 0 <= left < right < N_EXACT:
            raise ValueError("edge indices must satisfy 0 <= left < right < 20")
        if previous is not None and tuple(edge) <= previous:
            raise ValueError("edges must be strictly lexicographically ordered")
        previous = tuple(edge)
        if not isinstance(row, dict) or row.get("edge") != edge:
            raise ValueError("two-body phase edge does not match edge list")
        phase = row.get("phase_k")
        if isinstance(phase, bool) or not isinstance(phase, int) or not 0 <= phase < 9:
            raise ValueError("two-body phase_k must be an integer in [0,8]")


def exact_probabilities(contract: dict) -> tuple[np.ndarray, float]:
    """Return all 2^20 output probabilities and measured pre-sampling normalization."""
    verify_contract_identity(contract)
    count = 1 << N_EXACT
    states = np.arange(count, dtype=np.uint32)
    phase_k = np.zeros(count, dtype=np.int16)

    # Contract bit order is qubit 0 = most-significant bit.
    bit_columns = []
    for qubit in range(N_EXACT):
        bit = ((states >> (N_EXACT - 1 - qubit)) & 1).astype(np.int16)
        bit_columns.append(bit)
        phase_k += bit * contract["one_body_phase_k"][qubit]["phase_k"]

    for row in contract["two_body_phase_k"]:
        left, right = row["edge"]
        phase_k += (bit_columns[left] * bit_columns[right]) * row["phase_k"]

    # Start in |+>^n: each basis amplitude is 1/sqrt(2^n).
    # The final H^tensor-n transform contributes another 1/sqrt(2^n),
    # so the normalized Walsh-Hadamard sum is divided by 2^n.
    amplitudes = np.exp((2j * np.pi / 9.0) * phase_k.astype(np.float64)).astype(np.complex128)
    half = 1
    while half < count:
        blocks = amplitudes.reshape(-1, 2 * half)
        left = blocks[:, :half].copy()
        right = blocks[:, half:].copy()
        blocks[:, :half] = left + right
        blocks[:, half:] = left - right
        half *= 2
    amplitudes /= count
    probabilities = np.square(amplitudes.real) + np.square(amplitudes.imag)
    normalization = float(np.sum(probabilities, dtype=np.float64))
    if not np.all(np.isfinite(probabilities)):
        raise ArithmeticError("non-finite probability encountered")
    if np.any(probabilities < 0.0):
        raise ArithmeticError("negative probability encountered")
    if not math.isfinite(normalization) or abs(normalization - 1.0) > 5e-10:
        raise ArithmeticError(f"probability normalization outside tolerance: {normalization!r}")
    return probabilities, normalization


def sample_exact(contract: dict, seed: int, sample_count: int) -> dict:
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < (1 << 64):
        raise ValueError("seed must be an unsigned 64-bit integer")
    if (isinstance(sample_count, bool) or not isinstance(sample_count, int)
            or not 1 <= sample_count <= 1_000_000):
        raise ValueError("sample_count must be an integer in [1,1000000]")
    probabilities, normalization = exact_probabilities(contract)
    # Hash the exact little-endian float64 probability bytes separately. This keeps
    # floating-point values out of JCS while preserving the complete vector identity.
    probability_bytes = np.asarray(probabilities, dtype="<f8").tobytes(order="C")
    probability_digest = sha256(probability_bytes)
    rng = np.random.Generator(np.random.PCG64(seed))
    samples = rng.choice(1 << N_EXACT, size=sample_count, replace=True, p=probabilities)
    outputs = [int(value) for value in samples]
    unsigned_receipt = {
        "schema": "heavenzfire.iqp-vortex-exact-sampler-receipt/1",
        "n": N_EXACT,
        "circuit_sha256": contract["circuit_sha256"],
        "statevector_algorithm": STATEVECTOR_ALGORITHM,
        "arithmetic": "IEEE-754 complex128 amplitudes / float64 probabilities",
        "probability_dtype": "little-endian-float64",
        "probability_count": 1 << N_EXACT,
        "probability_vector_sha256": probability_digest,
        "normalization_observed_hex": normalization.hex(),
        "normalization_tolerance_decimal": "0.0000000005",
        "rng_algorithm": RNG_ALGORITHM,
        "seed_u64": seed,
        "sample_count": sample_count,
        "samples": outputs
    }
    receipt_bytes = jcs_bytes(unsigned_receipt)
    return {
        **unsigned_receipt,
        "receipt_sha256": sha256(receipt_bytes),
        "receipt_canonical_bytes": len(receipt_bytes)
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True, help="frozen n=20 circuit contract JSON")
    parser.add_argument("--seed", required=True, type=int, help="unsigned 64-bit deterministic seed")
    parser.add_argument("--samples", required=True, type=int, help="number of output bitstrings to draw")
    parser.add_argument("--out", required=True, help="receipt JSON output path")
    args = parser.parse_args()
    contract = json.loads(Path(args.contract).read_text(encoding="utf-8"))
    receipt = sample_exact(contract, args.seed, args.samples)
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": "PASS",
        "n": N_EXACT,
        "sample_count": receipt["sample_count"],
        "normalization_observed_hex": receipt["normalization_observed_hex"],
        "probability_vector_sha256": receipt["probability_vector_sha256"],
        "receipt_sha256": receipt["receipt_sha256"]
    }, sort_keys=True))


if __name__ == "__main__":
    main()
