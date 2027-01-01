#!/usr/bin/env python3
"""Deterministic Build-1 quadratic IQP contract and control generator (stdlib only)."""
from __future__ import annotations
import argparse
import hashlib
import json
import unicodedata
from pathlib import Path

SEED = "HEAVENZFIRE-IQP-VORTEX-BENCHMARK-V1-20261231"
SIZES = (4, 6, 8, 10, 12, 20, 30, 40, 50)
WORD = (1, 2, 4, 8, 7, 5, 3, 6)
MATERIAL = (1, 2, 4, 8, 7, 5)
OSCILLATION = (3, 6)
CONTROLS = ("vortex", "uniform_topology", "structured_graph")
GENERATOR_VERSION = "hf-iqp-vortex-generator/1.1.0"
SCHEMA = "heavenzfire.iqp-quadratic-circuit/1"
MAX_SAFE_INTEGER = (1 << 53) - 1


def jcs_bytes(value):
    """RFC 8785 JCS for the contract's JSON subset (safe integers, NFC strings)."""
    def normalize(node):
        if isinstance(node, float):
            raise TypeError("JCS circuit contracts forbid floating-point values")
        if isinstance(node, str):
            if unicodedata.normalize("NFC", node) != node:
                raise ValueError("JCS strings must be NFC-normalized")
            if any(0xD800 <= ord(ch) <= 0xDFFF for ch in node):
                raise ValueError("JCS strings cannot contain unpaired surrogates")
            return node
        if isinstance(node, dict):
            if not all(isinstance(k, str) for k in node):
                raise TypeError("object keys must be strings")
            ordered = {}
            for key in sorted(node, key=lambda k: k.encode("utf-16-be")):
                normalize(key)
                ordered[key] = normalize(node[key])
            return ordered
        if isinstance(node, list):
            return [normalize(item) for item in node]
        if isinstance(node, int) and not isinstance(node, bool):
            if abs(node) > MAX_SAFE_INTEGER:
                raise ValueError("JCS integer is outside the interoperable IEEE-754 safe range")
            return node
        if node is None or isinstance(node, bool):
            return node
        raise TypeError("unsupported JCS value")
    normalized = normalize(value)
    return json.dumps(normalized, ensure_ascii=False, sort_keys=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def coefficient(seed, domain, *indices):
    preimage = "HF-IQPV1|SEED|" + seed + "|" + domain
    if indices:
        preimage += "|" + "|".join(str(i) for i in indices)
    digest = hashlib.sha256(preimage.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=False) % 9


def topology(n):
    labels = [WORD[j % len(WORD)] for j in range(n)]
    material_vertices = [j for j, label in enumerate(labels) if label in MATERIAL]
    material_edges = set()
    if len(material_vertices) > 1:
        for pos, left in enumerate(material_vertices):
            right = material_vertices[(pos + 1) % len(material_vertices)]
            material_edges.add((min(left, right), max(left, right)))
    oscillation_edges = set()
    for block in range(n // 8):
        start = block * 8
        left = start + WORD.index(OSCILLATION[0])
        right = start + WORD.index(OSCILLATION[1])
        oscillation_edges.add((min(left, right), max(left, right)))
    all_edges = sorted(material_edges | oscillation_edges)
    return labels, sorted(material_edges), sorted(oscillation_edges), all_edges


def graph_properties(n, edges):
    adjacency = {i: set() for i in range(n)}
    for a, b in edges:
        adjacency[a].add(b)
        adjacency[b].add(a)
    degree_sequence = [len(adjacency[i]) for i in range(n)]
    histogram = []
    for degree in sorted(set(degree_sequence)):
        histogram.append({"degree": degree, "vertex_count": degree_sequence.count(degree)})
    unseen = set(range(n))
    components = 0
    while unseen:
        components += 1
        todo = [min(unseen)]
        unseen.remove(todo[0])
        while todo:
            v = todo.pop()
            for w in sorted(adjacency[v] & unseen):
                unseen.remove(w)
                todo.append(w)
    work = {v: set(neighbors) for v, neighbors in adjacency.items()}
    width = 0
    while work:
        def score(v):
            neighbors = sorted(work[v])
            missing = sum(1 for i, a in enumerate(neighbors) for b in neighbors[i + 1:]
                          if b not in work[a])
            return missing, len(neighbors), v
        v = min(work, key=score)
        neighbors = sorted(work[v])
        width = max(width, len(neighbors))
        for i, a in enumerate(neighbors):
            for b in neighbors[i + 1:]:
                work[a].add(b)
                work[b].add(a)
        for a in neighbors:
            work[a].discard(v)
        del work[v]
    return {
        "connected_components": components,
        "degree_histogram": histogram,
        "degree_sequence": degree_sequence,
        "edge_count": len(edges),
        "treewidth_estimate": {
            "algorithm": "deterministic_min_fill_upper_bound/1",
            "upper_bound": width
        }
    }


def control_edge_list(n, control, seed=SEED):
    _, _, _, vortex_edges = topology(n)
    target = len(vortex_edges)
    if control == "vortex":
        return vortex_edges
    if control == "uniform_topology":
        candidates = [(j, k) for j in range(n) for k in range(j + 1, n)]
        candidates.sort(key=lambda edge: (
            hashlib.sha256(
                f"HF-IQPV1|RANDOM-EDGE|{seed}|{edge[0]}|{edge[1]}".encode("utf-8")
            ).digest(), edge
        ))
        return sorted(candidates[:target])
    if control == "structured_graph":
        candidates = []
        seen = set()
        for distance in (1, 2):
            for j in range(n):
                k = (j + distance) % n
                if j == k:
                    continue
                edge = (min(j, k), max(j, k))
                if edge not in seen:
                    seen.add(edge)
                    candidates.append((distance, j, edge[0], edge[1]))
        candidates.sort()
        return sorted((a, b) for _, _, a, b in candidates[:target])
    raise ValueError(f"unknown control: {control}")


def build_contract(n, seed=SEED):
    if n not in SIZES:
        raise ValueError(f"n must be one of {SIZES}")
    labels, material_edges, oscillation_edges, edges = topology(n)
    obj = {
        "angle_encoding": {"denominator": 9, "meaning": "theta=2*pi*phase_k/9 modulo 2*pi"},
        "bit_order": "qubit_0_most_significant; exactly_n_bits",
        "edge_classes": {
            "material_cycle": [list(e) for e in material_edges],
            "oscillation_pairs": [list(e) for e in oscillation_edges]
        },
        "edges": [list(e) for e in edges],
        "family": "iqp_quadratic",
        "generator_algorithm": "HF-IQPV1 deterministic SHA256 domain-separated coefficient expansion; vortex residue word topology",
        "material_cycle": list(MATERIAL),
        "n": n,
        "one_body_phase_k": [
            {"index": j, "phase_k": coefficient(seed, "ONE", j)} for j in range(n)
        ],
        "oscillation_cycle": list(OSCILLATION),
        "residue_word": list(WORD),
        "schema": SCHEMA,
        "seed": seed,
        "two_body_phase_k": [
            {"edge": [j, k], "phase_k": coefficient(seed, "TWO", j, k)} for j, k in edges
        ],
        "version": "iqp-vortex-quadratic-v1",
        "vertex_labels": labels
    }
    obj["circuit_sha256"] = sha256(jcs_bytes(obj))
    return obj


def build_control_contract(n, control, seed=SEED):
    if n not in SIZES or control not in CONTROLS:
        raise ValueError("unsupported size or control")
    base = build_contract(n, seed)
    base.pop("circuit_sha256")
    edges = control_edge_list(n, control, seed)
    if control == "vortex":
        _, material_edges, oscillation_edges, _ = topology(n)
        classes = {
            "control_edges": [],
            "material_cycle": [list(e) for e in material_edges],
            "oscillation_pairs": [list(e) for e in oscillation_edges]
        }
        algorithm = "frozen vortex topology from SPEC section 2"
    else:
        classes = {
            "control_edges": [list(e) for e in edges],
            "material_cycle": [],
            "oscillation_pairs": []
        }
        algorithm = (
            "SHA256 digest-ranked complete-graph edge selection; digest ties lexicographic"
            if control == "uniform_topology" else
            "distance-1-then-2 undirected circulant candidates; ordered by distance,origin,edge"
        )
    base.update({
        "control": control,
        "control_algorithm": algorithm,
        "edge_classes": classes,
        "edges": [list(e) for e in edges],
        "graph_properties": graph_properties(n, edges),
        "schema": "heavenzfire.iqp-quadratic-control-circuit/1",
        "two_body_phase_k": [
            {"edge": [j, k], "phase_k": coefficient(seed, "TWO", j, k)} for j, k in edges
        ],
        "version": "iqp-vortex-quadratic-control-v1"
    })
    base["circuit_sha256"] = sha256(jcs_bytes(base))
    return base


def generate_bundle():
    return {"circuits": [build_contract(n) for n in SIZES],
            "schema": "heavenzfire.iqp-vortex-build1-bundle/1"}


def generate_control_bundle():
    return {"circuits": [build_control_contract(n, control) for n in SIZES for control in CONTROLS],
            "schema": "heavenzfire.iqp-vortex-build1-controls/1"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--controls-out")
    parser.add_argument("--single-n", type=int,
                        help="write one standalone circuit contract instead of the nine-size bundle")
    args = parser.parse_args()
    if args.single_n is not None:
        if args.controls_out:
            parser.error("--controls-out cannot be combined with --single-n")
        payload = build_contract(args.single_n)
    else:
        payload = generate_bundle()
    Path(args.out).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\\n",
                              encoding="utf-8")
    if args.controls_out:
        Path(args.controls_out).write_text(
            json.dumps(generate_control_bundle(), indent=2, sort_keys=True) + "\\n",
            encoding="utf-8"
        )

if __name__ == "__main__":
    main()
