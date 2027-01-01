#!/usr/bin/env python3
"""Independent Build-2 hard-contract verifier. Stdlib only; no sampler imports."""
from __future__ import annotations
import hashlib, itertools, json, math, unicodedata
from pathlib import Path

VERSION = "hf-iqp-cubic-independent-verifier/0.1.0"
SCHEMA = "heavenzfire.iqp-cubic-hard-contract/1"
DELTA = 0.15
A_TARGET = 0.498
ANTICONC_TARGET = 2.000
CHI_MIN = 4096
TREEWIDTH_MIN = 25
CUBIC_DENSITY_MIN = 0.25
MAX_WALL_S = 3600
MAX_MEMORY_BYTES = 32 * 1024**3
MAX_ATTEMPTS = 3
MAX_SAMPLES = 10_000

def canonical_bytes(value):
    def check(v):
        if isinstance(v, str):
            if unicodedata.normalize("NFC", v) != v or any(0xD800 <= ord(c) <= 0xDFFF for c in v):
                raise ValueError("strings must be NFC and contain no surrogate code points")
        elif isinstance(v, float):
            if not math.isfinite(v): raise ValueError("non-finite number")
        elif isinstance(v, dict):
            if any(not isinstance(k, str) for k in v): raise ValueError("object keys must be strings")
            for k, x in v.items(): check(k); check(x)
        elif isinstance(v, list):
            for x in v: check(x)
        elif v is None or isinstance(v, (bool, int)): pass
        else: raise ValueError("non-JSON value")
    check(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

def sha256(data): return hashlib.sha256(data).hexdigest()
def contract_digest(contract):
    body = {k:v for k,v in contract.items() if k != "contract_sha256"}
    return sha256(canonical_bytes(body))

def _graph(contract):
    n = contract.get("n")
    if not isinstance(n, int) or isinstance(n, bool) or n < 3: raise ValueError("n must be an integer >= 3")
    edges = contract.get("edges")
    if not isinstance(edges, list): raise ValueError("edges missing")
    normalized = []
    for e in edges:
        if not isinstance(e, list) or len(e) != 2 or any(not isinstance(v,int) or isinstance(v,bool) for v in e):
            raise ValueError("edge must be a pair of integer vertices")
        a,b=e
        if a == b or min(a,b)<0 or max(a,b)>=n: raise ValueError("edge endpoint invalid")
        normalized.append(tuple(sorted((a,b))))
    if len(set(normalized)) != len(normalized): raise ValueError("duplicate edge")
    return n, set(normalized)

def _verify_treewidth_lower_bound(n, edges, cert):
    """Verify a fractional bramble packing of value >= 26, a sound tw lower bound."""
    sets = cert.get("connected_sets")
    weights = cert.get("weights")
    if not isinstance(sets,list) or not sets or not isinstance(weights,list) or len(sets)!=len(weights):
        return False, "bramble sets/weights missing"
    parsed=[]
    for raw,w in zip(sets,weights):
        if not isinstance(raw,list) or not raw or len(set(raw))!=len(raw): return False,"invalid bramble set"
        if any(not isinstance(v,int) or v<0 or v>=n for v in raw): return False,"bramble vertex out of range"
        if not isinstance(w,(int,float)) or isinstance(w,bool) or not math.isfinite(w) or w<=0: return False,"invalid bramble weight"
        S=set(raw)
        seen={next(iter(S))}
        stack=list(seen)
        while stack:
            v=stack.pop()
            for a,b in edges:
                other = b if a==v else a if b==v else None
                if other in S and other not in seen: seen.add(other); stack.append(other)
        if seen != S: return False,"bramble member is not connected"
        parsed.append((S,float(w)))
    for i,(a,_) in enumerate(parsed):
        for b,_ in parsed[i+1:]:
            if not any(x==y or tuple(sorted((x,y))) in edges for x in a for y in b):
                return False,"bramble members do not pairwise touch"
    loads=[0.0]*n
    total=0.0
    for S,w in parsed:
        total += w
        for v in S: loads[v]+=w
    if max(loads,default=0)>1.0+1e-12: return False,"fractional bramble vertex capacity exceeded"
    if total+1e-12 < TREEWIDTH_MIN+1: return False,"fractional bramble order below treewidth lower bound 26"
    return True, {"fractional_order":total,"max_vertex_load":max(loads)}

def _metric(record, expected, key):
    if not isinstance(record,dict): return None, key+" evidence missing"
    if record.get("status") != "measured" or record.get("definition_id") is None or not record.get("raw_observations"):
        return None, key+" is not backed by measured raw observations and a metric definition"
    value=record.get("value")
    if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value):
        return False, key+" measured value invalid"
    if abs(value-expected)>1e-12: return False, key+" hard threshold mismatch"
    return True, key+" measured threshold verified"

