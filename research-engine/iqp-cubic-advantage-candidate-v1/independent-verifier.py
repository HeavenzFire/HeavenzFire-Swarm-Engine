#!/usr/bin/env python3
"""Independent cubic-candidate verifier; no import from generator."""
from __future__ import annotations
import argparse,hashlib,itertools,json,math,unicodedata
from pathlib import Path
VERSION="hf-iqp-cubic-candidate-independent-verifier/1.0.1"\nGENERATOR_VERSION="hf-iqp-cubic-candidate-generator/1.0.1"
SEED="HEAVENZFIRE-IQP-CUBIC-ADVANTAGE-CANDIDATE-V1-20270101"; DOMAIN="HF-IQPCV1"
CORE=tuple(range(26)); SIZES=(30,40,50); DENSITIES=(2500,3000,3500)

def canonical(x):
    def check(v):
        if isinstance(v,float): raise TypeError("float forbidden")
        if isinstance(v,str):
            if unicodedata.normalize("NFC",v)!=v or any(0xD800<=ord(c)<=0xDFFF for c in v): raise ValueError("noncanonical string")
        elif isinstance(v,dict):
            for k,z in v.items():
                if not isinstance(k,str): raise TypeError("non-string key")
                check(k);check(z)
        elif isinstance(v,list):
            for z in v:check(z)
        elif isinstance(v,int) and not isinstance(v,bool):
            if abs(v)>(1<<53)-1:raise ValueError("unsafe integer")
        elif v is not None and not isinstance(v,bool):raise TypeError("unsupported value")
    check(x)
    def out(v):
        if isinstance(v,dict):return "{"+",".join(json.dumps(k,ensure_ascii=False)+":"+out(v[k]) for k in sorted(v,key=lambda q:q.encode("utf-16-be")))+"}"
        if isinstance(v,list):return "["+",".join(out(z) for z in v)+"]"
        return json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return out(x).encode()
def sha(b):return "sha256:"+hashlib.sha256(b).hexdigest()
def expected_terms(n,bp):
    all_t=list(itertools.combinations(range(n),3)); chosen={(*p,25) for p in itertools.combinations(range(25),2)}
    need=math.ceil(len(all_t)*bp/10000); ranked=[]
    for t in all_t:
        if t in chosen:continue
        b=(DOMAIN+"|TERM|"+SEED+"|"+"|".join(map(str,t))).encode()
        ranked.append((hashlib.sha256(b).digest(),t))
    ranked.sort(key=lambda x:(x[0],x[1]));chosen.update(t for _,t in ranked[:max(0,need-len(chosen))])
    return sorted(chosen)
def replay_width(n,terms,order):
    g=[set() for _ in range(n)]
    for t in terms:
        for a,b in itertools.combinations(t,2):g[a].add(b);g[b].add(a)
    active=set(range(n));w=0
    if sorted(order)!=list(range(n)):raise ValueError("elimination order invalid")
    for v in order:
        ns=g[v]&active;w=max(w,len(ns))
        for a,b in itertools.combinations(sorted(ns),2):g[a].add(b);g[b].add(a)
        active.remove(v)
    return w
