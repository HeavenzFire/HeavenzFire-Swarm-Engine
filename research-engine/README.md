# HeavenzFire Research Engine

A reproducible research system whose numerical claims are independently checked and whose evidence travels with each experiment.

**This commit establishes the architecture and evidence contract. It does not claim that the scientific modules are implemented or that any new result has been replicated.**

## Modules

| Module | Responsibility | Required evidence |
|---|---|---|
| `tl_engine` | Exact, vectorized Temperley–Lieb (TL) signal evaluation; target measured range through n=26 | Raw signals, wall time, peak memory, environment, independent small-instance agreement |
| `tait_graph` | Construct planar Tait graphs and validate graph/embedding invariants | Vertex/edge/component/face counts, Euler residual, fixtures and counterexamples |
| `treewidth` | Exact treewidth for tractable instances; min-fill upper bound for larger instances | Method and bound class reported separately; exact results never inferred from heuristic bounds |
| `contraction` | Compare reverse-time ordering with min-fill on identical factor graphs | Instance hashes, complete elimination orders, merged width, modeled cost, measured runtime |
| `benchmark` | Compute HF-STJ and HFI from declared inputs | Versioned formula, units, inputs, uncertainty, and explicit calculated-vs-measured labels |
| `fabric` | Route real inference to Qwen, Llama and Gemma | Provider/model identity, prompt/input hash, raw output, latency, token counts, receipts |
| `verifier` | Independently recompute numerical claims and generate counterexamples | Separate implementation, fixtures, raw discrepancies, pass/fail/abstain |

## Verification protocol

1. Freeze the experiment specification, input bytes, parameters, seed and source revision.
2. The target engine executes and emits raw outputs plus a receipt.
3. An independent implementation recomputes numerical results. It must not import the target implementation's numerical core.
4. Inference engines may review assumptions, interpretation, code structure and possible counterexamples. They do not adjudicate numerical correctness.
5. Any mismatch is preserved verbatim as a discrepancy artifact. A correction is made on a branch and rerun against the same frozen instance.
6. The final verdict is `pass`, `fail`, or `abstain`; missing evidence never defaults to pass.

## Receipt contract

Every experiment emits a JSON receipt conforming to [experiment-receipt.schema.json](schemas/experiment-receipt.schema.json). Raw outputs are stored as immutable artifacts and referenced by content hash. Receipts form an append-only hash chain; canonicalization and hash exclusion rules are specified in [VERIFICATION.md](VERIFICATION.md).

## Scientific language rules

- **Measured:** directly observed by an executed experiment with raw evidence.
- **Calculated:** derived from declared inputs and a versioned formula.
- **Inferred:** interpretation not directly measured.
- **Claimed:** asserted but not yet independently verified.
- **Unknown:** unavailable or unresolved.
- **Pass:** all required checks independently reproduced.
- **Fail:** a required check contradicts the acceptance criterion.
- **Abstain:** execution, evidence, or verification is incomplete or ambiguous.

HF-STJ and HFI are research metrics, not evidence of quantum advantage. A calculated classical/quantum cost comparison must not be described as a measured speedup or practical advantage.

## Initial implementation sequence

1. Receipt schema, canonical serialization, hashing, and verifier fixtures.
2. Tait graph construction and Euler/embedding validation.
3. Exact small-instance TL evaluator plus independent reference implementation.
4. Vectorized TL evaluator and measured scaling through n=26, if resources permit.
5. Treewidth exact/upper-bound split and matched-instance contraction comparisons.
6. HF-STJ/HFI calculation with versioned formulas and sensitivity analysis.
7. Real multi-model inference adapter and fabric receipts.
8. Pareto search and equal-budget synergy ablation, only after the above foundations pass.

## Non-goals and constraints

- No telemetry, remote analytics, hidden uploads, or default outbound egress.
- No model-generated numerical verdicts.
- No substituting queued jobs, mock workers, model registrations, or synthetic responses for inference.
- No mixing exact treewidth with heuristic upper bounds.
- No claiming scientific novelty or quantum advantage without a separate prior-art and empirical case.
- Provider adapters are replaceable; the receipt and verification contracts are provider-independent.
