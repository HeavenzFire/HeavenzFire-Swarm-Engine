#!/usr/bin/env python3
"""Emit honest NOT RUN / NOT APPLICABLE attacker states for cubic candidate contracts."""
from __future__ import annotations
import argparse, hashlib, itertools, json, math, os, unicodedata
from pathlib import Path

VERSION = "hf-iqp-cubic-attacker-screen/1.0.0"
PROTOCOL_COMMIT = "60565bb52c2324d353e1629b2fdaa3a610215b86"
CANDIDATE_BASE = "2bfc9da5cbf0648450a8230437dd01856a6d48e0"
CHI_MAX = 4096
WALL_CAP_SECONDS = 3600
HOST_RAM_CAP_BYTES = 32 * 1024**3
SAMPLE_TARGET = 10000
MAX_ATTEMPTS = 9
REQUIRED_ARMS = ("stabilizer", "low_rank_mps", "pauli_path", "spoofing")

def canonical_bytes(value):
    def check(v):
        if isinstance(v, float): raise TypeError("floating-point values forbidden in canonical receipt")
        if isinstance(v, str):
            if unicodedata.normalize("NFC", v) != v or any(0xD800 <= ord(c) <= 0xDFFF for c in v):
                raise ValueError("receipt strings must be NFC Unicode scalar values")
        elif isinstance(v, dict):
            for k, x in v.items():
                if not isinstance(k, str): raise TypeError("receipt keys must be strings")
                check(k); check(x)
        elif isinstance(v, list):
            for x in v: check(x)
        elif isinstance(v, int) and not isinstance(v, bool):
            if abs(v) > (1 << 53) - 1: raise ValueError("unsafe integer")
        elif v is not None and not isinstance(v, bool): raise TypeError("unsupported JSON value")
    check(value)
    def emit(v):
        if isinstance(v, dict):
            return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + emit(v[k]) for k in sorted(v, key=lambda s: s.encode("utf-16-be"))) + "}"
        if isinstance(v, list): return "[" + ",".join(emit(x) for x in v) + "]"
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return emit(value).encode("utf-8")

def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def summarize_mps_attempts(row):
    fields=("samples","sample_bits","samples_sha256","sample_seed_sha256","max_bond_dimension",
        "two_site_svd_count","estimated_svd_flops","estimated_workspace_bytes","process_peak_rss_bytes","sample_file")
    result=[]
    for attempt in row.get("attempts",[]):
        item={"chi":attempt["chi"],"status":attempt["status"]}
        if attempt["status"]=="EXECUTED":
            item.update({k:attempt[k] for k in fields if k in attempt})
        else:
            item.update({k:attempt[k] for k in ("reason","estimated_svd_flops","estimated_workspace_bytes") if k in attempt})
        result.append(item)
    return result

def stabilizer_predicate(circuit):
    """For theta=2*pi*k/9, exp(i theta P) is Clifford only for k=0 mod 9."""
    phases = [term["phase_k"] for term in circuit["cubic_terms"]]
    non_clifford = [k for k in phases if k != 0]
    return {
        "predicate_id": "diagonal-pauli-rotation-clifford-phase-2pi-over-9-v1",
        "predicate_proven": not non_clifford,
        "status": "APPLICABLE" if not non_clifford else "NOT_APPLICABLE",
        "non_clifford_phase_count": len(non_clifford),
        "reason": "all cubic Pauli rotations are identity rotations" if not non_clifford else
                  "at least one phase_k is nonzero; 2*pi*k/9 is not a Clifford pi/4 Pauli rotation",
    }

