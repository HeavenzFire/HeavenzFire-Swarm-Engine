#!/usr/bin/env python3
"""Run one Build-1 MPS approximation arm and emit a hash-sealed sample receipt."""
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

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_CHI = (64, 128, 256)
ALLOWED_ORDERINGS = ("natural", "reverse", "span_local_opt")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verifier = _load("iqp_mps_verifier", "independent-verifier.py")
adapter = _load("iqp_mps_adapter", "classical-attackers/spin-monomial-adapter.py")
core = _load("iqp_mps_core", "classical-attackers/mps-core.py")


def sha256(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def span_cost(order, gates):
    position = {logical: physical for physical, logical in enumerate(order)}
    return sum(max(position[q] for q in support) - min(position[q] for q in support)
               for support, _ in gates if len(support) > 1)


def optimized_order(n, gates):
    order = list(range(n))
    current_cost = span_cost(order, gates)
    while True:
        best_order, best_cost = order, current_cost
        for left in range(n - 1):
            for right in range(left + 1, n):
                candidate = order.copy()
                candidate[left], candidate[right] = candidate[right], candidate[left]
                cost = span_cost(candidate, gates)
                if cost < best_cost:
                    best_order, best_cost = candidate, cost
        if best_order == order:
            return order
        order, current_cost = best_order, best_cost


def select_order(n, gates, name):
    if name == "natural":
        return list(range(n))
    if name == "reverse":
        return list(reversed(range(n)))
    if name == "span_local_opt":
        return optimized_order(n, gates)
    raise ValueError("unknown MPS ordering")


def _cpu_seconds():
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_utime +
                 resource.getrusage(resource.RUSAGE_SELF).ru_stime)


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


def run_mps_arm(contract, chi, ordering, seed, sample_count):  # bounded dense-output MPS arm
    if not isinstance(contract, dict) or contract.get("family") != "iqp_quadratic":
        raise ValueError("MPS attacker requires a Build-1 quadratic contract")
    n = contract.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 20:
        raise ValueError("dense-output MPS attacker is capped at n<=20")
    if chi not in ALLOWED_CHI:
        raise ValueError(f"chi must be one of {ALLOWED_CHI}")
    if ordering not in ALLOWED_ORDERINGS:
        raise ValueError(f"ordering must be one of {ALLOWED_ORDERINGS}")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < (1 << 64):
        raise ValueError("seed must be an unsigned 64-bit integer")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or not 1 <= sample_count <= 1_000_000:
        raise ValueError("sample_count must be in [1,1000000]")

    started = time.perf_counter()
    cpu_started = _cpu_seconds()
    verifier.verify_contract(contract)
    converted = adapter.spin_to_monomial_terms(contract)
    gates = adapter.monomial_gates(contract)
    logical_order = select_order(n, gates, ordering)
    state, metrics = core.mps_statevector(
        n, gates, chi=chi, logical_order=logical_order, return_metrics=True
    )
    probabilities = np.asarray(state.real * state.real + state.imag * state.imag,
                               dtype=np.float64)
    normalization = float(np.sum(probabilities, dtype=np.float64))
    if abs(normalization - 1.0) > 5e-10:
        raise ArithmeticError(f"MPS output probabilities fail normalization: {normalization!r}")
    rng = np.random.Generator(np.random.PCG64(seed))
    indices = rng.choice(1 << n, size=sample_count, replace=True, p=probabilities)
    samples = [format(int(index), f"0{n}b") for index in indices]
    resources = _resource_snapshot(started, cpu_started)
    distribution_hash = sha256(probabilities.astype("<f8").tobytes(order="C"))
    sample_bytes = ("\n".join(samples) + "\n").encode("ascii")
    unsigned = {
        "schema": "heavenzfire.iqp-vortex-mps-sampler-receipt/1",
        "experiment_family": "iqp_quadratic",
        "sampler_kind": "mps_approximation",
        "sampler_algorithm": "adjacent-swap-mps-gate-sweep/1",
        "n": n,
        "bit_order": contract["bit_order"],
        "circuit_sha256": contract["circuit_sha256"],
        "chi": chi,
        "ordering": ordering,
        "logical_order": logical_order,
        "ordering_span_cost": span_cost(logical_order, gates),
        "monomial_gate_count": len(gates),
        "global_phase_k": converted["global_phase_k"],
        "probability_count": 1 << n,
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
        "mps_metrics": {
            "max_bond": metrics["max_bond"],
            "swap_count": metrics["swap_count"],
            "truncation_count": metrics["truncation_count"],
            "raw_discarded_squared_weight_sum_hex": metrics["raw_discarded_squared_weight_sum"].hex(),
            "relative_discarded_weight_sum_hex": metrics["relative_discarded_weight_sum"].hex(),
            "max_relative_discarded_weight_hex": metrics["max_relative_discarded_weight"].hex(),
            "norm_before_normalization_hex": metrics["norm_before_normalization"].hex(),
            "pre_normalization_norm_deviation_hex": metrics["pre_normalization_norm_deviation"].hex()
        },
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--chi", required=True, type=int, choices=ALLOWED_CHI)
    parser.add_argument("--ordering", required=True, choices=ALLOWED_ORDERINGS)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--samples", required=True, type=int)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    contract = verifier.strict_json_loads(Path(args.contract).read_bytes())
    receipt = run_mps_arm(contract, args.chi, args.ordering, args.seed, args.samples)
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    print(json.dumps({"sampler_kind": receipt["sampler_kind"], "chi": args.chi,
                      "ordering": args.ordering, "sample_count": args.samples,
                      "receipt_sha256": receipt["receipt_sha256"],
                      "pre_norm_deviation_hex": receipt["mps_metrics"]["pre_normalization_norm_deviation_hex"]},
                     sort_keys=True))


if __name__ == "__main__":
    main()
