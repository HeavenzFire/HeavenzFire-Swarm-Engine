#!/usr/bin/env python3
"""Run a paired math-vs-words experiment against one local Ollama model.

No remote inference, paid fallback, or non-loopback endpoint is permitted.
"""
import argparse
import hashlib
import json
import random
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

FIELDS = ("Psi", "chi", "Q", "L", "S")
ARMS = ("math", "words")


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def seal_receipt(payload, previous_hash):
    body = {**payload, "previous_hash": previous_hash}
    return {**body, "receipt_hash": sha256_text(canonical_json(body))}


def verify_receipts(rows):
    previous = "0" * 64
    for row in rows:
        if row.get("previous_hash") != previous:
            return False
        body = {key: value for key, value in row.items() if key != "receipt_hash"}
        digest = sha256_text(canonical_json(body))
        if row.get("receipt_hash") != digest:
            return False
        previous = digest
    return True


def validate_endpoint(endpoint):
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("endpoint_must_be_http_loopback")
    if parsed.username or parsed.password:
        raise ValueError("endpoint_credentials_forbidden")
    return endpoint.rstrip("/")


def load_tasks(path):
    tasks = []
    seen = set()
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid_json_line:{line_number}") from exc
        task_id = row.get("task_id")
        expected = row.get("expected")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError(f"invalid_task_id:{line_number}")
        if task_id in seen:
            raise ValueError(f"duplicate_task_id:{task_id}")
        if not isinstance(expected, dict) or set(expected) != set(FIELDS):
            raise ValueError(f"expected_fields_must_be:{','.join(FIELDS)}")
        if isinstance(expected["Q"], bool) or not isinstance(expected["Q"], int):
            raise ValueError("Q_must_be_integer")
        for arm in ARMS:
            if not isinstance(row.get(f"{arm}_prompt"), str) or not row[f"{arm}_prompt"].strip():
                raise ValueError(f"missing_{arm}_prompt:{task_id}")
        seen.add(task_id)
        tasks.append(row)
    if not tasks:
        raise ValueError("empty_task_dataset")
    return tasks


def ollama_transport(endpoint, model, prompt, timeout, num_predict, temperature):
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": num_predict, "temperature": temperature},
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint + "/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    output = payload.get("response")
    if not isinstance(output, str):
        raise ValueError("ollama_response_missing_text")
    return output


def run_experiment(tasks, model, transport, seed, num_predict, temperature):
    rng = random.Random(seed)
    receipts = []
    evaluations = []
    previous = "0" * 64
    order = []
    index = 0

    for task in tasks:
        arms = list(ARMS)
        rng.shuffle(arms)
        order.append({"task_id": task["task_id"], "order": arms[:]})
        for arm in arms:
            prompt = task[f"{arm}_prompt"]
            started = time.monotonic()
            try:
                output = transport(model, prompt, num_predict, temperature)
                elapsed = round(time.monotonic() - started, 6)
                receipt_payload = {
                    "schema": "heavenzfire.math-ab.inference-receipt.v1",
                    "index": index,
                    "task_id": task["task_id"],
                    "arm": arm,
                    "model": model,
                    "seed": seed,
                    "num_predict": num_predict,
                    "temperature": temperature,
                    "prompt_sha256": sha256_text(prompt),
                    "output_sha256": sha256_text(output),
                    "elapsed_s": elapsed,
                    "ok": True,
                }
                evaluations.append({
                    "task_id": task["task_id"],
                    "arm": arm,
                    "expected": task["expected"],
                    "output": output,
                })
            except Exception as exc:
                elapsed = round(time.monotonic() - started, 6)
                receipt_payload = {
                    "schema": "heavenzfire.math-ab.inference-receipt.v1",
                    "index": index,
                    "task_id": task["task_id"],
                    "arm": arm,
                    "model": model,
                    "seed": seed,
                    "num_predict": num_predict,
                    "temperature": temperature,
                    "prompt_sha256": sha256_text(prompt),
                    "elapsed_s": elapsed,
                    "ok": False,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                }
            receipt = seal_receipt(receipt_payload, previous)
            receipts.append(receipt)
            previous = receipt["receipt_hash"]
            index += 1
            if not receipt_payload["ok"]:
                return evaluations, receipts, order, False
    return evaluations, receipts, order, True


def write_jsonl(path, rows):
    Path(path).write_text(
        "".join(canonical_json(row) + "\n" for row in rows),
        encoding="utf-8",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", required=True, help="JSONL dataset with task_id, expected, math_prompt, words_prompt")
    parser.add_argument("--model", required=True, help="Already-installed local Ollama model name")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--seed", type=int, default=20270102)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--num-predict", type=int, default=256)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--evaluations", default="math-ab-evaluations.jsonl")
    parser.add_argument("--receipts", default="math-ab-receipts.jsonl")
    args = parser.parse_args(argv)

    if not args.model.strip():
        parser.error("--model must be non-empty")
    if args.timeout <= 0 or args.num_predict <= 0 or args.temperature < 0:
        parser.error("timeout and num-predict must be positive; temperature must be non-negative")

    endpoint = validate_endpoint(args.endpoint)
    tasks = load_tasks(args.tasks)

    def transport(model, prompt, num_predict, temperature):
        return ollama_transport(endpoint, model, prompt, args.timeout, num_predict, temperature)

    evaluations, receipts, order, ok = run_experiment(
        tasks, args.model, transport, args.seed, args.num_predict, args.temperature
    )
    write_jsonl(args.evaluations, evaluations)
    write_jsonl(args.receipts, receipts)
    summary = {
        "schema": "heavenzfire.math-ab.run.v1",
        "model": args.model,
        "tasks": len(tasks),
        "expected_inference_calls": len(tasks) * 2,
        "completed_inference_calls": len(evaluations),
        "receipt_count": len(receipts),
        "receipt_chain_valid": verify_receipts(receipts),
        "randomized_pair_order": order,
        "seed": args.seed,
        "num_predict": args.num_predict,
        "temperature": args.temperature,
        "loopback_endpoint": endpoint,
        "complete": ok and len(evaluations) == len(tasks) * 2,
    }
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["complete"] and summary["receipt_chain_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
