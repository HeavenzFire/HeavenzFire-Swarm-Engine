"""Estimate task costs by lane and kind from JSONL execution receipts.

Only observed receipt values are used. Missing cost evidence abstains; no
provider prices, paid fallbacks, or quota bypasses are inferred.
"""
import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

COST_FIELDS = ("measured_cost_usd", "cost_usd", "estimated_cost_usd", "cost")
INPUT_FIELDS = ("input_tokens", "prompt_tokens", "tokens_in")
OUTPUT_FIELDS = ("output_tokens", "completion_tokens", "tokens_out")
LATENCY_FIELDS = ("latency_ms", "duration_ms")


def _first_number(row, fields):
    for field in fields:
        value = row.get(field)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be a finite non-negative number")
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{field} must be a finite non-negative number")
        return float(value), field
    return None, None


def _is_success(row):
    status = str(row.get("status", "")).upper()
    if isinstance(row.get("ok"), bool):
        return row["ok"]
    if isinstance(row.get("success"), bool):
        return row["success"]
    return status in {"OK", "SUCCESS", "SUCCEEDED", "INFERENCE_OK", "COMPLETED", "PASS"}


def _lane(row):
    return str(row.get("lane") or row.get("provider") or row.get("engine") or "unknown")


def _kind(row):
    return str(row.get("kind") or row.get("task_kind") or row.get("task_type") or "unknown")


def load_receipts(paths, include_test_transports=False):
    receipts = []
    skipped_test = 0
    for filename in paths:
        with Path(filename).open("r", encoding="utf-8") as stream:
            for line_number, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    row = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{filename}:{line_number}: invalid JSON: {exc.msg}") from exc
                if not isinstance(row, dict):
                    raise ValueError(f"{filename}:{line_number}: receipt must be a JSON object")
                transport = str(row.get("transport") or row.get("execution_mode") or "").lower()
                if not include_test_transports and ("injected" in transport or "test" in transport):
                    skipped_test += 1
                    continue
                receipts.append(row)
    return receipts, skipped_test


def estimate(receipts, min_samples=3):
    if isinstance(min_samples, bool) or not isinstance(min_samples, int) or min_samples < 1:
        raise ValueError("min_samples must be a positive integer")
    groups = defaultdict(lambda: {"receipts": 0, "successes": 0, "failures": 0,
                                  "costs": [], "cost_fields": set(),
                                  "input_tokens": [], "output_tokens": [], "latency_ms": []})
    for row in receipts:
        key = (_lane(row), _kind(row))
        group = groups[key]
        group["receipts"] += 1
        success = _is_success(row)
        group["successes" if success else "failures"] += 1
        if not success:
            continue
        cost, cost_field = _first_number(row, COST_FIELDS)
        if cost is not None:
            group["costs"].append(cost)
            group["cost_fields"].add(cost_field)
        for target, fields in (("input_tokens", INPUT_FIELDS),
                               ("output_tokens", OUTPUT_FIELDS),
                               ("latency_ms", LATENCY_FIELDS)):
            value, _ = _first_number(row, fields)
            if value is not None:
                group[target].append(value)

    result = []
    for (lane, kind), group in sorted(groups.items()):
        costs = sorted(group["costs"])
        enough = len(costs) >= min_samples
        p90 = costs[max(0, math.ceil(0.90 * len(costs)) - 1)] if costs else None
        result.append({
            "lane": lane,
            "kind": kind,
            "receipt_count": group["receipts"],
            "successes": group["successes"],
            "failures": group["failures"],
            "success_rate": round(group["successes"] / group["receipts"], 6),
            "cost_sample_count": len(costs),
            "cost_fields": sorted(group["cost_fields"]),
            "estimate_status": "estimated" if enough else "abstain_insufficient_cost_samples",
            "mean_cost_usd": round(statistics.fmean(costs), 10) if enough else None,
            "median_cost_usd": round(statistics.median(costs), 10) if enough else None,
            "p90_cost_usd": round(p90, 10) if enough else None,
            "mean_input_tokens": round(statistics.fmean(group["input_tokens"]), 2) if group["input_tokens"] else None,
            "mean_output_tokens": round(statistics.fmean(group["output_tokens"]), 2) if group["output_tokens"] else None,
            "mean_latency_ms": round(statistics.fmean(group["latency_ms"]), 2) if group["latency_ms"] else None,
        })
    return {"schema": "heavenzfire.task-cost-estimate.v1",
            "min_cost_samples": min_samples,
            "receipt_groups": len(result),
            "groups": result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", nargs="+", help="JSONL receipt file(s)")
    parser.add_argument("--min-samples", type=int, default=3)
    parser.add_argument("--include-test-transports", action="store_true",
                        help="include injected/test receipts (not recommended for estimates)")
    parser.add_argument("--output", help="write JSON summary to this path; stdout otherwise")
    args = parser.parse_args(argv)
    try:
        rows, skipped = load_receipts(args.receipts, args.include_test_transports)
        report = estimate(rows, args.min_samples)
        report["receipts_loaded"] = len(rows)
        report["test_receipts_skipped"] = skipped
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"cost-estimator: {exc}\n")


if __name__ == "__main__":
    main()
