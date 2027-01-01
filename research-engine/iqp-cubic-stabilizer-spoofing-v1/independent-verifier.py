#!/usr/bin/env python3
"""Independent guard verifier for cubic attacker-screen receipts; never promotes missing work."""
from __future__ import annotations
import argparse, hashlib, importlib.util, io, itertools, json, math, os, sys, unicodedata, unittest
from pathlib import Path

VERSION="hf-iqp-cubic-attacker-independent-verifier/1.0.0"
HERE=Path(__file__).resolve().parent
CANDIDATE=HERE.parent/"iqp-cubic-advantage-candidate-v1"/"independent-verifier.py"
REQUIRED={(n,d) for n in (30,40,50) for d in (2500,3000,3500)}
ARMS={"stabilizer","low_rank_mps","pauli_path","spoofing"}
STATUSES={"NOT RUN","NOT_APPLICABLE","ABSTAIN","PASS","FAIL"}

def canonical_bytes(v):
    def check(x):
        if isinstance(x,float): raise TypeError("float forbidden")
        if isinstance(x,str):
            if unicodedata.normalize("NFC",x)!=x or any(0xD800<=ord(c)<=0xDFFF for c in x): raise ValueError("invalid string")
        elif isinstance(x,dict):
            for k,z in x.items():
                if not isinstance(k,str): raise TypeError("non-string key")
                check(k);check(z)
        elif isinstance(x,list):
            for z in x:check(z)
        elif isinstance(x,int) and not isinstance(x,bool):
            if abs(x)>(1<<53)-1:raise ValueError("unsafe integer")
        elif x is not None and not isinstance(x,bool):raise TypeError("unsupported value")
    check(v)
    def emit(x):
        if isinstance(x,dict):return "{"+",".join(json.dumps(k,ensure_ascii=False)+":"+emit(x[k]) for k in sorted(x,key=lambda s:s.encode("utf-16-be")))+"}"
        if isinstance(x,list):return "["+",".join(emit(z) for z in x)+"]"
        return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return emit(v).encode()
