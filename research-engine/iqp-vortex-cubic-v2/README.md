# Cubic-v2 MPS validation and scaling experiments

This directory contains an exploratory implementation for the separate cubic-v2
IQP experiment. It is deliberately isolated from frozen Build 1.

## Mathematical convention

The experiment uses the monomial bit-variable phase
`f(z)=sum_S theta_S product(z[q] for q in S)` and output state
`H^n diag(exp(i f(z))) H^n |0>`. Build 1 has a different frozen spin-variable
and integer-phase contract. Do not mix files, hashes, receipts, or results
between these namespaces.

## Components

- `mps_validation.py`: exact Walsh-Hadamard statevector and gate-by-gate MPS.
- Nonlocal two-/three-body diagonal gates are routed to adjacent MPS sites with
  explicit physical SWAPs; each phase gate is applied to a compact contiguous
  block, then the dynamic logical-to-site map is maintained.
- Bond truncation is controlled by chi. The simulator records maximum bond,
  SWAP count, and cumulative discarded squared singular-value weight.
- NumPy SVD is attempted first; SciPy LAPACK `gesvd` is the convergence
  fallback.
- `tests/test_mps_validation.py`: small exact-vs-MPS correctness tests,
  including nonlocal cubic supports and reverse initial ordering.
- `benchmark_mps.py`: replicated n=8,10,12,14,16,18 sweep over three
  independent deterministic SHA-256 seed namespaces, cubic densities 0.1 and
  1/3, chi 64/128/256, and natural/reverse/span-local orderings. The default
  grid contains 324 measurements. Every row includes a seed and circuit SHA-256
  so results can be grouped and reproduced. It reports fidelity, linear XEB,
  max bond, SWAP count, discarded-weight diagnostics, norm drift, and runtime.
- `.github/workflows/cubic-v2-mps-scaling.yml`: runs the sweep and uploads the
  JSON result artifact.
- `.github/workflows/cubic-v2-mps-validation.yml`: runs correctness tests.

## Run locally

```bash
python -m pip install "numpy==2.2.6" "scipy==1.15.3"
python -m unittest discover -s research-engine/iqp-vortex-cubic-v2/tests -v
python research-engine/iqp-vortex-cubic-v2/benchmark_mps.py
```

## Interpretation and limits

A passing exact cross-check validates only the implementation on those fixtures.
The n=8..18 benchmark is a classical MPS approximation experiment, not a
quantum-device experiment. Linear XEB here is computed by comparing an MPS
approximation's output probabilities with the exact small-n distribution; it
is not sampled XEB and does not establish quantum advantage.

The span-local ordering is a deterministic pair-swap local minimum of the
sum of hyperedge spans, not a globally optimal ordering. The three seeds are
independent deterministic circuit instances, not independent hardware runs.
Report per-seed results and dispersion; do not pool rows as if they were
identically distributed repeats without checking circuit-size and density
strata. MPS SWAP routing and dense statevector output contraction are research
reference code, not an optimized production tensor-network simulator. Physical
gate noise, sampling cost, large-n scaling beyond n=18, and independent
simulator cross-validation remain separate work.
