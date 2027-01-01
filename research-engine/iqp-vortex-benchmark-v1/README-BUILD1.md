# IQP Vortex Build 1 deterministic contracts, controls and exact reference

This branch implements deterministic quadratic circuit contracts, topology controls, and an exact small-system probability reference. It does not implement a sampler, classical attacker, XEB scoring, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python -m pip install --no-deps -r research-engine/iqp-vortex-benchmark-v1/requirements.txt
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --controls-out research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json --controls research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json --controls-receipt research-engine/iqp-vortex-benchmark-v1/control-verification-receipt.json
```

The exact evaluator uses complex128 and a Walsh-Hadamard transform to compute the frozen probability formula. It is resource-capped at n<=20 (16 MiB raw complex128 state at n=20 before working arrays); n=30,40,50 are explicitly not evaluated by this exact reference. It does not silently substitute an approximation. Probability normalization is measured, not repaired by post-hoc rescaling. The evaluator rejects malformed coefficient tables, duplicate edges, and any mismatch between the edge list and two-body coefficient table.

The independent direct-definition tests compare the transform implementation against a separate O(4^n) amplitude sum for n=4 and n=6, test normalization through n=10, verify the zero-phase identity distribution, and assert that n=30 is rejected before state allocation.

The independent verifier runs three required suites itself: the complete suite, the explicitly named generator/contract regression suite, and a verifier-only suite that imports no generator code. Each run records its actual process exit code, test count, command and output digest; missing suites or insufficient discovered tests cannot authorize PASS. It independently regenerates all nine vortex circuits and all 27 topology-control circuits. PASS requires all three suites to pass and byte-identical canonical regeneration for every circuit. A missing or incomplete test suite produces ABSTAIN; a failed suite or deterministic mismatch produces FAIL.

Control arms are fixed by the frozen specification: vortex topology; digest-ranked uniform-topology selection with equal edge count; and the distance-1-then-2 circulant structured graph. Each circuit has its own full contract and SHA-256 identity. Graph properties include edge count, degree sequence/histogram, connected components and deterministic min-fill treewidth upper bound.

The contract canonicalizers are independently coded RFC 8785 implementations for the frozen JSON subset: UTF-16 property ordering, NFC strings, valid Unicode scalar values, interoperable safe integers, and exact JSON escaping. The verifier also rejects duplicate JSON keys, UTF-8 BOMs, non-finite constants and floating-point values before canonicalization. Floating-point values are forbidden in circuit contracts.

Build 2 cubic chi-density observations are kept in `BUILD2-MEASURED-EXTENSION.md` and are excluded from all Build 1 circuit hashes and verdicts.