def sha(v):return hashlib.sha256(canonical_bytes(v)).hexdigest()
def candidate_verifier():
    spec=importlib.util.spec_from_file_location("candidate_independent_verifier",CANDIDATE)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def mps_verifier_module():
    path=HERE/"mps-independent-verifier.py"
    spec=importlib.util.spec_from_file_location("mps_independent_verifier",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def summarize_mps_attempts(row):
    fields=("samples","sample_bits","samples_sha256","sample_seed_sha256","max_bond_dimension",
        "two_site_svd_count","estimated_svd_flops","estimated_workspace_bytes","process_peak_rss_bytes","sample_file")
    result=[]
    for attempt in row.get("attempts",[]):
        item={"chi":attempt["chi"],"status":attempt["status"]}
        if attempt["status"]=="EXECUTED":item.update({k:attempt[k] for k in fields if k in attempt})
        else:item.update({k:attempt[k] for k in ("reason","estimated_svd_flops","estimated_workspace_bytes") if k in attempt})
        result.append(item)
    return result

def verify_contracts(bundle):
    if bundle.get("schema")!="heavenzfire.iqp-cubic-advantage-candidate/1":raise ValueError("candidate schema mismatch")
    if len(bundle.get("circuits",[]))!=9:raise ValueError("required nine-circuit matrix incomplete")
    verifier=candidate_verifier(); seen=set()
    for circuit in bundle["circuits"]:
        result=verifier.verify(circuit)
        key=(result["n"],result["density_target_basis_points"])
        if key in seen:raise ValueError("duplicate size/density contract")
        seen.add(key)
    if seen!=REQUIRED:raise ValueError("required size/density matrix mismatch")
    return len(seen)

def verify_receipt(receipt, bundle, mps_receipt=None):
    contract_count=verify_contracts(bundle)
    circuit_map={(c["n"],c["density_target_basis_points"]):c for c in bundle["circuits"]}
    if receipt.get("schema")!="heavenzfire.iqp-cubic-attacker-screen/1":raise ValueError("receipt schema mismatch")
    if receipt.get("protocol_commit")!="60565bb52c2324d353e1629b2fdaa3a610215b86":raise ValueError("protocol anchor mismatch")
    if receipt.get("candidate_contract_base")!="2bfc9da5cbf0648450a8230437dd01856a6d48e0":raise ValueError("candidate base mismatch")
    hc=receipt.get("hard_contract",{})
    if hc!={"treewidth_min":25,"cubic_density_min":"0.25","nested_cubic_forbidden":True,
            "delta":"0.15","a":"0.498","anticoncentration_A2":"2.000","mps_chi_max":4096}:
        raise ValueError("hard contract mutated")
    rows=receipt.get("circuits",[])
    if len(rows)!=contract_count:raise ValueError("receipt circuit count mismatch")
    mps_rows={(r["n"],r["density_target_basis_points"]):r for r in (mps_receipt or {}).get("circuits",[])}
    seen=set()
    for row in rows:
        key=(row.get("n"),row.get("density_target_basis_points"))
        if key not in REQUIRED or key in seen:raise ValueError("unexpected/duplicate circuit row")
        seen.add(key)
        circuit=circuit_map[key]
        graph=circuit["graph_certificate"]
        if row.get("circuit_sha256")!=circuit.get("circuit_sha256"):
            raise ValueError("receipt circuit hash does not match candidate contract")
        if row.get("treewidth_lower_bound")!=graph.get("treewidth_lower_bound") or row.get("treewidth_lower_bound",0)<25:
            raise ValueError("treewidth receipt does not match candidate contract")
        if row.get("cubic_density_numerator")!=graph.get("cubic_density_numerator") or row.get("cubic_density_denominator")!=graph.get("cubic_density_denominator"):
            raise ValueError("density receipt does not match candidate contract")
        if row.get("cubic_density_numerator",0)*4<row.get("cubic_density_denominator",1):
            raise ValueError("density gate not met")
        arms=row.get("arms",{})
        if set(arms)!=ARMS:raise ValueError("required attacker matrix incomplete")
        stab=arms["stabilizer"]
        pred=stab.get("applicability",{})
        # Recompute applicability from the independently verified circuit, not
        # from the producer's receipt. For exp(i*2*pi*k/9*P), only k=0
        # gives an identity/Clifford rotation in this encoded family.
        phases=[term.get("phase_k") for term in circuit.get("cubic_terms",[])]
        if any(not isinstance(k,int) or isinstance(k,bool) or not 0<=k<=8 for k in phases):
            raise ValueError("candidate phase_k values invalid")
        non_clifford=[k for k in phases if k!=0]
        expected_pred_status="APPLICABLE" if not non_clifford else "NOT_APPLICABLE"
        expected_reason=("all cubic Pauli rotations are identity rotations" if not non_clifford else
            "at least one phase_k is nonzero; 2*pi*k/9 is not a Clifford pi/4 Pauli rotation")
        if (not isinstance(pred.get("predicate_id"),str) or type(pred.get("predicate_proven")) is not bool
                or not isinstance(pred.get("status"),str) or type(pred.get("non_clifford_phase_count")) is not int
                or not isinstance(pred.get("reason"),str)):
            raise ValueError("stabilizer applicability predicate field types invalid")
        if pred!={"predicate_id":"diagonal-pauli-rotation-clifford-phase-2pi-over-9-v1",
                  "predicate_proven":not non_clifford,"status":expected_pred_status,
                  "non_clifford_phase_count":len(non_clifford),"reason":expected_reason}:
            raise ValueError("stabilizer applicability predicate mismatch against candidate")
        expected="NOT RUN" if expected_pred_status=="APPLICABLE" else "NOT_APPLICABLE"
        if stab.get("status")!=expected:raise ValueError("stabilizer status contradicts predicate")
        mps=arms["low_rank_mps"];mps_row=mps_rows.get(key)
        if mps_row:
            if (mps.get("status")!=mps_row.get("status") or type(mps.get("chi_max")) is not int
                    or mps.get("chi_max")!=4096 or mps.get("implementation_present") is not True
                    or mps.get("sweep_receipt_sha256")!=(mps_receipt or {}).get("receipt_sha256")
                    or mps.get("attempts")!=summarize_mps_attempts(mps_row)
                    or mps.get("reference_comparison")!="ABSTAIN"):
                raise ValueError("MPS execution receipt binding mismatch")
        elif (mps.get("status")!="NOT RUN" or type(mps.get("chi_max")) is not int
                or mps.get("chi_max")!=4096 or mps.get("attempts")!=[]):
            raise ValueError("MPS execution/chi cap spoofed")
        if arms["pauli_path"].get("status")!="NOT RUN" or arms["pauli_path"].get("attempts")!=[]:raise ValueError("Pauli-path execution spoofed")
        if arms["spoofing"].get("status")!="NOT RUN" or arms["spoofing"].get("attempts")!=[]:raise ValueError("spoofing run claimed without raw attack evidence")
        for score in ("xeb","tvd"):
            s=row.get("scores",{}).get(score,{})
            if s.get("status")!="UNAVAILABLE" or s.get("value") is not None:
                raise ValueError(f"{score.upper()} promoted without evidence")
        ledger=row.get("resource_ledger",{})
        if mps_row and mps_row.get("status")=="PASS":
            expected_ledger=[{"arm":"low_rank_mps","status":"MEASURED_SOFTWARE_RUNTIME_AND_RSS",
                "sweep_receipt_sha256":(mps_receipt or {}).get("receipt_sha256")}]
            if ledger.get("status")!="PARTIAL" or ledger.get("budget_transfer") is not False or ledger.get("attempts")!=expected_ledger:
                raise ValueError("MPS software resource ledger binding mismatch")
        elif mps_row and mps_row.get("status")=="ABSTAIN":
            if ledger.get("status")!="ABSTAIN" or ledger.get("budget_transfer") is not False or ledger.get("attempts")!=[]:
                raise ValueError("MPS abstained resource ledger mismatch")
        elif ledger.get("status")!="NOT RUN" or ledger.get("budget_transfer") is not False or ledger.get("attempts")!=[]:
            raise ValueError("resource ledger falsely reports execution")
        caps=ledger.get("caps",{})
        if caps.get("wall_seconds")!=3600 or caps.get("host_ram_bytes")!=32*1024**3 or caps.get("samples_retained")!=10000 or caps.get("max_attempts")!=9 or caps.get("mps_chi_max")!=4096:
            raise ValueError("resource caps mutated")
    if seen!=REQUIRED:raise ValueError("receipt matrix incomplete")
    if receipt.get("benchmark_verdict")!="ABSTAIN":raise ValueError("benchmark verdict promotion forbidden")
    if receipt.get("ci_integrity")!="NOT RUN":raise ValueError("CI integrity field must be unset before independent verification")
    claimed=receipt.get("receipt_sha256")
    unsigned={k:v for k,v in receipt.items() if k!="receipt_sha256"}
    if claimed!=sha(unsigned):raise ValueError("receipt digest mismatch")
    return {"contracts_verified":contract_count,"attacker_rows_verified":len(rows),"benchmark_verdict":"ABSTAIN"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--contracts",required=True);p.add_argument("--receipt",required=True);p.add_argument("--ci-receipt",required=True)
    p.add_argument("--mps-receipt");p.add_argument("--mps-samples");a=p.parse_args()
    try:
        bundle=json.loads(Path(a.contracts).read_text(encoding="utf-8"))
        receipt=json.loads(Path(a.receipt).read_text(encoding="utf-8"))
        mps_receipt=json.loads(Path(a.mps_receipt).read_text(encoding="utf-8")) if a.mps_receipt else None
        mps_summary=None
        if mps_receipt is not None:
            if not a.mps_samples:raise ValueError("--mps-samples required with --mps-receipt")
            mps_summary=mps_verifier_module().verify(mps_receipt,bundle,a.mps_samples)
        count=verify_contracts(bundle);summary=verify_receipt(receipt,bundle,mps_receipt)
        if mps_summary is not None:summary["mps_execution"]=mps_summary
        ci={"schema":"heavenzfire.iqp-cubic-attacker-ci-receipt/1","verifier_version":VERSION,
            "source_head":os.environ.get("GITHUB_SHA"),"workflow_run_id":os.environ.get("GITHUB_RUN_ID"),
            "contract_matrix":"PASS","attacker_receipt_integrity":"PASS","spoofing_guard":"PASS",
            "benchmark_verdict":"ABSTAIN","test_execution":"SEE_WORKFLOW_JOB_LOG",
            "summary":summary}
        ci["receipt_sha256"]=sha(ci)
        Path(a.ci_receipt).write_bytes(canonical_bytes(ci))
        print(json.dumps(ci,sort_keys=True))
    except (OSError,json.JSONDecodeError,KeyError,TypeError,ValueError) as exc:
        print(json.dumps({"status":"FAIL","error_type":type(exc).__name__,"error":str(exc)[:500]}),file=sys.stderr)
        raise SystemExit(2)

if __name__=="__main__":main()
