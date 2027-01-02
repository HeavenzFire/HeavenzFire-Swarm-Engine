#!/usr/bin/env python3
"""Provision and smoke-test Llama 3.1 through a loopback-only Ollama service.

This runs on a deployment host, not in GitHub Actions. It downloads model
weights from Ollama at execution time; it never writes weights into this repo.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse

BASE = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")
PROMPT = "Reply with exactly: HEAVENZFIRE_LLAMA31_OK"


def validate_loopback_base(value: str) -> str:
    parsed = urlparse(value)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise ValueError("OLLAMA_HOST must be an unauthenticated loopback HTTP URL")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("OLLAMA_HOST has an invalid port") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("OLLAMA_HOST has an invalid port")
    return value.rstrip("/")


BASE = validate_loopback_base(BASE)


def request(path: str, payload: dict | None = None, timeout: int = 3600):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(BASE + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8")


def main() -> int:
    print(f"[1/3] Pulling {MODEL} from loopback Ollama")
    req = urllib.request.Request(
        BASE + "/api/pull",
        data=json.dumps({"name": MODEL, "stream": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=3600) as response:
            for raw in response:
                if not raw.strip():
                    continue
                event = json.loads(raw)
                if event.get("error"):
                    raise RuntimeError(event["error"])
                status = event.get("status")
                if status:
                    total = event.get("total")
                    completed = event.get("completed")
                    if isinstance(total, int) and total > 0 and isinstance(completed, int):
                        print(f"  {status}: {completed}/{total}")
                    else:
                        print(f"  {status}")
    except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"FAIL: model pull failed: {exc}", file=sys.stderr)
        return 1

    print("[2/3] Verifying exact model appears in /api/tags")
    try:
        tags = json.loads(request("/api/tags", timeout=30))
        models = tags.get("models", [])
        found = any(
            item.get("name") == MODEL or item.get("name", "").startswith(MODEL + ":")
            for item in models
        )
        if not found:
            raise RuntimeError(f"{MODEL} was not returned by /api/tags")
    except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"FAIL: model discovery failed: {exc}", file=sys.stderr)
        return 1

    print("[3/3] Running a real inference smoke test")
    try:
        result = json.loads(request(
            "/api/generate",
            {"model": MODEL, "prompt": PROMPT, "stream": False,
             "options": {"temperature": 0, "num_predict": 48}},
            timeout=600,
        ))
        output = (result.get("response") or "").strip()
        if not output:
            raise RuntimeError("empty generation")
        print(f"PASS: model={MODEL}; response_nonempty=true")
        print("NOTE: independent reasoning-quality review is a separate gate.")
        return 0
    except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"FAIL: live inference failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
