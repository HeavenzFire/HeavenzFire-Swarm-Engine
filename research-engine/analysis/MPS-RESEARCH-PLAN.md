# Cubic spin-IQP MPS study: analysis plan

## Research question

For the frozen deterministic spin-product circuit family, how do qubit count,
cubic interaction density, logical qubit ordering, and MPS bond-dimension cap
affect approximation accuracy and computational cost relative to exact
statevector simulation?

This is a classical simulation study, not a quantum-hardware experiment.

## Frozen mathematical contract

The circuit definition is in
research-engine/iqp-vortex-benchmark-v1/BUILD2-CUBIC-EXTENSION.md.
For computational basis string z, define s_q(z)=(-1)^z_q and

f_3(z) = sum_j theta_j s_j(z)
       + sum_(j,k) theta_jk s_j(z)s_k(z)
       + sum_(j,k,l) theta_jkl s_j(z)s_k(z)s_l(z),

where theta_S=2*pi*k_S/9 and k_S is in {0,...,8}. The output is
H^tensor-n diag(exp(i f_3(z))) H^tensor-n |0^n>. Build 1 is unchanged.

## Frozen grid

Three distinct seed namespaces; n = 8,10,12,14,16,18; cubic densities 0.1
and 1/3; orderings natural, reverse, and deterministic span-local ordering;
chi = 64,128,256. The complete design is 324 measurements over 36 circuits.

## Outcomes

Primary: state fidelity, MPS and exact runtimes, maximum per-truncation
relative discarded squared weight, pre-normalization norm deviation, maximum
bond dimension, and truncation count.

Secondary: linear XEB as a distribution-overlap diagnostic, probability
normalization, SWAP count, interaction-span cost, and SVD backend/fallback
provenance. Raw and summed discarded-weight metrics are diagnostics, not
global error probabilities.

## Analysis protocol

1. Reject artifacts unless complete=true and every expected circuit group
   and all 324 unique grid cells are present.
2. Verify the three seed namespaces and 36 stable circuit hashes.
3. Validate finite metrics, normalized probabilities, fidelity bounds, and
   SVD provenance.
4. Report each seed separately before descriptive across-seed summaries.
5. Show all three seed-level values for each (n, density, ordering, chi) arm.
6. Do not treat 324 paired measurements as 324 independent observations.
7. Do not infer confidence intervals from three deterministic seed namespaces.

## Falsifiability and interpretation

No trend is assumed. Higher chi may improve fidelity, ordering may change cost,
density may change truncation behavior, or the data may show no consistent
relationship. All outcomes are reportable.

Incomplete checkpoints, inconsistent circuit hashes, non-finite metrics, or
failed normalization invalidate complete-grid claims. A checkpoint can be
retained as operational evidence but cannot support full-grid conclusions.

## Claim boundaries

Results characterize only the tested circuit family, finite grid, software,
and hardware environment. They do not establish asymptotic complexity.
Linear XEB is not sampled hardware XEB. No physical quantum hardware, quantum
advantage, quantum supremacy, or new complexity-theoretic result is claimed.
The seed namespaces are computational replications, not independent laboratory
or hardware replications.

## Reproduction

Run the benchmark workflow to obtain the JSON artifact, then run:

    python -m unittest discover -s research-engine/analysis -v
    python research-engine/analysis/mps_artifact_analysis.py mps-benchmark-results.json --output mps-analysis-summary.json

The analyzer emits a summary only after strict validation.