def verify(c):
    if not isinstance(c,dict): raise ValueError("circuit must be an object")
    if c.get("schema")!="heavenzfire.iqp-cubic-advantage-candidate/1" or c.get("family")!="iqp_cubic":
        raise ValueError("schema/family mismatch")
    if c.get("version")!="iqp-cubic-advantage-candidate-v1" or c.get("generator_version")!=GENERATOR_VERSION:
        raise ValueError("contract/generator version mismatch")
    n=c.get("n");bp=c.get("density_target_basis_points")
    if isinstance(n,bool) or n not in SIZES or isinstance(bp,bool) or bp not in DENSITIES:
        raise ValueError("unsupported n/density")
    if c.get("seed")!=SEED or c.get("bit_order")!="qubit_0_most_significant":
        raise ValueError("seed/bit-order mismatch")
    if c.get("interaction_order")!=3 or c.get("coefficient_policy")!="sha256-domain-separated-integer-phase-k-mod-9":
        raise ValueError("interaction/coefficient policy mismatch")
    targets={"cubic_density_min":"0.25","treewidth_lower_bound_min":25,"delta":"0.15",
      "a":"0.498","anticoncentration_A2":"2.000","mps_chi_max":4096}
    if c.get("candidate_targets")!=targets: raise ValueError("frozen candidate targets mismatch")
    semantics={"delta":"UNSPECIFIED_BY_REQUEST","a":"UNSPECIFIED_BY_REQUEST",
      "anticoncentration":"A2=2^n*sum(p_x^2); see ANTICONCENTRATION.md"}
    if c.get("target_semantics")!=semantics: raise ValueError("target semantics mismatch")
    if c.get("nesting_policy")!="unique_uniform_3_subsets_no_proper_subset_nesting":
        raise ValueError("nested-cubic policy mismatch")
    raw_terms=c.get("cubic_terms")
    if not isinstance(raw_terms,list): raise ValueError("cubic_terms must be an array")
    terms=[]
    for item in raw_terms:
        if not isinstance(item,dict) or not isinstance(item.get("vertices"),list):
            raise ValueError("cubic term must contain a vertices array")
        t=tuple(item["vertices"])
        if len(t)!=3 or any(not isinstance(x,int) or isinstance(x,bool) for x in t):
            raise ValueError("nested/non-cubic support: every support must be exactly three integer vertices")
        if tuple(sorted(t))!=t or t[0]<0 or t[-1]>=n:
            raise ValueError("invalid cubic support ordering/range")
        terms.append(t)
    if terms!=sorted(set(terms)): raise ValueError("duplicate or unsorted cubic supports")
    # Equal-cardinality 3-subsets cannot properly contain one another; enforcing
    # exact cardinality plus uniqueness is the structural no-nesting proof.
    if terms!=expected_terms(n,bp): raise ValueError("independent triple enumeration mismatch")
    for item,t in zip(raw_terms,terms):
        b=(DOMAIN+"|PHASE|"+SEED+"|"+"|".join(map(str,t))).encode()
        if item.get("phase_k")!=int.from_bytes(hashlib.sha256(b).digest()[:8],"big")%9:
            raise ValueError("phase mismatch")
    possible=math.comb(n,3)
    if len(terms)*4<possible: raise ValueError("cubic density below 0.25")
    if c.get("core_clique_witness")!=list(CORE): raise ValueError("K26 witness mismatch")
    pairs={(a,b) for t in terms for a,b in itertools.combinations(t,2)}
    if pairs!=set(itertools.combinations(range(n),2)): raise ValueError("complete K_n primal witness invalid")
    cert=c.get("graph_certificate")
    if not isinstance(cert,dict): raise ValueError("graph certificate missing")
    expected_counts={"primal_vertex_count":n,"primal_edge_count":math.comb(n,2),
      "cubic_term_count":len(terms),"possible_cubic_term_count":possible,
      "cubic_density_numerator":len(terms),"cubic_density_denominator":possible}
    for key,value in expected_counts.items():
        if cert.get(key)!=value: raise ValueError("graph certificate count mismatch: "+key)
    if cert.get("lower_bound_witness")!="K_n_primal_complete":
        raise ValueError("complete primal lower-bound witness label mismatch")
    if cert.get("primal_complete_witness")!=list(range(n)):
        raise ValueError("complete primal witness mismatch")
    if cert.get("treewidth_lower_bound")!=n-1 or cert.get("exact_treewidth")!=n-1:
        raise ValueError("exact treewidth certificate mismatch")
    upper=replay_width(n,terms,cert.get("elimination_order",[]))
    if upper!=cert.get("treewidth_upper_bound") or upper!=n-1:
        raise ValueError("treewidth upper bound replay mismatch")
    unsigned=dict(c);claimed=unsigned.pop("circuit_sha256",None)
    if not isinstance(claimed,str) or sha(canonical(unsigned))!=claimed:
        raise ValueError("circuit hash mismatch")
    return {"n":n,"density_target_basis_points":bp,"terms":len(terms),"possible_terms":possible,
      "treewidth_lower_bound":n-1,"treewidth_upper_bound":upper,"exact_treewidth":n-1,
      "circuit_sha256":claimed,"status":"PASS"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--contracts",default="cubic-candidate-contracts.json");p.add_argument("--receipt",default="cubic-candidate-receipt.json");a=p.parse_args()
    bundle=json.loads(Path(a.contracts).read_text(encoding="utf-8"));rows=[verify(c) for c in bundle["circuits"]]
    if len(rows)!=len(SIZES)*len(DENSITIES):raise ValueError("incomplete size/density matrix")
    receipt={"schema":"heavenzfire.iqp-cubic-advantage-candidate/1","verifier_version":VERSION,
      "independent_contract_verification":"PASS","circuits":rows,
      "classical_screening":{"mps_chi_4096":"NOT_RUN","tensor_network":"NOT_RUN","pauli_path":"NOT_RUN"},
      "anticoncentration":"NOT_RUN","noise_density_sweep":"NOT_RUN","xeb_tvd":"NOT_RUN","device_execution":"NOT_RUN",
      "resource_ledger":"NOT_RUN","verdict":"ABSTAIN",
      "abstentions":["MPS/TN/Pauli-path implementations and runs absent","delta/a observable semantics unresolved",
        "No validated ideal probabilities or IID streams","Noise calibration, QPU, XEB/TVD and measured resource evidence NOT RUN"]}
    Path(a.receipt).write_bytes(canonical(receipt));print(json.dumps({"verified_contracts":len(rows),"verdict":"ABSTAIN"}))
if __name__=="__main__":main()
