#!/usr/bin/env python3
"""Deterministic, offline noise/device compiler estimator. Never submits QPU jobs."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from collections import deque
from pathlib import Path
from typing import Any

SCHEMA = "heavenzfire.iqp.noise-device-compiler.v1"
CONTRACT = {"treewidth_lower_bound_min": 25, "cubic_density_min": 0.25,
            "nested_cubic_allowed": False, "delta": 0.15, "a": 0.498,
            "anticoncentration": 2.0, "mps_chi_threshold": 4096}
NOISE_MULTIPLIERS = (0.0, 0.25, 0.5, 1.0)
XEB_POINT_MIN_EXCLUSIVE = 0.01
XEB_CI95_LOWER_MIN_EXCLUSIVE = 0.01
MAX_ATTEMPTS, MAX_WALL_SECONDS, MAX_HOST_RAM_BYTES = 3, 3600, 34359738368

def canonical_json(value: Any) -> bytes:
    """Deterministic JSON subset: sorted keys, compact UTF-8, finite numbers only."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()

def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)

def validate_contract(candidate: dict[str, Any]) -> list[str]:
    failures = []
    n = candidate.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n < 30:
        failures.append("candidate size n must be an integer >= 30")
    tw = candidate.get("treewidth_lower_bound")
    if isinstance(tw, bool) or not isinstance(tw, int) or tw < 25:
        failures.append("treewidth lower-bound certificate must be an integer >= 25")
    elif isinstance(n, int) and not isinstance(n, bool) and tw > n - 1:
        failures.append("treewidth lower bound cannot exceed n-1")
    cert = candidate.get("treewidth_certificate")
    if not isinstance(cert, dict) or cert.get("verified_independently") is not True:
        failures.append("independent treewidth certificate verification is missing")
    try:
        density = _number(candidate.get("cubic_density"), "cubic_density")
        if density < 0.25:
            failures.append("cubic density must be >= 0.25")
    except ValueError as exc:
        failures.append(str(exc))
    if candidate.get("nested_cubic") is not False:
        failures.append("nested cubic structures are forbidden")
    for key, expected in (("delta", 0.15), ("a", 0.498), ("anticoncentration", 2.0)):
        try:
            actual = _number(candidate.get(key), key)
            if not math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-12):
                failures.append(f"{key} must equal frozen target {expected}")
        except ValueError as exc:
            failures.append(str(exc))
    chi = candidate.get("mps_chi_threshold")
    if isinstance(chi, bool) or not isinstance(chi, int) or chi != 4096:
        failures.append("MPS chi threshold must equal 4096")
    return failures

def _shortest_path(adjacency: dict[str, set[str]], start: str, goal: str) -> list[str]:
    queue, previous = deque([start]), {start: None}
    while queue:
        node = queue.popleft()
        if node == goal:
            path, cur = [], goal
            while cur is not None:
                path.append(cur); cur = previous[cur]
            return list(reversed(path))
        for nxt in sorted(adjacency[node]):
            if nxt not in previous:
                previous[nxt] = node; queue.append(nxt)
    raise ValueError(f"device coupling graph has no route from {start} to {goal}")

