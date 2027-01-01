"""Exploratory gate-by-gate MPS reference for the separate cubic-v2 experiment.

This module uses the monomial bit convention
    f(z) = sum_terms theta * product(z[q] for q in support)
and amplitudes H^n diag(exp(i f(z))) H^n |0>.
It is intentionally NOT the frozen Build-1 spin-variable / integer-phase contract.
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

Gate = tuple[tuple[int, ...], float]


def _validate(n: int, gates: Iterable[Gate], chi: int) -> list[Gate]:
    if n < 1:
        raise ValueError("n must be positive")
    if chi < 1:
        raise ValueError("chi must be positive")
    checked: list[Gate] = []
    for support, theta in gates:
        support = tuple(support)
        if not support or len(set(support)) != len(support):
            raise ValueError("each gate needs a nonempty support with unique qubits")
        if any(not isinstance(q, int) or q < 0 or q >= n for q in support):
            raise ValueError("gate support contains an out-of-range qubit")
        checked.append((tuple(sorted(support)), float(theta)))
    return checked


def exact_statevector(n: int, gates: Iterable[Gate]) -> np.ndarray:
    """Exact complex128 statevector using a Walsh-Hadamard transform."""
    checked = _validate(n, gates, 1)
    size = 1 << n
    basis = np.arange(size, dtype=np.uint64)
    phase = np.zeros(size, dtype=np.float64)
    for support, theta in checked:
        # Qubit 0 is the most-significant bit in serialized basis indices.
        mask = sum(1 << (n - 1 - q) for q in support)
        phase += theta * ((basis & mask) == mask)
    amplitudes = np.exp(1j * phase).astype(np.complex128)
    width = 1
    while width < size:
        view = amplitudes.reshape(-1, 2 * width)
        left = view[:, :width].copy()
        right = view[:, width:].copy()
        view[:, :width] = left + right
        view[:, width:] = left - right
        amplitudes = view.reshape(-1)
        width *= 2
    return amplitudes / size


def _split_block(block: np.ndarray, sites: int, chi: int) -> list[np.ndarray]:
    """Refactor a contracted MPS block with left-to-right truncated SVD."""
    left_dim, right_dim = block.shape[0], block.shape[-1]
    remainder = block.reshape(left_dim * 2, -1)
    tensors: list[np.ndarray] = []
    current_left = left_dim
    for index in range(sites - 1):
        u, singular, vh = np.linalg.svd(remainder, full_matrices=False)
        rank = min(chi, singular.size)
        tensors.append(u[:, :rank].reshape(current_left, 2, rank))
        remainder = singular[:rank, None] * vh[:rank, :]
        current_left = rank
        if index < sites - 2:
            remainder = remainder.reshape(current_left * 2, -1)
    tensors.append(remainder.reshape(current_left, 2, right_dim))
    return tensors


def _apply_diagonal_gate(
    tensors: list[np.ndarray], support: Sequence[int], theta: float, chi: int
) -> None:
    lo, hi = min(support), max(support)
    block = tensors[lo]
    for site in range(lo + 1, hi + 1):
        block = np.tensordot(block, tensors[site], axes=([-1], [0]))

    span = hi - lo + 1
    block = block.reshape((block.shape[0],) + (2,) * span + (block.shape[-1],))
    phase = np.ones((2,) * span, dtype=np.complex128)
    selected = [slice(None)] * span
    for qubit in support:
        selected[qubit - lo] = 1
    phase[tuple(selected)] = np.exp(1j * theta)
    block *= phase.reshape((1,) + (2,) * span + (1,))
    tensors[lo : hi + 1] = _split_block(block, span, chi)


def mps_statevector(
    n: int,
    gates: Iterable[Gate],
    chi: int,
    logical_order: Sequence[int] | None = None,
) -> np.ndarray:
    """Apply diagonal gates gate-by-gate, truncating each refactorization to chi.

    logical_order[site] gives the logical qubit placed at that MPS site.
    The returned vector always uses logical qubit 0 as the most-significant bit.
    """
    checked = _validate(n, gates, chi)
    order = list(range(n)) if logical_order is None else list(logical_order)
    if len(order) != n or sorted(order) != list(range(n)):
        raise ValueError("logical_order must be a permutation of range(n)")
    logical_to_site = {logical: site for site, logical in enumerate(order)}
    tensors = [
        np.ones((1, 2, 1), dtype=np.complex128) / np.sqrt(2.0)
        for _ in range(n)
    ]

    for support, theta in checked:
        sites = [logical_to_site[q] for q in support]
        _apply_diagonal_gate(tensors, sites, theta, chi)

    # Complete H^n diag(exp(i f)) H^n: the MPS was initialized in |+>^n,
    # so apply the final Hadamards after all diagonal phase gates.
    hadamard = np.array([[1.0, 1.0], [1.0, -1.0]], dtype=np.complex128) / np.sqrt(2.0)
    tensors = [np.einsum("ab,lbr->lar", hadamard, tensor) for tensor in tensors]

    state = tensors[0]
    for tensor in tensors[1:]:
        state = np.tensordot(state, tensor, axes=([-1], [0]))
    state = state.reshape((2,) * n)
    state = np.transpose(state, axes=[logical_to_site[q] for q in range(n)])
    vector = state.reshape(-1)
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm == 0:
        raise FloatingPointError("MPS contraction produced an invalid norm")
    return vector / norm


def compare_to_exact(
    n: int,
    gates: Iterable[Gate],
    chi: int,
    logical_order: Sequence[int] | None = None,
) -> dict[str, float]:
    """Return exact-vs-MPS diagnostics; does not claim a hardness result."""
    gates = list(gates)
    exact = exact_statevector(n, gates)
    approximate = mps_statevector(n, gates, chi, logical_order)
    return {
        "state_fidelity": float(abs(np.vdot(exact, approximate)) ** 2),
        "max_abs_amplitude_error": float(np.max(np.abs(exact - approximate))),
        "exact_norm": float(np.linalg.norm(exact)),
        "mps_norm": float(np.linalg.norm(approximate)),
    }
