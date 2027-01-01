# IQP cubic stabilizer / low-rank / Pauli / spoofing screen

This is an isolated audit layer for the separate cubic candidate contract. It does not modify frozen Build 1, the cubic candidate generator, or incident 757b2b9.

## Frozen inputs

- Protocol base: 60565bb52c2324d353e1629b2fdaa3a610215b86
- Cubic candidate base: 2bfc9da5cbf0648450a8230437dd01856a6d48e0
- Required candidate: n=30/40/50; cubic density >=0.25; primal treewidth >=25; no nested supports; delta="0.15"; a="0.498"; anticoncentration A2="2.000"; MPS chi ceiling=4096.
- No semantics are invented for delta or a. They remain ABSTAIN pending a preregistered observable and acceptance interval.

## Attacker treatment

- Stabilizer: machine-check the diagonal cubic rotation predicate. With phase encoding theta=2*pi*k/9, a nonzero k is not a Clifford pi/4 Pauli rotation; such a circuit is NOT_APPLICABLE, with the failed predicate recorded. If all k are zero, the circuit is stabilizer-applicable but still NOT RUN.
- Low-rank MPS: NOT RUN until a real sampler, pinned implementation, output samples, truncation/discarded-weight evidence, and measured resource ledger exist. chi=4096 is a hard screening ceiling, not evidence of execution.
- Pauli-path: NOT RUN until a real implementation, cutoff/path ordering, omitted-mass bound, samples, and measured resources exist.
- Spoofing: receipt and contract tamper cases are tested. Passing those tests verifies the guard, not an attacker execution or a benchmark result.

XEB and TVD remain UNAVAILABLE until independently attested ideal probabilities and valid raw samples exist. Every missing execution remains NOT RUN. The benchmark verdict is therefore ABSTAIN.

## Reproduce

```sh
python research-engine/iqp-cubic-advantage-candidate-v1/cubic-generator.py --out /tmp/cubic-contracts.json --receipt /tmp/cubic-generator-receipt.json
python -m unittest discover -s research-engine/iqp-cubic-stabilizer-spoofing-v1/tests -v
python research-engine/iqp-cubic-stabilizer-spoofing-v1/attack-screen.py --contracts /tmp/cubic-contracts.json --out /tmp/attack-receipt.json
python research-engine/iqp-cubic-stabilizer-spoofing-v1/independent-verifier.py --contracts /tmp/cubic-contracts.json --receipt /tmp/attack-receipt.json --ci-receipt /tmp/ci-receipt.json
```

The independent verifier checks all nine candidate contracts, the stabilizer predicate, the complete required-arm matrix, resource caps, scoring availability, receipt digest, and the non-promotion rule. CI's PASS means only that these integrity checks passed; the benchmark verdict stays ABSTAIN.
