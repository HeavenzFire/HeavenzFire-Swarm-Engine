#!/usr/bin/env python3
"""Independent structural and raw-output verifier for MPS chi-sweep receipts."""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys
from pathlib import Path
CHIS=(16,32,64,128,256,512,1024,2048,4096)
SIZES=(30,40,50);DENSITY_BP=2500
FLOP_CAP=5_000_000_000_000;TOTAL_FLOP_CAP=1_200_000_000_000;MEMORY_CAP=32*1024**3;SWEEP_WALL_CAP=3300
SAMPLE_DOMAIN="HF-IQP-MPS-CHI-SWEEP-V1"

def canonical_bytes(v):
    def emit(x):
        if isinstance(x,dict):return "{"+",".join(json.dumps(k,ensure_ascii=False)+":"+emit(x[k]) for k in sorted(x,key=lambda s:s.encode("utf-16-be")))+"}"
        if isinstance(x,list):return "["+",".join(emit(z) for z in x)+"]"
        return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return emit(v).encode()
def digest(v):return hashlib.sha256(canonical_bytes(v)).hexdigest()
def gate_count(c):
    total=0
    for t in c["cubic_terms"]:
        i,j,k=t["vertices"]
        if t["phase_k"]:total+=2*((2*(k-i-1)+1)+(2*(k-j-1)+1))
    return total
def preflight(gates,chi):return int(gates*20*(2*chi)**3),int(256*chi*chi)

