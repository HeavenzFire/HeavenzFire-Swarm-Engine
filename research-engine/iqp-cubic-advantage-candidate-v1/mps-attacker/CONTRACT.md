# MPS chi=4096 attacker — branch-local contract

Base: `feat/iqp-cubic-advantage-candidate-v1-20270101` at verified CI run 53106063878 head `2bfc9da5cbf0648450a8230437dd01856a6d48e0`.

This is an independent attacker branch. It does not modify Build 1, the candidate base branch, or incident 757b2b9.

## Required sweep

Bond dimensions: 64, 128, 256, 512, 1024, 2048, 4096. Each completed run records ordering, swap count, discarded-weight events, maximum/summed discarded weight, sample count, wall time, and peak RSS. Deterministic min-fill ordering is computed from the candidate primal graph; nonadjacent three-body gates are brought together by adjacent MPS SWAP operations.

## Semantic gate

The candidate stores `phase_k` as a deterministic integer contract label. It does not define radians. This attacker therefore requires an externally preregistered JSON mapping from every phase label to a finite real angle in radians. No default mapping is invented. Without that file, candidate execution is explicitly NOT RUN.

## Quality gates

Fidelity requires an independent exact-state reference. TVD requires a complete independently validated probability vector and uncertainty method. XEB requires an independent ideal-probability oracle. None can be inferred from the MPS's own approximate state or its own samples; absent references remain NOT RUN.

## CI meaning

CI validates the MPS kernel on small synthetic fixtures, validates deterministic ordering, and checks fail-closed preflight receipt semantics. It does not claim candidate-circuit MPS execution or quantum advantage. Receipt verdict remains ABSTAIN until the semantic, independent-reference, resource and measurement gates are satisfied.
