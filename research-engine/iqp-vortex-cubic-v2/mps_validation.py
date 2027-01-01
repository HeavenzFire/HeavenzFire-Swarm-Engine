"""Cubic-v2 MPS reference using adjacent SWAP routing. Isolated from Build 1."""
from __future__ import annotations
from typing import Iterable, Sequence
import numpy as np

Gate = tuple[tuple[int, ...], float]

def _svd(matrix: np.ndarray):
    try:
        return np.linalg.svd(matrix, full_matrices=False)
    except np.linalg.LinAlgError:
        from scipy.linalg import svd
        return svd(matrix, full_matrices=False, lapack_driver="gesvd")

def _validate(n: int, gates: Iterable[Gate], chi: int) -> list[Gate]:
    if n < 1 or chi < 1:
        raise ValueError("n and chi must be positive")
    out = []
    for support, theta in gates:
        support = tuple(support)
        if not support or len(set(support)) != len(support):
            raise ValueError("support must be nonempty and unique")
        if any(not isinstance(q, int) or q < 0 or q >= n for q in support):
            raise ValueError("support index out of range")
        out.append((support, float(theta)))
    return out

def exact_statevector(n: int, gates: Iterable[Gate]) -> np.ndarray:
    gates = _validate(n, gates, 1)
    size = 1 << n
    basis = np.arange(size, dtype=np.uint64)
    phase = np.zeros(size, dtype=np.float64)
    for support, theta in gates:
        mask = sum(1 << (n - 1 - q) for q in support)
        phase += theta * ((basis & mask) == mask)
    y = np.exp(1j * phase).astype(np.complex128)
    width = 1
    while width < size:
        view = y.reshape(-1, 2 * width)
        a, b = view[:, :width].copy(), view[:, width:].copy()
        view[:, :width], view[:, width:] = a + b, a - b
        y = view.reshape(-1)
        width *= 2
    return y / size

def _split_pair(block: np.ndarray, chi: int):
    dl, _, _, dr = block.shape
    matrix = np.ascontiguousarray(block).reshape(dl * 2, 2 * dr)
    if not np.isfinite(matrix).all():
        raise FloatingPointError("non-finite values reached SWAP SVD")
    u, s, vh = _svd(matrix)
    rank = min(chi, len(s))
    loss = float(np.sum(s[rank:] ** 2))
    left = u[:, :rank].reshape(dl, 2, rank)
    right = (s[:rank, None] * vh[:rank]).reshape(rank, 2, dr)
    return left, right, loss

def _swap(tensors, order, site, chi):
    block = np.tensordot(tensors[site], tensors[site + 1], axes=([-1], [0]))
    block = block.transpose(0, 2, 1, 3)
    left, right, loss = _split_pair(block, chi)
    tensors[site], tensors[site + 1] = left, right
    order[site], order[site + 1] = order[site + 1], order[site]
    return loss

def _route(tensors, order, support, chi):
    selected = sorted(support, key=order.index)
    start = min(order.index(q) for q in selected)
    swaps, loss, max_bond = 0, 0.0, max((t.shape[2] for t in tensors[:-1]), default=1)
    for offset, logical in enumerate(selected):
        target = start + offset
        current = order.index(logical)
        while current > target:
            loss += _swap(tensors, order, current - 1, chi)
            max_bond = max(max_bond, tensors[current - 1].shape[2])
            swaps += 1
            current -= 1
    return start, swaps, loss, max_bond

def _apply_local(tensors, start, width, theta, chi):
    block = tensors[start]
    for site in range(start + 1, start + width):
        block = np.tensordot(block, tensors[site], axes=([-1], [0]))
    dl, dr = block.shape[0], block.shape[-1]
    shaped = block.reshape((dl,) + (2,) * width + (dr,))
    phase = np.ones((2,) * width, dtype=np.complex128)
    phase[(1,) * width] = np.exp(1j * theta)
    shaped *= phase.reshape((1,) + (2,) * width + (1,))
    remainder = np.ascontiguousarray(shaped).reshape(dl * 2, -1)
    if not np.isfinite(remainder).all():
        raise FloatingPointError("non-finite values reached gate SVD")
    left_dim, replacement, loss = dl, [], 0.0
    for index in range(width - 1):
        if not np.isfinite(remainder).all():
            raise FloatingPointError("non-finite values reached gate SVD")
        u, s, vh = _svd(remainder)
        rank = min(chi, len(s))
        loss += float(np.sum(s[rank:] ** 2))
        replacement.append(u[:, :rank].reshape(left_dim, 2, rank))
        remainder = s[:rank, None] * vh[:rank]
        left_dim = rank
        if index < width - 2:
            remainder = remainder.reshape(left_dim * 2, -1)
    replacement.append(remainder.reshape(left_dim, 2, dr))
    tensors[start:start + width] = replacement
    return loss

def mps_statevector(n: int, gates: Iterable[Gate], chi: int,
                    logical_order: Sequence[int] | None = None,
                    return_metrics: bool = False):
    gates = _validate(n, gates, chi)
    order = list(range(n)) if logical_order is None else list(logical_order)
    if len(order) != n or sorted(order) != list(range(n)):
        raise ValueError("logical_order must be a permutation of range(n)")
    tensors = [np.ones((1, 2, 1), dtype=np.complex128) / np.sqrt(2.0) for _ in range(n)]
    swaps, discarded, max_bond = 0, 0.0, 1
    for support, theta in gates:
        start, count, loss, route_bond = _route(tensors, order, support, chi)
        swaps += count
        discarded += loss
        max_bond = max(max_bond, route_bond)
        discarded += _apply_local(tensors, start, len(support), theta, chi)
        max_bond = max(max_bond, max((t.shape[2] for t in tensors[:-1]), default=1))
    h = np.array([[1.0, 1.0], [1.0, -1.0]], dtype=np.complex128) / np.sqrt(2.0)
    tensors = [np.einsum("ab,lbr->lar", h, t) for t in tensors]
    state = tensors[0]
    for tensor in tensors[1:]:
        state = np.tensordot(state, tensor, axes=([-1], [0]))
    state = state.reshape((2,) * n)
    state = np.transpose(state, axes=[order.index(q) for q in range(n)])
    vector = state.reshape(-1)
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm == 0:
        raise FloatingPointError("invalid MPS norm")
    vector = vector / norm
    metrics = {"max_bond": int(max_bond), "swap_count": int(swaps),
               "discarded_weight_sum": float(discarded),
               "norm_before_normalization": float(norm)}
    return (vector, metrics) if return_metrics else vector

def compare_to_exact(n: int, gates: Iterable[Gate], chi: int,
                     logical_order: Sequence[int] | None = None):
    gates = list(gates)
    exact = exact_statevector(n, gates)
    approx = mps_statevector(n, gates, chi, logical_order)
    return {"state_fidelity": float(abs(np.vdot(exact, approx)) ** 2),
            "max_abs_amplitude_error": float(np.max(np.abs(exact - approx))),
            "exact_norm": float(np.linalg.norm(exact)),
            "mps_norm": float(np.linalg.norm(approx))}
