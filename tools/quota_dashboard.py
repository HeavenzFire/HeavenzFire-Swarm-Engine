"""Build auditable quota summaries from append-only ledger and inference receipt JSONL.

No network access, quota mutation, provider calls, or quota bypass.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def read_jsonl(paths, label):
    rows = []
    for path_value in paths:
        path = Path(path_value)
        if not path.exists():
            raise FileNotFoundError(f"{label} file not found: {path}")
        with path.open(encoding="utf-8") as stream:
            for line_number, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    value = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
                if not isinstance(value, dict):
                    raise ValueError(f"{path}:{line_number}: each JSONL row must be an object")
                rows.append(value)
    return rows


def _number(value, field):
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{field} must be a finite number")
    return float(value)


def build_summary(ledger_rows, receipt_rows):
    decisions = Counter()
    lanes = defaultdict(lambda: {"decisions": 0, "dispatch": 0, "reroute": 0,
                                  "defer": 0, "est_cost": 0.0})
    for index, row in enumerate(ledger_rows, 1):
        decision = row.get("decision", "unknown")
        lane = row.get("lane") or "unassigned"
        if not isinstance(decision, str) or not isinstance(lane, str):
            raise ValueError(f"ledger row {index}: decision and lane must be strings")
        cost = _number(row.get("est_cost"), f"ledger row {index} est_cost")
        decisions[decision] += 1
        target = lanes[lane]
        target["decisions"] += 1
        target[decision] = target.get(decision, 0) + 1
        target["est_cost"] += cost

    engines = defaultdict(lambda: {"receipts": 0, "ok": 0, "failed": 0,
                                    "latency_s": 0.0, "chars": 0,
                                    "chars_per_s": 0.0, "paid_usd": 0.0})
    for index, row in enumerate(receipt_rows, 1):
        engine = row.get("engine") or row.get("provider") or row.get("model") or "unknown"
        if not isinstance(engine, str):
            raise ValueError(f"receipt row {index}: engine/provider/model must be a string")
        ok = row.get("ok", row.get("success", False)) is True
        latency = _number(row.get("latency_s"), f"receipt row {index} latency_s")
        chars = _number(row.get("chars"), f"receipt row {index} chars")
        paid = _number(row.get("paid_usd"), f"receipt row {index} paid_usd")
        if latency < 0 or chars < 0 or paid < 0:
            raise ValueError(f"receipt row {index}: latency, chars, and paid_usd cannot be negative")
        target = engines[engine]
        target["receipts"] += 1
        target["ok" if ok else "failed"] += 1
        target["latency_s"] += latency
        target["chars"] += int(chars)
        target["paid_usd"] += paid
        if latency:
            target["chars_per_s"] += chars / latency

    engine_summary = {}
    for name, values in sorted(engines.items()):
        engine_summary[name] = {
            **values,
            "latency_s": round(values["latency_s"], 6),
            "chars_per_s": round(values["chars_per_s"], 4),
            "paid_usd": round(values["paid_usd"], 6),
            "success_rate": round(values["ok"] / values["receipts"], 6),
        }
    lane_summary = {name: {**values, "est_cost": round(values["est_cost"], 6)}
                    for name, values in sorted(lanes.items())}
    return {
        "schema_version": 1,
        "ledger": {"entries": len(ledger_rows), "decisions": dict(sorted(decisions.items())),
                   "lanes": lane_summary},
        "receipts": {"count": len(receipt_rows), "ok": sum(x["ok"] for x in engine_summary.values()),
                     "failed": sum(x["failed"] for x in engine_summary.values()),
                     "paid_usd": round(sum(x["paid_usd"] for x in engine_summary.values()), 6),
                     "engines": engine_summary},
    }


def render_markdown(summary):
    ledger, receipts = summary["ledger"], summary["receipts"]
    lines = [
        "# Quota dashboard", "",
        "> Read-only aggregation of supplied JSONL ledger and inference receipts. "
        "Missing input is not interpreted as zero spend or successful inference.", "",
        "## Routing ledger", "",
        f"- Entries: **{ledger['entries']}**",
        f"- Decisions: {json.dumps(ledger['decisions'], sort_keys=True)}", "",
        "| Lane | Decisions | Dispatch | Reroute | Defer | Estimated cost |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, lane in ledger["lanes"].items():
        lines.append(f"| {name} | {lane['decisions']} | {lane['dispatch']} | "
                     f"{lane['reroute']} | {lane['defer']} | {lane['est_cost']:.6f} |")
    lines += ["", "## Inference receipts", "",
              f"- Receipts: **{receipts['count']}**",
              f"- Successful: **{receipts['ok']}**",
              f"- Failed: **{receipts['failed']}**",
              f"- Explicit paid_usd total: **{receipts['paid_usd']:.6f}**", "",
              "| Engine | Receipts | OK | Failed | Success rate | Latency (s) | Chars | Chars/s (sum) | paid_usd |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, engine in receipts["engines"].items():
        lines.append(f"| {name} | {engine['receipts']} | {engine['ok']} | "
                     f"{engine['failed']} | {engine['success_rate']:.4f} | "
                     f"{engine['latency_s']:.4f} | {engine['chars']} | "
                     f"{engine['chars_per_s']:.4f} | {engine['paid_usd']:.6f} |")
    lines += ["", "## Interpretation", "",
              "- Estimated routing cost is a router estimate, not provider billing.",
              "- paid_usd reports only explicit values present in receipt rows; it does not prove "
              "that external billing was zero.",
              "- This report does not infer live inference from fixtures or synthetic receipts.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", action="append", default=[], help="ledger JSONL path (repeatable)")
    parser.add_argument("--receipts", action="append", default=[], help="receipt JSONL path (repeatable)")
    parser.add_argument("--json-out", help="write summary JSON to this path")
    parser.add_argument("--markdown-out", help="write Markdown report to this path")
    args = parser.parse_args()
    summary = build_summary(read_jsonl(args.ledger, "ledger"),
                            read_jsonl(args.receipts, "receipt"))
    encoded = json.dumps(summary, indent=2, sort_keys=True) + "\n"
    markdown = render_markdown(summary)
    if args.json_out:
        Path(args.json_out).write_text(encoded, encoding="utf-8")
    if args.markdown_out:
        Path(args.markdown_out).write_text(markdown, encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        print(markdown)


if __name__ == "__main__":
    main()
