#!/usr/bin/env python3
"""Verify a grid-minor certificate for a treewidth lower bound.

Input graph JSON:
  {"vertices": [0, ...], "edges": [[u, v], ...]}
Certificate JSON:
  {"schema":"heavenzfire.treewidth.grid-minor/1",
   "side":25, "branch_sets":[[...], ...]}
branch_sets are row-major, side*side nonempty, pairwise disjoint connected
vertex sets. Every horizontal/vertical neighboring pair must have at least
one graph edge between its branch sets. This is a checkable minor model of
the side x side grid; its treewidth is side, so tw(G) >= side.

The min-fill routine is heuristic and returns an upper bound only. It can
never promote a receipt to PASS.
"""
from __future__ import annotations
import argparse
import itertools
import json
from pathlib import Path

SCHEMA = "heavenzfire.treewidth.grid-minor/1"\nREQUIRED_TREEWIDTH = 25


def load_graph(path):
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or not isinstance(obj.get("vertices"), list) or not isinstance(obj.get("edges"), list):
        raise ValueError("graph must contain vertices[] and edges[]")
    vertices = obj["vertices"]
    if len(set(vertices)) != len(vertices):
        raise ValueError("duplicate vertices")
    known = set(vertices)
    adj = {v: set() for v in vertices}
    for edge in obj["edges"]:
        if not isinstance(edge, list) or len(edge) != 2:
            raise ValueError("each edge must be a 2-item array")
        u, v = edge
        if u not in known or v not in known or u == v:
            raise ValueError("edge has unknown endpoint or self-loop")
        adj[u].add(v)
        adj[v].add(u)
    return vertices, adj


def connected(branch, adj):
    if not branch:
        return False
    seen = {next(iter(branch))}
    todo = list(seen)
    while todo:
        u = todo.pop()
        for v in adj[u] & branch:
            if v not in seen:
                seen.add(v)
                todo.append(v)
    return seen == branch


def verify_grid_minor(vertices, adj, cert):
    failures = []
    if cert.get("schema") != SCHEMA:
        failures.append("wrong certificate schema")
    side = cert.get("side")
    if not isinstance(side, int) or isinstance(side, bool) or side < 2:
        failures.append("side must be an integer >= 2")
        return {"verdict": "ABSTAIN", "failures": failures, "lower_bound": None}
    sets = cert.get("branch_sets")
    if not isinstance(sets, list) or len(sets) != side * side:
        failures.append("branch_sets must contain exactly side*side sets")
        return {"verdict": "ABSTAIN", "failures": failures, "lower_bound": None}
    normalized = []
    owner = {}
    for i, raw in enumerate(sets):
        if not isinstance(raw, list) or not raw:
            failures.append(f"branch set {i} is empty or malformed")
            continue
        b = set(raw)
        if len(b) != len(raw):
            failures.append(f"branch set {i} contains duplicate vertices")
        unknown = b - set(vertices)
        if unknown:
            failures.append(f"branch set {i} contains unknown vertices")
            continue
        for v in b:
            if v in owner:
                failures.append(f"branch sets {owner[v]} and {i} overlap at {v!r}")
            owner[v] = i
        if not connected(b, adj):
            failures.append(f"branch set {i} is disconnected")
        normalized.append(b)

    if len(normalized) == side * side:
        def adjacent(a, b):
            return any(v in adj[u] for u in a for v in b)
        for r in range(side):
            for c in range(side):
                i = r * side + c
                if c + 1 < side and not adjacent(normalized[i], normalized[i + 1]):
                    failures.append(f"missing grid-minor edge ({r},{c})-({r},{c+1})")
                if r + 1 < side and not adjacent(normalized[i], normalized[i + side]):
                    failures.append(f"missing grid-minor edge ({r},{c})-({r+1},{c})")
    return {
        "verdict": "PASS" if not failures else "ABSTAIN",
        "failures": failures,
        "lower_bound": side if not failures else None,
        "certificate_type": "grid_minor",
        "claim": f"treewidth >= {side}" if not failures else None,
    }


def min_fill_upper_bound(vertices, adj):
    """Deterministic min-fill elimination heuristic; result is an upper bound."""
    work = {v: set(adj[v]) for v in vertices}
    width = 0
    order = []
    while work:
        def score(v):
            ns = sorted(work[v], key=repr)
            missing = sum(1 for i, u in enumerate(ns) for w in ns[i + 1:] if w not in work[u])
            return (missing, len(ns), repr(v))
        v = min(work, key=score)
        ns = list(work[v])
        width = max(width, len(ns))
        for u, w in itertools.combinations(ns, 2):
            work[u].add(w)
            work[w].add(u)
        for u in ns:
            work[u].discard(v)
        del work[v]
        order.append(v)
    return {"method": "deterministic_min_fill", "upper_bound": width,
            "elimination_order": order, "is_lower_bound": False,
            "certified": False}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--certificate")
    ap.add_argument("--heuristic", action="store_true")
    args = ap.parse_args()
    vertices, adj = load_graph(args.graph)
    result = {"vertex_count": len(vertices), "edge_count": sum(map(len, adj.values())) // 2}
    if args.certificate:
        cert = json.loads(Path(args.certificate).read_text(encoding="utf-8"))
        result["certificate"] = verify_grid_minor(vertices, adj, cert)
    if args.heuristic:
        result["heuristic"] = min_fill_upper_bound(vertices, adj)
    if not args.certificate and not args.heuristic:
        result["verdict"] = "NOT RUN"
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
