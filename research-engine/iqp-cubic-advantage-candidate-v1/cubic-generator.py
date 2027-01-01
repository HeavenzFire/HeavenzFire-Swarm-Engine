#!/usr/bin/env python3
"""Deterministic IQP cubic candidate contract generator (stdlib only)."""
from __future__ import annotations
import argparse, hashlib, itertools, json, math, unicodedata
from pathlib import Path

VERSION="hf-iqp-cubic-candidate-generator/1.0.1"
SCHEMA="heavenzfire.iqp-cubic-advantage-candidate/1"
SIZES=(30,40,50)
DENSITIES_BP=(2500,3000,3500)
CORE=tuple(range(26))
DELTA_TARGET="0.15"; A_TARGET="0.498"; ANTICONCENTRATION_TARGET="2.000"
CHI_MAX=4096
SEED="HEAVENZFIRE-IQP-CUBIC-ADVANTAGE-CANDIDATE-V1-20270101"
DOMAIN="HF-IQPCV1"

def canonical_bytes(value):
    def check(x):
        if isinstance(x,float): raise TypeError("floating-point values forbidden")
        if isinstance(x,str):
            if unicodedata.normalize("NFC",x)!=x or any(0xD800<=ord(c)<=0xDFFF for c in x): raise ValueError("noncanonical string")
        elif isinstance(x,dict):
            for k,v in x.items():
                if not isinstance(k,str): raise TypeError("keys must be strings")
                check(k); check(v)
        elif isinstance(x,list):
            for v in x: check(v)
        elif isinstance(x,int) and not isinstance(x,bool):
            if abs(x)>(1<<53)-1: raise ValueError("unsafe integer")
        elif x is not None and not isinstance(x,bool): raise TypeError("unsupported JSON value")
    check(value)
    def emit(x):
        if isinstance(x,dict):
            return "{"+",".join(json.dumps(k,ensure_ascii=False)+":"+emit(x[k]) for k in sorted(x,key=lambda z:z.encode("utf-16-be")))+"}"
        if isinstance(x,list): return "["+",".join(emit(v) for v in x)+"]"
        return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return emit(value).encode("utf-8")

def sha(data): return "sha256:"+hashlib.sha256(data).hexdigest()

def core_cover_terms():
    # (i,j,25) covers every pair in the 26-vertex witness clique.
    return [(*pair,25) for pair in itertools.combinations(range(25),2)]

def triples_for(n,density_bp):
    universe=list(itertools.combinations(range(n),3))
    target=math.ceil(len(universe)*density_bp/10000)
    selected=set(core_cover_terms())
    ranked=[]
    for term in universe:
        if term in selected: continue
        msg=(DOMAIN+"|TERM|"+SEED+"|"+"|".join(map(str,term))).encode()
        ranked.append((hashlib.sha256(msg).digest(),term))
    ranked.sort(key=lambda x:(x[0],x[1]))
    selected.update(t for _,t in ranked[:max(0,target-len(selected))])
    return sorted(selected)

def primal_graph(n,terms):
    adj=[set() for _ in range(n)]
    for a,b,c in terms:
        for x,y in ((a,b),(a,c),(b,c)): adj[x].add(y); adj[y].add(x)
    return adj

def min_fill_order(n,terms):
    work=[set(x) for x in primal_graph(n,terms)]; active=set(range(n)); order=[]; width=0
    while active:
        def score(v):
            ns=sorted(work[v]&active)
            missing=sum(1 for i,a in enumerate(ns) for b in ns[i+1:] if b not in work[a])
            return missing,len(ns),v
        v=min(active,key=score); ns=sorted(work[v]&active); width=max(width,len(ns)); order.append(v)
        for i,a in enumerate(ns):
            for b in ns[i+1:]: work[a].add(b); work[b].add(a)
        active.remove(v)
    return order,width

def phase_for(term):
    msg=(DOMAIN+"|PHASE|"+SEED+"|"+"|".join(map(str,term))).encode()
    return int.from_bytes(hashlib.sha256(msg).digest()[:8],"big")%9

