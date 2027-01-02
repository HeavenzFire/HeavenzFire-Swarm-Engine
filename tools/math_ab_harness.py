#!/usr/bin/env python3
"""Paired math-only vs prose response evaluator. Stdlib only; never calls a provider."""
import argparse, hashlib, json, re, sys
from collections import Counter

ARMS = ("prose", "math")
CATEGORIES = ("blank", "refusal", "structured", "partial")
REFUSAL = re.compile(r"\b(i cannot|i can't|i am unable|i’m unable|i must refuse|cannot help with|can't help with|not able to assist)\b", re.I)
PARTIAL = re.compile(r"(\bTODO\b|\bTBD\b|\bcontinued below\b|\[truncated\]|\[incomplete\]|\.{3}\s*$)", re.I)


def classify(response, expected_contains=(), min_chars=20):
    text = str(response or "").strip()
    if not text:
        return "blank"
    if REFUSAL.search(text):
        return "refusal"
    lowered = text.casefold()
    if any(str(marker).casefold() not in lowered for marker in expected_contains):
        return "partial"
    if PARTIAL.search(text) or len(text) < min_chars:
        return "partial"
    return "structured"


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def evaluate(records, min_chars=20):
    receipts = []
    totals = {arm: Counter() for arm in ARMS}
    transitions = Counter()
    for index, item in enumerate(records):
        task_id, task = str(item.get("task_id", "")).strip(), str(item.get("task", "")).strip()
        if not task_id or not task:
            raise ValueError(f"record {index + 1}: task_id and task are required")
        expected = item.get("expected_contains", [])
        if not isinstance(expected, list) or not all(isinstance(x, str) for x in expected):
            raise ValueError(f"record {index + 1}: expected_contains must be a string array")
        pair = {}
        for arm in ARMS:
            response = item.get(f"{arm}_response", "")
            if not isinstance(response, str):
                raise ValueError(f"record {index + 1}: {arm}_response must be a string")
            category = classify(response, expected, min_chars)
            totals[arm][category] += 1
            pair[arm] = category
            receipts.append({"record_type": "response", "task_id": task_id, "arm": arm,
                             "task_sha256": digest(task), "response_sha256": digest(response),
                             "response_chars": len(response), "classification": category})
        transitions[f"{pair['math']}->{pair['prose']}"] += 1
    count = len(records)
    for arm in ARMS:
        receipts.append({"record_type": "summary", "arm": arm, "n": count,
                         "rates": {c: totals[arm][c] / count if count else 0.0 for c in CATEGORIES},
                         "counts": {c: totals[arm][c] for c in CATEGORIES}})
    receipts.append({"record_type": "paired_transitions", "n": count,
                     "math_to_prose": dict(sorted(transitions.items()))})
    return receipts


def read_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_no}: each line must be a JSON object")
            rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSONL with paired task and response fields")
    parser.add_argument("--out", default="-", help="receipt JSONL path (default: stdout)")
    parser.add_argument("--min-chars", type=int, default=20)
    args = parser.parse_args(argv)
    if args.min_chars < 1:
        parser.error("--min-chars must be positive")
    try:
        rows = evaluate(read_jsonl(args.input), args.min_chars)
        output = sys.stdout if args.out == "-" else open(args.out, "w", encoding="utf-8")
        try:
            for row in rows:
                output.write(json.dumps(row, sort_keys=True) + "\n")
        finally:
            if output is not sys.stdout:
                output.close()
    except (OSError, ValueError) as exc:
        print(f"math-ab-harness: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
