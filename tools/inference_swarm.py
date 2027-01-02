"""Free own inference swarm: Gemma/Qwen/Llama via loopback Ollama only.
Receipts include provider-reported token timings for measured throughput tuning.
No paid fallback, no API keys. Transport remains injectable for deterministic tests.
"""
import argparse, hashlib, json, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from urllib.parse import urlparse

@dataclass(frozen=True)
class Engine:
    name: str
    model: str
    priority: int
    endpoint: str = "http://127.0.0.1:11434"
    num_predict: int = 16

def default_engines():
    return [
        Engine("gemma", os.environ.get("SWARM_GEMMA_MODEL", "gemma3"), 1),
        Engine("qwen", os.environ.get("SWARM_QWEN_MODEL", "qwen3"), 2),
        Engine("llama", os.environ.get("SWARM_LLAMA_MODEL", "llama3.1"), 3),
    ]

def ollama_transport(engine, prompt):
    u = urlparse(engine.endpoint)
    if u.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(f"non-loopback endpoint refused: {engine.endpoint}")
    body = json.dumps({
        "model": engine.model,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": engine.num_predict, "temperature": 0},
    }).encode()
    req = urllib.request.Request(
        engine.endpoint.rstrip("/") + "/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.loads(response.read())

class Swarm:
    def __init__(self, engines=None, transport=None):
        self.engines = sorted(engines or default_engines(), key=lambda e: e.priority)
        self.transport = transport or ollama_transport
        self.stats = {
            e.name: {"ok": 0, "fail": 0, "chars": 0, "latency_s": 0.0,
                     "eval_count": 0, "eval_duration_ns": 0}
            for e in self.engines
        }
        self._lock = threading.Lock()

    def route(self, shard=0):
        return self.engines[shard % len(self.engines)]

    def infer(self, prompt, shard=0, config=None):
        engine = config or self.route(shard)
        started = time.perf_counter()
        try:
            raw = self.transport(engine, prompt)
            # Ollama's non-streaming /api/generate response is a mapping.
            # Accept strings only for injected test transports.
            if isinstance(raw, str):
                output, metadata = raw, {}
            else:
                output, metadata = raw.get("response", ""), raw
            if not isinstance(output, str) or not output.strip():
                raise ValueError("empty response")
            wall_s = time.perf_counter() - started
            eval_count = int(metadata.get("eval_count", 0) or 0)
            eval_ns = int(metadata.get("eval_duration", 0) or 0)
            prompt_count = int(metadata.get("prompt_eval_count", 0) or 0)
            prompt_ns = int(metadata.get("prompt_eval_duration", 0) or 0)
            total_ns = int(metadata.get("total_duration", 0) or 0)
            receipt = {
                "engine": engine.name, "model": engine.model, "shard": shard,
                "workers_config": None, "num_predict": engine.num_predict,
                "ok": True, "wall_latency_s": round(wall_s, 6),
                "chars": len(output), "eval_count": eval_count,
                "eval_duration_ns": eval_ns,
                "generation_tokens_per_s": round(eval_count / (eval_ns / 1e9), 4) if eval_ns else None,
                "prompt_eval_count": prompt_count, "prompt_eval_duration_ns": prompt_ns,
                "total_duration_ns": total_ns,
                "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
                "output": output,
            }
            with self._lock:
                stats = self.stats[engine.name]
                stats["ok"] += 1
                stats["chars"] += len(output)
                stats["latency_s"] += wall_s
                stats["eval_count"] += eval_count
                stats["eval_duration_ns"] += eval_ns
            return receipt
        except Exception as exc:
            with self._lock:
                self.stats[engine.name]["fail"] += 1
            return {
                "engine": engine.name, "model": engine.model, "shard": shard,
                "num_predict": engine.num_predict, "ok": False,
                "wall_latency_s": round(time.perf_counter() - started, 6),
                "error": str(exc),
            }

    def parallel_shards(self, prompts, max_workers=4, config=None):
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(self.infer, prompt, i, config)
                for i, prompt in enumerate(prompts)
            ]
            return sorted((future.result() for future in as_completed(futures)),
                          key=lambda receipt: receipt["shard"])

def summarize(receipts, workers, num_predict):
    ok = [r for r in receipts if r["ok"]]
    elapsed = max((r["wall_latency_s"] for r in receipts), default=0.0)
    # Wall time for the complete batch is measured by the caller and supplied
    # separately; this fallback is intentionally not used as aggregate RPS.
    return {
        "workers": workers, "num_predict": num_predict,
        "receipts": len(receipts), "ok": len(ok), "failed": len(receipts) - len(ok),
        "chars": sum(r["chars"] for r in ok),
        "eval_tokens": sum(r["eval_count"] for r in ok),
        "generation_tokens_per_s": round(
            sum(r["eval_count"] for r in ok) /
            (sum(r["eval_duration_ns"] for r in ok) / 1e9), 4
        ) if sum(r["eval_duration_ns"] for r in ok) else None,
        "mean_request_wall_s": round(
            sum(r["wall_latency_s"] for r in ok) / len(ok), 6
        ) if ok else None,
        "max_request_wall_s": round(elapsed, 6) if receipts else None,
    }

