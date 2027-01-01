"""Spin-variable cubic IQP MPS reference using adjacent SWAP routing."""
from __future__ import annotations
from itertools import product
from typing import Iterable, Sequence
import numpy as np

Gate = tuple[tuple[int, ...], float]


def _svd(matrix: np.ndarray):
    try:
        u, s, vh = np.linalg.svd(matrix, full_matrices=False)
        return u, s, vh, 0
    except np.linalg.LinAlgError:
        from scipy.linalg import svd
        u, s, vh = svd(matrix, full_matrices=False, lapack_driver="gesvd")
        return u, s, vh, 1


def _validate(n: int, gates: Iterable[Gate], chi: int) -> list[Gate]:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError("n must be a positive integer")
    if isinstance(chi, bool) or not isinstance(chi, int) or chi < 1:
        raise ValueError("chi must be a positive integer")
    out = []
    for support, theta in gates:
        support = tuple(support)
        if not support or len(support) > 3 or len(set(support)) != len(support):
            raise ValueError("support must contain one to three unique qubits")
        if any(isinstance(q, bool) or not isinstance(q, int) or q < 0 or q >= n
               for q in support):
            raise ValueError("support index out of range")
        theta = float(theta)
        if not np.isfinite(theta):
            raise ValueError("gate angle must be finite")
        out.append((support, theta))
    return out


def exact_statevector(n: int, gates: Iterable[Gate]) -> np.ndarray:
    """Evaluate H^n diag(exp(i sum theta_S prod_{q in S} Z_q)) H^n |0>."""
    gates = _validate(n, gates, 1)
    size = 1 << n
    basis = np.arange(size, dtype=np.uint64)
    phase = np.zeros(size, dtype=np.float64)
    for support, theta in gates:
        spin_product = np.ones(size, dtype=np.int8)
        for q in support:
            bit = (basis >> (n - 1 - q)) & 1
            spin_product *= np.where(bit == 0, 1, -1).astype(np.int8)
        phase += theta * spin_product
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
    u, s, vh, fallback_count = _svd(matrix)
    rank = min(chi, len(s))
    raw_loss = float(np.sum(s[rank:] ** 2))
    total_weight = float(np.sum(s ** 2))
    relative_loss = raw_loss / total_weight if total_weight > 0.0 else 0.0
    left = u[:, :rank].reshape(dl, 2, rank)
    right = (s[:rank, None] * vh[:rank]).reshape(rank, 2, dr)
    return left, right, raw_loss, relative_loss, fallback_count


def _swap(tensors, order, site, chi):
    block = np.tensordot(tensors[site], tensors[site + 1], axes=([-1], [0]))
    block = block.transpose(0, 2, 1, 3)
    left, right, raw_loss, relative_loss, fallback_count = _split_pair(block, chi)
    tensors[site], tensors[site + 1] = left, right
    order[site], order[site + 1] = order[site + 1], order[site]
    return raw_loss, relative_loss, fallback_count


def _route(tensors, order, support, chi):
    selected = sorted(support, key=order.index)
    start = min(order.index(q) for q in selected)
    swaps, raw_loss, relative_loss, max_relative, max_bond, fallback_count = (
        0, 0.0, 0.0, 0.0, max((t.shape[2] for t in tensors[:-1]), default=1), 0
    )
    for offset, logical in enumerate(selected):
        target = start + offset
        current = order.index(logical)
        while current > target:
            raw, relative, fallback = _swap(tensors, order, current - 1, chi)
            fallback_count += fallback
            raw_loss += raw
            relative_loss += relative
            max_relative = max(max_relative, relative)
            max_bond = max(max_bond, tensors[current - 1].shape[2])
            swaps += 1
            current -= 1
    return start, swaps, raw_loss, relative_loss, max_relative, max_bond, fallback_count


