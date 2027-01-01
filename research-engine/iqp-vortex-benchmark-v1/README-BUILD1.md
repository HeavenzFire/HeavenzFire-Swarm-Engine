# IQP Vortex Build 1 deterministic contract slice

This directory implements only the frozen quadratic contract-generation slice. It does not implement a sampler, attacker, probability oracle, XEB calculation, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json
```

The independent verifier runs the required unittest suite itself, records the actual process exit code, test count, command and output digest, then independently regenerates every frozen circuit. PASS requires both a successful test run and byte-identical canonical regeneration for all nine sizes. A missing test runner produces ABSTAIN; a failed test suite produces FAIL.

The contract canonicalizer implements the RFC 8785 rules exercised by the frozen contract subset: UTF-16 property ordering, NFC strings, valid Unicode scalar values, interoperable safe integers, and exact JSON escaping. Floating-point values are forbidden by the circuit schema. The generator and verifier canonicalizers are separately coded and tested against the same canonical byte vectors.

The CI workflow pins checkout, setup-python, and upload-artifact to the exact upstream action commit SHAs used in this run.

Build 2 cubic chi-density observations are kept in `BUILD2-MEASURED-EXTENSION.md` and are excluded from all Build 1 circuit hashes and verdicts.
