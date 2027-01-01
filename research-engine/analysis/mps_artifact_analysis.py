"""Strict validation and seed-stratified summaries for cubic-v2 MPS artifacts."""
import argparse
import itertools
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

SEEDS=("HeavenzFire-proof-v1","HeavenzFire-replication-v2","HeavenzFire-replication-v3")
N_VALUES=(8,10,12,14,16,18)
DENSITIES=(0.1,1/3)
ORDERINGS=("natural","reverse","span_local_opt")
CHI_VALUES=(64,128,256)
NUMERIC=("mps_seconds","exact_seconds","raw_discarded_squared_weight_sum",
"relative_discarded_weight_sum","max_relative_discarded_weight","norm_before_normalization",
"pre_normalization_norm_deviation","state_fidelity","linear_xeb",
"max_scaled_ideal_probability","mps_probability_sum")
SUMMARY=("state_fidelity","linear_xeb","mps_seconds","exact_seconds",
"max_relative_discarded_weight","pre_normalization_norm_deviation","truncation_count","swap_count")

def _num(row,field,index):
    x=row.get(field)
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):
        raise ValueError(f"row {index}: {field} must be finite numeric")
    return float(x)

def validate(report):
    if report.get("complete") is not True:
        raise ValueError("incomplete/checkpoint-only artifact is not admissible")
    if tuple(report.get("seeds",())) != SEEDS:
        raise ValueError("unexpected seed namespaces")
    groups=len(SEEDS)*len(N_VALUES)*len(DENSITIES)
    if report.get("expected_circuit_groups") != groups or report.get("completed_circuit_groups") != groups:
        raise ValueError("circuit-group completion mismatch")
    rows=report.get("results")
    if not isinstance(rows,list): raise ValueError("results must be a list")
    expected=set(itertools.product(SEEDS,N_VALUES,DENSITIES,ORDERINGS,CHI_VALUES))
    seen=set(); hashes={}; owners={}
    for i,row in enumerate(rows):
        if not isinstance(row,dict): raise ValueError(f"row {i}: expected object")
        key=(row.get("seed"),row.get("n"),row.get("cubic_density"),row.get("ordering"),row.get("chi"))
        if key not in expected: raise ValueError(f"row {i}: unexpected grid key")
        if key in seen: raise ValueError(f"row {i}: duplicate grid key")
        seen.add(key)
        digest=row.get("circuit_sha256")
        if not isinstance(digest,str) or len(digest)!=64:
            raise ValueError(f"row {i}: invalid circuit hash")
        try: int(digest,16)
        except ValueError as e: raise ValueError(f"row {i}: invalid circuit hash") from e
        circuit=key[:3]
        if hashes.setdefault(circuit,digest)!=digest:
            raise ValueError(f"row {i}: circuit hash differs across MPS settings")
        if owners.setdefault(digest,circuit)!=circuit:
            raise ValueError(f"row {i}: hash reused across circuits")
        vals={field:_num(row,field,i) for field in NUMERIC}
        if vals["mps_seconds"]<0 or vals["exact_seconds"]<0: raise ValueError(f"row {i}: negative runtime")
        if not -1e-10<=vals["state_fidelity"]<=1+1e-8: raise ValueError(f"row {i}: fidelity out of bounds")
        if abs(vals["mps_probability_sum"]-1)>1e-8: raise ValueError(f"row {i}: probabilities not normalized")
        if not -1e-12<=vals["max_relative_discarded_weight"]<=1+1e-8:
            raise ValueError(f"row {i}: relative discarded weight out of bounds")
        for field in ("truncation_count","swap_count","svd_decomposition_count","svd_fallback_count"):
            v=row.get(field)
            if isinstance(v,bool) or not isinstance(v,int) or v<0: raise ValueError(f"row {i}: invalid {field}")
        if row["svd_fallback_count"]>row["svd_decomposition_count"]:
            raise ValueError(f"row {i}: SVD fallback count exceeds decompositions")
        if not isinstance(row.get("svd_backend"),str) or not row["svd_backend"]:
            raise ValueError(f"row {i}: missing SVD backend provenance")
    if seen!=expected: raise ValueError(f"missing {len(expected-seen)} expected grid cells")
    if len(rows)!=324 or len(hashes)!=36: raise ValueError("expected 324 measurements and 36 circuits")
    return rows

def _summary(rows):
    out={"measurements":len(rows)}
    for field in SUMMARY:
        xs=[float(r[field]) for r in rows]
        out[field]={"min":min(xs),"median":statistics.median(xs),"max":max(xs)}
    return out

def build_summary(report):
    rows=validate(report)
    seed_rows=defaultdict(list); seed_arm=defaultdict(list); arms=defaultdict(list)
    for r in rows:
        seed_rows[r["seed"]].append(r)
        arm=(r["n"],r["cubic_density"],r["ordering"],r["chi"])
        seed_arm[(r["seed"],)+arm].append(r); arms[arm].append(r)
    return {
      "schema":"heavenzfire.mps-artifact-analysis.v1","validation":"PASS",
      "measurement_count":len(rows),"unique_circuit_count":len({r["circuit_sha256"] for r in rows}),
      "seeds":list(SEEDS),
      "per_seed":{s:{"measurements":len(seed_rows[s]),
        "circuits":len({r["circuit_sha256"] for r in seed_rows[s]}),**_summary(seed_rows[s])} for s in SEEDS},
      "per_seed_arm":[{"seed":k[0],"n":k[1],"density":k[2],"ordering":k[3],"chi":k[4],**_summary(v)}
        for k,v in sorted(seed_arm.items())],
      "across_seed_descriptive":[{"n":k[0],"density":k[1],"ordering":k[2],"chi":k[3],**_summary(v),
        "seed_values":[{"seed":r["seed"],"state_fidelity":r["state_fidelity"],"linear_xeb":r["linear_xeb"]}
          for r in sorted(v,key=lambda x:x["seed"])]} for k,v in sorted(arms.items())],
      "interpretation_limits":[
        "Seed namespaces are deterministic computational replications, not hardware runs.",
        "Across-seed summaries are descriptive; no inferential confidence intervals are claimed.",
        "Linear XEB is a distribution-overlap diagnostic, not sampled hardware XEB.",
        "No quantum advantage or complexity-theoretic result is established."]
    }

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("input",type=Path)
    p.add_argument("--output",type=Path,default=Path("mps-analysis-summary.json")); a=p.parse_args()
    result=build_summary(json.loads(a.input.read_text(encoding="utf-8")))
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(f"validated {result['measurement_count']} measurements; wrote {a.output}")

if __name__=="__main__": main()
