#!/usr/bin/env python3
"""Validate, seal, and verify HeavenzFire swarm JSONL receipts.

The tool accepts the existing verifier JSONL rows and the tagged summary
records emitted by inference_swarm.py and quota_router.py. Sealing adds a
receipt_sha256 over canonical JSON (excluding that field); verification
recomputes it. Inference output_sha256 is independently checked against output.
Stdlib only; no network, provider calls, or secrets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

HEX_256 = re.compile(r"^[0-9a-f]{64}$")
TAGS = {
    "INFERENCE_SWARM_100_GATE": "inference_summary",
    "LIVE_INFERENCE_GATE": "inference_summary",
    "QUOTA_ROUTER_GATE": "quota_summary",
}


class ReceiptError(ValueError):
    """A receipt failed parsing, schema validation, or digest verification."""


def canonical_bytes(record: dict[str, Any]) -> bytes:
    payload = {key: value for key, value in record.items() if key != "receipt_sha256"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def infer_type(record: dict[str, Any], tag: str | None = None) -> str:
    declared = record.get("record_type")
    supported = {"verifier_gate", "verifier_summary", "inference_receipt",
                 "inference_summary", "quota_summary"}
    if declared is not None:
        if declared not in supported:
            raise ReceiptError(f"unsupported declared record_type {declared!r}")
        return declared
    if tag in TAGS:
        return TAGS[tag]
    if "summary" in record:
        return "verifier_summary"
    if {"seed", "kind", "ok", "detail"} <= record.keys():
        return "verifier_gate"
    if {"engine", "model", "shard", "ok"} <= record.keys():
        return "inference_receipt"
    raise ReceiptError("unknown receipt shape (no supported record discriminator)")


def parse_line(raw: str, line_number: int) -> dict[str, Any]:
    text = raw.strip()
    if not text:
        raise ReceiptError(f"line {line_number}: blank lines are not valid JSONL receipts")
    tag = None
    if " " in text and not text.startswith("{"):
        possible_tag, payload = text.split(" ", 1)
        if possible_tag in TAGS:
            tag, text = possible_tag, payload
        else:
            raise ReceiptError(f"line {line_number}: unsupported record prefix {possible_tag!r}")
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ReceiptError(f"line {line_number}: invalid JSON: {exc.msg}") from exc
    if not isinstance(record, dict):
        raise ReceiptError(f"line {line_number}: each JSONL record must be an object")
    record_type = infer_type(record, tag)
    if "record_type" in record and record["record_type"] != record_type:
        raise ReceiptError(f"line {line_number}: record_type conflicts with detected {record_type}")
    record["record_type"] = record_type
    return record


def validate_schema(record: dict[str, Any]) -> None:
    kind = record["record_type"]
    if kind == "verifier_gate":
        if not isinstance(record.get("seed"), int) or isinstance(record.get("seed"), bool) or record["seed"] < 0:
            raise ReceiptError("verifier_gate.seed must be a nonnegative integer")
        if record.get("kind") not in {"glyph", "iqp", "jones", "gyroid", "capacity"}:
            raise ReceiptError("verifier_gate.kind is unsupported")
        if not isinstance(record.get("ok"), bool) or not isinstance(record.get("detail"), str):
            raise ReceiptError("verifier_gate requires boolean ok and string detail")
    elif kind == "verifier_summary":
        if not isinstance(record.get("summary"), str) or not isinstance(record.get("passed"), int):
            raise ReceiptError("verifier_summary requires string summary and integer passed")
        if record.get("quantum_advantage") not in {"ABSTAIN", "NOT_CLAIMED"}:
            raise ReceiptError("verifier_summary quantum_advantage must remain ABSTAIN")
    elif kind == "inference_receipt":
        for field in ("engine", "model"):
            if not isinstance(record.get(field), str) or not record[field]:
                raise ReceiptError(f"inference_receipt.{field} must be a non-empty string")
        if not isinstance(record.get("shard"), int) or isinstance(record.get("shard"), bool) or record["shard"] < 0:
            raise ReceiptError("inference_receipt.shard must be a nonnegative integer")
        if not isinstance(record.get("ok"), bool):
            raise ReceiptError("inference_receipt.ok must be boolean")
        if record["ok"]:
            if not isinstance(record.get("output"), str):
                raise ReceiptError("successful inference_receipt requires string output")
            digest = record.get("output_sha256")
            if not isinstance(digest, str) or not HEX_256.fullmatch(digest):
                raise ReceiptError("successful inference_receipt requires a lowercase SHA-256 output_sha256")
            actual = hashlib.sha256(record["output"].encode("utf-8")).hexdigest()
            if actual != digest:
                raise ReceiptError("inference_receipt output_sha256 mismatch")
        elif not isinstance(record.get("error"), str):
            raise ReceiptError("failed inference_receipt requires string error")
    elif kind == "inference_summary":
        if not isinstance(record.get("receipts"), int) or not isinstance(record.get("engines"), dict):
            raise ReceiptError("inference_summary requires integer receipts and object engines")
        if "paid_usd" in record and record["paid_usd"] != 0:
            raise ReceiptError("inference_summary paid_usd must be zero for this local-only lane")
    elif kind == "quota_summary":
        if not all(isinstance(record.get(k), int) for k in ("batches", "deferred", "ledger_entries")):
            raise ReceiptError("quota_summary requires integer batches, deferred, and ledger_entries")
        if not isinstance(record.get("lanes"), dict):
            raise ReceiptError("quota_summary.lanes must be an object")
    else:
        raise ReceiptError(f"unsupported record_type {kind!r}")


def validate_records(records: list[dict[str, Any]], require_digest: bool = False) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line_number, record in enumerate(records, 1):
        validate_schema(record)
        counts[record["record_type"]] = counts.get(record["record_type"], 0) + 1
        digest = record.get("receipt_sha256")
        if require_digest and digest is None:
            raise ReceiptError(f"line {line_number}: receipt_sha256 is required")
        if digest is not None:
            if not isinstance(digest, str) or not HEX_256.fullmatch(digest):
                raise ReceiptError(f"line {line_number}: receipt_sha256 must be lowercase SHA-256")
            actual = hashlib.sha256(canonical_bytes(record)).hexdigest()
            if actual != digest:
                raise ReceiptError(f"line {line_number}: receipt_sha256 mismatch")
    return counts


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ReceiptError(f"cannot read {path}: {exc}") from exc
    for number, raw in enumerate(lines, 1):
        records.append(parse_line(raw, number))
    if not records:
        raise ReceiptError("receipt file is empty")
    return records


def seal_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sealed = []
    for original in records:
        record = dict(original)
        record.pop("receipt_sha256", None)
        record["receipt_sha256"] = hashlib.sha256(canonical_bytes(record)).hexdigest()
        sealed.append(record)
    return sealed


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    data = "".join(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                              allow_nan=False) + "\n" for r in records)
    path.write_text(data, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--validate", metavar="INPUT", help="validate schemas and verify any present digests")
    group.add_argument("--seal", metavar="INPUT", help="validate and add receipt_sha256 to every record")
    group.add_argument("--verify", metavar="INPUT", help="require and verify receipt_sha256 on every record")
    parser.add_argument("--output", metavar="PATH", help="sealed output path (required with --seal)")
    args = parser.parse_args(argv)
    if bool(args.seal) != bool(args.output):
        parser.error("--seal and --output must be supplied together")
    source = Path(args.validate or args.seal or args.verify)
    try:
        records = read_jsonl(source)
        validate_records(records, require_digest=bool(args.verify))
        if args.seal:
            sealed = seal_records(records)
            validate_records(sealed, require_digest=True)
            write_jsonl(Path(args.output), sealed)
            print(json.dumps({"status": "SEALED", "records": len(sealed), "output": args.output}))
        else:
            print(json.dumps({"status": "PASS", "records": len(records),
                              "digest_required": bool(args.verify)}))
        return 0
    except (ReceiptError, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
