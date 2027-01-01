"""Deterministic spin-variable cubic IQP MPS benchmark; writes checkpointed JSON evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import tempfile
from itertools import combinations
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from mps_validation import exact_statevector, mps_statevector

DEFAULT_SEEDS = [
    "HeavenzFire-proof-v1",
    "HeavenzFire-replication-v2",
    "HeavenzFire-replication-v3",
]
SUPPORTED_N = (8, 10, 12, 14, 16, 18)
SUPPORTED_DENSITIES = (0.1, 1 / 3)
SUPPORTED_CHI = (64, 128, 256)
LABEL_WORD = (1, 2, 4, 8, 7, 5, 3, 6)
MATERIAL_LABELS = frozenset((1, 2, 4, 8, 7, 5))


def _digest_u64(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")


def _phase_k(domain: str) -> int:
    return _digest_u64(domain) % 9


def _cubic_keep(seed: str, support: tuple[int, int, int]) -> float:
    i, j, k = support
    value = _digest_u64(f"HF-IQPV2|CUBIC-KEEP|{seed}|{i}|{j}|{k}")
    return value / 2**64


def make_circuit(n: int, density: float, seed: str):
    """Build Build-1 spin topology plus a domain-separated cubic extension."""
    if n not in SUPPORTED_N:
        raise ValueError(f"n must be one of {SUPPORTED_N}")
    if not math.isfinite(density) or not 0.0 <= density <= 1.0:
        raise ValueError("cubic density must be finite and in [0, 1]")
    if not isinstance(seed, str) or not seed.strip():
        raise ValueError("seed must be a nonempty string")

    labels = [LABEL_WORD[index % len(LABEL_WORD)] for index in range(n)]
    material_indices = [index for index, label in enumerate(labels)
                        if label in MATERIAL_LABELS]
    edges = set()
    if len(material_indices) > 1:
        for index, left in enumerate(material_indices):
            right = material_indices[(index + 1) % len(material_indices)]
            if left != right:
                edges.add((min(left, right), max(left, right)))
    for block_start in range(0, n - 7, 8):
        block = labels[block_start:block_start + 8]
        left = block_start + block.index(3)
        right = block_start + block.index(6)
        edges.add((min(left, right), max(left, right)))
    edges = sorted(edges)

    one_body = [
        _phase_k(f"HF-IQPV1|SEED|{seed}|ONE|{q}")
        for q in range(n)
    ]
    two_body = [
        _phase_k(f"HF-IQPV1|SEED|{seed}|TWO|{left}|{right}")
        for left, right in edges
    ]
    cubic_supports = [
        support for support in combinations(range(n), 3)
        if _cubic_keep(seed, support) < density
    ]
    cubic_phases = [
        _phase_k(f"HF-IQPV2|CUBIC|{seed}|{i}|{j}|{k}")
        for i, j, k in cubic_supports
    ]

    phase_scale = 2.0 * math.pi / 9.0
    terms = [((q,), phase * phase_scale) for q, phase in enumerate(one_body)]
    terms += [(edge, phase * phase_scale) for edge, phase in zip(edges, two_body)]
    terms += [(support, phase * phase_scale)
              for support, phase in zip(cubic_supports, cubic_phases)]

    contract = {
        "schema": "heavenzfire.iqp-cubic-v2-mps-circuit.v1",
        "family": "iqp_cubic",
        "seed": seed,
        "n": n,
        "bit_order": "qubit0_most_significant",
        "spin_definition": "s_q=(-1)^z_q",
        "phase_encoding": "theta=2*pi*phase_k/9; phase_k in {0,...,8}",
        "vertex_labels": labels,
        "material_labels": sorted(MATERIAL_LABELS),
        "edges": [list(edge) for edge in edges],
        "one_body_phase_k": one_body,
        "two_body_phase_k": [
            {"support": list(edge), "phase_k": phase}
            for edge, phase in zip(edges, two_body)
        ],
        "cubic_density": repr(density),
        "cubic_terms": [
            {"support": list(support), "phase_k": phase}
            for support, phase in zip(cubic_supports, cubic_phases)
        ],
    }
    canonical = json.dumps(
        contract, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    circuit_sha256 = hashlib.sha256(canonical).hexdigest()
    return terms, contract, circuit_sha256


def make_terms(n, density, seed):
    """Compatibility helper returning the deterministic spin-product gates."""
    return make_circuit(n, density, seed)[0]


def ordering_cost(order, terms):
    pos = {logical: site for site, logical in enumerate(order)}
    return sum(max(pos[q] for q in support) - min(pos[q] for q in support)
               for support, _ in terms)


def optimized_order(n, terms):
    order = list(range(n))
    score = ordering_cost(order, terms)
    improved = True
    while improved:
        improved = False
        best = (score, None)
        for i in range(n - 1):
            for j in range(i + 1, n):
                candidate = order.copy()
                candidate[i], candidate[j] = candidate[j], candidate[i]
                candidate_score = ordering_cost(candidate, terms)
                if candidate_score < best[0]:
                    best = (candidate_score, (i, j))
        if best[1] is not None:
            i, j = best[1]
            order[i], order[j] = order[j], order[i]
            score = best[0]
            improved = True
    return order, score


def _atomic_json_write(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent,
        prefix=path.name + ".", suffix=".tmp", delete=False,
    ) as handle:
        temp_path = Path(handle.name)
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write("\\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, path)


def validate_args(args):
    if not args.seeds or any(not isinstance(seed, str) or not seed.strip()
                             for seed in args.seeds):
        raise ValueError("seeds must be nonempty strings")
    if len(set(args.seeds)) != len(args.seeds):
        raise ValueError("duplicate seeds are not independent replications")
    if not args.n_values or any(n not in SUPPORTED_N for n in args.n_values):
        raise ValueError(f"n-values must be drawn from {SUPPORTED_N}")
    if len(set(args.n_values)) != len(args.n_values):
        raise ValueError("duplicate n-values are not allowed")
    if not args.densities or any(
        not math.isfinite(d) or d < 0.0 or d > 1.0 for d in args.densities
    ):
        raise ValueError("densities must be finite values in [0, 1]")
    if len(set(args.densities)) != len(args.densities):
        raise ValueError("duplicate densities are not allowed")
    if not args.chi_values or any(chi not in SUPPORTED_CHI for chi in args.chi_values):
        raise ValueError(f"chi-values must be drawn from {SUPPORTED_CHI}")
    if len(set(args.chi_values)) != len(args.chi_values):
        raise ValueError("duplicate chi-values are not allowed")


def run(args, checkpoint_path: Path | None = None):
    validate_args(args)
    report = {
        "seeds": args.seeds,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "method": "spin-variable IQP; gate-by-gate MPS with adjacent SWAP routing",
        "phase_convention": "s_q=(-1)^z_q; theta=2*pi*phase_k/9; discrete phase_k",
        "replication_design": (
            "distinct deterministic seed namespaces; each seed runs the full "
            "paired density/ordering/chi grid; not independent hardware runs"
        ),
        "metric_definitions": {
            "raw_discarded_squared_weight_sum": (
                "sum of unnormalized squared singular-value tails over all "
                "truncations; not a global probability"
            ),
            "relative_discarded_weight_sum": (
                "sum of per-truncation relative discarded squared weights; "
                "a diagnostic sum, not a global error probability"
            ),
            "max_relative_discarded_weight": "largest per-truncation relative discarded squared weight",
            "norm_before_normalization": "contracted MPS statevector norm before final normalization",
            "pre_normalization_norm_deviation": "absolute difference of pre-normalization norm from one",
        },
        "orderings": "natural, reverse, deterministic pair-swap local minimum of total interaction span",
        "results": [],
        "completed_circuit_groups": 0,
        "expected_circuit_groups": len(args.seeds) * len(args.n_values) * len(args.densities),
        "complete": False,
    }
    for seed in args.seeds:
        for n in args.n_values:
            for density in args.densities:
                terms, contract, circuit_sha256 = make_circuit(n, density, seed)
                exact_start = time.perf_counter()
                exact = exact_statevector(n, terms)
                exact_seconds = time.perf_counter() - exact_start
                ideal_p = np.abs(exact) ** 2
                order_opt, opt_cost = optimized_order(n, terms)
                orderings = {
                    "natural": list(range(n)),
                    "reverse": list(reversed(range(n))),
                    "span_local_opt": order_opt,
                }
                for order_name, order in orderings.items():
                    for chi in args.chi_values:
                        start = time.perf_counter()
                        approx, meta = mps_statevector(
                            n, terms, chi, logical_order=order, return_metrics=True
                        )
                        elapsed = time.perf_counter() - start
                        approx_p = np.abs(approx) ** 2
                        report["results"].append({
                            "seed": seed,
                            "circuit_sha256": circuit_sha256,
                            "n": n,
                            "cubic_density": density,
                            "quadratic_terms": sum(len(s) == 2 for s, _ in terms),
                            "one_body_terms": sum(len(s) == 1 for s, _ in terms),
                            "cubic_terms": sum(len(s) == 3 for s, _ in terms),
                            "total_terms": len(terms),
                            "ordering": order_name,
                            "ordering_span_cost": ordering_cost(order, terms),
                            "optimized_span_cost": opt_cost,
                            "chi": chi,
                            "mps_seconds": elapsed,
                            "exact_seconds": exact_seconds,
                            "max_bond": meta["max_bond"],
                            "swap_count": meta["swap_count"],
                            "raw_discarded_squared_weight_sum": meta["raw_discarded_squared_weight_sum"],
                            "relative_discarded_weight_sum": meta["relative_discarded_weight_sum"],
                            "max_relative_discarded_weight": meta["max_relative_discarded_weight"],
                            "truncation_count": meta["truncation_count"],
                            "svd_decomposition_count": meta["svd_decomposition_count"],
                            "svd_fallback_count": meta["svd_fallback_count"],
                            "svd_backend": meta["svd_backend"],
                            "norm_before_normalization": meta["norm_before_normalization"],
                            "pre_normalization_norm_deviation": meta["pre_normalization_norm_deviation"],
                            "state_fidelity": float(abs(np.vdot(exact, approx)) ** 2),
                            "linear_xeb": float((1 << n) * np.sum(ideal_p * approx_p) - 1),
                            "max_scaled_ideal_probability": float((1 << n) * ideal_p.max()),
                            "mps_probability_sum": float(approx_p.sum()),
                        })
                report["completed_circuit_groups"] += 1
                if checkpoint_path is not None:
                    _atomic_json_write(checkpoint_path, report)
                print(
                    f"completed seed={seed}, n={n}, density={density}, terms={len(terms)}",
                    flush=True,
                )
    report["complete"] = True
    if checkpoint_path is not None:
        _atomic_json_write(checkpoint_path, report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n-values", nargs="+", type=int, default=list(SUPPORTED_N))
    parser.add_argument("--densities", nargs="+", type=float, default=list(SUPPORTED_DENSITIES))
    parser.add_argument("--chi-values", nargs="+", type=int, default=list(SUPPORTED_CHI))
    parser.add_argument("--seeds", nargs="+", default=DEFAULT_SEEDS)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    output = Path(args.output) if args.output else Path(
        f"mps-benchmark-results-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{os.getpid()}.json"
    )
    result = run(args, checkpoint_path=output)
    print(f"wrote {output} with {len(result['results'])} measurements", flush=True)
