# Cubic-v2 MPS validation (exploratory)

This directory contains a small-system correctness harness for the separate
`iqp_cubic` / `iqp-vortex-cubic-v2` experiment namespace.

**Isolation rule:** this is not Build 1. It uses a monomial bit-variable phase
`f(z)=sum theta_S product(z[q] for q in S)`; the frozen Build-1 specification
uses spin variables, integer phase coefficients, and its own canonical hashes.
No file, hash, result, or receipt here may be imported into Build-1 evidence.

## What is implemented

- Exact complex128 statevector reference using an in-place Walsh-Hadamard transform.
- Gate-by-gate MPS application of diagonal two- and three-body phase gates.
- SVD refactorization with a configurable maximum bond dimension.
- Logical-qubit ordering support and explicit output bit-order conversion.
- Exact-vs-MPS state fidelity, maximum amplitude error, and norm diagnostics.
- Small deterministic fixtures at n=3,4,5,6, including reversed ordering.

## Run

From the repository root:

```bash
python -m pip install numpy
python -m unittest discover -s research-engine/iqp-vortex-cubic-v2/tests -v
```

The CI workflow runs this command for changes in this directory.

## Pass criteria

For untruncated small fixtures, state fidelity must be at least
`1 - 1e-10`, and maximum absolute amplitude error must be at most `1e-10`.
The truncated smoke test checks finite values and normalization only.

## Limitations

This is a correctness harness, not an optimized production MPS simulator.
It uses dense block contraction and SVD, only tests small systems, and does not
measure sampling cost, large-n scaling, physical gate noise, XEB, or quantum
advantage. A passing test establishes implementation agreement on the listed
fixtures only.
