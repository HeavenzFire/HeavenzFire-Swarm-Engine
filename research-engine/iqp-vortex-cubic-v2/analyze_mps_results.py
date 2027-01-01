"""Validate and summarize cubic-v2 MPS scaling artifacts without pooling away seeds."""
from __future__ import annotations

import argparse
import itertools
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

EXPECTED_SEEDS = (
    "HeavenzFire-proof-v1",
    "HeavenzFire-replication-v2",
    "HeavenzFire-replication-v3",
)
EXPECTED_N = (8, 10, 12, 14, 16, 18)
EXPECTED_DENSITIES = (0.1, 1 / 3)
EXPECTED_ORDERINGS = ("natural", "reverse", "span_local_opt")
EXPECTED_CHI = (64, 128, 256)
NUMERIC_FIELDS = (
    "mps_seconds", "exact_seconds", "raw_discarded_squared_weight_sum",
    "relative_discarded_weight_sum", "max_relative_discarded_weight",
    "norm_before_normalization", "pre_normalization_norm_deviation",
    "state_fidelity", "linear_xeb", "mps_probability_sum",
)


def _finite_number(row: dict[str, Any], field: str, index: int) -> float:
    value = row.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"row {index}: {field} must be numeric")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"row {index}: {field} must be finite")
    return value


def validate_report(report: dict[str, Any]) -> list[dict[str, Any]]:
    if tuple(report.get("seeds", ())) != EXPECTED_SEEDS:
        raise ValueError("seed namespaces do not match the frozen three-seed design")
    rows = report.get("results")
    if not isinstance(rows, list):
        raise ValueError("results must be a list")

    expected = set(itertools.product(
        EXPECTED_SEEDS, EXPECTED_N, EXPECTED_DENSITIES,
        EXPECTED_ORDERINGS, EXPECTED_CHI,
    ))
    seen: set[tuple[Any, ...]] = set()
    circuit_hashes: dict[tuple[str, int, float], str] = {}
    hash_owners: dict[str, tuple[str, int, float]] = {}

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {index}: expected object")
        key = (
            row.get("seed"), row.get("n"), row.get("cubic_density"),
            row.get("ordering"), row.get("chi"),
        )
        if key not in expected:
            raise ValueError(f"row {index}: unexpected grid key {key!r}")
        if key in seen:
            raise ValueError(f"row {index}: duplicate grid key {key!r}")
        seen.add(key)

        digest = row.get("circuit_sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError(f"row {index}: circuit_sha256 must be 64 hex characters")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError(f"row {index}: invalid circuit_sha256") from exc
        circuit_key = (key[0], key[1], key[2])
        previous = circuit_hashes.setdefault(circuit_key, digest)
        if previous != digest:
            raise ValueError(f"row {index}: circuit hash changed across arms")
        owner = hash_owners.setdefault(digest, circuit_key)
        if owner != circuit_key:
            raise ValueError(f"row {index}: circuit hash collision across seed/size/density")

        for field in NUMERIC_FIELDS:
            _finite_number(row, field, index)
        fidelity = _finite_number(row, "state_fidelity", index)
        probability_sum = _finite_number(row, "mps_probability_sum", index)
        max_relative = _finite_number(row, "max_relative_discarded_weight", index)
        if fidelity < -1e-10 or fidelity > 1.0 + 1e-8:
            raise ValueError(f"row {index}: fidelity outside numerical tolerance")
        if abs(probability_sum - 1.0) > 1e-8:
            raise ValueError(f"row {index}: MPS probability sum is not normalized")
        if max_relative < -1e-12 or max_relative > 1.0 + 1e-8:
            raise ValueError(f"row {index}: per-truncation relative loss out of range")
        if row.get("truncation_count", -1) < 0 or row.get("swap_count", -1) < 0:
            raise ValueError(f"row {index}: counts must be nonnegative")
        if row["truncation_count"] < row["swap_count"]:
            raise ValueError(f"row {index}: every SWAP must be counted as a truncation")

    missing = expected - seen
    if missing:
        raise ValueError(f"missing {len(missing)} expected grid cells: {sorted(missing)!r}")
    if len(rows) != 324 or len(circuit_hashes) != 36:
        raise ValueError("expected exactly 324 measurements over 36 distinct circuits")
    return rows


def _metric_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fields = (
        "state_fidelity", "linear_xeb", "mps_seconds", "exact_seconds",
        "max_relative_discarded_weight", "pre_normalization_norm_deviation",
        "truncation_count", "swap_count",
    )
    summary: dict[str, Any] = {"n": len(rows)}
    for field in fields:
        values = [float(row[field]) for row in rows]
        summary[field] = {
            "min": min(values),
            "median": statistics.median(values),
            "max": max(values),
        }
    return summary


def build_summary(report: dict[str, Any]) -> dict[str, Any]:
    rows = validate_report(report)
    by_seed_arm: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    by_arm_across_seeds: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    by_seed: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in rows:
        arm_key = (row["n"], row["cubic_density"], row["ordering"], row["chi"])
        by_seed_arm[(row["seed"],) + arm_key].append(row)
        by_arm_across_seeds[arm_key].append(row)
        by_seed[row["seed"]].append(row)

    per_seed = {
        seed: {
            "measurements": len(by_seed[seed]),
            "circuits": len({r["circuit_sha256"] for r in by_seed[seed]}),
            "by_n_density": [
                {
                    "n": n, "cubic_density": density,
                    **_metric_summary([
                        r for r in by_seed[seed]
                        if r["n"] == n and r["cubic_density"] == density
                    ]),
                }
                for n in EXPECTED_N for density in EXPECTED_DENSITIES
            ],
        }
        for seed in EXPECTED_SEEDS
    }

    per_seed_arm = [
        {
            "seed": key[0], "n": key[1], "cubic_density": key[2],
            "ordering": key[3], "chi": key[4],
            **_metric_summary(group),
        }
        for key, group in sorted(by_seed_arm.items())
    ]
    across_seed = [
        {
            "n": key[0], "cubic_density": key[1],
            "ordering": key[2], "chi": key[3],
            **_metric_summary(group),
            "seed_values": [
                {"seed": row["seed"], "state_fidelity": row["state_fidelity"],
                 "linear_xeb": row["linear_xeb"]}
                for row in sorted(group, key=lambda r: r["seed"])
            ],
        }
        for key, group in sorted(by_arm_across_seeds.items())
    ]
    return {
        "schema": "heavenzfire.cubic-v2-mps-analysis.v1",
        "validation": "PASS",
        "interpretation": (
            "Descriptive deterministic-circuit replication only. Cross-seed "
            "summaries are not independent hardware replicates or inferential "
            "confidence intervals. No quantum-advantage claim."
        ),
        "measurement_count": len(rows),
        "unique_circuit_count": len({r["circuit_sha256"] for r in rows}),
        "seeds": list(EXPECTED_SEEDS),
        "per_seed": per_seed,
        "per_seed_arm": per_seed_arm,
        "across_seed_descriptive": across_seed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="benchmark_mps.py JSON artifact")
    parser.add_argument("--output", type=Path, default=Path("mps-benchmark-summary.json"))
    args = parser.parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    summary = build_summary(report)
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"validated {summary['measurement_count']} measurements; "
          f"wrote {args.output}")


if __name__ == "__main__":
    main()
