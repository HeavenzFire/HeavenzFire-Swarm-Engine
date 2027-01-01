# IQP Vortex Build 1 deterministic contract and controls

This branch implements deterministic quadratic circuit contracts and their topology controls. It does not implement a sampler, attacker, probability oracle, XEB calculation, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --controls-out research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json --controls research-engine/iqp-vortex-benchmark-v1/control-circuit-contract.json --controls-receipt research-engine/iqp-vortex-benchmark-v1/control-verification-receipt.json
```

The independent verifier runs the required unittest suite itself, records the actual process exit code, test count, command and output digest, then independently regenerates all nine vortex circuits and all 27 topology-control circuits. PASS requires successful tests and byte-identical canonical regeneration for every circuit. A missing test runner produces ABSTAIN; a failed test suite or deterministic mismatch produces FAIL.

Control arms are fixed by the frozen specification: vortex topology; digest-ranked uniform-topology selection with equal edge count; and the distance-1-then-2 circulant structured graph. Each circuit has its own full contract and SHA-256 identity. Graph properties include edge count, degree sequence/histogram, connected components and deterministic min-fill treewidth upper bound.

The contract canonicalizers are independently coded RFC 8785 implementations for the frozen JSON subset: UTF-16 property ordering, NFC strings, valid Unicode scalar values, interoperable safe integers, and exact JSON escaping. Floating-point values are forbidden by the circuit schema. CI runs the test suite through the verifier and pins all third-party workflow actions to upstream commit SHAs.

Build 2 cubic chi-density observations are kept in `BUILD2-MEASURED-EXTENSION.md` and are excluded from all Build 1 circuit hashes and verdicts.
