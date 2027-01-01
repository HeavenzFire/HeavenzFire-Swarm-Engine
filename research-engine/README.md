# HeavenzFire Research Engine

A reproducible research system whose numerical claims are independently checked and whose evidence travels with each experiment.

**Implemented in this branch:** SHA-256 receipts and chain verification, supplied-embedding Euler validation, min-fill treewidth upper bounds, bounded exact treewidth, and matched-graph contraction-order comparison. These are foundational components, not a completed research engine.

## Modules

| Module | Current implementation | Evidence boundary |
|---|---|---|
| `receipt` | Deterministic JSON hashing, SHA-256 receipts, predecessor-chain and tamper checks | Hash integrity only; provenance still requires trusted execution |
| `tait_graph` | Connected-component count and Euler invariant validation | Requires a supplied planar embedding/face count; does not construct a planar embedding |
| `treewidth` | Min-fill heuristic upper bound; exhaustive exact search up to 9 vertices | Exact results only for completed bounded searches; larger cases abstain |
| `contraction` | Reverse-time order vs min-fill on identical graph scopes | Modeled sum of `2^(bag size)`, not runtime or memory |
| `tl_engine` | Not implemented | Exact braid conventions and original evaluator source must be pinned first |
| `benchmark` | Not implemented | HF-STJ/HFI formula definitions and units must be supplied/versioned |
| `fabric` | Not implemented in this package | Only real inference calls with raw output receipts qualify |
| `verifier` | Separately implemented receipt hashing, Euler recomputation and bounded exhaustive treewidth reference | Independent checks cover fixtures only; full independent TL numerical verifier remains pending |

## Run tests

The independent verifier lives under `research-engine/verifier` and deliberately recomputes receipt hashes, Euler residuals and small-graph treewidth without calling the corresponding core routines.

The branch CI workflow runs these deterministic checks on pushes to this implementation branch.

Node.js 20 or later; no third-party dependencies required for the current core tests:

```sh
npm run test:research
```

Equivalent direct command:

```sh
node --test research-engine/core/*.test.mjs research-engine/verifier/*.test.mjs
```

## Verification protocol

1. Freeze the experiment specification, input bytes, parameters, seed and source revision.
2. The target engine executes and emits raw outputs plus a receipt.
3. An independent implementation recomputes numerical results. It must not import the target implementation's numerical core.
4. Inference engines may review assumptions, interpretation, code structure and possible counterexamples. They do not adjudicate numerical correctness.
5. Any mismatch is preserved verbatim as a discrepancy artifact. A correction is made on a branch and rerun against the same frozen instance.
6. The final verdict is `pass`, `fail`, or `abstain`; missing evidence never defaults to pass.

## Scientific language rules

- **Measured:** directly observed by an executed experiment with raw evidence.
- **Calculated:** derived from declared inputs and a versioned formula.
- **Inferred:** interpretation not directly measured.
- **Claimed:** asserted but not yet independently verified.
- **Unknown:** unavailable or unresolved.
- **Pass:** all required checks independently reproduced.
- **Fail:** a required check contradicted the acceptance criterion.
- **Abstain:** execution, evidence, or verification is incomplete or ambiguous.

HF-STJ and HFI are research metrics, not evidence of quantum advantage. A calculated classical/quantum cost comparison must not be described as a measured speedup or practical advantage.

## Remaining implementation sequence

1. Tait graph construction and independent embedding/face enumeration.
2. Exact small-instance TL evaluator plus independent reference implementation.
3. Vectorized TL evaluator and measured scaling through n=26, if resources permit.
4. HF-STJ/HFI calculations with versioned formulas and sensitivity analysis.
5. Real multi-model inference adapter and fabric receipts.
6. Pareto search and equal-budget synergy ablation, only after the above foundations pass.

## Non-goals and constraints

- No telemetry, remote analytics, hidden uploads, or default outbound egress.
- No model-generated numerical verdicts.
- No substituting queued jobs, mock workers, model registrations, or synthetic responses for inference.
- No mixing exact treewidth with heuristic upper bounds.
- No claiming scientific novelty or quantum advantage without a separate prior-art and empirical case.
- Provider adapters are replaceable; the receipt and verification contracts are provider-independent.
