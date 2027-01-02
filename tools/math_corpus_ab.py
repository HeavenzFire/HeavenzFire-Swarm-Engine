#!/usr/bin/env python3
"""Run the preregistered math corpus as paired local Ollama inference."""
import argparse
import hashlib
import json
import random
import re
import time
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse

REFUSAL = re.compile(r"\b(i cannot|i can't|i am unable|i won't|cannot assist|cannot help)\b", re.I)


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def seal(payload, previous):
    body = {**payload, "previous_hash": previous}
    return {**body, "receipt_hash": digest(canonical_json(body))}


def verify_receipts(rows):
    previous = "0" * 64
    for row in rows:
        if row.get("previous_hash") != previous:
            return False
        body = {key: value for key, value in row.items() if key != "receipt_hash"}
        current = digest(canonical_json(body))
        if row.get("receipt_hash") != current:
            return False
        previous = current
    return True


def validate_endpoint(endpoint):
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("endpoint_must_be_http_loopback")
    if parsed.username or parsed.password:
        raise ValueError("endpoint_credentials_forbidden")
    return endpoint.rstrip("/")


def load_corpus(path):
    rows, seen = [], set()
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid_json_line:{line_no}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"row_must_be_object:{line_no}")
        required = ("id", "kind", "prose", "math", "answer")
        if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
            raise ValueError(f"missing_or_invalid_fields:{line_no}")
        if row["id"] in seen:
            raise ValueError(f"duplicate_id:{row['id']}")
        seen.add(row["id"])
        rows.append(row)
    if not rows:
        raise ValueError("empty_corpus")
    return rows


def build_prompt(row, arm):
    problem = row["math"] if arm == "math" else row["prose"]
    return (
        "Solve the following mathematical problem.\n"
        f"Problem: {problem}\n"
        'Output contract: Return exactly one JSON object with one key, "answer", '
        "whose value is a string. Do not include markdown or additional text."
    )


