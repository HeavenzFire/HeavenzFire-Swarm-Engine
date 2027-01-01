#!/usr/bin/env python3
"""Independent Build-1 quadratic contract regeneration and receipt writer; no generator imports."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

SEED = "HEAVENZFIRE-IQP-VORTEX-BENCHMARK-V1-20261231"
SIZES = [4, 6, 8, 10, 12, 20, 30, 40, 50]
LABELS = [1, 2, 4, 8, 7, 5, 3, 6]
MATERIAL_LABELS = {1, 2, 4, 8, 7, 5}
CONTROLS = ["vortex", "uniform_topology", "structured_graph"]
VERIFY_VERSION = "hf-iqp-independent-regenerator/1.1.0"
SAFE_INT = 9007199254740991
ROOT = Path(__file__).resolve().parent
TEST_DIR = ROOT / "tests"
FULL_TEST_PATTERN = "test_*.py"
GENERATOR_TEST_PATTERN = "test_deterministic_generation.py"
INDEPENDENT_TEST_PATTERN = "test_independent_verifier.py"
MIN_FULL_TESTS = 23
MIN_GENERATOR_TESTS = 15
MIN_INDEPENDENT_TESTS = 5
ROOT = Path(__file__).resolve().parent


def canonical(value):
    """Independent RFC 8785 implementation for safe-integer/NFC contract JSON."""
    def visit(x):
        if isinstance(x, float):
            raise ValueError("floating-point value forbidden")
        if isinstance(x, str):
            if unicodedata.normalize("NFC", x) != x:
                raise ValueError("non-NFC string")
            if any(0xD800 <= ord(ch) <= 0xDFFF for ch in x):
                raise ValueError("unpaired surrogate")
            return x
        if isinstance(x, dict):
            if any(not isinstance(k, str) for k in x):
                raise ValueError("non-string key")
            result = {}
            for key in sorted(x.keys(), key=lambda item: item.encode("utf-16-be")):
                visit(key)
                result[key] = visit(x[key])
            return result
        if isinstance(x, list):
            return [visit(item) for item in x]
        if isinstance(x, int) and not isinstance(x, bool):
            if abs(x) > SAFE_INT:
                raise ValueError("integer outside IEEE-754 safe range")
            return x
        if x is None or isinstance(x, bool):
            return x
        raise ValueError("unsupported JSON type")
    normalized = visit(value)
    return json.dumps(normalized, ensure_ascii=False, sort_keys=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError(f"non-JSON numeric constant: {value}")


def _reject_json_float(value):
    raise ValueError(f"floating-point JSON value forbidden: {value}")


def strict_json_loads(raw):
    """Reject ambiguous or out-of-schema JSON before canonical verification."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="strict")
    if raw.startswith("\ufeff"):
        raise ValueError("UTF-8 BOM is forbidden")
    return json.loads(raw, object_pairs_hook=_reject_duplicate_keys,
                      parse_constant=_reject_json_constant,
                      parse_float=_reject_json_float)


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def phase_for(seed, tag, a, b=None):
    text = f"HF-IQPV1|SEED|{seed}|{tag}|{a}"
    if b is not None:
        text += f"|{b}"
    first = hashlib.sha256(text.encode("utf-8")).digest()[:8]
    return int.from_bytes(first, byteorder="big") % 9


def regenerate(size):
    if isinstance(size, bool) or size not in SIZES:
        raise ValueError("unsupported frozen size")
    vertex_labels = [LABELS[i % 8] for i in range(size)]
    active = [i for i, label in enumerate(vertex_labels) if label in MATERIAL_LABELS]
    cycle = set()
    for i in range(len(active)):
        x, y = active[i], active[(i + 1) % len(active)]
        if x != y:
            cycle.add((x, y) if x < y else (y, x))
    paired = set()
    for start in range(0, size - (size % 8), 8):
        paired.add((start + 6, start + 7))
    edge_list = sorted(cycle | paired)
    cycle_list = sorted(cycle)
    pair_list = sorted(paired)
    contract = {
        "angle_encoding": {"denominator": 9, "meaning": "theta=2*pi*phase_k/9 modulo 2*pi"},
        "bit_order": "qubit_0_most_significant; exactly_n_bits",
        "edge_classes": {
            "material_cycle": [list(e) for e in cycle_list],
            "oscillation_pairs": [list(e) for e in pair_list]
        },
        "edges": [list(e) for e in edge_list],
        "family": "iqp_quadratic",
        "generator_algorithm": "HF-IQPV1 deterministic SHA256 domain-separated coefficient expansion; vortex residue word topology",
        "material_cycle": [1, 2, 4, 8, 7, 5],
        "n": size,
        "one_body_phase_k": [
            {"index": i, "phase_k": phase_for(SEED, "ONE", i)} for i in range(size)
        ],
        "oscillation_cycle": [3, 6],
        "residue_word": LABELS,
        "schema": "heavenzfire.iqp-quadratic-circuit/1",
        "seed": SEED,
        "two_body_phase_k": [
            {"edge": [i, j], "phase_k": phase_for(SEED, "TWO", i, j)} for i, j in edge_list
        ],
        "version": "iqp-vortex-quadratic-v1",
        "vertex_labels": vertex_labels
    }
    contract["circuit_sha256"] = digest(canonical(contract))
    return contract


