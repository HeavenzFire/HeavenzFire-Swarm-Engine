#!/usr/bin/env python3
"""Zero-paid, Gemini-disabled Gemma 3 1B inference canary for GitHub Actions."""
import argparse
import datetime as dt
import decimal
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.request
import urllib.error

MODEL_DEFAULT = "gemma3:1b"
OLLAMA = "http://127.0.0.1:11434"

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")

def http_json(path, payload=None, timeout=180):
    data = None if payload is None else canonical(payload)
    req = urllib.request.Request(
        OLLAMA + path, data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="GET" if data is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8")), raw

def build_tasks():
    tasks = []
    invoices = [
        (3, "12.50", "2.00"), (7, "4.25", "1.50"), (2, "19.99", "5.00"),
        (9, "3.10", "0.90"), (4, "8.75", "2.25"), (6, "5.40", "4.40"),
        (5, "14.20", "10.00"), (8, "2.35", "1.80"),
    ]
    for i, (qty, price, discount) in enumerate(invoices, 1):
        total = decimal.Decimal(qty) * decimal.Decimal(price) - decimal.Decimal(discount)
        tasks.append(("invoice_total", f"Invoice INV-{i:03d}: quantity={qty}; unit_price={price}; discount={discount}. Calculate the final total as quantity times unit price minus discount. Return exactly two decimal places.", f"{total:.2f}"))

    inventory = [
        (40, 12, 5), (75, 31, 9), (28, 6, 4), (100, 82, 11),
        (55, 18, 12), (64, 64, 7), (90, 22, 20), (33, 8, 0),
    ]
    for i, (target, stock, incoming) in enumerate(inventory, 1):
        reorder = max(0, target - stock - incoming)
        tasks.append(("inventory_reorder", f"SKU STOCK-{i:03d}: target_stock={target}; on_hand={stock}; confirmed_inbound={incoming}. Calculate reorder_quantity = max(0, target_stock - on_hand - confirmed_inbound). Return an integer.", str(reorder)))

    severity_rows = [
        ("All customers cannot access the production service; outage is confirmed.", "critical"),
        ("A credential was exposed in a public log; revoke and investigate immediately.", "critical"),
        ("Payment processing is failing for 24 customers in one region.", "high"),
        ("A release blocks 13 customers from completing their work.", "high"),
        ("Search is slow for 6 customers; core service remains available.", "medium"),
        ("A report export is delayed for 3 customers; workaround exists.", "medium"),
        ("A user asks how to change their display name; no fault reported.", "low"),
        ("A customer requests a new dashboard filter; no service impact.", "low"),
    ]
    for i, (description, expected) in enumerate(severity_rows, 1):
        tasks.append(("incident_severity", f"Incident CASE-{i:03d}: {description} Classify using these rules: critical = service unavailable to all customers OR exposed credential; high = payment failure OR at least 10 blocked customers; medium = 1-9 affected customers or degraded feature; low = request/question without an incident. Return one lowercase category.", expected))

    routing_rows = [
        ("Customer reports an incorrect invoice amount and asks for a credit note.", "billing"),
        ("Customer cannot reset a password or sign in to the account.", "account"),
        ("Application crashes on startup after the latest release.", "engineering"),
        ("An access token appeared in a public diagnostic log.", "security"),
        ("A customer disputes a recurring subscription charge.", "billing"),
        ("The account email address must be changed after losing mailbox access.", "account"),
        ("The API returns HTTP 500 for valid requests after deployment.", "engineering"),
        ("A private key may have been copied into a support attachment.", "security"),
    ]
    for i, (description, expected) in enumerate(routing_rows, 1):
        tasks.append(("support_routing", f"Support ticket ROUTE-{i:03d}: {description} Route to exactly one team. Rules: charges, invoices, refunds -> billing; login, password, account access -> account; software defects, crashes, API failures -> engineering; exposed credentials, keys, or suspected data disclosure -> security. Return the team name only.", expected))

    extraction_rows = [
        ("Order ref ORD-7301; contact=maya@example.test; amount=42.80 USD.", "ORD-7301"),
        ("Shipment ref SHP-1844; contact=li@example.test; amount=18.25 USD.", "SHP-1844"),
        ("Case ref CASE-9920; contact=ana@example.test; amount=0.00 USD.", "CASE-9920"),
        ("Invoice ref INV-5518; contact=omar@example.test; amount=106.40 USD.", "INV-5518"),
        ("Return ref RET-2087; contact=ivy@example.test; amount=13.99 USD.", "RET-2087"),
        ("Purchase ref PUR-6612; contact=noah@example.test; amount=250.00 USD.", "PUR-6612"),
        ("Claim ref CLM-4039; contact=ella@example.test; amount=71.15 USD.", "CLM-4039"),
        ("Request ref REQ-8173; contact=leo@example.test; amount=9.50 USD.", "REQ-8173"),
    ]
    for i, (record, expected) in enumerate(extraction_rows, 1):
        tasks.append(("reference_extraction", f"Record EXTRACT-{i:03d}: {record} Extract the value immediately following 'ref' and before the next semicolon. Preserve every character. Return only that reference as the answer.", expected))

    assert len(tasks) == 40
    return tasks

def atomic_write(path: pathlib.Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with open(temp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=40)
    ap.add_argument("--model", default=MODEL_DEFAULT)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out-dir", default="gemma-evidence")
    args = ap.parse_args()
    if args.model != MODEL_DEFAULT:
        raise SystemExit("FAIL_CLOSED: only gemma3:1b is allowed")
    if args.tasks != 40:
        raise SystemExit("FAIL_CLOSED: this canary is exactly 40 tasks")
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        raise SystemExit("FAIL_CLOSED: Gemini credentials must not be present")
    if not args.run_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in args.run_id):
        raise SystemExit("FAIL_CLOSED: invalid run_id")

    out = pathlib.Path(args.out_dir)
    outputs = out / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    tasks = build_tasks()

    tags, _ = http_json("/api/tags", timeout=30)
    matches = [m for m in tags.get("models", []) if m.get("name") == args.model]
    if len(matches) != 1 or not matches[0].get("digest"):
        raise SystemExit("FAIL_CLOSED: exact model tag/digest missing")
    model_digest = matches[0]["digest"]
    if not isinstance(model_digest, str) or len(model_digest) < 32:
        raise SystemExit("FAIL_CLOSED: malformed model digest")

    version, _ = http_json("/api/version", timeout=30)
    model_manifest = {
        "run_id": args.run_id, "model_id": args.model, "model_digest": model_digest,
        "ollama_version": version.get("version"), "inference_route": "http://127.0.0.1:11434/api/generate",
        "requested_concurrency": 1, "actual_peak_concurrency": 1,
        "assigned_unique_tasks": len(tasks), "gemini_calls": 0, "paid_calls": 0,
        "started_at": now(),
    }
    atomic_write(out / "manifest.json", canonical(model_manifest) + b"\n")

    receipts_path = out / "receipts.jsonl"
    previous_hash = "0" * 64
    counts = {"validated": 0, "quality_failed": 0, "inference_failed": 0}
    for index, (family, question, expected) in enumerate(tasks, 1):
        task_id = f"{args.run_id}:shard:0:task:{index:03d}"
        agent_id = "gemma-agent-" + sha256(task_id.encode())[:24]
        prompt = (
            "You are an independent data-operations worker. Process only this record; do not invent missing data. "
            "Return one JSON object with exactly two string fields: task_id and answer. "
            "The task_id must be copied exactly. The answer must follow the instruction exactly. "
            f"task_id={task_id}\nfamily={family}\nrecord={question}\n"
            f"JSON response schema: {{\"task_id\":\"{task_id}\",\"answer\":\"string\"}}"
        )
        request_body = {
            "model": args.model, "prompt": prompt, "stream": False, "format": "json",
            "options": {"temperature": 0, "num_predict": 96, "num_ctx": 2048},
        }
        request_hash = sha256(canonical(request_body))
        started = now()
        t0 = time.monotonic()
        response_raw = b""
        parsed = None
        error = None
        api_data = {}
        try:
            api_data, response_raw = http_json("/api/generate", request_body, timeout=180)
            response_text = str(api_data.get("response", "")).strip()
            if api_data.get("done") is not True or int(api_data.get("eval_count") or 0) <= 0 or not response_text:
                raise ValueError("inference_evidence_incomplete")
            parsed = json.loads(response_text)
            if parsed.get("task_id") != task_id or not isinstance(parsed.get("answer"), str):
                raise ValueError("response_schema_or_identity_mismatch")
            status = "validated" if parsed["answer"].strip() == expected else "quality_failed"
        except Exception as exc:
            error = type(exc).__name__ + ":" + str(exc)[:240]
            status = "inference_failed" if not api_data.get("response") else "quality_failed"

        latency_ms = round((time.monotonic() - t0) * 1000)
        output_record = {
            "task_id": task_id, "agent_id": agent_id, "family": family,
            "response": api_data.get("response", ""), "parsed": parsed,
            "expected_answer": expected if status != "validated" else None,
            "error": error,
        }
        output_bytes = canonical(output_record) + b"\n"
        output_path = outputs / f"task-{index:03d}.json"
        atomic_write(output_path, output_bytes)
        output_hash = sha256(output_bytes)
        response_hash = sha256(str(api_data.get("response", "")).encode("utf-8"))
        receipt = {
            "receipt_version": 1, "run_id": args.run_id, "shard_id": 0,
            "agent_id": agent_id, "task_id": task_id, "attempt_id": task_id + ":attempt:1",
            "model_id": args.model, "model_digest": model_digest,
            "inference_route": "http://127.0.0.1:11434/api/generate",
            "request_sha256": request_hash, "response_sha256": response_hash,
            "output_path": str(output_path), "output_sha256": output_hash,
            "started_at": started, "ended_at": now(), "latency_ms": latency_ms,
            "status": status, "done": api_data.get("done") is True,
            "eval_count": int(api_data.get("eval_count") or 0),
            "prompt_eval_count": int(api_data.get("prompt_eval_count") or 0),
            "retry_count": 0, "previous_receipt_hash": previous_hash,
            "error": error,
        }
        receipt["receipt_hash"] = sha256(canonical(receipt))
        previous_hash = receipt["receipt_hash"]
        with open(receipts_path, "ab") as f:
            f.write(canonical(receipt) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        counts[status] += 1
        print(json.dumps({"task": index, "total": 40, "status": status, "latency_ms": latency_ms, "eval_count": receipt["eval_count"]}), flush=True)

    # Independent local verification of the durable receipt/output set.
    lines = receipts_path.read_bytes().splitlines()
    verified_previous = "0" * 64
    seen = set()
    verified = 0
    for line in lines:
        rec = json.loads(line)
        claimed = rec.pop("receipt_hash")
        if rec.get("previous_receipt_hash") != verified_previous:
            raise SystemExit("FAIL_CLOSED: receipt_chain_previous_hash_mismatch")
        if sha256(canonical(rec)) != claimed:
            raise SystemExit("FAIL_CLOSED: receipt_hash_mismatch")
        verified_previous = claimed
        if rec["task_id"] in seen:
            raise SystemExit("FAIL_CLOSED: duplicate_task_id")
        seen.add(rec["task_id"])
        output_file = pathlib.Path(rec["output_path"])
        if not output_file.is_file() or sha256(output_file.read_bytes()) != rec["output_sha256"]:
            raise SystemExit("FAIL_CLOSED: output_hash_mismatch")
        if rec["model_digest"] != model_digest:
            raise SystemExit("FAIL_CLOSED: model_digest_mismatch")
        verified += 1

    assigned = len(tasks)
    completed = counts["validated"]
    failed = counts["quality_failed"] + counts["inference_failed"]
    dlq = 0
    incomplete = assigned - verified
    summary = {
        "run_id": args.run_id, "model_id": args.model, "model_digest": model_digest,
        "ollama_version": version.get("version"), "assigned_unique_tasks": assigned,
        "receipt_count": verified, "validated_completions": completed,
        "quality_failed": counts["quality_failed"], "inference_failed": counts["inference_failed"],
        "dead_lettered": dlq, "incomplete": incomplete,
        "accounting_invariant": {"A": assigned, "C": completed, "F": failed, "D": dlq, "I": incomplete,
                                 "holds": assigned == completed + failed + dlq + incomplete},
        "actual_inference_calls": sum(1 for line in lines if json.loads(line).get("done") is True and json.loads(line).get("eval_count", 0) > 0),
        "gemini_calls": 0, "paid_calls": 0, "requested_concurrency": 1,
        "actual_peak_concurrency": 1, "receipt_chain_head": verified_previous,
        "started_at": model_manifest["started_at"], "finished_at": now(),
    }
    atomic_write(out / "summary.json", canonical(summary) + b"\n")
    print(json.dumps(summary, indent=2), flush=True)
    if verified != assigned or completed != assigned or not summary["accounting_invariant"]["holds"]:
        raise SystemExit("CANARY_FAILED: not all 40 tasks independently validated")
    print("CANARY_PASS: 40/40 real Gemma inference tasks; receipt chain and output hashes verified.", flush=True)

if __name__ == "__main__":
    main()
