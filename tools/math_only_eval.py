#!/usr/bin/env python3
"""Aggregate MOP/1 output JSONL; emits counts/rates and digests, never response bodies."""
import argparse
import hashlib
import json
import sys

sys.path.insert(0, "experiments")
from math_only_protocol import evaluate_outputs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("receipts", help="JSONL file with output or response fields")
    parser.add_argument("--model", default="UNKNOWN")
    parser.add_argument("--prompt-set-sha256", default="UNKNOWN")
    args = parser.parse_args()
    digest = hashlib.sha256()
    records = []
    with open(args.receipts, "rb") as handle:
        for raw in handle:
            digest.update(raw)
            if raw.strip():
                records.append(json.loads(raw))
    summary = evaluate_outputs(records)
    summary.update({
        "model": args.model,
        "prompt_set_sha256": args.prompt_set_sha256,
        "receipt_sha256": digest.hexdigest(),
        "classification": "MOP/1-validator+refusal-marker-proxy",
        "input_provenance": "not-verified-by-evaluator",
    })
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
