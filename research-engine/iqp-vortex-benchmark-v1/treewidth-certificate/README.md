# Treewidth lower-bound certificate

This module verifies a **grid-minor model**, not a heuristic treewidth estimate.
A verified $k \times k$ grid minor proves treewidth at least $k$. For the
requested threshold, supply a certificate with side >= 25.

## Inputs

Graph JSON:
```json
{"vertices":[0,1,2],"edges":[[0,1],[1,2]]}
```

Certificate JSON:
```json
{"schema":"heavenzfire.treewidth.grid-minor/1","side":2,
 "branch_sets":[[0],[1],[2],[3]]}
```

Branch sets are row-major and must be nonempty, disjoint, connected, and
adjacent for every horizontal/vertical grid-neighbor pair. The verifier
checks every condition directly against the supplied graph.

## Run

```sh
python treewidth_certificate.py --graph graph.json --certificate cert.json --heuristic
python -m unittest -v
```

The min-fill elimination result is an upper bound and is labeled
`certified=false`. It must never be used as a lower-bound proof.

## Receipt policy

- PASS only when a verified grid-minor certificate proves lower_bound >= 25.
- ABSTAIN for missing, malformed, disconnected, overlapping, or incomplete
  certificates, or when the verified bound is below 25.
- NOT RUN when no graph/certificate execution has occurred.

The requested IQP parameters (cubic density >= 0.25, nested cubic forbidden,
delta=0.15, a=0.498, anticoncentration=2.000, MPS chi=4096) are independent
contract gates. This treewidth module does not assert or certify them.