def _apply_local(tensors, start, width, theta, chi):
    block = tensors[start]
    for site in range(start + 1, start + width):
        block = np.tensordot(block, tensors[site], axes=([-1], [0]))
    dl, dr = block.shape[0], block.shape[-1]
    shaped = block.reshape((dl,) + (2,) * width + (dr,))
    phase = np.empty((2,) * width, dtype=np.complex128)
    for bits in product((0, 1), repeat=width):
        spin_product = -1.0 if sum(bits) % 2 else 1.0
        phase[bits] = np.exp(1j * theta * spin_product)
    shaped *= phase.reshape((1,) + (2,) * width + (1,))
    remainder = np.ascontiguousarray(shaped).reshape(dl * 2, -1)
    if not np.isfinite(remainder).all():
        raise FloatingPointError("non-finite values reached gate SVD")
    left_dim, replacement = dl, []
    raw_loss_sum = relative_loss_sum = max_relative_loss = 0.0
    truncation_count = fallback_count = 0
    for index in range(width - 1):
        if not np.isfinite(remainder).all():
            raise FloatingPointError("non-finite values reached gate SVD")
        u, s, vh, fallback = _svd(remainder)
        fallback_count += fallback
        rank = min(chi, len(s))
        raw_loss = float(np.sum(s[rank:] ** 2))
        total_weight = float(np.sum(s ** 2))
        relative_loss = raw_loss / total_weight if total_weight > 0.0 else 0.0
        raw_loss_sum += raw_loss
        relative_loss_sum += relative_loss
        max_relative_loss = max(max_relative_loss, relative_loss)
        truncation_count += 1
        replacement.append(u[:, :rank].reshape(left_dim, 2, rank))
        remainder = s[:rank, None] * vh[:rank]
        left_dim = rank
        if index < width - 2:
            remainder = remainder.reshape(left_dim * 2, -1)
    replacement.append(remainder.reshape(left_dim, 2, dr))
    tensors[start:start + width] = replacement
    return raw_loss_sum, relative_loss_sum, max_relative_loss, truncation_count, fallback_count


def mps_statevector(n: int, gates: Iterable[Gate], chi: int,
                    logical_order: Sequence[int] | None = None,
                    return_metrics: bool = False):
    gates = _validate(n, gates, chi)
    order = list(range(n)) if logical_order is None else list(logical_order)
    if len(order) != n or sorted(order) != list(range(n)):
        raise ValueError("logical_order must be a permutation of range(n)")
    tensors = [np.ones((1, 2, 1), dtype=np.complex128) / np.sqrt(2.0) for _ in range(n)]
    swaps = truncation_count = svd_fallback_count = 0
    raw_discarded_sum = relative_discarded_sum = max_relative_discarded = 0.0
    max_bond = 1
    for support, theta in gates:
        start, count, raw, relative, max_rel, route_bond, route_fallbacks = _route(
            tensors, order, support, chi
        )
        swaps += count
        truncation_count += count
        svd_fallback_count += route_fallbacks
        raw_discarded_sum += raw
        relative_discarded_sum += relative
        max_relative_discarded = max(max_relative_discarded, max_rel)
        max_bond = max(max_bond, route_bond)
        raw, relative, max_rel, count, gate_fallbacks = _apply_local(
            tensors, start, len(support), theta, chi
        )
        raw_discarded_sum += raw
        relative_discarded_sum += relative
        max_relative_discarded = max(max_relative_discarded, max_rel)
        truncation_count += count
        svd_fallback_count += gate_fallbacks
        max_bond = max(max_bond, max((t.shape[2] for t in tensors[:-1]), default=1))
    h = np.array([[1.0, 1.0], [1.0, -1.0]], dtype=np.complex128) / np.sqrt(2.0)
    tensors = [np.einsum("ab,lbr->lar", h, t) for t in tensors]
    state = tensors[0]
    for tensor in tensors[1:]:
        state = np.tensordot(state, tensor, axes=([-1], [0]))
    state = state.reshape((2,) * n)
    state = np.transpose(state, axes=[order.index(q) for q in range(n)])
    vector = state.reshape(-1)
    norm_before_normalization = float(np.linalg.norm(vector))
    if not np.isfinite(norm_before_normalization) or norm_before_normalization == 0:
        raise FloatingPointError("invalid MPS norm")
    vector = vector / norm_before_normalization
    metrics = {
        "max_bond": int(max_bond),
        "swap_count": int(swaps),
        "truncation_count": int(truncation_count),
        "svd_decomposition_count": int(truncation_count),
        "svd_fallback_count": int(svd_fallback_count),
        "svd_backend": (
            "numpy" if svd_fallback_count == 0 else
            "scipy_gesvd_fallback" if svd_fallback_count == truncation_count else
            "mixed_numpy_scipy_gesvd"
        ),
        "raw_discarded_squared_weight_sum": float(raw_discarded_sum),
        "relative_discarded_weight_sum": float(relative_discarded_sum),
        "max_relative_discarded_weight": float(max_relative_discarded),
        "norm_before_normalization": norm_before_normalization,
        "pre_normalization_norm_deviation": abs(norm_before_normalization - 1.0),
    }
    return (vector, metrics) if return_metrics else vector


def compare_to_exact(n: int, gates: Iterable[Gate], chi: int,
                     logical_order: Sequence[int] | None = None):
    gates = list(gates)
    exact = exact_statevector(n, gates)
    approx, meta = mps_statevector(
        n, gates, chi, logical_order, return_metrics=True
    )
    return {
        "state_fidelity": float(abs(np.vdot(exact, approx)) ** 2),
        "max_abs_amplitude_error": float(np.max(np.abs(exact - approx))),
        "exact_norm": float(np.linalg.norm(exact)),
        "mps_norm": float(np.linalg.norm(approx)),
        **meta,
    }