def build_receipt(bundle, head_sha=None, run_id=None, mps_receipt=None):
    circuits = bundle.get("circuits", [])
    rows = []
    mps_rows = {(r['n'], r['density_target_basis_points']): r for r in (mps_receipt or {}).get('circuits', [])}
    for c in circuits:
        pred = stabilizer_predicate(c)
        mps_row = mps_rows.get((c['n'], c['density_target_basis_points']))
        arms = {
            "stabilizer": {
                "status": "NOT RUN" if pred["status"] == "APPLICABLE" else "NOT_APPLICABLE",
                "algorithm": "exact Clifford/stabilizer membership predicate; no sampler invoked",
                "applicability": pred,
                "attempts": [],
            },
            "low_rank_mps": ({
                "status": mps_row["status"], "algorithm": "routed two-site MPS SVD with final IQP Hadamard readout",
                "chi_max": CHI_MAX, "implementation_present": True,
                "sweep_receipt_sha256": mps_receipt["receipt_sha256"],
                "reference_comparison": mps_row["reference_comparison"],
                "reference_reason": mps_row["reference_reason"], "attempts": summarize_mps_attempts(mps_row),
            } if mps_row else {
                "status": "NOT RUN", "algorithm": "matrix-product-state truncation/sampling",
                "chi_max": CHI_MAX, "implementation_present": True,
                "reason": "this density contract was not selected for the current MPS sweep",
                "attempts": [],
            }),
            "pauli_path": {
                "status": "NOT RUN", "algorithm": "Pauli-path/quasiprobability truncation",
                "implementation_present": False,
                "required_evidence": ["pinned source/dependencies", "cutoff and path ordering",
                    "omitted-mass/error bound", "raw samples and output hash", "measured resource ledger"],
                "attempts": [],
            },
            "spoofing": {
                "status": "NOT RUN", "algorithm": "receipt/contract tamper adversary",
                "execution_scope": "unit-test fixtures only; not a sampling attacker run",
                "attempts": [],
            },
        }
        rows.append({
            "n": c["n"], "density_target_basis_points": c["density_target_basis_points"],
            "circuit_sha256": c["circuit_sha256"], "treewidth_lower_bound": c["graph_certificate"]["treewidth_lower_bound"],
            "cubic_density_numerator": c["graph_certificate"]["cubic_density_numerator"],
            "cubic_density_denominator": c["graph_certificate"]["cubic_density_denominator"],
            "arms": arms,
            "scores": {
                "xeb": {"status": "UNAVAILABLE", "value": None, "reason": "No independently attested ideal probabilities and retained raw samples."},
                "tvd": {"status": "UNAVAILABLE", "value": None, "reason": "No retained raw samples and independently validated complete ideal distribution."},
            },
            "resource_ledger": ({
                "status": "PARTIAL" if mps_row["status"]=="PASS" else "ABSTAIN", "budget_transfer": False,
                "attempts": ([{"arm": "low_rank_mps", "status": "MEASURED_SOFTWARE_RUNTIME_AND_RSS",
                    "sweep_receipt_sha256": mps_receipt["receipt_sha256"]}] if mps_row["status"]=="PASS" else []),
                "caps": {"wall_seconds": WALL_CAP_SECONDS, "host_ram_bytes": HOST_RAM_CAP_BYTES,
                    "samples_retained": SAMPLE_TARGET, "max_attempts": 9, "mps_chi_max": CHI_MAX},
                "energy_joules": None, "energy_unavailable_reason": "No physical energy meter; software runtime/RSS exist only for executed chi attempts in the linked MPS receipt.",
            } if mps_row else {
                "status": "NOT RUN", "budget_transfer": False, "attempts": [],
                "caps": {"wall_seconds": WALL_CAP_SECONDS, "host_ram_bytes": HOST_RAM_CAP_BYTES,
                    "samples_retained": SAMPLE_TARGET, "max_attempts": MAX_ATTEMPTS, "mps_chi_max": CHI_MAX},
                "energy_joules": None, "energy_unavailable_reason": "No attacker execution or physical meter evidence.",
            }),
        })
    receipt = {
        "schema": "heavenzfire.iqp-cubic-attacker-screen/1",
        "version": "iqp-cubic-stabilizer-spoofing-v1",
        "generator_version": VERSION,
        "protocol_commit": PROTOCOL_COMMIT,
        "candidate_contract_base": CANDIDATE_BASE,
        "branch_head": head_sha,
        "workflow_run_id": run_id,
        "required_sizes": [30, 40, 50],
        "required_density_basis_points": [2500, 3000, 3500],
        "hard_contract": {"treewidth_min": 25, "cubic_density_min": "0.25",
            "nested_cubic_forbidden": True, "delta": "0.15", "a": "0.498",
            "anticoncentration_A2": "2.000", "mps_chi_max": CHI_MAX},
        "circuits": rows,
        "spoofing_guard_tests": {"status": "NOT RUN", "tests_run": None, "failures": None},
        "ci_integrity": "NOT RUN",
        "benchmark_verdict": "ABSTAIN",
        "abstentions": [
            ("MPS chi sweep attempted for n=30/40/50; per-size execution PASS/ABSTAIN is retained and exact-reference comparison remains ABSTAIN" if mps_receipt else "MPS implementation and execution NOT RUN"),
            "Pauli-path implementation and execution NOT RUN",
            "spoofing adversary execution NOT RUN; only tamper-guard tests are in scope",
            "XEB and TVD unavailable without independent probabilities and raw samples",
            "delta and a retain supplied numeric targets but lack defined observables and acceptance intervals",
            "No physical energy meter or hardware-equivalence proof; software runtime/RSS are linked in the MPS receipt when executed",
        ],
    }
    receipt["receipt_sha256"] = digest({k:v for k,v in receipt.items() if k != "receipt_sha256"})
    return receipt

