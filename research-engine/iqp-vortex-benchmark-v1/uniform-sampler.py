#!/usr/bin/env python3
"""Uniform bitstring baseline sampler with a hash-sealed distribution receipt."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
def _load_verifier():
    spec = importlib.util.spec_from_file_location("iqp_uniform_verifier", ROOT / "independent-verifier.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

verifier = _load_verifier()


def sha256(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _cpu_seconds():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return float(usage.ru_utime + usage.ru_stime)


def _resource_snapshot(started, cpu_started):
    usage = resource.getrusage(resource.RUSAGE_SELF)
    host_memory = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                host_memory = int(line.split()[1]) * 1024
                break
    except (OSError, ValueError, IndexError):
        pass
    cpu_model = None
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "wall_seconds_hex": float(time.perf_counter() - started).hex(),
        "cpu_seconds_hex": (_cpu_seconds() - cpu_started).hex(),
        "peak_host_ram_bytes": int(usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)),
        "host_memory_bytes": host_memory,
        "cpu_model": cpu_model or platform.processor() or None,
        "cpu_threads": os.cpu_count(),
        "accelerator_count": 0,
        "runner_os": os.environ.get("RUNNER_OS", platform.system()),
        "runner_arch": os.environ.get("RUNNER_ARCH", platform.machine()),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "energy_joules": None,
        "energy_unavailable_reason": "No validated physical energy meter is exposed by this GitHub Actions runner."
    }


def run_uniform(contract, seed, sample_count):
    if not isinstance(contract, dict) or contract.get("family") != "iqp_quadratic":
        raise ValueError("uniform baseline requires a Build-1 quadratic contract")
    n = contract.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 20:
        raise ValueError("uniform baseline is capped at n<=20 for this exact-reference comparison")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < (1 << 64):
        raise ValueError("seed must be an unsigned 64-bit integer")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or not 1 <= sample_count <= 1_000_000:
        raise ValueError("sample_count must be in [1,1000000]")
    started = time.perf_counter()
    cpu_started = _cpu_seconds()
    verifier.verify_contract(contract)
    count = 1 << n
    probabilities = np.full(count, 1.0 / count, dtype=np.float64)
    normalization = float(np.sum(probabilities, dtype=np.float64))
    rng = np.random.Generator(np.random.PCG64(seed))
    indices = rng.choice(count, size=sample_count, replace=True, p=probabilities)
    samples = [format(int(index), f"0{n}b") for index in indices]
    resources = _resource_snapshot(started, cpu_started)
    distribution_hash = sha256(probabilities.astype("<f8").tobytes(order="C"))
    sample_bytes = ("\n".join(samples) + "\n").encode("ascii")
    unsigned = {
        "schema": "heavenzfire.iqp-vortex-uniform-sampler-receipt/1",
        "experiment_family": "iqp_quadratic",
        "sampler_kind": "uniform_baseline",
        "sampler_algorithm": "uniform-index-pcg64/1",
        "n": n,
        "bit_order": contract["bit_order"],
        "circuit_sha256": contract["circuit_sha256"],
        "probability_count": count,
        "probability_dtype": "little-endian-float64",
        "probability_vector_sha256": distribution_hash,
        "sampling_distribution_sha256": distribution_hash,
        "normalization_observed_hex": normalization.hex(),
        "rng_algorithm": "numpy.random.PCG64",
        "seed_u64": seed,
        "sample_count": sample_count,
        "sample_encoding": "ASCII binary strings, exactly n bits, one per line",
        "samples_sha256": sha256(sample_bytes),
        "samples": samples,
        "resource_ledger": {
            **resources,
            "requested_samples": sample_count,
            "emitted_samples": sample_count,
            "retained_samples": sample_count,
            "rejected_samples": 0,
            "attempts": 1
        }
    }
    canonical = verifier.canonical(unsigned)
    return {**unsigned, "receipt_sha256": sha256(canonical),
            "receipt_canonical_bytes": len(canonical)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--contract", required=True)
    p.add_argument("--seed", required=True, type=int)
    p.add_argument("--samples", required=True, type=int)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    contract = verifier.strict_json_loads(Path(args.contract).read_bytes())
    receipt = run_uniform(contract, args.seed, args.samples)
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    print(json.dumps({"sampler_kind": receipt["sampler_kind"],
                      "sample_count": receipt["sample_count"],
                      "receipt_sha256": receipt["receipt_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