def verify(receipt,bundle,sample_dir):
    if receipt.get("schema")!="heavenzfire.iqp-cubic-mps-sweep/1":raise ValueError("MPS schema mismatch")
    if receipt.get("engine")!="numpy-complex128-routed-two-site-SVD/1":raise ValueError("MPS engine identifier mismatch")
    if receipt.get("chi_values")!=list(CHIS):raise ValueError("chi sweep incomplete or reordered")
    if receipt.get("resource_caps")!={"wall_seconds":3600,"sweep_wall_seconds":SWEEP_WALL_CAP,"host_ram_bytes":MEMORY_CAP,"flop_preflight_cap":FLOP_CAP,"total_svd_flop_budget":TOTAL_FLOP_CAP}:
        raise ValueError("MPS resource caps mutated")
    if receipt.get("sample_count")!=10000:raise ValueError("MPS sample count mismatch")
    if receipt.get("sweep_wall_seconds_elapsed") is None:raise ValueError("MPS aggregate wall time missing")
    circuits={(c["n"],c["density_target_basis_points"]):c for c in bundle.get("circuits",[])}
    rows=receipt.get("circuits",[]);expected={(n,DENSITY_BP) for n in SIZES}
    if {(r.get("n"),r.get("density_target_basis_points")) for r in rows}!=expected or len(rows)!=3:
        raise ValueError("MPS candidate size matrix incomplete")
    executed=abstained=total_flops_used=0;sizes_with_execution=[];sizes_abstained=[]
    for row in sorted(rows,key=lambda r:r['n']):
        key=(row["n"],row["density_target_basis_points"]);c=circuits.get(key)
        if c is None or row.get("circuit_sha256")!=c.get("circuit_sha256"):
            raise ValueError("MPS circuit hash does not match hard-contract candidate")
        if row.get("reference_comparison")!="ABSTAIN":raise ValueError("MPS reference comparison promoted without exact reference")
        attempts=row.get("attempts",[])
        if [a.get("chi") for a in attempts]!=list(CHIS):raise ValueError("MPS attempt matrix incomplete")
        gates=gate_count(c);n=row["n"];row_executed=0
        for a in attempts:
            chi=a["chi"];flops,mem=preflight(gates,chi)
            if a.get("status")=="ABSTAIN":
                if a.get("estimated_svd_flops")!=str(flops) or a.get("estimated_workspace_bytes")!=str(mem):
                    raise ValueError("MPS preflight estimate mismatch")
                reason=a.get("reason")
                if reason=="deterministic preflight exceeds declared compute/memory budget":
                    if flops<=FLOP_CAP and mem<=MEMORY_CAP//4:raise ValueError("MPS per-attempt abstention is not justified")
                elif reason=="deterministic preflight exceeds remaining sweep compute budget":
                    if flops>FLOP_CAP or mem>MEMORY_CAP//4 or total_flops_used+flops<=TOTAL_FLOP_CAP:
                        raise ValueError("MPS total-budget abstention is not justified")
                elif reason=="sweep-wide wall budget exhausted":
                    if a.get("estimated_svd_flops")!=str(flops) or a.get("estimated_workspace_bytes")!=str(mem):raise ValueError("MPS wall-budget estimate mismatch")
                elif reason in ("numerical execution failed: RuntimeError","numerical execution failed: FloatingPointError","numerical execution failed: ValueError","numerical execution failed: LinAlgError"):
                    if flops>FLOP_CAP or mem>MEMORY_CAP//4:raise ValueError("numerical failure recorded for ineligible attempt")
                else:raise ValueError("MPS abstention reason mismatch")
                abstained+=1;continue
            if a.get("status")!="EXECUTED":raise ValueError("unknown MPS attempt status")
            if a.get("estimated_svd_flops")!=str(flops) or a.get("estimated_workspace_bytes")!=str(mem):
                raise ValueError("MPS execution preflight estimate mismatch")
            if flops>FLOP_CAP or mem>MEMORY_CAP//4 or total_flops_used+flops>TOTAL_FLOP_CAP:
                raise ValueError("MPS execution exceeded deterministic preflight")
            total_flops_used+=flops
            if a.get("samples")!=10000 or a.get("sample_bits")!=n:raise ValueError("MPS raw sample dimensions mismatch")
            if not 1<=a.get("max_bond_dimension",0)<=chi:raise ValueError("MPS bond dimension exceeds chi")
            if a.get("two_site_svd_count")!=gates:raise ValueError("MPS two-site gate count mismatch")
            for field in ("discarded_weight_max","discarded_weight_sum","retained_norm_product_diagnostic_not_a_fidelity_bound","wall_seconds"):
                value=a.get(field)
                if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value):
                    raise ValueError("invalid MPS numeric metric: "+field)
            if not 0<=a["discarded_weight_max"]<=1 or a["discarded_weight_sum"]<0 or not 0<=a["retained_norm_product_diagnostic_not_a_fidelity_bound"]<=1 or not 0<a["wall_seconds"]<=3600:
                raise ValueError("MPS metric outside declared range")
            rss=a.get("process_peak_rss_bytes",0)
            if not isinstance(rss,int) or isinstance(rss,bool) or not 0<rss<=MEMORY_CAP:raise ValueError("MPS process RSS outside cap")
            seed=hashlib.sha256((SAMPLE_DOMAIN+"|"+c["circuit_sha256"]+"|"+str(chi)).encode()).hexdigest()
            if a.get("sample_seed_sha256")!=seed:raise ValueError("MPS deterministic sample seed mismatch")
            name=f"mps-n{n}-circuit{c['circuit_sha256'][:16]}-chi{chi}.samples.txt"
            if a.get("sample_file")!=name:raise ValueError("MPS sample file name mismatch")
            try:raw=(Path(sample_dir)/name).read_bytes()
            except OSError as exc:raise ValueError(f"MPS sample file unavailable: {name}") from exc
            if hashlib.sha256(raw).hexdigest()!=a.get("samples_sha256"):raise ValueError("MPS sample output digest mismatch")
            lines=raw.decode("ascii").splitlines()
            if len(lines)!=10000 or any(len(x)!=n or set(x)-{"0","1"} for x in lines):
                raise ValueError("MPS raw sample format/count mismatch")
            row_executed+=1;executed+=1
        if row_executed:
            if row.get("status")!="PASS":raise ValueError("MPS row status contradicts attempt ledger")
            sizes_with_execution.append(n)
        else:
            if row.get("status")!="ABSTAIN":raise ValueError("unexecuted MPS size must remain ABSTAIN")
            sizes_abstained.append(n)
    elapsed=receipt.get("sweep_wall_seconds_elapsed")
    if not isinstance(elapsed,(int,float)) or isinstance(elapsed,bool) or not math.isfinite(elapsed) or not 0<=elapsed<=SWEEP_WALL_CAP:
        raise ValueError("MPS aggregate wall time outside sweep cap")
    if elapsed+1e-6<sum(float(a.get("wall_seconds",0)) for row in rows for a in row.get("attempts",[]) if a.get("status")=="EXECUTED"):
        raise ValueError("MPS aggregate wall time understates executed attempts")
    if elapsed+1e-6<sum(float(a.get("wall_seconds",0)) for row in rows for a in row.get("attempts",[]) if a.get("status")=="EXECUTED"):
        raise ValueError("MPS aggregate wall time understates executed attempts")
    if 30 not in sizes_with_execution:raise ValueError("required n=30 MPS candidate has no executed chi attempt")
    if receipt.get("benchmark_verdict")!="ABSTAIN":raise ValueError("MPS receipt promoted benchmark verdict")
    if receipt.get("xeb_tvd",{}).get("status")!="UNAVAILABLE":raise ValueError("XEB/TVD promoted without exact probabilities")
    if receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"}):
        raise ValueError("MPS receipt digest mismatch")
    if os.environ.get("GITHUB_SHA") and receipt.get("branch_head")!=os.environ["GITHUB_SHA"]:
        raise ValueError("MPS receipt source HEAD mismatch")
    if os.environ.get("GITHUB_RUN_ID") and str(receipt.get("workflow_run_id"))!=os.environ["GITHUB_RUN_ID"]:
        raise ValueError("MPS receipt workflow run mismatch")
    return {"mps_attempts_executed":executed,"mps_attempts_abstained":abstained,
        "sizes_with_execution":sizes_with_execution,"sizes_abstained":sizes_abstained,
        "sizes_verified":len(sizes_with_execution),"benchmark_verdict":"ABSTAIN"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--receipt",required=True);p.add_argument("--contracts",required=True);p.add_argument("--samples",required=True)
    a=p.parse_args()
    try:
        receipt=json.loads(Path(a.receipt).read_text());bundle=json.loads(Path(a.contracts).read_text())
        print(json.dumps(verify(receipt,bundle,a.samples),sort_keys=True))
    except (OSError,json.JSONDecodeError,KeyError,TypeError,ValueError) as exc:
        print(json.dumps({"status":"FAIL","error_type":type(exc).__name__,"error":str(exc)[:500]}),file=sys.stderr)
        raise SystemExit(2)
if __name__=="__main__":main()
