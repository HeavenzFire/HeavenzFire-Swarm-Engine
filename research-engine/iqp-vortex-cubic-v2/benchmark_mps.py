"""Deterministic multi-seed n=8..18 cubic-v2 MPS benchmark; writes JSON evidence."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import platform
import time
from pathlib import Path
import numpy as np
from mps_validation import exact_statevector, mps_statevector

DEFAULT_SEEDS = [
    "HeavenzFire-proof-v1",
    "HeavenzFire-replication-v2",
    "HeavenzFire-replication-v3",
]

def u01(key, seed):
    return int.from_bytes(hashlib.sha256(f"{seed}:{key}".encode()).digest()[:8], "big") / 2**64

def angle(term, seed, delta=0.15):
    for counter in range(10000):
        digest = hashlib.sha256(f"{seed}:angle:{term}:{counter}".encode()).digest()
        value = -math.pi + int.from_bytes(digest[:8], "big") / 2**64 * 2 * math.pi
        if abs(value - round(value * 4 / math.pi) * math.pi / 4) >= delta:
            return value
    raise RuntimeError("angle rejection exhausted")

def make_terms(n, density, seed):
    terms = []
    for i in range(n):
        for j in range(i + 1, n):
            if u01(f"quad-keep:{i}:{j}", seed) < 1 / 3:
                terms.append(((i, j), angle(f"q:{i}:{j}", seed)))
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                if u01(f"cubic-keep:{i}:{j}:{k}", seed) < density:
                    terms.append(((i, j, k), angle(f"c:{i}:{j}:{k}", seed)))
    return terms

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

def run(args):
    report = {
        "seeds": args.seeds,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "method": "gate-by-gate MPS with adjacent SWAP routing; final statevector contracted for exact comparison",
        "replication_design": "independent deterministic circuit instances generated from distinct SHA-256 seed namespaces; every seed runs the full paired density/ordering/chi grid",
        "metric_definitions": {
            "raw_discarded_squared_weight_sum": "sum of unnormalized squared singular-value tails over all truncations; not a global probability",
            "relative_discarded_weight_sum": "sum over truncations of discarded squared singular-value weight divided by total squared singular-value weight at that truncation; a diagnostic sum, not a global error probability",
            "max_relative_discarded_weight": "largest per-truncation relative discarded squared weight",
            "norm_before_normalization": "contracted MPS statevector norm before final normalization",
            "pre_normalization_norm_deviation": "absolute difference of pre-normalization norm from one",
        },
        "orderings": "natural, reverse, deterministic pair-swap local minimum of total interaction span",
        "results": []
    }
    for seed in args.seeds:
        if not seed or not seed.strip():
            raise ValueError("seeds must be nonempty strings")
        for n in args.n_values:
            for density in args.densities:
                terms = make_terms(n, density, seed)
                circuit_payload = json.dumps(
                    {"n": n, "density": density, "terms": terms},
                    separators=(",", ":"), sort_keys=True
                ).encode()
                circuit_sha256 = hashlib.sha256(circuit_payload).hexdigest()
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
                            "norm_before_normalization": meta["norm_before_normalization"],
                            "pre_normalization_norm_deviation": meta["pre_normalization_norm_deviation"],
                            "state_fidelity": float(abs(np.vdot(exact, approx)) ** 2),
                            "linear_xeb": float((1 << n) * np.sum(ideal_p * approx_p) - 1),
                            "max_scaled_ideal_probability": float((1 << n) * ideal_p.max()),
                            "mps_probability_sum": float(approx_p.sum()),
                        })
                print(f"completed seed={seed}, n={n}, density={density}, terms={len(terms)}", flush=True)
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n-values", nargs="+", type=int, default=[8, 10, 12, 14, 16, 18])
    parser.add_argument("--densities", nargs="+", type=float, default=[0.1, 1/3])
    parser.add_argument("--chi-values", nargs="+", type=int, default=[64, 128, 256])
    parser.add_argument("--seeds", nargs="+", default=DEFAULT_SEEDS)
    parser.add_argument("--output", default="mps-benchmark-results.json")
    args = parser.parse_args()
    result = run(args)
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} with {len(result['results'])} measurements", flush=True)
