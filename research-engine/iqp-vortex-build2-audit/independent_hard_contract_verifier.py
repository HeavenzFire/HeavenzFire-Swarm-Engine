#!/usr/bin/env python3
"""Independent Build-2 hard-contract verifier. Stdlib only; no sampler imports."""
from __future__ import annotations
import hashlib, json, math, unicodedata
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
    # The estimator definitions are not present in the frozen inputs. A caller-supplied
    # value/status is not independent recomputation, so this gate cannot PASS yet.
    if not isinstance(record,dict):
        return None, key+" evidence missing"
    return None, key+" estimator is not frozen/implemented here; independent recomputation unavailable"

