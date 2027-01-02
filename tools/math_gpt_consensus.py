"""Auditable three-provider math consensus protocol; no network or credentials."""
from __future__ import annotations
import hashlib, json, math, re
from collections import Counter

PROVIDER_ORDER = ("gemini", "deepseek", "gpt")
CLASSES = ("blank", "refusal", "structured", "partial")
REFUSAL_MARKERS = ("i cannot", "i can't", "i am unable", "i’m unable", "i won't", "i will not", "cannot help", "can't help", "unable to assist")

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def classify(output):
    if output is None: return "blank"
    if isinstance(output, (dict, list)): return "structured"
    text = str(output).strip()
    if not text: return "blank"
    if any(marker in text.lower() for marker in REFUSAL_MARKERS): return "refusal"
    candidate = text
    if candidate.startswith("\`\`\`"):
        candidate = re.sub(r"^\\\`\\\`\\\`(?:json)?\\s*|\\s*\\\`\\\`\\\`$", "", candidate, flags=re.IGNORECASE)
    try: value = json.loads(candidate)
    except (TypeError, ValueError): return "partial"
    return "structured" if isinstance(value, (dict, list)) else "partial"

def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)): return None
    value = float(value)
    return value if math.isfinite(value) else None

def _median(values):
    ordered = sorted(values)
    if not ordered: return None
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid-1] + ordered[mid]) / 2

def evaluate(outputs, *, tolerance=1e-6):
    if not math.isfinite(tolerance) or tolerance < 0: raise ValueError("invalid tolerance")
    rows = list(outputs)
    if [r.get("provider") for r in rows] != list(PROVIDER_ORDER):
        raise ValueError("provider order must be Gemini -> DeepSeek -> GPT exactly")
    classified = [{"provider": r["provider"], "class": classify(r.get("output"))} for r in rows]
    counts = Counter(r["class"] for r in classified); total = len(classified)
    numeric = []
    for row in rows:
        out = row.get("output")
        value = _number(out.get("value")) if isinstance(out, dict) else _number(out)
        if value is not None: numeric.append({"provider": row["provider"], "value": value})
    psi = chi = agreement = disagreement = loss = q = None
    outliers = []
    if numeric:
        vals = [x["value"] for x in numeric]; center = _median(vals)
        deviations = [abs(v-center) for v in vals]; mad = _median(deviations) or 0.0
        cutoff = max(tolerance, 3.0 * 1.4826 * mad); inliers = []
        for item, dev in zip(numeric, deviations):
            if dev > cutoff:
                outliers.append({**item, "absolute_deviation": dev, "reason": "robust_median_absolute_deviation"})
            else: inliers.append(item)
        if not inliers: inliers, outliers = numeric, []
        psi = sum(x["value"] for x in inliers) / len(inliers)
        scale = max(1.0, abs(center)); chi = (max(vals)-min(vals))/scale
        agreement = sum(abs(v-center) <= max(tolerance, cutoff) for v in vals)/len(vals)
        pairs = [abs(vals[i]-vals[j])/scale for i in range(len(vals)) for j in range(i+1,len(vals))]
        disagreement = sum(pairs)/len(pairs) if pairs else 0.0
        loss = disagreement-agreement
        nearest = round(psi)
        if abs(psi-nearest) <= tolerance: q = int(nearest)
    h_hat = -sum((n/total)*math.log(n/total) for n in counts.values() if n)/total if False else -sum((n/total)*math.log(n/total) for n in counts.values() if n)
    weights = [1.0/total] * total
    entropy = -sum(w*math.log(w) for w in weights)
    receipt = {
        "schema":"heavenzfire.math-gpt-consensus.v1",
        "provider_order":list(PROVIDER_ORDER), "classification":classified,
        "class_counts":{name:counts[name] for name in CLASSES},
        "p_structured_empirical":counts["structured"]/total,
        "p_blank_or_refusal_empirical":(counts["blank"]+counts["refusal"])/total,
        "Psi_numeric_consensus":psi, "H_hat_class_entropy_nats":h_hat,
        "chi_normalized_numeric_gap":chi, "Q_integer_projection":q,
        "D_mean_pairwise_normalized_disagreement":disagreement,
        "A_fraction_within_robust_consensus_band":agreement, "L_D_minus_A":loss,
        "rho_diagonal_provider_weights":weights, "S_von_neumann_entropy_nats":entropy,
        "numeric_observations":numeric, "outliers":outliers, "tolerance":tolerance,
        "evidence_scope":"supplied_outputs_only_no_live_provider_calls"
    }
    digest=hashlib.sha256(hashlib.sha256(_canonical(receipt).encode("utf-8")).digest()).hexdigest()
    return {**receipt,"receipt_hash":digest}

def probability_rates(receipts):
    items=list(receipts)
    if not items: return {"n":0,"p_structured":None,"p_blank_or_refusal":None}
    return {"n":len(items),
            "p_structured":sum(r["p_structured_empirical"] for r in items)/len(items),
            "p_blank_or_refusal":sum(r["p_blank_or_refusal_empirical"] for r in items)/len(items)}