def verify(contract):
    checks=[]
    def add(name,status,detail): checks.append({"name":name,"status":status,"detail":detail})
    if not isinstance(contract,dict): return {"verdict":"ABSTAIN","checks":[{"name":"contract","status":"ABSTAIN","detail":"contract unavailable"}]}
    if contract.get("schema") != SCHEMA or contract.get("family") != "iqp_cubic":
        add("schema_family","FAIL","wrong schema or non-cubic family")
    else: add("schema_family","PASS","Build 2 cubic family identified")
    if contract.get("version") != "iqp-vortex-cubic-v2": add("version","FAIL","wrong Build 2 version")
    else: add("version","PASS","Build 2 version matches")
    try:
        n,edges=_graph(contract)
        terms=contract.get("cubic_terms")
        if not isinstance(terms,list): raise ValueError("cubic_terms missing")
        normalized=[]
        for t in terms:
            if not isinstance(t,list) or len(t)!=3 or any(not isinstance(v,int) or isinstance(v,bool) for v in t):
                raise ValueError("each cubic term must be a triple")
            if len(set(t))!=3 or min(t)<0 or max(t)>=n: raise ValueError("invalid cubic triple")
            normalized.append(tuple(sorted(t)))
        if len(set(normalized))!=len(normalized): raise ValueError("duplicate cubic term")
        density=len(normalized)/math.comb(n,3)
        if density+1e-12 < CUBIC_DENSITY_MIN: add("cubic_density","FAIL",f"observed {density:.12f} < 0.25")
        else: add("cubic_density","PASS",f"observed {density:.12f}")
        nested=contract.get("nested_cubic_terms",[])
        if nested: add("nested_cubic_forbidden","FAIL","nested cubic terms present")
        else: add("nested_cubic_forbidden","PASS","no nested cubic terms declared")
        tw=contract.get("treewidth_certificate")
        if not isinstance(tw,dict): add("treewidth_lower_bound","ABSTAIN","fractional bramble certificate missing")
        else:
            ok,detail=_verify_treewidth_lower_bound(n,edges,tw)
            add("treewidth_lower_bound","PASS" if ok else "FAIL",detail)
    except Exception as exc:
        add("graph_and_cubic_structure","FAIL",str(exc))
    if contract.get("delta") != DELTA: add("delta","FAIL","delta must equal 0.15")
    else: add("delta","PASS","delta=0.15")
    for key,target in (("a_metric",A_TARGET),("anticoncentration",ANTICONC_TARGET)):
        ok,detail=_metric(contract.get(key),target,key)
        add(key,"ABSTAIN" if ok is None else "PASS" if ok else "FAIL",detail)
    chi=contract.get("chi_gate")
    if not isinstance(chi,dict) or chi.get("status")!="measured" or not chi.get("raw_observations"):
        add("chi4096","ABSTAIN","chi=4096 gate lacks measured raw observations")
    elif chi.get("value") != CHI_MIN: add("chi4096","FAIL","chi threshold must be exactly 4096")
    else: add("chi4096","PASS","measured chi=4096 gate")
    ledger=contract.get("resource_ledger")
    if not isinstance(ledger,dict) or not isinstance(ledger.get("attempts"),list) or not ledger["attempts"]:
        add("resource_ledger","ABSTAIN","attempt ledger missing")
    else:
        attempts=ledger["attempts"]
        valid=True; total_samples=0
        if len(attempts)>MAX_ATTEMPTS: valid=False
        for a in attempts:
            if not isinstance(a,dict): valid=False; continue
            required=("attempt_id","status","wall_time_s","peak_memory_bytes","retained_samples","raw_output_sha256")
            if any(k not in a for k in required): valid=False; continue
            if a["status"] not in ("completed","failed","partial"): valid=False
            if not isinstance(a["wall_time_s"],(int,float)) or a["wall_time_s"]<0 or a["wall_time_s"]>MAX_WALL_S: valid=False
            if not isinstance(a["peak_memory_bytes"],int) or a["peak_memory_bytes"]<0 or a["peak_memory_bytes"]>MAX_MEMORY_BYTES: valid=False
            if not isinstance(a["retained_samples"],int) or a["retained_samples"]<0: valid=False
            total_samples+=max(0,a["retained_samples"]) if isinstance(a["retained_samples"],int) else 0
            if not isinstance(a["raw_output_sha256"],str) or len(a["raw_output_sha256"])!=64 or any(c not in "0123456789abcdef" for c in a["raw_output_sha256"]): valid=False
        if total_samples>MAX_SAMPLES: valid=False
        add("resource_ledger","PASS" if valid else "FAIL",f"{len(attempts)} attempts; retained_samples={total_samples}; caps enforced" if valid else "attempt fields, attempt count, sample, wall-time, memory, or hash cap invalid")
    digest=contract.get("contract_sha256")
    if not isinstance(digest,str) or digest!=contract_digest(contract): add("contract_hash","FAIL","canonical contract SHA-256 mismatch")
    else: add("contract_hash","PASS","canonical contract SHA-256 verified")
    statuses={c["status"] for c in checks}
    verdict="FAIL" if "FAIL" in statuses else "ABSTAIN" if "ABSTAIN" in statuses else "PASS"
    return {"schema":"heavenzfire.iqp-cubic-verification-receipt/1","verifier":VERSION,
            "verdict":verdict,"checks":checks,"contract_sha256":digest}

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("contract")
    p.add_argument("--receipt",default="independent-verification-receipt.json")
    a=p.parse_args()
    result=verify(json.loads(Path(a.contract).read_text(encoding="utf-8")))
    Path(a.receipt).write_bytes(canonical_bytes(result)+b"\n")
    print(json.dumps({"verdict":result["verdict"],"checks":len(result["checks"]),
                      "pass":sum(c["status"]=="PASS" for c in result["checks"]),
                      "fail":sum(c["status"]=="FAIL" for c in result["checks"]),
                      "abstain":sum(c["status"]=="ABSTAIN" for c in result["checks"])},sort_keys=True))
    raise SystemExit(0 if result["verdict"]=="PASS" else 1)

if __name__=="__main__": main()
