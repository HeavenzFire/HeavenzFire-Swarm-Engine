#!/usr/bin/env python3
"""Deterministic Build-1 quadratic IQP contract generator (stdlib only)."""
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
GENERATOR_VERSION = "hf-iqp-vortex-generator/1.0.1"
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


def generate_bundle():
    circuits = [build_contract(n) for n in SIZES]
    return {"circuits": circuits, "schema": "heavenzfire.iqp-vortex-build1-bundle/1"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    Path(args.out).write_text(json.dumps(generate_bundle(), indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")


if __name__ == "__main__":
    main()
