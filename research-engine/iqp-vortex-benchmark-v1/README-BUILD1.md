# IQP Vortex Build 1 deterministic contract slice

This directory implements only the frozen quadratic contract-generation slice. It does not implement a sampler, attacker, probability oracle, XEB calculation, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json
```

The verifier runs two required suites itself: the explicitly named generator/contract regression suite and a verifier-only suite that imports no generator code. It records each process exit code, test count, command, and output digest. A suite that is missing or discovers fewer than its minimum required tests is NOT_RUN and cannot authorize PASS. A failing suite produces FAIL. PASS additionally requires independent regeneration to be byte-identical for all nine frozen sizes.

The verifier's JSON parser rejects duplicate object keys, UTF-8 BOMs, non-finite constants, and floating-point values before canonicalization. Its RFC 8785 implementation is intentionally scoped to the frozen contract's integer-only JSON domain: UTF-16 property ordering, NFC strings, valid Unicode scalar values, interoperable safe integers, and exact JSON string escaping. It is independently coded from the generator and has separate known-vector tests.

The CI workflow pins checkout, setup-python, and upload-artifact to exact upstream action commit SHAs.

Build 2 cubic chi-density observations are kept in `BUILD2-MEASURED-EXTENSION.md` and are excluded from all Build 1 circuit hashes and verdicts.
