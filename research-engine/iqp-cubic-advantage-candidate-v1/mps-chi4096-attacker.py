#!/usr/bin/env python3
"""MPS chi-sweep attacker for the frozen cubic IQP candidate.

The circuit phase map is deliberately external: phase_k is an integer contract
label, not an angle. Without an explicit phase-map file, physical candidate
execution is NOT RUN. This module contains a real three-site diagonal-gate MPS
kernel and deterministic ordering/sampling for supplied radians.
"""
from __future__ import annotations
import argparse, hashlib, json, math, random, resource, sys, time
from pathlib import Path
import numpy as np

CHI_VALUES=(64,128,256,512,1024,2048,4096)
SCHEMA="heavenzfire.iqp-cubic-mps-chi-sweep.v1"

def ordering(n, terms):
    adj=[set() for _ in range(n)]
    for t in terms:
        a,b,c=t
        for x,y in ((a,b),(a,c),(b,c)):
            adj[x].add(y); adj[y].add(x)
    active=set(range(n)); work=[set(x) for x in adj]; out=[]
    while active:
        def score(v):
            ns=sorted(work[v]&active)
            fill=sum(1 for i,x in enumerate(ns) for y in ns[i+1:] if y not in work[x])
            return fill,len(ns),v
        v=min(active,key=score); ns=sorted(work[v]&active)
        for i,x in enumerate(ns):
            for y in ns[i+1:]:
                work[x].add(y); work[y].add(x)
        active.remove(v); out.append(v)
    return out

def _apply_two(mps, i, gate, chi):
    a,b=mps[i],mps[i+1]
    theta=np.einsum("aib,bjc->aijc",a,b,optimize=True)
    theta=np.einsum("uvij,aijc->auvc",gate.reshape(2,2,2,2),theta,optimize=True)
    dl,_,_,dr=theta.shape
    mat=theta.transpose(0,1,2,3).reshape(dl*2,2*dr)
    u,s,vh=np.linalg.svd(mat,full_matrices=False)
    keep=min(chi,len(s)); total=float(np.dot(s,s))
    discarded=float(np.dot(s[keep:],s[keep:])/total) if total else 0.0
    mps[i]=u[:,:keep].reshape(dl,2,keep)
    mps[i+1]=(s[:keep,None]*vh[:keep,:]).reshape(keep,2,dr)
    return discarded

def _swap(mps,i,chi):
    swap=np.zeros((2,2,2,2),dtype=np.complex128)
    for a in range(2):
        for b in range(2): swap[b,a,a,b]=1
    return _apply_two(mps,i,swap.reshape(4,4),chi)

def _apply_three(mps,start,angle,chi):
    a,b,c=mps[start:start+3]
    theta=np.einsum("aib,bjc,ckd->aijkd",a,b,c,optimize=True)
    phases=np.empty((2,2,2),dtype=np.complex128)
    for x in range(2):
        for y in range(2):
            for z in range(2):
                phases[x,y,z]=np.exp(1j*angle*((1-2*x)*(1-2*y)*(1-2*z)))
    theta*=phases[None,:,:,:,None]
    dl=theta.shape[0]; dr=theta.shape[-1]
    mat=theta.reshape(dl*2,4*dr)
    u,s,vh=np.linalg.svd(mat,full_matrices=False)
    keep=min(chi,len(s)); norm=float(np.dot(s,s))
    d1=float(np.dot(s[keep:],s[keep:])/norm) if norm else 0.0
    left=u[:,:keep].reshape(dl,2,keep)
    rest=(s[:keep,None]*vh[:keep,:]).reshape(keep,2,2,dr)
    mat2=rest.reshape(keep*2,2*dr)
    u2,s2,vh2=np.linalg.svd(mat2,full_matrices=False)
    keep2=min(chi,len(s2)); norm2=float(np.dot(s2,s2))
    d2=float(np.dot(s2[keep2:],s2[keep2:])/norm2) if norm2 else 0.0
    mps[start]=left
    mps[start+1]=u2[:,:keep2].reshape(keep,2,keep2)
    mps[start+2]=(s2[:keep2,None]*vh2[:keep2,:]).reshape(keep2,2,dr)
    return d1,d2

def _right_canonicalize(mps):
    for i in range(len(mps)-1,0,-1):
        a=mps[i]; dl,_,dr=a.shape
        u,s,vh=np.linalg.svd(a.reshape(dl,2*dr),full_matrices=False)
        rank=len(s)
        mps[i]=vh.reshape(rank,2,dr)
        transfer=u*s[None,:]
        mps[i-1]=np.einsum("aib,bc->aic",mps[i-1],transfer,optimize=True)
    return mps

