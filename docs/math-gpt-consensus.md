# Math-GPT consensus lane

Branch-only protocol scaffold. It evaluates supplied provider outputs; it does
not call Gemini, DeepSeek, or GPT, and does not claim live inference.

## Metrics
- Provider order: Gemini -> DeepSeek -> GPT; GPT adjudicates but does not erase dissent.
- Ψ: mean of numeric inliers retained by median/MAD outlier gate.
- Ĥ: empirical Shannon entropy of observed output classes, in nats.
- χ: normalized numeric spread (max-min)/max(1,abs(median)); χ=0 for exact agreement.
- Q ∈ ℤ: nearest-integer projection only within tolerance; otherwise null.
- D: mean pairwise normalized disagreement; A: fraction within robust consensus band; L=D-A.
- ρ: diagonal equal-weight provider density matrix. S=-Tr(ρ log ρ)=ln(3) nats.
  This is provider-slot entropy, not semantic uncertainty.
- Outliers remain explicit with provider, value, deviation and reason; never genericized.

## Classification and probability
classify(out) returns blank/refusal/structured/partial. Structured means a JSON
object or array (or parsed dict/list); ordinary prose is partial. Rates are
empirical frequencies over supplied outputs, not calibrated future probabilities.
Population estimates need a representative corpus of independent receipts.

## Receipt
receipt_hash = SHA256(SHA256(canonical(R without receipt_hash))).
Canonical JSON uses sorted keys, compact separators, UTF-8, rejects NaN.
The receipt labels its scope as supplied outputs only. Provider transport is
not implemented and requires separate authorization and verification.

## Test
python3 -m unittest discover -s tests -p 'test_math_gpt_consensus.py' -v

No provider keys, paid calls, network access, merge, or main writes.
