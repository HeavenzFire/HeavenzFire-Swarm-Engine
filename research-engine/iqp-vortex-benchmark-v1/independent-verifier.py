#!/usr/bin/env python3
"""Independent Build-1 contract regeneration, test execution, and receipt writer; no generator imports."""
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
VERIFY_VERSION = "hf-iqp-independent-regenerator/1.1.0"
TEST_COMMAND = [
    sys.executable, "-m", "unittest", "discover",
    "-s", "research-engine/iqp-vortex-benchmark-v1/tests", "-v"
]


def canonical(value):
    def walk(x):
        if isinstance(x, float):
            raise ValueError("floating-point value forbidden")
        if isinstance(x, str) and unicodedata.normalize("NFC", x) != x:
            raise ValueError("non-NFC string")
        if isinstance(x, dict):
            for key, val in x.items():
                if not isinstance(key, str):
                    raise ValueError("non-string key")
                walk(key)
                walk(val)
        elif isinstance(x, list):
            for val in x:
                walk(val)
        elif x is not None and not isinstance(x, (str, int, bool)):
            raise ValueError("unsupported JSON type")
    walk(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def phase_for(seed, tag, a, b=None):
    text = f"HF-IQPV1|SEED|{seed}|{tag}|{a}"
    if b is not None:
        text += f"|{b}"
    first = hashlib.sha256(text.encode("utf-8")).digest()[:8]
    return int.from_bytes(first, byteorder="big") % 9


def regenerate(size):
    if size not in SIZES:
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
        x, y = start + 6, start + 7
        paired.add((x, y))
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


def verify_contract(contract):
    if not isinstance(contract, dict):
        raise ValueError("contract must be an object")
    if contract.get("family") != "iqp_quadratic":
        raise ValueError("Build-1 verifier rejects non-quadratic family")
    forbidden = {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract)
    if forbidden:
        raise ValueError("Build-1 verifier rejects Build-2 fields: " + ",".join(sorted(forbidden)))
    n = contract.get("n")
    expected = regenerate(n)
    if canonical(contract) != canonical(expected):
        raise ValueError(f"independent regeneration mismatch at n={n}")
    unhashed = copy.deepcopy(contract)
    claimed = unhashed.pop("circuit_sha256", None)
    if claimed != digest(canonical(unhashed)):
        raise ValueError(f"circuit hash mismatch at n={n}")
    return True


def verify_bundle(bundle):
    if bundle.get("schema") != "heavenzfire.iqp-vortex-build1-bundle/1":
        raise ValueError("unknown bundle schema")
    circuits = bundle.get("circuits")
    if not isinstance(circuits, list) or [c.get("n") for c in circuits] != SIZES:
        raise ValueError("bundle must contain all nine frozen sizes in order")
    rows = []
    discrepancies = []
    for circuit in circuits:
        try:
            verify_contract(circuit)
            raw = canonical(circuit)
            rows.append({
                "n": circuit["n"],
                "vertex_labels": circuit["vertex_labels"],
                "edge_classes": circuit["edge_classes"],
                "edges": circuit["edges"],
                "one_body_phase_k": circuit["one_body_phase_k"],
                "two_body_phase_k": circuit["two_body_phase_k"],
                "edge_count": len(circuit["edges"]),
                "canonical_bytes_sha256": digest(raw),
                "canonical_byte_length": len(raw),
                "circuit_sha256": circuit["circuit_sha256"],
                "byte_identical": True
            })
        except Exception as exc:
            discrepancies.append({"n": circuit.get("n"), "reason": str(exc)})
    return rows, discrepancies


def parse_test_result(returncode, output):
    match = re.search(r"Ran (\d+) tests? in ", output)
    count = int(match.group(1)) if match else None
    if count is None or count < 1:
        status = "ABSTAIN"
    elif returncode != 0:
        status = "FAIL"
    elif re.search(r"(?m)^OK$", output):
        status = "PASS"
    else:
        status = "ABSTAIN"
    return {
        "status": status,
        "exit_code": returncode,
        "test_count": count,
        "output_sha256": digest(output.encode("utf-8"))
    }


def execute_test_suite(repo_root):
    try:
        result = subprocess.run(
            TEST_COMMAND, cwd=repo_root, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=False
        )
    except OSError as exc:
        return {
            "status": "NOT_RUN",
            "command": TEST_COMMAND,
            "exit_code": None,
            "test_count": None,
            "output_sha256": None,
            "error": f"{type(exc).__name__}: {exc}"
        }
    output = result.stdout + result.stderr
    evidence = parse_test_result(result.returncode, output)
    evidence["command"] = TEST_COMMAND
    return evidence


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--contract", required=True)
    p.add_argument("--receipt", required=True)
    args = p.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    bundle_path = Path(args.contract)
    if not bundle_path.is_absolute():
        bundle_path = repo_root / bundle_path
    bundle_bytes = bundle_path.read_bytes()
    bundle = json.loads(bundle_bytes.decode("utf-8"))
    rows, discrepancies = verify_bundle(bundle)
    all_identical = len(rows) == len(SIZES) and not discrepancies
    tests = execute_test_suite(repo_root)
    if discrepancies or tests["status"] == "FAIL":
        verdict = "FAIL"
    elif all_identical and tests["status"] == "PASS":
        verdict = "PASS"
    else:
        verdict = "ABSTAIN"
    receipt = {
        "schema": "heavenzfire.iqp-vortex-generator-verification-receipt/1",
        "experiment_family": "iqp_quadratic",
        "build_scope": "Build 1 deterministic contract generation only",
        "seed": SEED,
        "sizes": SIZES,
        "generator_version": "hf-iqp-vortex-generator/1.0.0",
        "independent_verifier_version": VERIFY_VERSION,
        "contract_bundle": {
            "file": bundle_path.name,
            "byte_length": len(bundle_bytes),
            "sha256": digest(bundle_bytes)
        },
        "test_execution": tests,
        "per_size": rows,
        "byte_identical_for_every_size": all_identical,
        "discrepancies": discrepancies,
        "verdict": verdict,
        "verdict_reason": (
            "Independent regeneration is byte-identical for all nine frozen sizes and the verifier executed the test suite successfully."
            if verdict == "PASS" else
            "A deterministic contract mismatch or an executed test failure was found."
            if verdict == "FAIL" else
            "Required independent regeneration or directly executed test evidence is incomplete."
        )
    }
    receipt_path = Path(args.receipt)
    if not receipt_path.is_absolute():
        receipt_path = repo_root / receipt_path
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    print(json.dumps({
        "verdict": verdict,
        "sizes_verified": len(rows),
        "tests": tests["status"],
        "test_count": tests["test_count"],
        "discrepancies": discrepancies
    }, sort_keys=True))
    if verdict != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