def sample_mps(mps, count, seed):
    state=_right_canonicalize([x.copy() for x in mps])
    rng=random.Random(seed); out=[]
    for _ in range(count):
        vec=np.ones(1,dtype=np.complex128); bits=[]
        for tensor in state:
            v0=vec@tensor[:,0,:]; v1=vec@tensor[:,1,:]
            p0=float(np.vdot(v0,v0).real); p1=float(np.vdot(v1,v1).real)
            total=p0+p1
            if not math.isfinite(total) or total<=0: raise ValueError("invalid conditional MPS norm")
            bit=0 if rng.random()<p0/total else 1
            vec=(v0 if bit==0 else v1)/math.sqrt(p0 if bit==0 else p1)
            bits.append(bit)
        out.append("".join(map(str,bits)))
    return out

def initial_plus(n):
    v=np.array([1,1],dtype=np.complex128)/math.sqrt(2)
    return [v.reshape(1,2,1).copy() for _ in range(n)]

def run_circuit(n, terms, phase_map, chi, sample_count=0, seed=0):
    started=time.perf_counter(); order=ordering(n,[tuple(x["vertices"]) for x in terms])
    # MPS physical order is the optimized logical order. Keep both maps explicit.
    logical_to_pos={q:i for i,q in enumerate(order)}
    mps=initial_plus(n); disc=[]; swaps=0
    for item in terms:
        term=tuple(item["vertices"])
        logical=sorted(term,key=lambda q:logical_to_pos[q])
        pos=[logical_to_pos[q] for q in logical]
        # Bring the three logical wires together using adjacent SWAPs.
        for target_idx in (1,2):
            target=pos[target_idx]
            desired=pos[0]+target_idx
            while target>desired:
                d=_swap(mps,target-1,chi); disc.append(d); swaps+=1
                order[target-1],order[target]=order[target],order[target-1]
                logical_to_pos={q:i for i,q in enumerate(order)}
                target-=1
            pos=[logical_to_pos[q] for q in logical]
        angle=phase_map[str(item["phase_k"])]
        d1,d2=_apply_three(mps,pos[0],float(angle),chi); disc.extend((d1,d2))
        # Recompute maps after the swaps already recorded.
    samples=sample_mps(mps,sample_count,seed) if sample_count else []
    elapsed=time.perf_counter()-started
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"chi":chi,"samples":samples,"sample_count":len(samples),
            "discarded_weight_events":len(disc),"discarded_weight_max":max(disc,default=0.0),
            "discarded_weight_sum":float(sum(disc)),"swap_count":swaps,
            "ordering":order,"wall_seconds":elapsed,"peak_rss_platform_units":peak}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--contracts",required=True); p.add_argument("--phase-map")
    p.add_argument("--out",default="mps-chi4096-receipt.json")
    p.add_argument("--samples",type=int,default=0); p.add_argument("--seed",type=int,default=20270101)
    p.add_argument("--chi",type=int,nargs="*",default=list(CHI_VALUES))
    p.add_argument("--preflight-only",action="store_true")
    a=p.parse_args()
    bundle=json.loads(Path(a.contracts).read_text(encoding="utf-8"))
    missing=[]; rows=[]
    if not a.phase_map:
        missing.append("No preregistered integer-phase-to-radian mapping supplied; physical candidate MPS execution NOT RUN.")
    phase_map={}
    if a.phase_map:
        phase_map=json.loads(Path(a.phase_map).read_text(encoding="utf-8"))
    if not a.preflight_only and a.phase_map:
        required={str(x["phase_k"]) for c in bundle["circuits"] for x in c["cubic_terms"]}
        absent=sorted(required-set(phase_map))
        if absent: missing.append("Phase map missing labels: "+",".join(absent))
        else:
            for circuit in bundle["circuits"]:
                terms=circuit["cubic_terms"]
                for chi in a.chi:
                    result=run_circuit(circuit["n"],terms,phase_map,chi,a.samples,a.seed)
                    rows.append({"n":circuit["n"],"density_bp":circuit["density_target_basis_points"],**result})
    else:
        missing.append("Preflight-only mode: candidate circuit measurements NOT RUN.")
    receipt={"schema":SCHEMA,"chi_values_requested":a.chi,"circuits_attempted":len(rows),
      "results":rows,"ordering_method":"deterministic min-fill on primal interaction graph; logical-to-physical swaps",
      "quality_metrics":{"fidelity":"NOT RUN: independent exact state reference unavailable",
        "tvd":"NOT RUN: complete independently validated probability vector unavailable",
        "xeb":"NOT RUN: independent ideal probability oracle unavailable"},
      "resource_ledger":{"wall_seconds":"recorded per completed run only",
        "peak_rss":"recorded per completed run only","hardware":"GitHub runner environment not a target-device measurement"},
      "blockers":missing,"verdict":"ABSTAIN" if missing or not rows else "ABSTAIN"}
    Path(a.out).write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"circuits_attempted":len(rows),"verdict":receipt["verdict"],"blockers":missing}))
    return 0
if __name__=="__main__": raise SystemExit(main())