def build(n,density_bp=2500):
    if n not in SIZES: raise ValueError("n must be one of 30,40,50")
    if density_bp not in DENSITIES_BP: raise ValueError("unsupported preregistered density")
    terms=triples_for(n,density_bp)
    if len(terms)!=len(set(terms)) or any(len(t)!=3 or tuple(sorted(t))!=t for t in terms): raise ValueError("invalid cubic supports")
    adj=primal_graph(n,terms); order,upper=min_fill_order(n,terms)
    pairs={(a,b) for t in terms for a,b in itertools.combinations(t,2)}
    if pairs != set(itertools.combinations(range(n),2)): raise ValueError("complete primal-graph witness incomplete")
    possible=math.comb(n,3)
    obj={"schema":SCHEMA,"version":"iqp-cubic-advantage-candidate-v1","generator_version":VERSION,
      "seed":SEED,"n":n,"density_target_basis_points":density_bp,"bit_order":"qubit_0_most_significant",
      "family":"iqp_cubic","interaction_order":3,
      "candidate_targets":{"cubic_density_min":"0.25","treewidth_lower_bound_min":25,"delta":"0.15",
        "a":"0.498","anticoncentration_A2":"2.000","mps_chi_max":CHI_MAX},
      "target_semantics":{"delta":"UNSPECIFIED_BY_REQUEST","a":"UNSPECIFIED_BY_REQUEST",
        "anticoncentration":"A2=2^n*sum(p_x^2); see ANTICONCENTRATION.md"},
      "nesting_policy":"unique_uniform_3_subsets_no_proper_subset_nesting",
      "core_clique_witness":list(CORE),
      "cubic_terms":[{"vertices":list(t),"phase_k":phase_for(t)} for t in terms],
      "graph_certificate":{"primal_vertex_count":n,"primal_edge_count":sum(map(len,adj))//2,
        "cubic_term_count":len(terms),"possible_cubic_term_count":possible,
        "cubic_density_numerator":len(terms),"cubic_density_denominator":possible,
        "treewidth_lower_bound":n-1,"lower_bound_witness":"K_n_primal_complete","primal_complete_witness":list(range(n)),
        "elimination_order":order,"treewidth_upper_bound":upper,"exact_treewidth":n-1},
      "coefficient_policy":"sha256-domain-separated-integer-phase-k-mod-9","circuit_sha256":""}
    unsigned=dict(obj); unsigned.pop("circuit_sha256"); obj["circuit_sha256"]=sha(canonical_bytes(unsigned))
    return obj

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default="cubic-candidate-contracts.json");p.add_argument("--receipt",default="cubic-candidate-receipt.json")
    a=p.parse_args(); circuits=[build(n,d) for n in SIZES for d in DENSITIES_BP]
    bundle={"schema":SCHEMA,"version":"iqp-cubic-advantage-candidate-v1","circuits":circuits}
    Path(a.out).write_bytes(canonical_bytes(bundle))
    receipt={"schema":SCHEMA,"generator_version":VERSION,"sizes":list(SIZES),"density_sweep_basis_points":list(DENSITIES_BP),
      "deterministic_contracts":"GENERATED","independent_verification":"NOT_RUN",
      "classical_screening":{"mps_chi_4096":"NOT_RUN","tensor_network":"NOT_RUN","pauli_path":"NOT_RUN"},
      "anticoncentration":"NOT_RUN","noise_density_sweep":"NOT_RUN","xeb_tvd":"NOT_RUN","device_execution":"NOT_RUN",
      "resource_ledger":"NOT_RUN","verdict":"ABSTAIN",
      "abstentions":["Independent verifier must run in CI","MPS/TN/Pauli-path implementations and runs are absent",
        "delta/a observable semantics and acceptance intervals are unspecified",
        "Anticoncentration samples/probabilities absent","Noise calibration, XEB/TVD, QPU and resource measurements NOT RUN"]}
    Path(a.receipt).write_bytes(canonical_bytes(receipt))
    print(json.dumps({"contracts":len(circuits),"verdict":"ABSTAIN"}))
if __name__=="__main__": main()
