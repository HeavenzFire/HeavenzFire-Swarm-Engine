# Tensor-network attacker — isolated candidate lane

Status: **implementation slice; execution NOT RUN; verdict ABSTAIN**.

This lane is based on protocol anchor `60565bb52c2324d353e1629b2fdaa3a610215b86` and does not edit the frozen protocol, sampler, verifier, integration receipt, or incident `757b2b9`.

## Contract interpretation

The candidate contract's cubic density is the **3-uniform hypergraph density**:

`rho_3 = |T| / C(n,3)`

It is not the ordinary edge density of the primal graph. The primal graph joins two variables that co-occur in any cubic term. A K26 primal-graph witness certifies treewidth at least 25. The elimination ordering is an upper-bound certificate; the planner does not call a heuristic width an exact treewidth unless the primal graph is complete.

Frozen targets: n=30/40/50; rho_3 >= 0.25; K26 witness; no duplicate/nested cubic terms; delta=`0.15`; a=`0.498`; anticoncentration A2=`2.000`; MPS ceiling chi=4096. The supplied candidate contract does not define observables for delta or a, so this implementation preserves them as opaque contract parameters and leaves those gates ABSTAIN.

## Implemented

- Deterministic min-fill and min-degree elimination-path heuristics with stable tie-breaking.
- Memory-cap-driven variable slicing, exact slice count, structural peak-intermediate estimate, and operation-count estimate.
- Exact binary-factor contraction kernel for small explicit fixtures, including sliced contraction.
- Input validation for 3-uniform terms, density, duplicate terms, K26 witness, and elimination upper bound.
- Scoring helpers for linear XEB, plug-in descriptive TVD, squared Bhattacharyya distribution fidelity, and collision-moment A2, requiring a complete normalized probability vector.
- Fail-closed receipt template and branch-only GitHub Actions test/artifact workflow.

## Deliberate limits

The cubic candidate's phase-label-to-angle semantics are not specified. No candidate-specific IQP factor adapter, sampling loop, independent ideal-probability oracle, MPS chi=4096 run, Pauli-path implementation, or raw sample stream is supplied here. Therefore the planner is a real structural path optimizer, and the factor kernel is a real exact contraction primitive, but neither is represented as an executed candidate attack. The receipt must remain **ABSTAIN / NOT RUN** until the missing model semantics, independent oracle, raw samples, and equal-cap measured runs exist.

TVD is reported as plug-in descriptive only; it is not an advantage gate. `distribution_fidelity_squared_bhattacharyya` is a classical distribution-overlap statistic, not quantum-state fidelity. XEB, TVD, fidelity, and A2 helpers are scoring functions only; they do not manufacture an oracle or sample provenance.

## Local verification

From repository root:

```bash
python -m unittest discover -s research-engine/iqp-cubic-advantage-candidate-v1/tests -v
python research-engine/iqp-cubic-advantage-candidate-v1/tensor_network_attacker.py --write-receipt artifacts/tn-attacker-receipt.json
```

The CLI exits with code 3 because the honest receipt verdict is ABSTAIN. CI explicitly accepts that code after generating the receipt. Passing unit tests validates implementation fixtures only; it does not pass the classical-hardness, fidelity, XEB/TVD, MPS, or resource-comparison gates.