def selftest_100():
    fake = lambda engine, prompt: f"{engine.name}:{prompt} verified"
    swarm = Swarm(transport=fake)
    receipts = swarm.parallel_shards([f"seed-{i}" for i in range(100)])
    assert len(receipts) == 100 and all(r["ok"] for r in receipts)
    counts = {name: stats["ok"] for name, stats in swarm.stats.items()}
    assert counts == {"gemma": 34, "qwen": 33, "llama": 33}, counts
    print("INFERENCE_SWARM_100_GATE", json.dumps({
        "receipts": 100, "engines": counts, "paid_usd": 0
    }, sort_keys=True))
    return 0

def _run_batch(engines, prompts, workers):
    swarm = Swarm(engines=engines)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(swarm.infer, prompt, i, engines[i % len(engines)])
            for i, prompt in enumerate(prompts)
        ]
        receipts = sorted((future.result() for future in as_completed(futures)),
                          key=lambda receipt: receipt["shard"])
    return swarm, receipts, time.perf_counter() - started

def _live(engine_name, count, workers, num_predict, out_path):
    engines = [e for e in default_engines() if not engine_name or e.name == engine_name]
    if not engines:
        raise ValueError(f"unknown engine: {engine_name}")
    configured = [replace(e, num_predict=num_predict) for e in engines]
    prompts = [f"swarm-seed-{i}: reply with one short verified token." for i in range(count)]
    swarm, receipts, elapsed = _run_batch(configured, prompts, workers)
    for receipt in receipts:
        receipt["workers_config"] = workers
        receipt["batch_elapsed_s"] = round(elapsed, 6)
        receipt["receipts_per_s"] = round(len(receipts) / elapsed, 6) if elapsed else 0
    if out_path:
        with open(out_path, "w", encoding="utf-8") as output_file:
            for receipt in receipts:
                output_file.write(json.dumps(receipt, sort_keys=True) + "\n")
    summary = summarize(receipts, workers, num_predict)
    summary.update({
        "mode": "live", "engine": engines[0].name if len(engines) == 1 else "mixed",
        "models": {e.name: e.model for e in configured},
        "elapsed_s": round(elapsed, 6),
        "receipts_per_s": round(len(receipts) / elapsed, 6) if elapsed else 0,
        "aggregate_generation_tokens_per_s": round(
            sum(r["eval_count"] for r in receipts if r["ok"]) / elapsed, 4
        ) if elapsed else 0,
        "paid_usd": 0,
    })
    print("LIVE_INFERENCE_GATE", json.dumps(summary, sort_keys=True))
    if summary["ok"] != count:
        raise RuntimeError(f"live inference failed: {summary}")
    return summary

def _benchmark_sweep(engine_name, count, out_path):
    # Keep the sweep bounded and below the workflow's Ollama parallelism cap.
    worker_values = (1, 2, 4)
    predict_values = (8, 16, 32)
    all_receipts, summaries = [], []
    for workers in worker_values:
        for num_predict in predict_values:
            configured = [
                replace(e, num_predict=num_predict)
                for e in default_engines() if e.name == engine_name
            ]
            if not configured:
                raise ValueError(f"unknown engine: {engine_name}")
            prompts = [
                f"Write approximately {num_predict} tokens explaining why reproducible "
                f"benchmarks matter. Keep the response coherent. Sample {i}."
                for i in range(count)
            ]
            swarm, receipts, elapsed = _run_batch(configured, prompts, workers)
            summary = summarize(receipts, workers, num_predict)
            summary.update({
                "mode": "live", "engine": engine_name,
                "model": configured[0].model, "elapsed_s": round(elapsed, 6),
                "receipts_per_s": round(len(receipts) / elapsed, 6) if elapsed else 0,
                "aggregate_generation_tokens_per_s": round(
                    sum(r["eval_count"] for r in receipts if r["ok"]) / elapsed, 4
                ) if elapsed else 0,
                "paid_usd": 0,
            })
            summaries.append(summary)
            for receipt in receipts:
                receipt["workers_config"] = workers
                receipt["batch_elapsed_s"] = round(elapsed, 6)
                receipt["receipts_per_s"] = round(count / elapsed, 6) if elapsed else 0
                receipt["benchmark_sweep"] = True
            all_receipts.extend(receipts)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as output_file:
            for receipt in all_receipts:
                output_file.write(json.dumps(receipt, sort_keys=True) + "\n")
    valid = [s for s in summaries if s["failed"] == 0]
    best = max(valid, key=lambda s: s["aggregate_generation_tokens_per_s"], default=None)
    print("THROUGHPUT_SWEEP", json.dumps({
        "engine": engine_name, "configurations": len(summaries),
        "requests_per_configuration": count,
        "best_by_aggregate_generation_tokens_per_s": best,
        "results": summaries, "paid_usd": 0,
    }, sort_keys=True))
    if len(valid) != len(summaries):
        raise RuntimeError("one or more throughput sweep configurations failed")
    return summaries

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--benchmark-sweep", action="store_true")
    parser.add_argument("--engine", choices=["gemma", "qwen", "llama"])
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--num-predict", type=int, default=16)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.count < 1 or args.workers < 1 or args.num_predict < 1:
        parser.error("--count, --workers, and --num-predict must be positive")
    if args.benchmark_sweep:
        if not args.engine:
            parser.error("--benchmark-sweep requires --engine")
        _benchmark_sweep(args.engine, args.count, args.out)
    elif args.live:
        _live(args.engine, args.count, args.workers, args.num_predict, args.out)
    else:
        selftest_100()
