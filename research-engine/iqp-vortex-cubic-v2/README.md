# Cubic-v2 spin-variable MPS validation and scaling experiments

This directory contains a classical MPS reference for a cubic IQP circuit family.
It is isolated from frozen Build 1 outputs and receipts.

## Mathematical convention

The circuit phase is

`f(z) = sum_S theta_S product_{q in S} s_q(z)`, where
`s_q(z)=(-1)^z_q` and `theta_S=2*pi*phase_k/9` for
`phase_k in {0,...,8}`.

The output state is `H^n diag(exp(i f(z))) H^n |0^n>`.
The exact statevector and MPS implementations use the same spin-product
operator convention. A term on support S applies the phase
`exp(i theta_S product_{q in S} s_q)` to every computational basis state;
it is not a phase applied only to the all-ones basis pattern.

## Circuit generation

- The one-body and two-body terms use the frozen Build 1 label word,
  material-edge topology, oscillation edges, and SHA-256 phase derivation.
- The cubic extension has its own `HF-IQPV2` hash domain. A cubic support
  (i,j,k) is included when its domain-separated SHA-256 value, interpreted as
  an unsigned big-endian 64-bit integer divided by 2^64, is below the configured
  density. Its discrete phase is derived from a separate cubic coefficient
  domain.
- The three configured seed namespaces produce distinct deterministic circuit
  instances. They are computational replications, not independent hardware
  runs.
- Each circuit has a canonical sorted-key JSON contract and SHA-256 identity.
  The density is serialized as a decimal string to avoid floating-point JSON
  ambiguity in the circuit identity.

The exact extension-generation rule is documented in
`research-engine/iqp-vortex-benchmark-v1/BUILD2-CUBIC-EXTENSION.md`.

## Components

- `mps_validation.py`: exact Walsh-Hadamard statevector and gate-by-gate MPS.
- Nonlocal two-/three-body gates are routed to adjacent MPS sites with explicit
  physical SWAPs.
- Bond truncation is controlled by chi. The simulator records maximum bond,
  SWAP count, raw discarded squared-weight accumulation, relative discarded
  weight diagnostics, and pre-normalization norm drift.
- NumPy SVD is attempted first; SciPy LAPACK `gesvd` is the convergence
  fallback.
- `tests/test_mps_validation.py`: exact-vs-MPS fixtures, alternate ordering,
  routing, truncation, discrete spin-phase semantics, and deterministic circuit
  generation.
- `benchmark_mps.py`: three-seed sweep over n=8,10,12,14,16,18; cubic
  densities 0.1 and 1/3; chi 64,128,256; and natural, reverse, and
  span-local orderings. The full grid contains 324 measurements.
- `.github/workflows/cubic-v2-mps-scaling.yml`: runs the sweep, checkpoints
  completed circuit groups, and uploads the latest checkpoint even on failure.

## Run locally

```bash
python -m pip install "numpy==2.2.6" "scipy==1.15.3"
python -m unittest discover -s research-engine/iqp-vortex-cubic-v2/tests -v
python research-engine/iqp-vortex-cubic-v2/benchmark_mps.py
```

## Interpretation and limits

A passing exact cross-check validates only the tested fixtures. The n=8..18
benchmark is a classical MPS approximation experiment, not a quantum-device
experiment. Linear XEB here is computed from the exact small-n distribution
and the MPS output probabilities; it is not sampled hardware XEB and does not
establish quantum advantage.

The span-local ordering is a deterministic pair-swap local minimum of total
interaction span, not a globally optimal ordering. Do not pool the three
deterministic seed namespaces as independent hardware replications. MPS SWAP
routing and dense statevector output contraction are research reference code,
not an optimized production tensor-network simulator. Physical gate noise,
sampling cost, large-n scaling beyond n=18, and independent simulator
cross-validation remain separate work.
