#!/usr/bin/env python3
"""Exact small-system IQP probability evaluator using a complex128 Walsh-Hadamard transform."""
from __future__ import annotations
import numpy as np

EXACT_STATEVECTOR_MAX_N = 20


class ExactReferenceLimitError(ValueError):
    """Raised when exact statevector evaluation exceeds the declared reference limit."""


def exact_probabilities(contract, max_exact_n=EXACT_STATEVECTOR_MAX_N):
    """Return p(x)=2^(-2n)|sum_z (-1)^(x.z) exp(i f(z))|^2 in integer x order.

    The contract's serialized bit order is qubit-0-most-significant. The FWHT
    operates on integer-index bits; parity is invariant under that bit
    permutation, so output indices map to the same declared bitstring order.
    No renormalization is applied: normalization error remains measurable.
    """
    if not isinstance(contract, dict) or contract.get("family") != "iqp_quadratic":
        raise ValueError("exact Build-1 evaluator requires an iqp_quadratic contract")
    forbidden = {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract)
    if forbidden:
        raise ValueError("Build-1 exact evaluator rejects cubic fields")
    n = contract.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError("n must be a positive integer")
    if n > max_exact_n:
        raise ExactReferenceLimitError(
            f"exact statevector is capped at n<={max_exact_n}; n={n} is not evaluated"
        )
    if contract.get("bit_order") != "qubit_0_most_significant; exactly_n_bits":
        raise ValueError("unsupported bit-order declaration")
    one_body = contract.get("one_body_phase_k")
    two_body = contract.get("two_body_phase_k")
    if not isinstance(one_body, list) or len(one_body) != n:
        raise ValueError("one-body coefficient table must contain exactly n entries")
    if not isinstance(two_body, list):
        raise ValueError("two-body coefficient table must be an array")
    one = {}
    for item in one_body:
        if not isinstance(item, dict):
            raise ValueError("one-body entries must be objects")
        index, phase = item.get("index"), item.get("phase_k")
        if (isinstance(index, bool) or not isinstance(index, int) or
                index in one or not 0 <= index < n):
            raise ValueError("invalid or duplicate one-body index")
        if isinstance(phase, bool) or not isinstance(phase, int) or not 0 <= phase <= 8:
            raise ValueError("one-body phase_k must be an integer in [0,8]")
        one[index] = phase
    if set(one) != set(range(n)):
        raise ValueError("one-body indices are incomplete")
    edges = set()
    for item in two_body:
        if not isinstance(item, dict):
            raise ValueError("two-body entries must be objects")
        edge, phase = item.get("edge"), item.get("phase_k")
        if not isinstance(edge, list) or len(edge) != 2:
            raise ValueError("two-body edge must contain two indices")
        left, right = edge
        if (not isinstance(left, int) or isinstance(left, bool) or
                not isinstance(right, int) or isinstance(right, bool) or
                not 0 <= left < right < n):
            raise ValueError("two-body edge must satisfy 0 <= j < k < n")
        if (left, right) in edges:
            raise ValueError("duplicate two-body edge")
        if isinstance(phase, bool) or not isinstance(phase, int) or not 0 <= phase <= 8:
            raise ValueError("two-body phase_k must be an integer in [0,8]")
        edges.add((left, right))
    declared = contract.get("edges")
    if (not isinstance(declared, list) or
            [tuple(edge) for edge in declared if isinstance(edge, list) and len(edge) == 2] !=
            sorted(edges) or len(declared) != len(edges)):
        raise ValueError("two-body coefficient table must exactly match the declared edge list")

    state_count = 1 << n
    z = np.arange(state_count, dtype=np.uint32)
    phase_function = np.zeros(state_count, dtype=np.float64)
    angle_unit = (2.0 * np.pi) / 9.0
    for index, phase_k in one.items():
        bit = ((z >> (n - 1 - index)) & 1).astype(np.float64)
        phase_function += (angle_unit * phase_k) * (1.0 - 2.0 * bit)
    phase_lookup = {tuple(item["edge"]): item["phase_k"] for item in two_body}
    for (left, right), phase_k in phase_lookup.items():
        left_bit = ((z >> (n - 1 - left)) & 1).astype(np.float64)
        right_bit = ((z >> (n - 1 - right)) & 1).astype(np.float64)
        phase_function += (angle_unit * phase_k) * (1.0 - 2.0 * left_bit) * (1.0 - 2.0 * right_bit)

    transformed = np.exp(1j * phase_function).astype(np.complex128, copy=False)
    for bit in range(n):
        half = 1 << bit
        blocks = transformed.reshape(-1, 2, half)
        low = blocks[:, 0, :].copy()
        high = blocks[:, 1, :].copy()
        blocks[:, 0, :] = low + high
        blocks[:, 1, :] = low - high
    denominator = float(1 << (2 * n))
    probabilities = (transformed.real * transformed.real +
                    transformed.imag * transformed.imag) / denominator
    return np.asarray(probabilities, dtype=np.float64)