def compile_and_score(candidate: dict[str, Any], device: dict[str, Any],
                      noise_multiplier: float) -> dict[str, Any]:
    """Deterministic routed gate estimator; not backend-native transpilation."""
    qubits, coupling = device.get("qubits"), device.get("coupling_edges")
    if not isinstance(qubits, list) or not qubits or len(set(qubits)) != len(qubits):
        raise ValueError("device.qubits must be a nonempty unique list")
    if not isinstance(coupling, list):
        raise ValueError("device.coupling_edges must be a list")
    adjacency = {str(q): set() for q in qubits}
    for edge in coupling:
        if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in adjacency or edge[1] not in adjacency:
            raise ValueError("coupling edges must reference declared physical qubits")
        adjacency[edge[0]].add(edge[1]); adjacency[edge[1]].add(edge[0])
    logical = candidate.get("logical_qubit_map")
    n = candidate.get("n")
    if not isinstance(n, int) or isinstance(n, bool) or not isinstance(logical, dict) or len(logical) != n:
        raise ValueError("logical_qubit_map must map every logical qubit")
    if len(set(logical.values())) != len(logical) or any(q not in adjacency for q in logical.values()):
        raise ValueError("logical_qubit_map must be injective and use declared physical qubits")
    errors = device.get("gate_error", {})
    p1 = _number(errors.get("one_qubit"), "gate_error.one_qubit")
    p2 = _number(errors.get("two_qubit"), "gate_error.two_qubit")
    pr = _number(errors.get("readout"), "gate_error.readout")
    if any(x < 0 or x >= 1 for x in (p1, p2, pr)):
        raise ValueError("gate error probabilities must be in [0,1)")
    edges = candidate.get("edges")
    if not isinstance(edges, list):
        raise ValueError("candidate.edges must be a list")
    swaps, max_hops, hops = 0, 0, []
    for pair in edges:
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] not in logical or pair[1] not in logical:
            raise ValueError("logical edges must reference mapped logical vertices")
        path = _shortest_path(adjacency, logical[pair[0]], logical[pair[1]])
        distance = len(path) - 1
        swaps += max(0, distance - 1); max_hops = max(max_hops, distance); hops.append(distance)
    zz_gates = len(edges)
    two_gates = zz_gates + 3 * swaps
    depth_upper = two_gates
    one_gates = 2 * n + zz_gates
    scaled = noise_multiplier
    total_error = (one_gates * p1 + two_gates * p2 + n * pr) * scaled
    return {
        "logical_qubits": n, "logical_zz_edges": zz_gates,
        "native_zz_gates_estimate": zz_gates, "one_qubit_gates_estimate": one_gates,
        "two_qubit_gates_estimate_including_swaps": two_gates,
        "routing_swaps_estimate": swaps, "max_route_hops": max_hops,
        "two_qubit_depth_upper_bound": depth_upper, "route_hop_counts": hops,
        "noise_multiplier": scaled, "first_order_error_budget": total_error,
        "predicted_xeb_attenuation": math.exp(-total_error),
        "quality_gate_prediction": "NOT EVALUABLE: raw samples and independent oracle required",
        "estimator_only": True,
    }

def evaluate(candidate: dict[str, Any], device: dict[str, Any]) -> dict[str, Any]:
    failures = validate_contract(candidate)
    if failures:
        return {"schema": SCHEMA, "verdict": "FAIL", "failures": failures, "blockers": [],
                "candidate_sha256": sha256_json(candidate), "device_sha256": sha256_json(device)}
    if not device.get("calibration_timestamp_utc") or not device.get("calibration_snapshot_sha256"):
        return {"schema": SCHEMA, "verdict": "ABSTAIN", "failures": [],
                "blockers": ["timestamped backend calibration snapshot and SHA-256 are required"],
                "candidate_sha256": sha256_json(candidate), "device_sha256": sha256_json(device)}
    scenarios = [compile_and_score(candidate, device, x) for x in NOISE_MULTIPLIERS]
    return {
        "schema": SCHEMA, "verdict": "ABSTAIN", "failures": [],
        "blockers": [
            "compiler output is an estimator, not a backend-native transpiler artifact",
            "no raw device samples or independent XEB oracle; XEB point and 95% lower CI are NOT RUN",
            "no physical job, calibration capture, or provider execution performed",
            "MPS chi=4096 and independent tensor-network/Pauli-path receipts are required before density selection"
        ],
        "candidate_sha256": sha256_json(candidate), "device_sha256": sha256_json(device),
        "contract": CONTRACT, "noise_scenarios": scenarios,
        "primary_measured_calibration_scenario": scenarios[-1],
        "thresholds": {"xeb_point_min_exclusive": XEB_POINT_MIN_EXCLUSIVE,
                       "xeb_ci95_lower_min_exclusive": XEB_CI95_LOWER_MIN_EXCLUSIVE,
                       "max_attempts": MAX_ATTEMPTS, "wall_seconds": MAX_WALL_SECONDS,
                       "host_ram_bytes": MAX_HOST_RAM_BYTES},
        "density_sweet_spot": "NOT SELECTED: requires >=2 independent classical attack failures and measured-calibration XEB gate",
        "receipt_status": "NOT RUN",
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--device", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = evaluate(json.loads(args.candidate.read_text()), json.loads(args.device.read_text()))
    rendered = json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if args.out: args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return {"PASS": 0, "ABSTAIN": 3, "FAIL": 1}[result["verdict"]]

if __name__ == "__main__":
    raise SystemExit(main())
