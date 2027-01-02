"""Legitimate API clients for GPT, Gemini and Perplexity.

Keys are read only from the process environment. Missing keys disable a lane.
No account rotation, quota bypass, implicit retries or secret-bearing receipts.
Transport is injectable so tests never make network calls.
"""
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from datetime import timezone


PROVIDERS = {
    "gpt": {
        "key_env": "OPENAI_API_KEY",
        "url": "https://api.openai.com/v1/chat/completions",
        "model_env": "OPENAI_MODEL",
        "default_model": "gpt-4.1-mini",
    },
    "gemini": {
        "key_env": "GEMINI_API_KEY",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-2.5-flash",
    },
    "perplexity": {
        "key_env": "PERPLEXITY_API_KEY",
        "url": "https://api.perplexity.ai/chat/completions",
        "model_env": "PERPLEXITY_MODEL",
        "default_model": "sonar",
    },
}


class ProviderError(RuntimeError):
    pass


class ProviderRateLimited(ProviderError):
    def __init__(self, retry_after):
        super().__init__("provider rate limited (HTTP 429)")
        self.retry_after = retry_after


class ProviderHTTPError(ProviderError):
    pass


@dataclass
class ProviderClient:
    name: str
    api_key: str
    model: str
    transport: object
    timeout: float = 30.0

    def complete(self, prompt):
        if not self.api_key:
            raise ProviderError(f"{self.name} API key is not configured")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        spec = PROVIDERS[self.name]
        if self.name == "gemini":
            url = spec["url"].format(model=self.model)
            headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}
            body = {"contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0}}
        else:
            url = spec["url"]
            headers = {"Content-Type": "application/json",
                       "Authorization": "Bearer " + self.api_key}
            body = {"model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0}
        return self.transport(self.name, url, headers, body, self.timeout)


def urllib_transport(provider, url, headers, body, timeout):
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ProviderRateLimited(_retry_after(exc.headers.get("Retry-After"))) from None
        # Never include response bodies or request headers: they may contain secrets.
        raise ProviderHTTPError(f"{provider} returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProviderHTTPError(f"{provider} transport failed: {type(exc).__name__}") from None
    return _extract_text(provider, data)


def _extract_text(provider, data):
    try:
        if provider == "gemini":
            text = "".join(p.get("text", "") for p in
                           data["candidates"][0]["content"]["parts"])
        else:
            text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ProviderHTTPError(f"{provider} returned an invalid response shape") from None
    if not isinstance(text, str) or not text.strip():
        raise ProviderHTTPError(f"{provider} returned empty content")
    return text


def _retry_after(value, now=None):
    now = time.time() if now is None else now
    if value:
        try:
            return max(1.0, float(value))
        except (TypeError, ValueError):
            try:
                dt = parsedate_to_datetime(value)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(1.0, dt.timestamp() - now)
            except (TypeError, ValueError, OverflowError):
                pass
    return 60.0


def clients_from_env(environ=None, transport=None):
    """Return configured clients only; absent/blank keys leave lanes disabled."""
    env = os.environ if environ is None else environ
    transport = transport or urllib_transport
    clients = {}
    for name, spec in PROVIDERS.items():
        key = env.get(spec["key_env"], "").strip()
        if key:
            clients[name] = ProviderClient(
                name=name, api_key=key,
                model=env.get(spec["model_env"], spec["default_model"]).strip()
                     or spec["default_model"],
                transport=transport)
    return clients


def dispatch_with_router(router, task, prompt, clients, now=None):
    """Try eligible configured providers in route order; 429 opens a lane circuit."""
    now = time.time() if now is None else now
    from quota_router import ROUTES\n    order = ROUTES.get(task.kind, ["swarm"])
    errors = []
    for name in order:
        lane = router.lanes.get(name)
        client = clients.get(name)
        if lane is None or client is None or not lane.can_accept(task, now):
            continue
        before = lane.remaining
        try:
            output = client.complete(prompt)
        except ProviderRateLimited as exc:
            lane.mark_exhausted(now + exc.retry_after)
            errors.append(name + ":429")
            router._log(task, name, "circuit_break", before, before,
                        "HTTP 429; circuit open until reset")
            continue
        except ProviderError as exc:
            errors.append(name + ":error")
            router._log(task, name, "provider_error", before, before,
                        str(exc))
            continue
        lane.quota_used += task.est_cost
        router._log(task, name, "dispatch" if name == order[0] else "reroute",
                    before, lane.remaining,
                    "provider API success" if name == order[0] else "alternate provider API success")
        return {"ok": True, "provider": name, "model": client.model,
                "text": output, "errors": errors}
    router._log(task, None, "defer", None, None,
                "no configured eligible provider; " + ",".join(errors))
    return {"ok": False, "provider": None, "text": None, "errors": errors,
            "reason": "no configured eligible provider or all lanes unavailable"}
