"""Fail-closed health probes for configured inference lanes.

Only an explicit, fresh, successful probe is healthy. Missing configuration,
timeouts, malformed responses, stale timestamps, and model mismatches fail closed.
The built-in Ollama probe is loopback-only and never falls back to a paid API.
"""
from __future__ import annotations

import json
import time
from typing import Callable, Mapping
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


def _result(lane: str, healthy: bool, reason: str, checked_at: float,
            latency_ms: float | None = None, models: list[str] | None = None) -> dict:
    value = {
        "lane": lane,
        "healthy": bool(healthy),
        "status": "healthy" if healthy else "unhealthy",
        "reason": reason,
        "checked_at": checked_at,
    }
    if latency_ms is not None:
        value["latency_ms"] = round(latency_ms, 3)
    if models is not None:
        value["models"] = sorted(models)
    return value


def evaluate_probe(lane: str, response: object, *, now: float | None = None,
                   max_age_seconds: float = 30.0) -> dict:
    """Validate an adapter probe result; unknown or stale evidence is unhealthy."""
    current = time.time() if now is None else now
    if not isinstance(response, Mapping):
        return _result(lane, False, "probe response is not an object", current)
    checked_at = response.get("checked_at")
    if isinstance(checked_at, bool) or not isinstance(checked_at, (int, float)):
        return _result(lane, False, "missing or invalid checked_at", current)
    age = current - float(checked_at)
    if age < 0:
        return _result(lane, False, "probe timestamp is in the future", current)
    if age > max_age_seconds:
        return _result(lane, False, "probe result is stale", current)
    if response.get("ok") is not True:
        return _result(lane, False, str(response.get("reason") or "probe did not explicitly pass"),
                       float(checked_at))
    return _result(lane, True, "explicit fresh probe passed", float(checked_at))


def probe_ollama(lane: str, endpoint: str, *, expected_model: str | None = None,
                 timeout_seconds: float = 2.0, opener: Callable = urlopen,
                 clock: Callable[[], float] = time.time) -> dict:
    """Probe Ollama /api/tags; refuse non-loopback endpoints and malformed replies."""
    checked_at = clock()
    started = checked_at
    try:
        parsed = urlparse(endpoint)
        if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            return _result(lane, False, "non-loopback or non-http endpoint refused", checked_at)
        url = endpoint.rstrip("/") + "/api/tags"
        request = Request(url, headers={"Accept": "application/json"})
        with opener(request, timeout=timeout_seconds) as response:
            if getattr(response, "status", None) != 200:
                return _result(lane, False, "health endpoint returned non-200 status", checked_at)
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
            return _result(lane, False, "malformed Ollama model inventory", checked_at)
        models = [item.get("name") for item in payload["models"]
                  if isinstance(item, dict) and isinstance(item.get("name"), str)]
        if not models:
            return _result(lane, False, "no models reported by Ollama", checked_at, models=[])
        if expected_model and expected_model not in models:
            return _result(lane, False, "expected model is not available", checked_at, models=models)
        return _result(lane, True, "Ollama responded and model inventory validated",
                       checked_at, (clock() - started) * 1000, models)
    except (TimeoutError, URLError):
        return _result(lane, False, "health probe timed out or connection failed", checked_at)
    except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return _result(lane, False, "health probe failed or returned invalid JSON", checked_at)


def probe_configured_lanes(config: Mapping[str, Mapping], *,
                           probe: Callable = probe_ollama) -> dict[str, dict]:
    """Probe each configured lane; absent/invalid configuration is unhealthy."""
    results = {}
    for lane, settings in config.items():
        if not isinstance(settings, Mapping) or not isinstance(settings.get("endpoint"), str):
            results[lane] = _result(lane, False, "missing endpoint configuration", time.time())
            continue
        results[lane] = probe(lane, settings["endpoint"],
                              expected_model=settings.get("model"))
    return results


def healthy_lane_names(results: Mapping[str, Mapping]) -> set[str]:
    """Return only lanes with an explicit boolean healthy=True result."""
    return {name for name, result in results.items()
            if isinstance(result, Mapping) and result.get("healthy") is True}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Fail-closed loopback Ollama lane health")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--model")
    args = parser.parse_args()
    report = probe_ollama("ollama", args.endpoint, expected_model=args.model)
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report["healthy"] else 1)
