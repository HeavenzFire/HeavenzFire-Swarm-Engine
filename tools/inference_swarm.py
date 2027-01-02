"""Free own inference swarm: Gemma/Qwen/Llama via loopback Ollama only.
No paid fallback, no API keys, fail closed. Routing by registry priority.
Transport injectable for 100-gate tests; default urllib to 127.0.0.1:11434.
Receipts: model, shard, latency_s, chars, chars_per_s, output_sha256, ok.
Live mode (--live) runs real loopback inference and writes JSONL receipts.
"""
import argparse, hashlib, json, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urlparse

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

@dataclass(frozen=True)
class Engine:
    name: str
    model: str
    priority: int
    endpoint: str = "http://127.0.0.1:11434"

    def __post_init__(self):
        parsed = urlparse(self.endpoint)
        if (parsed.scheme != "http" or parsed.hostname not in LOOPBACK_HOSTS
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            raise ValueError("Ollama endpoint must be an unauthenticated loopback HTTP URL")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("invalid Ollama endpoint port") from exc
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("invalid Ollama endpoint port")

def default_engines():
    return [
        Engine("gemma", os.environ.get("SWARM_GEMMA_MODEL", "gemma3"), 1),
        Engine("qwen", os.environ.get("SWARM_QWEN_MODEL", "qwen3"), 2),
        Engine("llama", os.environ.get("SWARM_LLAMA_MODEL", "llama3.1"), 3),
    ]

def ollama_transport(engine, prompt, timeout=120):
    body = json.dumps({"model": engine.model, "prompt": prompt, "stream": False,
                       "options": {"num_predict": 16, "temperature": 0}}).encode()
    req = urllib.request.Request(engine.endpoint.rstrip("/") + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["response"]

class Swarm:
    def __init__(self, engines=None, transport=None):
        self.engines = sorted(default_engines() if engines is None else engines, key=lambda e: e.priority)
        if not self.engines:
            raise ValueError("at least one inference engine is required")
        self.transport = transport or ollama_transport
        self.stats = {e.name: {"ok": 0, "fail": 0, "chars": 0, "latency_s": 0.0} for e in self.engines}
        self._lock = threading.Lock()
    def route(self, shard=0):
        return self.engines[shard % len(self.engines)]
    def infer(self, prompt, shard=0):
        e = self.route(shard); t = time.time()
        try:
            out = self.transport(e, prompt)
            if not out or not out.strip(): raise ValueError("empty response")
            dt = time.time() - t
            with self._lock:
                s = self.stats[e.name]; s["ok"] += 1; s["chars"] += len(out); s["latency_s"] += dt
            return {"engine": e.name, "model": e.model, "shard": shard, "ok": True,
                    "latency_s": round(dt, 4), "chars": len(out),
                    "chars_per_s": round(len(out) / dt, 2) if dt else 0,
                    "output_sha256": hashlib.sha256(out.encode()).hexdigest(), "output": out}
        except Exception as ex:
            with self._lock: self.stats[e.name]["fail"] += 1
            return {"engine": e.name, "model": e.model, "shard": shard, "ok": False, "error": str(ex)}
    def receipts(self):
        return {n: {"n": s["ok"], "ok": s["ok"], "fail": s["fail"],
                    "chars": s["chars"], "latency_s": round(s["latency_s"], 4)}
                for n, s in self.stats.items()}
    def parallel_shards(self, prompts, max_workers=4):
        if not isinstance(max_workers, int) or not 1 <= max_workers <= 64:
            raise ValueError("max_workers must be an integer from 1 to 64")
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futs = [ex.submit(self.infer, p, i) for i, p in enumerate(prompts)]
            return sorted((f.result() for f in as_completed(futs)), key=lambda r: r["shard"])

def selftest_100():
    fake = lambda e, p: f"{e.name}:{p} verified"
    sw = Swarm(transport=fake)
    receipts = sw.parallel_shards([f"seed-{i}" for i in range(100)])
    assert len(receipts) == 100 and all(r["ok"] for r in receipts)
    counts = {n: s["ok"] for n, s in sw.stats.items()}
    assert counts == {"gemma": 34, "qwen": 33, "llama": 33}, counts
    print("INFERENCE_SWARM_100_GATE", json.dumps({"receipts": 100, "engines": counts, "paid_usd": 0}))

def _live(engine_name, count, workers, out_path):
    if not isinstance(count, int) or not 1 <= count <= 10000:
        raise ValueError("count must be an integer from 1 to 10000")
    engines = [e for e in default_engines() if not engine_name or e.name == engine_name]
    if not engines:
        raise ValueError(f"unknown engine: {engine_name}")
    sw = Swarm(engines=engines)
    prompts = [f"swarm-seed-{i}: reply with one short verified token." for i in range(count)]
    t = time.time(); receipts = sw.parallel_shards(prompts, max_workers=workers); dt = time.time() - t
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            for r in receipts: f.write(json.dumps(r) + "\n")
    summary = {"mode": "live", "receipts": len(receipts), "ok": sum(r["ok"] for r in receipts),
               "engines": {n: s["ok"] for n, s in sw.stats.items()},
               "models": {e.name: e.model for e in engines}, "workers": workers,
               "elapsed_s": round(dt, 3), "receipts_per_s": round(len(receipts) / dt, 4) if dt else 0,
               "chars": sum(r.get("chars", 0) for r in receipts), "paid_usd": 0}
    print("LIVE_INFERENCE_GATE", json.dumps(summary, sort_keys=True))
    assert summary["ok"] == count, summary

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--engine", choices=["gemma", "qwen", "llama"])
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out")
    a = ap.parse_args()
    _live(a.engine, a.count, a.workers, a.out) if a.live else selftest_100()