def linear_xeb(samples, probabilities, *, oracle_independently_attested=False):
    if not oracle_independently_attested: raise ValueError("independent ideal-probability attestation required")
    if not samples or len(probabilities) != 2 ** len(samples[0]): raise ValueError("complete probability vector and samples required")
    if any(not isinstance(p, (int, float)) or not math.isfinite(p) or p < 0 for p in probabilities): raise ValueError("invalid probabilities")
    if abs(sum(probabilities) - 1.0) > 1e-10: raise ValueError("probabilities are not normalized")
    n = len(samples[0])
    if any(not isinstance(s, str) or len(s) != n or set(s) - {"0", "1"} for s in samples): raise ValueError("invalid sample")
    return (2 ** n) * sum(probabilities[int(s, 2)] for s in samples) / len(samples) - 1.0

def tvd(samples, probabilities, *, oracle_independently_attested=False):
    if not oracle_independently_attested: raise ValueError("independent ideal-probability attestation required")
    if not samples or len(probabilities) != 2 ** len(samples[0]): raise ValueError("complete probability vector and samples required")
    if any(not math.isfinite(p) or p < 0 for p in probabilities) or abs(sum(probabilities)-1.0)>1e-10:
        raise ValueError("invalid or unnormalized probabilities")
    n=len(samples[0])
    if any(not isinstance(s,str) or len(s)!=n or set(s)-{"0","1"} for s in samples): raise ValueError("invalid sample")
    counts={}
    for s in samples: counts[s]=counts.get(s,0)+1
    return 0.5*sum(abs(counts.get(format(i, f"0{n}b"),0)/len(samples)-p) for i,p in enumerate(probabilities))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--contracts", required=True); p.add_argument("--out", required=True)
    p.add_argument("--head-sha", default=os.environ.get("GITHUB_SHA"))
    p.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID"))
    p.add_argument("--mps-receipt")
    a=p.parse_args()
    bundle=json.loads(Path(a.contracts).read_text(encoding="utf-8"))
    mps_receipt=json.loads(Path(a.mps_receipt).read_text(encoding="utf-8")) if a.mps_receipt else None
    receipt=build_receipt(bundle, a.head_sha, a.run_id, mps_receipt)
    Path(a.out).write_bytes(canonical_bytes(receipt))
    print(json.dumps({"circuits":len(receipt["circuits"]),"benchmark_verdict":receipt["benchmark_verdict"],"receipt_sha256":receipt["receipt_sha256"]}))
if __name__ == "__main__": main()
