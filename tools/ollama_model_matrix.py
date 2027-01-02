#!/usr/bin/env python3
"""Small local Ollama model matrix with reproducible cache/pull measurements.

Defaults are plan-only. Use --measure to query /api/tags and pull missing
models from the configured local Ollama service. No cloud or paid fallback.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

DEFAULT_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")


@dataclass(frozen=True)
class ModelSpec:
    key: str
    tag: str
    num_ctx: int
    num_predict: int
    temperature: float
    keep_alive: str
    workers: int = 1


MATRIX = (
    ModelSpec("gemma", "gemma3:1b", 2048, 64, 0.0, "5m"),
    ModelSpec("qwen", "qwen2.5:0.5b", 2048, 64, 0.0, "5m"),
    ModelSpec("llama", "llama3.2:1b", 2048, 64, 0.0, "5m"),
)


def local_base(host: str) -> str:
    parsed = urlparse(host)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Ollama host must be plain HTTP on loopback; remote/cloud endpoints are refused")
    return host.rstrip("/")


def request_json(base: str, path: str, payload: dict[str, Any] | None = None,
                 timeout: int = 30) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(base + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def installed_models(base: str) -> dict[str, dict[str, Any]]:
    data = request_json(base, "/api/tags")
    return {item.get("name", ""): item for item in data.get("models", [])
            if isinstance(item, dict) and item.get("name")}


def pull_model(base: str, spec: ModelSpec, timeout: int = 3600) -> dict[str, Any]:
    req = urllib.request.Request(
        base + "/api/pull",
        data=json.dumps({"name": spec.tag, "stream": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    started = time.monotonic()
    statuses: list[str] = []
    with urllib.request.urlopen(req, timeout=timeout) as response:
        for raw in response:
            if not raw.strip():
                continue
            event = json.loads(raw.decode("utf-8"))
            if event.get("error"):
                raise RuntimeError(f"pull failed for {spec.tag}: {event['error']}")
            status = event.get("status")
            if status and (not statuses or statuses[-1] != status):
                statuses.append(status)
    return {"pull_seconds": round(time.monotonic() - started, 4), "pull_statuses": statuses}


def plan() -> list[dict[str, Any]]:
    return [{"key": spec.key, **asdict(spec), "options": {
        "num_ctx": spec.num_ctx, "num_predict": spec.num_predict,
        "temperature": spec.temperature,
    }} for spec in MATRIX]


def measure(host: str, pull_missing: bool = True) -> list[dict[str, Any]]:
    base = local_base(host)
    before = installed_models(base)
    results = []
    for spec in MATRIX:
        cached = spec.tag in before
        result: dict[str, Any] = {
            "key": spec.key, "model": spec.tag, "cache_hit": cached,
            "cache_size_bytes": before.get(spec.tag, {}).get("size"),
            "digest_before": before.get(spec.tag, {}).get("digest"),
            "pull_seconds": 0.0 if cached else None,
            "pull_statuses": [],
            "tuning": {"num_ctx": spec.num_ctx, "num_predict": spec.num_predict,
                       "temperature": spec.temperature, "keep_alive": spec.keep_alive,
                       "workers": spec.workers},
        }
        if not cached:
            if not pull_missing:
                result["status"] = "missing"
                results.append(result)
                continue
            result.update(pull_model(base, spec))
            after = installed_models(base)
            found = after.get(spec.tag)
            if not found:
                raise RuntimeError(f"{spec.tag} pull completed but tag is absent from /api/tags")
            result["cache_size_bytes"] = found.get("size")
            result["digest_after"] = found.get("digest")
            result["status"] = "pulled"
            before = after
        else:
            result["digest_after"] = result["digest_before"]
            result["status"] = "cached"
        results.append(result)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="print matrix without contacting Ollama (default)")
    parser.add_argument("--measure", action="store_true", help="measure local cache and pull times")
    parser.add_argument("--no-pull", action="store_true", help="report missing tags without pulling")
    parser.add_argument("--host", default=DEFAULT_HOST)
    args = parser.parse_args()
    if args.measure:
        payload = {"mode": "local-ollama-measurement", "host": local_base(args.host),
                   "models": measure(args.host, pull_missing=not args.no_pull),
                   "paid_usd": 0, "cloud_fallback": False}
    else:
        payload = {"mode": "plan-only", "models": plan(), "network_calls": 0,
                   "paid_usd": 0, "cloud_fallback": False}
    print("OLLAMA_MODEL_MATRIX " + json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