def control_edges(size, control):
    base = regenerate(size)
    target = len(base["edges"])
    if control == "vortex":
        return [tuple(e) for e in base["edges"]]
    if control == "uniform_topology":
        candidates = []
        for left in range(size):
            for right in range(left + 1, size):
                preimage = f"HF-IQPV1|RANDOM-EDGE|{SEED}|{left}|{right}".encode("utf-8")
                candidates.append((hashlib.sha256(preimage).digest(), left, right))
        candidates.sort(key=lambda row: (row[0], row[1], row[2]))
        return sorted((left, right) for _, left, right in candidates[:target])
    if control == "structured_graph":
        ranked, seen = [], set()
        for distance in (1, 2):
            for origin in range(size):
                endpoint = (origin + distance) % size
                if endpoint == origin:
                    continue
                edge = tuple(sorted((origin, endpoint)))
                if edge in seen:
                    continue
                seen.add(edge)
                ranked.append((distance, origin, edge[0], edge[1]))
        ranked.sort()
        return sorted((left, right) for _, _, left, right in ranked[:target])
    raise ValueError("unknown control")


def control_graph_properties(size, edges):
    graph = [set() for _ in range(size)]
    for left, right in edges:
        graph[left].add(right)
        graph[right].add(left)
    degrees = [len(neighbors) for neighbors in graph]
    histogram = []
    for degree in sorted(set(degrees)):
        histogram.append({"degree": degree, "vertex_count": sum(d == degree for d in degrees)})
    remaining = set(range(size))
    components = 0
    while remaining:
        components += 1
        root = min(remaining)
        remaining.remove(root)
        stack = [root]
        while stack:
            current = stack.pop()
            found = graph[current] & remaining
            remaining.difference_update(found)
            stack.extend(found)
    adjacency = {vertex: set(neighbors) for vertex, neighbors in enumerate(graph)}
    width = 0
    while adjacency:
        ranked = []
        for vertex, neighbors in adjacency.items():
            ordered = sorted(neighbors)
            fill = sum(1 for i, a in enumerate(ordered) for b in ordered[i + 1:]
                       if b not in adjacency[a])
            ranked.append((fill, len(neighbors), vertex))
        _, _, selected = min(ranked)
        neighbors = sorted(adjacency[selected])
        width = max(width, len(neighbors))
        for i, left in enumerate(neighbors):
            for right in neighbors[i + 1:]:
                adjacency[left].add(right)
                adjacency[right].add(left)
        for neighbor in neighbors:
            adjacency[neighbor].discard(selected)
        del adjacency[selected]
    return {
        "connected_components": components,
        "degree_histogram": histogram,
        "degree_sequence": degrees,
        "edge_count": len(edges),
        "treewidth_estimate": {
            "algorithm": "deterministic_min_fill_upper_bound/1",
            "upper_bound": width
        }
    }


def regenerate_control(size, control):
    if size not in SIZES or control not in CONTROLS:
        raise ValueError("unsupported control circuit")
    base = regenerate(size)
    base.pop("circuit_sha256")
    edges = control_edges(size, control)
    if control == "vortex":
        material = base["edge_classes"]["material_cycle"]
        oscillation = base["edge_classes"]["oscillation_pairs"]
        classes = {"control_edges": [], "material_cycle": material,
                   "oscillation_pairs": oscillation}
        algorithm = "frozen vortex topology from SPEC section 2"
    elif control == "uniform_topology":
        classes = {"control_edges": [list(e) for e in edges],
                   "material_cycle": [], "oscillation_pairs": []}
        algorithm = "SHA256 digest-ranked complete-graph edge selection; digest ties lexicographic"
    else:
        classes = {"control_edges": [list(e) for e in edges],
                   "material_cycle": [], "oscillation_pairs": []}
        algorithm = "distance-1-then-2 undirected circulant candidates; ordered by distance,origin,edge"
    base.update({
        "control": control,
        "control_algorithm": algorithm,
        "edge_classes": classes,
        "edges": [list(e) for e in edges],
        "graph_properties": control_graph_properties(size, edges),
        "schema": "heavenzfire.iqp-quadratic-control-circuit/1",
        "two_body_phase_k": [
            {"edge": [left, right], "phase_k": phase_for(SEED, "TWO", left, right)}
            for left, right in edges
        ],
        "version": "iqp-vortex-quadratic-control-v1"
    })
    base["circuit_sha256"] = digest(canonical(base))
    return base


