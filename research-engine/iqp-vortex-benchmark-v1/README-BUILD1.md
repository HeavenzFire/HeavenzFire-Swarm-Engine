# IQP Vortex Build 1 deterministic contracts, controls and exact n20 sampler

This branch implements deterministic quadratic circuit contracts, topology controls, an exact small-system probability reference, and a resource-capped exact n=20 distribution sampler. It does not implement a classical attacker, XEB scoring, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python -m pip install --no-deps -r research-engine/iqp-vortex-benchmark-v1/requirements.txt
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --controls-out research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --single-n 20 --out research-engine/iqp-vortex-benchmark-v1/n20-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json --controls research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json --controls-receipt research-engine/iqp-vortex-benchmark-v1/control-verification-receipt.json
python research-engine/iqp-vortex-benchmark-v1/sampler.py --contract research-engine/iqp-vortex-benchmark-v1/n20-circuit-contract.json --seed 20270101 --samples 1024 --out research-engine/iqp-vortex-benchmark-v1/exact-sampler-receipt.json
```

The exact evaluator uses the frozen spin-variable phase (s_j=(-1)^{z_j}), complex128 and a Walsh-Hadamard transform. It is resource-capped at n<=20 (16 MiB raw complex128 state at n=20 before working arrays); n=30,40,50 are explicitly not evaluated by this exact reference. Probability normalization is measured, not repaired by post-hoc rescaling.

The n=20 sampler draws 1,024 fixed-width bitstrings from the exact distribution with NumPy PCG64 seed 20270101. Its receipt records the exact probability-vector hash, normalization, RNG, seed, sample hash and receipt hash. The sampler uses the frozen spin-variable evaluator; it does not replace the specified (s_j s_k) terms with (z_j z_k) monomials.

The independent direct-definition tests compare the transform implementation against a separate O(4^n) amplitude sum for n=4 and n=6, test normalization through n=10, verify the zero-phase identity distribution, and assert that n=30 is rejected before state allocation. The n=20 CI job executes the full statevector and sample receipt.

The independent verifier rejects duplicate JSON keys, UTF-8 BOMs, non-finite constants and all floating-point JSON values. It independently regenerates all nine vortex circuits and all 27 topology-control circuits. It runs three required suites itself: the complete suite, the explicitly named generator/contract regression suite, and a verifier-only suite that imports no generator code. Each run records its actual exit code, test count, command and output digest; missing suites or insufficient discovered tests cannot authorize PASS. PASS requires all three suites and every circuit comparison to pass.

Control arms are vortex topology, digest-ranked uniform topology, and the distance-1-then-2 circulant structured graph. Each has its own full contract and SHA-256 identity, with degree sequence/histogram, connected components and deterministic min-fill treewidth upper bound.

Build 2 cubic chi-density observations remain separate in `BUILD2-MEASURED-EXTENSION.md`; they do not enter Build 1 circuit hashes or verdicts.
