# Math corpus lane 24/48

## Scope
- Repository: HeavenzFire/HeavenzFire-Swarm-Engine
- Branch: feat/math-corpus-20270102
- Base: 2bd8ff4466c5f6c88f5c27af965f32add80d6907
- Corpus: 100 paired examples, 10 task families, 10 examples per family.
- Each pair includes prose, math-only expression, and a reference answer.

## Token measurement
Tokenizer: deterministic Unicode whitespace split (Python str.split), not a model-specific tokenizer.

| Measure | Count |
|---|---:|
| Pairs | 100 |
| Prose whitespace tokens | 590 |
| Math whitespace tokens | 100 |
| Δ math − prose | -490 |
| Relative change vs prose | -83.05% |

Interpretation: this is a formatting/token-count baseline only. It does not establish semantic equivalence for every model, model-tokenizer savings, improved completion rates, or live inference performance. Model inference is not run; paid spend is zero.

## Evidence outputs
- Per-pair JSONL receipts include token counts, signed delta, SHA-256 digests, reference answer, and explicit non-inference status.
- Summary JSON reconciles totals from all 100 receipts.
- Tests cover count, unique IDs, family balance, tokenizer determinism, receipt reconciliation, no-inference labeling, and malformed corpus rejection.

## CI
Branch-push workflow: .github/workflows/math-corpus.yml. It runs the focused unittest module and emits receipts as a 14-day artifact. CI result remains unverified until GitHub Actions reports completion on the exact branch head.
