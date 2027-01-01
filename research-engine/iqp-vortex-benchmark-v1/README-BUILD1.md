# IQP Vortex Build 1 deterministic contract slice

This directory implements only the frozen quadratic contract-generation slice. It does not implement a sampler, attacker, probability oracle, XEB calculation, runtime comparison, or quantum-advantage test.

## Reproduce

```sh
python -m unittest discover -s research-engine/iqp-vortex-benchmark-v1/tests -v
python research-engine/iqp-vortex-benchmark-v1/vortex-generator.py --out research-engine/iqp-vortex-benchmark-v1/circuit-contract.json
python research-engine/iqp-vortex-benchmark-v1/independent-verifier.py --contract research-engine/iqp-vortex-benchmark-v1/circuit-contract.json --receipt research-engine/iqp-vortex-benchmark-v1/generator-verification-receipt.json --tests-passed
```

The verifier independently regenerates all nine frozen sizes and writes PASS only when every canonical contract is byte-identical and the test suite has been attested as passing. The `--tests-passed` flag must only be supplied after the test command succeeds; CI enforces this order.

Build 2 cubic chi-density observations are kept in `BUILD2-MEASURED-EXTENSION.md` and are excluded from all Build 1 hashes and verdicts.
