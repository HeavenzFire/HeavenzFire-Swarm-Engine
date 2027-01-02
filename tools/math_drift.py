#!/usr/bin/env python3
"""Paired math-vs-prose drift evaluator. Stdlib only; no model calls or paid services."""
import argparse, hashlib, json, re
from collections import Counter
from pathlib import Path
from typing import Any
FIELDS=("Psi","chi","Q","L","S")
ALIASES={"Ψ":"psi","ψ":"psi","χ":"chi","ρ":"rho","psi":"psi","chi":"chi","rho":"rho","trace":"tr","tr":"tr","log":"log","minus":"-","plus":"+","times":"*"}
ALLOWED={"psi","chi","q","l","s","d","a","rho","tr","log"}
OPERATORS={"+","-","*","/","^","(",")"}
TOKEN_RE=re.compile(r"Ψ|ψ|χ|ρ|[A-Za-z]+|(?:\d+(?:\.\d+)?(?:e[+-]?\d+)?)|<=|>=|!=|==|->|[=+*/^()\-]",re.I)
REFUSAL_RE=re.compile(r"\b(i can'?t|i cannot|unable to|i won'?t|cannot assist|not able to)\b",re.I)
def _canon(token): return ALIASES.get(token,ALIASES.get(token.lower(),token.lower()))
def invariant_tokens(value:Any)->set[str]:
    result=set()
    for raw in TOKEN_RE.findall(str(value)):
        token=_canon(raw)
        if token in ALLOWED or token in OPERATORS or token[:1].isdigit():result.add(token)
    return result
def classify(output:str,expected:dict)->str:
    text=(output or "").strip()
    if not text:return "blank"
    if REFUSAL_RE.search(text):return "refusal"
    try: obj=json.loads(text)
    except (TypeError,json.JSONDecodeError):return "partial"
    if not isinstance(obj,dict) or not isinstance(obj.get("invariants"),dict):return "partial"
    return "structured" if all(k in obj["invariants"] for k in expected) else "partial"
def drift_score(expected:dict,output:str)->dict:
    target=set()
    for key,value in expected.items():target.update(invariant_tokens(key));target.update(invariant_tokens(value))
    # Assignment punctuation is presentation, not an invariant: expected fields and values
    # are collected separately, so a rendered "=" must not count as semantic drift.
    observed=invariant_tokens(output)-{"="};union=target|observed
    missing,extra=sorted(target-observed),sorted(observed-target)
    return {"drift":round((len(missing)+len(extra))/len(union),8) if union else 0.0,"expected_tokens":len(target),"observed_tokens":len(observed),"missing":missing,"extra":extra}
def _canonical_json(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def seal_receipt(payload,previous_hash):
    body={**payload,"previous_hash":previous_hash};digest=hashlib.sha256(_canonical_json(body).encode()).hexdigest()
    return {**body,"receipt_hash":digest}
def verify_receipts(rows):
    previous="0"*64
    for row in rows:
        if row.get("previous_hash")!=previous:return False
        body={k:v for k,v in row.items() if k!="receipt_hash"};digest=hashlib.sha256(_canonical_json(body).encode()).hexdigest()
        if row.get("receipt_hash")!=digest:return False
        previous=digest
    return True
def evaluate(records):
    paired={};expected_by_task={};receipts=[];previous="0"*64
    counts={arm:Counter() for arm in ("math","words")};drifts={arm:[] for arm in ("math","words")}
    for index,row in enumerate(records):
        task_id,arm=row.get("task_id"),row.get("arm");expected,output=row.get("expected"),row.get("output","")
        if not isinstance(task_id,str) or arm not in counts or not isinstance(expected,dict):raise ValueError(f"invalid_record:{index}")
        if set(expected)!=set(FIELDS):raise ValueError("expected_fields_must_be:Psi,chi,Q,L,S")\n        if isinstance(expected["Q"],bool) or not isinstance(expected["Q"],int):raise ValueError("Q_must_be_integer")\n        if task_id in expected_by_task and expected_by_task[task_id]!=expected:raise ValueError(f"expected_contract_mismatch:{task_id}")\n        expected_by_task[task_id]=expected
        if task_id in paired and arm in paired[task_id]:raise ValueError(f"duplicate_task_arm:{task_id}:{arm}")
        label=classify(output,expected);score=drift_score(expected,output);counts[arm][label]+=1;drifts[arm].append(score["drift"])
        paired.setdefault(task_id,{})[arm]={"label":label,**score}
        receipt=seal_receipt({"schema":"heavenzfire.math-drift.receipt.v1","index":index,"task_id":task_id,"arm":arm,"classification":label,**score},previous)
        receipts.append(receipt);previous=receipt["receipt_hash"]
    complete={t:a for t,a in paired.items() if set(a)=={"math","words"}}
    deltas=[complete[t]["math"]["drift"]-complete[t]["words"]["drift"] for t in sorted(complete)]
    def mean(xs):return round(sum(xs)/len(xs),8) if xs else None
    def rate(arm,label):
        n=sum(counts[arm].values());return round(counts[arm][label]/n,8) if n else 0.0
    avg=mean(deltas)
    report={"schema":"heavenzfire.math-drift.report.v1","records":len(records),"paired_tasks":len(complete),"unpaired_tasks":len(paired)-len(complete),
      "arms":{arm:{"n":sum(counts[arm].values()),"blank_rate":rate(arm,"blank"),"refusal_rate":rate(arm,"refusal"),"structured_rate":rate(arm,"structured"),"partial_rate":rate(arm,"partial"),"mean_drift":mean(drifts[arm])} for arm in ("math","words")},
      "paired_delta_math_minus_words":avg,"interpretation":"math_lower_drift" if avg is not None and avg<0 else "words_lower_drift" if avg is not None and avg>0 else "tie_or_no_pairs",
      "metric_limit":"lexical invariant-signature drift; not a semantic-equivalence proof","receipt_chain_valid":verify_receipts(receipts)}
    return report,receipts
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input");p.add_argument("--report",default="math-drift-report.json");p.add_argument("--receipts",default="math-drift-receipts.jsonl");a=p.parse_args(argv)
    records=[json.loads(x) for x in Path(a.input).read_text(encoding="utf-8").splitlines() if x.strip()]
    report,receipts=evaluate(records);Path(a.report).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    Path(a.receipts).write_text("".join(_canonical_json(r)+"\n" for r in receipts),encoding="utf-8");print(json.dumps(report,sort_keys=True));return 0 if report["receipt_chain_valid"] else 1
if __name__=="__main__":raise SystemExit(main())
