"""Free own inference swarm: Gemma/Qwen/Llama via loopback Ollama only.
No paid fallback, no API keys, fail closed. Routing by registry priority.
Transport injectable for 100-gate tests; default urllib to 127.0.0.1:11434.
Live receipts may be appended to the shared hash-chained quota ledger.
"""
import argparse
import hashlib
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urlparse

from quota_ledger import append_swarm_receipt, load_checkpoint, verify_ledger, write_checkpoint


@dataclass(frozen=True)
class Engine:
    name: str
    model: str
    priority: int
    endpoint: str = "http://127.0.0.1:11434"


def default_engines():
    return [
        Engine("gemma", os.environ.get("SWARM_GEMMA_MODEL", "gemma3"), 1),
        Engine("qwen", os.environ.get("SWARM_QWEN_MODEL", "qwen3"), 2),
        Engine("llama", os.environ.get("SWARM_LLAMA_MODEL", "llama3.1"), 3),
    ]


def ollama_transport(engine, prompt, timeout=120):
    u = urlparse(engine.endpoint)
    if u.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(f"non-loopback endpoint refused: {engine.endpoint}")
    body = json.dumps({"model": engine.model, "prompt": prompt, "stream": False,
                       "options": {"num_predict": 16, "temperature": 0}}).encode()
    req = urllib.request.Request(engine.endpoint.rstrip("/") + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())["response"]


class Swarm:
    def __init__(self, engines=None, transport=None):
        self.engines = sorted(engines or default_engines(), key=lambda engine: engine.priority)
        self.transport = transport or ollama_transport
        self.stats = {engine.name: {"ok": 0, "fail": 0, "chars": 0, "latency_s": 0.0}
                      for engine in self.engines}
        self._lock = threading.Lock()

    def route(self, shard=0):
        return self.engines[shard % len(self.engines)]

    def infer(self, prompt, shard=0):
        engine = self.route(shard)
        started = time.time()
        try:
            output = self.transport(engine, prompt)
            if not output or not output.strip():
                raise ValueError("empty response")
            elapsed = time.time() - started
            with self._lock:
                stats = self.stats[engine.name]
                stats["ok"] += 1
                stats["chars"] += len(output)
                stats["latency_s"] += elapsed
            return {"engine": engine.name, "model": engine.model, "shard": shard, "ok": True,
                    "latency_s": round(elapsed, 4), "chars": len(output),
                    "chars_per_s": round(len(output) / elapsed, 2) if elapsed else 0,
                    "output_sha256": hashlib.sha256(output.encode()).hexdigest(), "output": output}
        except Exception as exc:
            with self._lock:
                self.stats[engine.name]["fail"] += 1
            return {"engine": engine.name, "model": engine.model, "shard": shard,
                    "ok": False, "error": str(exc)}

    def receipts(self):
        """Return deterministic per-engine counters for diagnostics and tests."""
        return {name: {"n": stats["ok"] + stats["fail"], **stats}
                for name, stats in self.stats.items()}

    def parallel_shards(self, prompts, max_workers=4):
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(self.infer, prompt, index)
                       for index, prompt in enumerate(prompts)]
            return sorted((future.result() for future in as_completed(futures)),
                          key=lambda receipt: receipt["shard"])


def selftest_100():
    fake = lambda engine, prompt: f"{engine.name}:{prompt} verified"
    swarm = Swarm(transport=fake)
    receipts = swarm.parallel_shards([f"seed-{index}" for index in range(100)])
    assert len(receipts) == 100 and all(receipt["ok"] for receipt in receipts)
    counts = {name: stats["ok"] for name, stats in swarm.stats.items()}
    assert counts == {"gemma": 34, "qwen": 33, "llama": 33}, counts
    print("INFERENCE_SWARM_100_GATE", json.dumps(
        {"receipts": 100, "engines": counts, "paid_usd": 0}))
    return 0


def _live(engine_name, count, workers, out_path, ledger_path=None,
          checkpoint_path=None, resume=False, transport=None):
    engines = [engine for engine in default_engines()
               if not engine_name or engine.name == engine_name]
    assert engines, f"unknown engine: {engine_name}"
    swarm = Swarm(engines=engines, transport=transport)
    prompts = [f"swarm-seed-{index}: reply with one short verified token."
               for index in range(count)]
    completed = set()
    latest = {}
    if resume:
        if not ledger_path or not checkpoint_path:
            raise ValueError("--resume requires --ledger-path and --checkpoint-path")
        checkpoint = load_checkpoint(checkpoint_path, ledger_path)
        state = checkpoint.get("state", {})
        if state.get("mode") != "live_inference" or state.get("engine") != engine_name:
            raise ValueError("checkpoint does not match this inference lane")
        if state.get("count") != count:
            raise ValueError("checkpoint count does not match requested shard count")
        verified = verify_ledger(ledger_path)
        for event in verified["records"]:
            if event.get("event_type") == "swarm_receipt" and event.get("engine") == engine_name:
                latest[event["shard"]] = event
        completed = {shard for shard, receipt in latest.items() if receipt.get("ok")}
    pending = [index for index in range(count) if index not in completed]
    started = time.time()
    if ledger_path and checkpoint_path:
        write_checkpoint(checkpoint_path, ledger_path, {
            "mode": "live_inference", "engine": engine_name, "count": count,
            "completed_shards": sorted(completed), "pending_shards": pending,
        })
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(swarm.infer, prompts[index], index): index
                   for index in pending}
        for future in as_completed(futures):
            receipt = future.result()
            latest[receipt["shard"]] = receipt
            if ledger_path:
                append_swarm_receipt(ledger_path, receipt)
            if receipt["ok"]:
                completed.add(receipt["shard"])
            if ledger_path and checkpoint_path:
                write_checkpoint(checkpoint_path, ledger_path, {
                    "mode": "live_inference", "engine": engine_name, "count": count,
                    "completed_shards": sorted(completed),
                    "pending_shards": [i for i in range(count) if i not in completed],
                })
    elapsed = time.time() - started
    receipts = [latest[index] for index in sorted(latest)]
    if out_path:
        with open(out_path, "w", encoding="utf-8") as stream:
            for receipt in receipts:
                stream.write(json.dumps(receipt) + "\n")
    summary = {"mode": "live", "receipts": len(receipts),
               "ok": sum(bool(receipt.get("ok")) for receipt in receipts),
               "engines": {engine.name: sum(1 for receipt in receipts
                                            if receipt.get("engine") == engine.name
                                            and receipt.get("ok"))
                           for engine in engines},
               "models": {engine.name: engine.model for engine in engines},
               "workers": workers, "elapsed_s": round(elapsed, 3),
               "receipts_per_s": round(len(pending) / elapsed, 4) if elapsed else 0,
               "chars": sum(receipt.get("chars", 0) for receipt in receipts),
               "paid_usd": 0, "ledger_path": ledger_path,
               "resumed": resume, "pending_shards": [i for i in range(count) if i not in completed]}
    print("LIVE_INFERENCE_GATE", json.dumps(summary, sort_keys=True))
    assert summary["ok"] == count, summary
    return summary

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--engine", choices=["gemma", "qwen", "llama"])
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out")
    parser.add_argument("--ledger-path")
    parser.add_argument("--checkpoint-path")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.live:
        if args.checkpoint_path and not args.ledger_path:
            parser.error("--checkpoint-path requires --ledger-path")
        _live(args.engine, args.count, args.workers, args.out,
              args.ledger_path, args.checkpoint_path, args.resume)
    else:
        selftest_100()
