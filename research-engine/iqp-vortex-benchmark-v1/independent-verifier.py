#!/usr/bin/env python3
"""Independent Build-1 contract regeneration and receipt writer; no generator imports."""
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
VERIFY_VERSION = "hf-iqp-independent-regenerator/1.0.2"
SAFE_INT = 9007199254740991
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


def verify_bundle(bundle):
    if not isinstance(bundle, dict) or bundle.get("schema") != "heavenzfire.iqp-vortex-build1-bundle/1":
        raise ValueError("unknown bundle schema")
    circuits = bundle.get("circuits")
    if not isinstance(circuits, list) or [c.get("n") for c in circuits] != SIZES:
        raise ValueError("bundle must contain all nine frozen sizes in order")
    rows, discrepancies = [], []
    for circuit in circuits:
        try:
            verify_contract(circuit)
            raw = canonical(circuit)
            rows.append({
                "n": circuit["n"],
                "canonical_bytes": len(raw),
                "canonical_bytes_sha256": digest(raw),
                "circuit_sha256": circuit["circuit_sha256"],
                "edge_count": len(circuit["edges"]),
                "byte_identical": True
            })
        except Exception as exc:
            discrepancies.append({"n": circuit.get("n"), "reason": str(exc)})
    return rows, discrepancies


def execute_required_tests():
    command = [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"]
    try:
        result = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, check=False)
    except OSError as exc:
        return {"status": "NOT_RUN", "return_code": None, "test_count": None,
                "command": command, "output_sha256": None, "reason": str(exc)}
    output = result.stdout + "\n" + result.stderr
    match = re.search(r"Ran (\d+) tests?", output)
    count = int(match.group(1)) if match else None
    status = "PASS" if result.returncode == 0 and count is not None else "FAIL"
    return {"status": status, "return_code": result.returncode, "test_count": count,
            "command": command, "output_sha256": digest(output.encode("utf-8")),
            "reason": None if status == "PASS" else "Test process failed or unittest summary was missing."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    test_execution = execute_required_tests()
    bundle = json.loads(Path(args.contract).read_text(encoding="utf-8"))
    rows, discrepancies = verify_bundle(bundle)
    all_identical = len(rows) == len(SIZES) and not discrepancies
    verdict = ("PASS" if all_identical and test_execution["status"] == "PASS"
               else "FAIL" if discrepancies or test_execution["status"] == "FAIL"
               else "ABSTAIN")
    receipt = {
        "schema": "heavenzfire.iqp-vortex-generator-verification-receipt/1",
        "experiment_family": "iqp_quadratic",
        "build_scope": "Build 1 deterministic contract generation only",
        "seed": SEED,
        "sizes": SIZES,
        "generator_version": "hf-iqp-vortex-generator/1.0.1",
        "independent_verifier_version": VERIFY_VERSION,
        "test_execution": test_execution,
        "per_size": rows,
        "byte_identical_for_every_size": all_identical,
        "discrepancies": discrepancies,
        "verdict": verdict,
        "verdict_reason": (
            "Independent regeneration is byte-identical for all nine frozen sizes and the verifier-executed test suite passed."
            if verdict == "PASS" else
            "A deterministic contract, hash, or required test check failed." if verdict == "FAIL" else
            "Required test execution was unavailable; no PASS is permitted."
        )
    }
    Path(args.receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                  encoding="utf-8")
    print(json.dumps({"verdict": verdict, "sizes_verified": len(rows),
                      "test_status": test_execution["status"],
                      "test_count": test_execution["test_count"],
                      "discrepancies": discrepancies}, sort_keys=True))
    if verdict != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