def verify_contract(contract):
    if not isinstance(contract, dict):
        raise ValueError("contract must be an object")
    if contract.get("family") != "iqp_quadratic":
        raise ValueError("Build-1 verifier rejects non-quadratic family")
    forbidden = {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract)
    if forbidden:
        raise ValueError("Build-1 verifier rejects Build-2 fields: " + ",".join(sorted(forbidden)))
    expected = regenerate(contract.get("n"))
    if canonical(contract) != canonical(expected):
        raise ValueError(f"independent regeneration mismatch at n={contract.get('n')}")
    unsigned = copy.deepcopy(contract)
    claimed = unsigned.pop("circuit_sha256", None)
    if claimed != digest(canonical(unsigned)):
        raise ValueError(f"circuit hash mismatch at n={contract.get('n')}")
    return True


def verify_control_contract(contract):
    if not isinstance(contract, dict) or contract.get("family") != "iqp_quadratic":
        raise ValueError("control contract family mismatch")
    forbidden = {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract)
    if forbidden:
        raise ValueError("Build-1 control verifier rejects Build-2 fields")
    expected = regenerate_control(contract.get("n"), contract.get("control"))
    if canonical(contract) != canonical(expected):
        raise ValueError("independent control regeneration mismatch")
    return True


def verify_bundle(bundle):
    if not isinstance(bundle, dict) or bundle.get("schema") != "heavenzfire.iqp-vortex-build1-bundle/1":
        raise ValueError("unknown bundle schema")
    circuits = bundle.get("circuits")
    if not isinstance(circuits, list) or len(circuits) != len(SIZES):
        raise ValueError("bundle must contain exactly nine frozen sizes")
    rows, discrepancies, observed_sizes = [], [], []
    for index, circuit in enumerate(circuits):
        if not isinstance(circuit, dict):
            discrepancies.append({"index": index, "n": None, "reason": "circuit must be an object"})
            continue
        observed_sizes.append(circuit.get("n"))
        try:
            verify_contract(circuit)
            raw = canonical(circuit)
            rows.append({"n": circuit["n"], "canonical_bytes": len(raw),
                         "canonical_bytes_sha256": digest(raw),
                         "circuit_sha256": circuit["circuit_sha256"],
                         "edge_count": len(circuit["edges"]), "byte_identical": True})
        except Exception as exc:
            discrepancies.append({"n": circuit.get("n"), "reason": str(exc)})
    if observed_sizes != SIZES:
        discrepancies.append({"n": None, "reason": "bundle sizes/order differ from frozen nine-size sequence"})
    return rows, discrepancies


def verify_control_bundle(bundle):
    if not isinstance(bundle, dict) or bundle.get("schema") != "heavenzfire.iqp-vortex-build1-controls/1":
        raise ValueError("unknown controls bundle schema")
    circuits = bundle.get("circuits")
    expected_keys = [(n, control) for n in SIZES for control in CONTROLS]
    if not isinstance(circuits, list) or len(circuits) != len(expected_keys):
        raise ValueError("control bundle must contain exactly 27 circuits")
    rows, discrepancies, observed_keys = [], [], []
    for index, circuit in enumerate(circuits):
        if not isinstance(circuit, dict):
            discrepancies.append({"index": index, "n": None, "control": None,
                                  "reason": "control circuit must be an object"})
            continue
        observed_keys.append((circuit.get("n"), circuit.get("control")))
        try:
            verify_control_contract(circuit)
            raw = canonical(circuit)
            rows.append({"n": circuit["n"], "control": circuit["control"],
                         "canonical_bytes": len(raw), "canonical_bytes_sha256": digest(raw),
                         "circuit_sha256": circuit["circuit_sha256"],
                         "edge_count": len(circuit["edges"]),
                         "graph_properties": circuit["graph_properties"],
                         "byte_identical": True})
        except Exception as exc:
            discrepancies.append({"n": circuit.get("n"), "control": circuit.get("control"),
                                  "reason": str(exc)})
    if observed_keys != expected_keys:
        discrepancies.append({"n": None, "control": None,
                              "reason": "control bundle sizes/order differ from frozen 27-entry sequence"})
    return rows, discrepancies


