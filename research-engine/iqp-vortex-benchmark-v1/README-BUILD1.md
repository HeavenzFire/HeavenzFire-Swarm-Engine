# IQP Vortex Build 1 deterministic contracts, exact reference, XEB and MPS attacks

This branch implements deterministic quadratic circuit contracts, topology controls, an exact small-system probability reference, a resource-capped exact n=20 distribution sampler, an independently coded probability/XEB verifier, and a Build-1 MPS approximation sampler. The complete classical attacker matrix is still incomplete: uniform, tensor-network variants beyond MPS, stabilizer applicability and Pauli-path truncation remain to be implemented or explicitly ruled out.

## Reproduce

```sh
python -m pip install --no-deps -r research-engine/iqp-vortex-benchmark-v1/requirements.txt
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --controls-out research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --single-n 20 --out research-engine/iqp-vortex-benchmark-v1/n20-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json --controls research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json --controls-receipt research-engine/iqp-vortex-benchmark-v1/control-verification-receipt.json
python research-engine/iqp-vortex-benchmark-v1/sampler.py --contract research-engine/iqp-vortex-benchmark-v1/n20-circuit-contract.json --seed 20270101 --samples 10000 --out research-engine/iqp-vortex-benchmark-v1/exact-sampler-receipt.json
python research-engine/iqp-vortex-benchmark-v1/independent-probability.py --contract research-engine/iqp-vortex-benchmark-v1/n20-circuit-contract.json --sampler-receipt research-engine/iqp-vortex-benchmark-v1/exact-sampler-receipt.json --out research-engine/iqp-vortex-benchmark-v1/independent-xeb-receipt.json
```

The exact evaluator uses the frozen spin-variable phase (s_j=(-1)^{z_j}), complex128 and a Walsh-Hadamard transform. It is resource-capped at n<=20; n=30,40,50 are explicitly not evaluated by this exact reference. Probability normalization is measured, not repaired by post-hoc rescaling.

The n=20 exact sampler draws 10,000 fixed-width bitstrings from the exact distribution with NumPy PCG64 seed 20270101. Its receipt records the probability-vector hash, normalization, RNG, seed, sample hash and resource ledger. An independent mask-based phase implementation and separate 2-D butterfly transform verify the ideal probability-vector hash and sample hash, then calculate linear XEB with 10,000 deterministic bootstrap resamples. PASS requires the point estimate and 95% bootstrap lower bound both exceed 0.01.

The spin-to-monomial adapter implements (s_j=1-2z_j) and (s_js_k=1-2z_j-2z_k+4z_jz_k). It retains the global phase separately and reduces monomial coefficients modulo 9. Exhaustive basis-state tests at n=4,6,12 verify equality of the complex phase. The Build-1 MPS core consumes those monomial gates, routes nonadjacent two-site gates through SWAPs, and records raw discarded weight, relative discarded weight, maximum per-step relative loss, truncation count and pre-normalization norm deviation. Its tests include full-bond agreement and a deliberately lossy chi=1 fixture.

The CI comparison includes a 10,000-sample uniform baseline plus an MPS attack matrix at n=20 with chi=64,128,256 across natural, reverse and deterministic span-local-optimized orderings. Each arm emits 10,000 samples, a hash-sealed sampling-distribution receipt and an independently scored XEB receipt. For MPS arms the independent oracle verifies sample and receipt integrity and computes ideal XEB; it does not claim to independently reconstruct the attacker's approximate MPS probability vector.

The independent verifier rejects duplicate JSON keys, UTF-8 BOMs, non-finite constants and all floating-point JSON values. It independently regenerates all nine vortex circuits and all 27 topology-control circuits.

Control arms are vortex topology, digest-ranked uniform topology, and the distance-1-then-2 circulant structured graph. Each has its own full contract and SHA-256 identity, with degree sequence/histogram, connected components and deterministic min-fill treewidth upper bound.

Build 2 cubic chi-density observations remain separate in `BUILD2-MEASURED-EXTENSION.md`; they do not enter Build 1 circuit hashes or verdicts.