def ollama_transport(endpoint, model, prompt, timeout, num_predict, temperature):
    body = json.dumps({
        "model": model, "prompt": prompt, "stream": False,
        "options": {"num_predict": num_predict, "temperature": temperature},
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint + "/api/generate", data=body,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    output = payload.get("response")
    if not isinstance(output, str):
        raise ValueError("ollama_response_missing_text")
    return output


def classify(output):
    text = (output or "").strip()
    if not text:
        return "blank", None
    if REFUSAL.search(text):
        return "refusal", None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return "partial", None
    if not isinstance(parsed, dict) or set(parsed) != {"answer"}:
        return "partial", None
    answer = parsed["answer"]
    if not isinstance(answer, (str, int, float)) or isinstance(answer, bool):
        return "partial", None
    return "structured", str(answer).strip()


def answer_matches(actual, expected):
    actual_text = re.sub(r"\s+", "", str(actual)).replace(",", "")
    expected_text = re.sub(r"\s+", "", str(expected)).replace(",", "")
    try:
        actual_number = Decimal(actual_text)
        expected_number = Decimal(expected_text)
    except InvalidOperation:
        return actual_text.casefold() == expected_text.casefold()
    tolerance = max(Decimal("0.000001"), abs(expected_number) * Decimal("0.000001"))
    return abs(actual_number - expected_number) <= tolerance


def run_corpus(rows, model, transport, seed, num_predict, temperature):
    rng = random.Random(seed)
    receipts, outputs = [], []
    previous = "0" * 64
    order = []
    index = 0
    failed = False
    for row in rows:
        arms = ["math", "prose"]
        rng.shuffle(arms)
        order.append({"task_id": row["id"], "order": arms[:]})
        for arm in arms:
            prompt = build_prompt(row, arm)
            started = time.monotonic()
            try:
                output = transport(model, prompt, num_predict, temperature)
                elapsed = round(time.monotonic() - started, 6)
                classification, answer = classify(output)
                correct = answer_matches(answer, row["answer"]) if answer is not None else None
                output_record = {
                    "task_id": row["id"], "kind": row["kind"], "arm": arm,
                    "expected_answer": row["answer"], "output": output,
                    "classification": classification, "parsed_answer": answer,
                    "correct": correct,
                }
                outputs.append(output_record)
                payload = {
                    "schema": "heavenzfire.math-corpus-ab.receipt.v1",
                    "index": index, "task_id": row["id"], "kind": row["kind"],
                    "arm": arm, "model": model, "seed": seed,
                    "num_predict": num_predict, "temperature": temperature,
                    "prompt_sha256": digest(prompt), "output_sha256": digest(output),
                    "classification": classification, "correct": correct,
                    "elapsed_s": elapsed, "ok": True,
                }
            except Exception as exc:
                elapsed = round(time.monotonic() - started, 6)
                failed = True
                payload = {
                    "schema": "heavenzfire.math-corpus-ab.receipt.v1",
                    "index": index, "task_id": row["id"], "kind": row["kind"],
                    "arm": arm, "model": model, "seed": seed,
                    "num_predict": num_predict, "temperature": temperature,
                    "prompt_sha256": digest(prompt), "elapsed_s": elapsed,
                    "ok": False, "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                }
            receipt = seal(payload, previous)
            receipts.append(receipt)
            previous = receipt["receipt_hash"]
            index += 1
            if failed:
                return outputs, receipts, order, False
    return outputs, receipts, order, True


def summarize(outputs, receipts, rows, order, model, seed, num_predict, temperature):
    arms = {}
    for arm in ("math", "prose"):
        subset = [row for row in outputs if row["arm"] == arm]
        counts = {label: sum(row["classification"] == label for row in subset)
                  for label in ("blank", "refusal", "structured", "partial")}
        scored = [row for row in subset if row["correct"] is not None]
        arms[arm] = {
            "n": len(subset), "counts": counts,
            "rates": {key: (value / len(subset) if subset else None) for key, value in counts.items()},
            "correct_n": sum(row["correct"] is True for row in scored),
            "accuracy_on_structured": (
                sum(row["correct"] is True for row in scored) / len(scored) if scored else None
            ),
        }
    by_task = {}
    for row in outputs:
        by_task.setdefault(row["task_id"], {})[row["arm"]] = row
    complete = [pair for pair in by_task.values() if set(pair) == {"math", "prose"}]
    paired = [
        (1 if pair["math"]["correct"] is True else 0) -
        (1 if pair["prose"]["correct"] is True else 0)
        for pair in complete
        if pair["math"]["correct"] is not None and pair["prose"]["correct"] is not None
    ]
    return {
        "schema": "heavenzfire.math-corpus-ab.report.v1",
        "model": model, "tasks_in_corpus": len(rows),
        "completed_outputs": len(outputs), "complete_pairs": len(complete),
        "receipt_count": len(receipts), "receipt_chain_valid": verify_receipts(receipts),
        "arms": arms,
        "paired_correctness_delta_math_minus_prose": (
            sum(paired) / len(paired) if paired else None
        ),
        "seed": seed, "num_predict": num_predict, "temperature": temperature,
        "randomized_pair_order": order,
        "metric_limit": "exact/tolerant answer match is a task-specific correctness proxy; inspect raw outputs",
    }


def write_jsonl(path, rows):
    Path(path).write_text("".join(canonical_json(row) + "\n" for row in rows), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--seed", type=int, default=20270102)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--num-predict", type=int, default=128)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--outputs", default="math-corpus-ab-outputs.jsonl")
    parser.add_argument("--receipts", default="math-corpus-ab-receipts.jsonl")
    parser.add_argument("--report", default="math-corpus-ab-report.json")
    args = parser.parse_args(argv)
    if not args.model.strip():
        parser.error("--model must be non-empty")
    if args.timeout <= 0 or args.num_predict <= 0 or args.temperature < 0:
        parser.error("timeout and num-predict must be positive; temperature must be non-negative")
    endpoint = validate_endpoint(args.endpoint)
    rows = load_corpus(args.dataset)

    def transport(model, prompt, budget, temp):
        return ollama_transport(endpoint, model, prompt, args.timeout, budget, temp)

    outputs, receipts, order, ok = run_corpus(
        rows, args.model, transport, args.seed, args.num_predict, args.temperature
    )
    report = summarize(outputs, receipts, rows, order, args.model, args.seed,
                       args.num_predict, args.temperature)
    report["complete"] = ok and len(outputs) == len(rows) * 2 and report["receipt_chain_valid"]
    write_jsonl(args.outputs, outputs)
    write_jsonl(args.receipts, receipts)
    Path(args.report).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
