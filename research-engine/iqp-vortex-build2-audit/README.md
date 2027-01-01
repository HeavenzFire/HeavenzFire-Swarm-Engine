# Independent Build 2 hard-contract verifier

This audit-only slice is isolated from Build 1 and does not alter its generator, sampler, verifier, contracts, receipts, or workflow.

## Frozen gate inputs

- Family/version: `iqp_cubic` / `iqp-vortex-cubic-v2`
- Cubic density: at least 0.25, computed as unique cubic triples divided by `C(n,3)`
- Nested cubic terms: forbidden; any nonempty `nested_cubic_terms` field fails
- Density spacing: exactly 0.15
- `a_metric.value`: exactly 0.498, with measured status, definition ID and raw observations
- Anticoncentration: exactly 2.000, with measured status, definition ID and raw observations
- Chi gate: measured value 4096 with raw observations
- Treewidth: at least 25, proven by a fractional bramble packing of order at least 26. The verifier checks connectedness, pairwise touching, and per-vertex fractional load <= 1. This is a mathematical lower-bound certificate, not a heuristic estimate.
- Resource ledger: <=3 attempts, <=3600 seconds/attempt, <=32 GiB peak memory/attempt, <=10,000 retained samples total, and SHA-256 output digests.

## Verdict semantics

- FAIL: an integrity or explicit hard-gate violation.
- ABSTAIN: required measured evidence or proof certificate is missing or unmeasured.
- PASS: every gate independently verifies. The verifier never upgrades claimed/inferred values to measured.

## Important boundary

The user-supplied scalar targets do not define the scientific estimators for `a_metric` or anticoncentration. This verifier therefore requires an explicit `definition_id` and raw observations but does not invent an estimator. A future version must independently implement the frozen estimators and uncertainty rules before those metrics can be considered scientifically certified. The fractional-bramble certificate is a sound sufficient proof of treewidth >=25; inability to supply one is ABSTAIN, not evidence that the graph has low treewidth.

The verifier is implemented independently in Python stdlib and imports no Build 1 generator, sampler, amplitude, or probability code. The included tests are synthetic verifier tests only; they do not constitute measured Build 2 evidence.
