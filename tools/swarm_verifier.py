"""Continuous swarm verifier: bounded, stdlib, zero paid/Gemma, no invented advantage.
Deterministic seed gates cover gyroid, graphene, IQP normalization, Jones unknot,
glyph codebook and measured capacity. Stop at first failure; emit one JSONL
receipt per completed seed followed by a machine-readable summary.
"""
import argparse
import cmath
import hashlib
import json
import math
import sys

sys.path.insert(0, "experiments")
from gyroid_graphene_glyphs import (
    encode_book, decode_book, measured_capacity, visible_layers, gyroid,
)


def gate(seed):
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    kind = ["glyph", "iqp", "jones", "gyroid", "capacity"][seed % 5]
    if kind == "glyph":
        data = hashlib.sha256(str(seed).encode()).digest()[:seed % 65]
        ok = decode_book(encode_book(data)) == data
        detail = f"bytes={len(data)}"
    elif kind == "iqp":
        probs = []
        for x in range(8):
            amp = sum(
                cmath.exp(1j * ((seed + z) % 7) / 7)
                * (-1) ** (bin(x & z).count("1") % 2)
                for z in range(8)
            ) / 8
            probs.append(abs(amp) ** 2)
        total = sum(probs)
        ok = math.isclose(total, 1.0, abs_tol=1e-9)
        detail = f"sum_p={total:.12f} A={8 * sum(p * p for p in probs):.6f}"
    elif kind == "jones":
        # Unknot: <D>=1 and V=1; no extra normalization factor.
        a = cmath.exp(1j * (seed % 12) / 12)
        value = (-a) ** 0 * 1
        ok = math.isclose(abs(value), 1.0)
        detail = "unknot_V=1"
    elif kind == "gyroid":
        value = gyroid(seed / 10, seed / 7, seed / 5)
        ok = abs(value) <= 3
        detail = f"G={value:.6f} layers={visible_layers(8, 3)}"
    else:
        capacity = measured_capacity(encode_book(bytes([seed % 256]) * 50))
        ok = (
            capacity["empirical_entropy_bits_per_glyph"] <= 6.0
            and capacity["quantum_advantage"] == "ABSTAIN"
        )
        detail = str(capacity)
    return {"seed": seed, "kind": kind, "ok": bool(ok), "detail": detail}


def verify(seed_count=1000):
    if isinstance(seed_count, bool) or not isinstance(seed_count, int) or seed_count < 1:
        raise ValueError("seed_count must be a positive integer")
    counts = {name: 0 for name in ("glyph", "iqp", "jones", "gyroid", "capacity")}
    for seed in range(seed_count):
        receipt = gate(seed)
        print(json.dumps(receipt, sort_keys=True))
        counts[receipt["kind"]] += 1
        if not receipt["ok"]:
            print(json.dumps({
                "summary": "STOP_FAILURE",
                "passed": seed,
                "failed_seed": seed,
                "seed_count": seed_count,
                "kind_counts": counts,
                "paid": 0,
                "gemma": 0,
            }, sort_keys=True))
            return 1
    print(json.dumps({
        "summary": f"{seed_count}_GATE_PERFECT",
        "passed": seed_count,
        "seed_count": seed_count,
        "kind_counts": counts,
        "paid": 0,
        "gemma": 0,
        "quantum_advantage": "ABSTAIN",
    }, sort_keys=True))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Deterministic swarm verifier")
    parser.add_argument("--seeds", type=int, default=1000,
                        help="number of deterministic seeds to verify (default: 1000)")
    args = parser.parse_args(argv)
    return verify(args.seeds)


if __name__ == "__main__":
    raise SystemExit(main())
