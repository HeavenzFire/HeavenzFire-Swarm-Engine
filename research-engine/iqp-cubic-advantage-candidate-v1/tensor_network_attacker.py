#!/usr/bin/env python3
"""Independent binary-factor TN path planner and exact small-fixture contraction.

This module deliberately does not invent the IQP phase map for the cubic
candidate. It accepts explicitly supplied factors for exact contraction;
the candidate-specific adapter remains NOT IMPLEMENTED until its phase
semantics and independently verified instance inputs are supplied.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

SCHEMA = "heavenzfire.iqp.cubic-instance.v1"
RECEIPT_SCHEMA = "heavenzfire.iqp.tensor-network-attacker-receipt.v1"
CONTRACT = {
    "n": [30, 40, 50],
    "cubic_density_min": 0.25,
    "treewidth_lower_min": 25,
    "k26_witness_required": True,
    "nested_cubic_forbidden": True,
    "delta": "0.15",
    "a": "0.498",
    "anticoncentration_target": "2.000",
    "mps_chi_ceiling": 4096,
    "resource_caps": {"wall_seconds": 3600, "host_ram_bytes": 34359738368},
}


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_json(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def primal_graph(n: int, triples: Sequence[Sequence[int]]) -> dict[int, set[int]]:
    graph = {v: set() for v in range(n)}
    for triple in triples:
        for u, v in itertools.combinations(triple, 2):
            graph[u].add(v)
            graph[v].add(u)
    return graph


def min_fill_order(graph: dict[int, set[int]]) -> tuple[list[int], int, int]:
    """Deterministic min-fill elimination; returns order, width, fill-edge count."""
    g = {v: set(ns) for v, ns in graph.items()}
    order: list[int] = []
    width = 0
    fill_count = 0
    while g:
        candidates = []
        for v, ns in g.items():
            missing = sum(1 for a, b in itertools.combinations(sorted(ns), 2) if b not in g[a])
            candidates.append((missing, len(ns), v))
        _, _, chosen = min(candidates)
        ns = sorted(g[chosen])
        width = max(width, len(ns))
        for a, b in itertools.combinations(ns, 2):
            if b not in g[a]:
                g[a].add(b)
                g[b].add(a)
                fill_count += 1
        for u in ns:
            g[u].discard(chosen)
        del g[chosen]
        order.append(chosen)
    return order, width, fill_count


def min_degree_order(graph: dict[int, set[int]]) -> tuple[list[int], int, int]:
    g = {v: set(ns) for v, ns in graph.items()}
    order: list[int] = []
    width = 0
    fill_count = 0
    while g:
        chosen = min(g, key=lambda v: (len(g[v]), v))
        ns = sorted(g[chosen])
        width = max(width, len(ns))
        for a, b in itertools.combinations(ns, 2):
            if b not in g[a]:
                g[a].add(b)
                g[b].add(a)
                fill_count += 1
        for u in ns:
            g[u].discard(chosen)
        del g[chosen]
        order.append(chosen)
    return order, width, fill_count


def validate_instance(instance: dict) -> dict:
    errors: list[str] = []
    if not isinstance(instance, dict) or instance.get("schema") != SCHEMA:
        return {"valid": False, "errors": ["instance schema mismatch"]}
    n, triples = instance.get("n"), instance.get("triples")
    if type(n) is not int or n not in CONTRACT["n"]:
        return {"valid": False, "errors": ["n must be one of 30, 40, 50"]}
    if not isinstance(triples, list):
        errors.append("triples must be an array")
        triples = []
    normalized: list[tuple[int, int, int]] = []
    for i, term in enumerate(triples):
        if (not isinstance(term, list) or len(term) != 3
                or any(type(v) is not int for v in term)
                or term != sorted(term) or len(set(term)) != 3
                or any(v < 0 or v >= n for v in term)):
            errors.append(f"triple[{i}] must be a sorted 3-subset of [0,n)")
            continue
        normalized.append(tuple(term))
    if len(set(normalized)) != len(normalized):
        errors.append("duplicate cubic terms are forbidden")
    total = math.comb(n, 3) if isinstance(n, int) and n >= 3 else 0
    density = len(set(normalized)) / total if total else 0.0
    if density < CONTRACT["cubic_density_min"]:
        errors.append("cubic density |T|/C(n,3) is below 0.25")
    graph = primal_graph(n, normalized) if isinstance(n, int) and n > 0 else {}
    k26 = all(b in graph[a] for a, b in itertools.combinations(range(min(n, 26)), 2))
    if CONTRACT["k26_witness_required"] and not k26:
        errors.append("K26 primal-graph witness missing; treewidth lower bound 25 uncertified")
    order, width, fills = min_fill_order(graph) if graph else ([], 0, 0)
    # The deterministic min-fill width is an upper bound, not an exact treewidth claim.
    complete = bool(graph) and all(len(ns) == n - 1 for ns in graph.values())
    if width < CONTRACT["treewidth_lower_min"]:
        errors.append("elimination upper bound is below required treewidth lower bound")
    return {
        "valid": not errors, "errors": errors, "n": n, "term_count": len(set(normalized)),
        "cubic_density": density, "primal_edge_count": sum(map(len, graph.values())) // 2,
        "k26_witness": k26, "treewidth_lower_bound": 25 if k26 else None,
        "elimination_order": order, "treewidth_upper_bound": width,
        "treewidth_exact": n - 1 if complete else None,
        "min_fill_edges": fills,
    }


def make_plan(graph: dict[int, set[int]], memory_cap_bytes: int = 34359738368) -> dict:
    if memory_cap_bytes < 16:
        raise ValueError("memory cap must be at least one complex128 value")
    candidates = []
    for strategy, fn in (("min_fill", min_fill_order), ("min_degree", min_degree_order)):
        order, width, fills = fn(graph)
        candidates.append((width, fills, strategy, order))
    _, _, strategy, order = min(candidates, key=lambda x: (x[0], x[1], x[2]))
    n = len(graph)
    sliced: list[int] = []
    remaining = {v: set(ns) for v, ns in graph.items()}
    while remaining:
        _, width, _ = min_fill_order(remaining)
        peak = 16 * (1 << (width + 1))
        if peak <= memory_cap_bytes:
            break
        # Slice highest current degree first; tie-break on lowest variable id.
        chosen = min(remaining, key=lambda v: (-len(remaining[v]), v))
        for u in list(remaining[chosen]):
            remaining[u].discard(chosen)
        del remaining[chosen]
        sliced.append(chosen)
    if remaining:
        residual_order, residual_width, residual_fills = min_fill_order(remaining)
        peak_bytes = 16 * (1 << (residual_width + 1))
    else:
        residual_order, residual_width, residual_fills, peak_bytes = [], 0, 0, 16
    slices = 1 << len(sliced)
    estimated_ops = slices * max(1, len(remaining)) * (1 << (residual_width + 1))
    return {
        "schema": "heavenzfire.iqp.tensor-network-plan.v1",
        "strategy": strategy, "unsliced_order": order,
        "sliced_variables": sliced, "slice_count": slices,
        "contraction_order_after_slicing": residual_order,
        "estimated_treewidth_after_slicing": residual_width,
        "estimated_peak_intermediate_bytes": peak_bytes,
        "estimated_complex_multiply_adds": estimated_ops,
        "memory_cap_bytes": memory_cap_bytes,
        "path_is_heuristic": True, "runtime_measured": False,
        "warning": "Operation and memory values are structural estimates, not measured execution.",
    }


@dataclass(frozen=True)
class BinaryFactor:
    scope: tuple[int, ...]
    values: tuple[complex, ...]

    def __post_init__(self):
        if tuple(sorted(set(self.scope))) != self.scope:
            raise ValueError("factor scope must be sorted and unique")
        if len(self.values) != (1 << len(self.scope)):
            raise ValueError("factor value count must equal 2**len(scope)")


def _factor_value(factor: BinaryFactor, assignment: dict[int, int]) -> complex:
    index = 0
    for bit, variable in enumerate(factor.scope):
        index |= (assignment[variable] & 1) << bit
    return factor.values[index]


def _restrict(factor: BinaryFactor, fixed: dict[int, int]) -> BinaryFactor:
    kept = tuple(v for v in factor.scope if v not in fixed)
    vals = []
    for bits in range(1 << len(kept)):
        assignment = dict(fixed)
        assignment.update({v: (bits >> i) & 1 for i, v in enumerate(kept)})
        vals.append(_factor_value(factor, assignment))
    return BinaryFactor(kept, tuple(vals))


def _contract_one_slice(factors: Sequence[BinaryFactor], order: Sequence[int]) -> complex:
    work = list(factors)
    for variable in order:
        bucket = [f for f in work if variable in f.scope]
        if not bucket:
            continue
        work = [f for f in work if variable not in f.scope]
        union = tuple(sorted(set().union(*(set(f.scope) for f in bucket))))
        out_scope = tuple(v for v in union if v != variable)
        out_values: list[complex] = []
        for bits in range(1 << len(out_scope)):
            base = {v: (bits >> i) & 1 for i, v in enumerate(out_scope)}
            total = 0j
            for value in (0, 1):
                assignment = dict(base)
                assignment[variable] = value
                product = 1 + 0j
                for factor in bucket:
                    product *= _factor_value(factor, assignment)
                total += product
            out_values.append(total)
        work.append(BinaryFactor(out_scope, tuple(out_values)))
    result = 1 + 0j
    for factor in work:
        if factor.scope:
            raise ValueError("elimination order omitted variables")
        result *= factor.values[0]
    return result


def contract_binary_factors(factors: Sequence[BinaryFactor], order: Sequence[int],
                            sliced_variables: Sequence[int] = ()) -> complex:
    """Exact complex128-style contraction for explicit small binary factors."""
    sliced = tuple(sorted(set(sliced_variables)))
    total = 0j
    for bits in range(1 << len(sliced)):
        fixed = {v: (bits >> i) & 1 for i, v in enumerate(sliced)}
        restricted = [_restrict(f, fixed) for f in factors]
        total += _contract_one_slice(restricted, [v for v in order if v not in fixed])
    return total


def score_distribution(probabilities: Sequence[float], samples: Sequence[int]) -> dict:
    size = len(probabilities)
    if size < 2 or size & (size - 1):
        raise ValueError("probability vector length must be 2**n")
    if not samples or any(type(x) is not int or x < 0 or x >= size for x in samples):
        raise ValueError("samples must be nonempty integer outcomes in the vector range")
    if any(p < 0 or not math.isfinite(p) for p in probabilities):
        raise ValueError("probabilities must be finite and nonnegative")
    if not math.isclose(sum(probabilities), 1.0, rel_tol=0, abs_tol=1e-10):
        raise ValueError("probability vector must be normalized")
    counts = [0] * size
    for sample in samples:
        counts[sample] += 1
    q = [c / len(samples) for c in counts]
    xeb = size * (sum(probabilities[x] for x in samples) / len(samples)) - 1.0
    tvd = 0.5 * sum(abs(p - qx) for p, qx in zip(probabilities, q))
    classical_fidelity = sum(math.sqrt(p * qx) for p, qx in zip(probabilities, q)) ** 2
    a2 = size * sum(p * p for p in probabilities)
    return {
        "linear_xeb": xeb, "tvd_plugin_descriptive": tvd,
        "distribution_fidelity_squared_bhattacharyya": classical_fidelity,
        "anticoncentration_collision_moment_a2": a2,
        "sample_count": len(samples), "tvd_is_advantage_gate": False,
    }


def not_run_receipt(instance_digest: str | None = None, plan: dict | None = None) -> dict:
    return {
        "schema": RECEIPT_SCHEMA, "verdict": "ABSTAIN",
        "contract_targets": CONTRACT,
        "execution_status": "NOT RUN", "model_adapter_status": "NOT IMPLEMENTED",
        "instance_sha256": instance_digest, "plan": plan,
        "mps_chi_ceiling": 4096, "mps_arm_status": "NOT RUN",
        "fidelity_status": "NOT RUN", "xeb_status": "NOT RUN",
        "tvd_status": "NOT RUN", "anticoncentration_status": "NOT RUN",
        "resource_ledger": {
            "status": "NOT RUN", "wall_seconds": None, "peak_ram_bytes": None,
            "accelerator_seconds": None, "energy_joules": None,
            "attempts": [], "budget_transfer": False,
        },
        "blockers": [
            "No candidate-specific phase/model adapter is defined; do not infer IQP semantics from phase labels.",
            "No contraction/sampling execution or raw sample stream was supplied.",
            "Independent ideal-probability oracle and scoring evidence are absent.",
            "MPS chi=4096 comparison and cross-attacker resource ledger are NOT RUN.",
            "delta=0.15 and a=0.498 remain unbound to defined observables.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path)
    parser.add_argument("--write-receipt", type=Path)
    args = parser.parse_args()
    instance = json.loads(args.instance.read_text(encoding="utf-8")) if args.instance else None
    validation = validate_instance(instance) if instance is not None else None
    plan = None
    digest = None
    if instance is not None:
        digest = sha256_json(instance)
        if validation and validation["valid"]:
            graph = primal_graph(instance["n"], instance["triples"])
            plan = make_plan(graph)
    receipt = not_run_receipt(digest, plan)
    receipt["instance_validation"] = validation
    rendered = json.dumps(receipt, sort_keys=True, indent=2) + "\n"
    if args.write_receipt:
        args.write_receipt.parent.mkdir(parents=True, exist_ok=True)
        args.write_receipt.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
