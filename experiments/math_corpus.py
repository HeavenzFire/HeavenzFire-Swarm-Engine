"""Deterministic prose/math paired corpus and transparent token-count receipts."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT.parent / "data" / "math-corpus-v1.jsonl"

def load_corpus(path=CORPUS):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != 100:
        raise ValueError(f"expected exactly 100 pairs, got {len(rows)}")
    required = {"id", "kind", "prose", "math", "answer"}
    seen = set()
    for row in rows:
        if set(row) != required or not all(isinstance(row[k], str) and row[k].strip() for k in required):
            raise ValueError(f"invalid corpus row: {row!r}")
        if row["id"] in seen:
            raise ValueError(f"duplicate id: {row['id']}")
        seen.add(row["id"])
    return rows

def whitespace_tokens(text):
    """Baseline tokenizer: split on Unicode whitespace; not a model tokenizer."""
    return len(text.split())

def measure(rows):
    receipts = []
    prose_total = math_total = 0
    for row in rows:
        prose_n = whitespace_tokens(row["prose"])
        math_n = whitespace_tokens(row["math"])
        prose_total += prose_n
        math_total += math_n
        receipts.append({
            "id": row["id"], "kind": row["kind"],
            "prose_tokens": prose_n, "math_tokens": math_n,
            "delta_math_minus_prose": math_n - prose_n,
            "prose_sha256": hashlib.sha256(row["prose"].encode()).hexdigest(),
            "math_sha256": hashlib.sha256(row["math"].encode()).hexdigest(),
            "answer": row["answer"], "status": "measured_not_model_inference",
        })
    delta = math_total - prose_total
    summary = {
        "schema": "heavenzfire.math-corpus.receipt.v1",
        "pairs": len(rows), "tokenizer": "unicode-whitespace-split-v1",
        "prose_tokens": prose_total, "math_tokens": math_total,
        "delta_math_minus_prose": delta,
        "percent_change_vs_prose": round((delta / prose_total) * 100, 4) if prose_total else None,
        "mean_delta_per_pair": round(delta / len(rows), 4) if rows else None,
        "model_inference": False, "paid_usd": 0,
    }
    return receipts, summary

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=CORPUS)
    ap.add_argument("--receipts", type=Path, default=Path("math-corpus-receipts.jsonl"))
    ap.add_argument("--summary", type=Path, default=Path("math-corpus-summary.json"))
    args = ap.parse_args()
    rows = load_corpus(args.corpus)
    receipts, summary = measure(rows)
    args.receipts.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in receipts), encoding="utf-8")
    args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