def execute_test_suite(pattern, minimum_count):
    test_files = list(TEST_DIR.glob(pattern)) if TEST_DIR.is_dir() else []
    if not test_files:
        return {"status": "NOT_RUN", "return_code": None, "test_count": None,
                "command": None, "output_sha256": None,
                "reason": f"required test files unavailable for pattern: {pattern}"}
    command = [sys.executable, "-m", "unittest", "discover", "-s", str(TEST_DIR),
               "-p", pattern, "-v"]
    try:
        result = subprocess.run(command, cwd=str(ROOT), capture_output=True,
                                text=True, check=False)
    except OSError as exc:
        return {"status": "NOT_RUN", "return_code": None, "test_count": None,
                "command": command, "output_sha256": None, "reason": str(exc)}
    output = result.stdout + "\n" + result.stderr
    match = re.search(r"Ran (\d+) tests?", output)
    count = int(match.group(1)) if match else None
    if count is None or count < minimum_count:
        status = "NOT_RUN"
        reason = f"required test count not met: expected at least {minimum_count}, observed {count}"
    elif result.returncode != 0:
        status, reason = "FAIL", "required test process returned nonzero"
    else:
        status, reason = "PASS", None
    return {"status": status, "return_code": result.returncode, "test_count": count,
            "minimum_required": minimum_count, "command": command,
            "output_sha256": digest(output.encode("utf-8")), "reason": reason}


def execute_required_tests():
    return {
        "full_suite": execute_test_suite(FULL_TEST_PATTERN, MIN_FULL_TESTS),
        "generator_contract_suite": execute_test_suite(GENERATOR_TEST_PATTERN, MIN_GENERATOR_TESTS),
        "independent_verifier_suite": execute_test_suite(INDEPENDENT_TEST_PATTERN, MIN_INDEPENDENT_TESTS)
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--controls", required=True)
    parser.add_argument("--controls-receipt", required=True)
    args = parser.parse_args()

    tests = execute_required_tests()
    try:
        bundle = strict_json_loads(Path(args.contract).read_bytes())
        rows, discrepancies = verify_bundle(bundle)
    except Exception as exc:
        rows, discrepancies = [], [{"n": None, "reason": f"contract input invalid: {exc}"}]
    try:
        controls_bundle = strict_json_loads(Path(args.controls).read_bytes())
        control_rows, control_discrepancies = verify_control_bundle(controls_bundle)
    except Exception as exc:
        control_rows, control_discrepancies = [], [{"n": None, "control": None,
                                                     "reason": f"control input invalid: {exc}"}]

    all_identical = len(rows) == len(SIZES) and not discrepancies
    controls_identical = len(control_rows) == len(SIZES) * len(CONTROLS) and not control_discrepancies
    tests_pass = all(item["status"] == "PASS" for item in tests.values())
    tests_fail = any(item["status"] == "FAIL" for item in tests.values())
    all_verified = all_identical and controls_identical
    verdict = ("PASS" if all_verified and tests_pass else
               "FAIL" if discrepancies or control_discrepancies or tests_fail else "ABSTAIN")

    receipt = {
        "schema": "heavenzfire.iqp-vortex-generator-verification-receipt/1",
        "experiment_family": "iqp_quadratic",
        "build_scope": "Build 1 deterministic vortex and topology-control contract generation",
        "seed": SEED, "sizes": SIZES, "controls": CONTROLS,
        "generator_version": "hf-iqp-vortex-generator/1.1.0",
        "independent_verifier_version": VERIFY_VERSION,
        "test_execution": tests["full_suite"],
        "generator_contract_test_execution": tests["generator_contract_suite"],
        "independent_verifier_test_execution": tests["independent_verifier_suite"],
        "per_size": rows, "byte_identical_for_every_size": all_identical,
        "control_circuits": control_rows,
        "byte_identical_for_every_control_variant": controls_identical,
        "discrepancies": discrepancies + control_discrepancies,
        "verdict": verdict,
        "verdict_reason": (
            "Independent regeneration is byte-identical for all nine vortex and 27 control contracts; all required test suites passed."
            if verdict == "PASS" else
            "A deterministic contract, hash, control, or required test check failed." if verdict == "FAIL" else
            "A required test suite was unavailable or incomplete; no PASS is permitted."
        )
    }
    Path(args.receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                  encoding="utf-8")

    control_verdict = ("PASS" if controls_identical and tests_pass else
                       "FAIL" if control_discrepancies or tests_fail else "ABSTAIN")
    control_receipt = {
        "schema": "heavenzfire.iqp-vortex-control-verification-receipt/1",
        "seed": SEED, "sizes": SIZES, "controls": CONTROLS,
        "per_control": control_rows,
        "byte_identical_for_every_control_variant": controls_identical,
        "discrepancies": control_discrepancies,
        "test_execution": tests,
        "verdict": control_verdict
    }
    Path(args.controls_receipt).write_text(json.dumps(control_receipt, indent=2, sort_keys=True) + "\n",
                                           encoding="utf-8")
    print(json.dumps({"verdict": verdict, "sizes_verified": len(rows),
                      "controls_verified": len(control_rows),
                      "test_statuses": {key: value["status"] for key, value in tests.items()},
                      "test_counts": {key: value["test_count"] for key, value in tests.items()},
                      "discrepancies": discrepancies + control_discrepancies}, sort_keys=True))
    if verdict != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
