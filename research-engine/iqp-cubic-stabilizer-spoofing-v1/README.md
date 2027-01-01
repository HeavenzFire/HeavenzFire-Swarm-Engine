# IQP cubic stabilizer / MPS / Pauli / spoofing screen

This isolated audit layer does not modify frozen Build 1, the cubic candidate generator, or incident 757b2b9.

## Frozen hard contract

- Protocol base: 60565bb52c2324d353e1629b2fdaa3a610215b86
- Candidate base: 2bfc9da5cbf0648450a8230437dd01856a6d48e0
- Candidate sizes: n=30/40/50; density >=0.25; primal treewidth >=25; no nested supports.
- Recorded targets: delta=0.15, a=0.498, anticoncentration A2=2.000, MPS chi ceiling=4096.
- delta and a observables/acceptance intervals remain unspecified; they are not promoted.

## MPS implementation and evidence boundary

`mps-sweep.py` applies each diagonal cubic rotation as parity-compute / single-site phase / parity-uncompute using routed nearest-neighbour CNOTs. Each adjacent two-site update is contracted and SVD-truncated at the selected chi. The final H^n layer is applied before computational-basis sampling, so this is the standard IQP readout rather than sampling the diagonal-state's trivially uniform computational basis.

The sweep requests chi=16,32,64,128,256,512,1024,2048,4096 for each n=30/40/50 at the 0.25 density contract. A deterministic per-attempt and total-work preflight marks higher chi values ABSTAIN before allocation when they exceed the declared budgets. Executed rows retain 10,000 raw samples, SHA-256, bond dimensions, discarded-weight diagnostics, SVD counts, wall time, and process peak RSS. The verifier checks candidate binding, the full chi ledger, raw sample-file hashes and shape, resource caps, and ABSTAIN semantics. Sample hashes and deterministic seed identifiers provide reproducibility metadata; they are not a cryptographic producer attestation or an independent reimplementation of the sampler.

Small-n tests compare the MPS output state against an independently computed dense IQP statevector (n<=12). The n=30/40/50 candidate states do not have an independently validated complete exact probability vector in this run; therefore reference fidelity, XEB, and TVD remain ABSTAIN/UNAVAILABLE. The product of per-truncation retained norms is explicitly a diagnostic, not a fidelity bound. Execution PASS is not a quantum-advantage claim.

## Other attacker arms

- Stabilizer: independently recompute the Clifford applicability predicate from candidate phase_k values. A nonzero phase is not a Clifford pi/4 Pauli rotation; no stabilizer sampler is claimed.
- Pauli-path: NOT RUN until path ordering, cutoff, omitted-mass/error bound, raw samples and resource ledger are implemented.
- Spoofing: tamper-guard regression tests are not an adversarial sampling run.

The supported resource-metered runtime is Linux/POSIX (the CI runner). The workflow limits the whole sweep to 55 minutes, one hour per job, and cancels superseded runs for the same PR. It requires at least one executed chi value for each of n=30, 40 and 50; if any size cannot execute within the declared caps, CI fails rather than counting an all-ABSTAIN size as verified.

## Reproduce

```sh
python research-engine/iqp-cubic-advantage-candidate-v1/cubic-generator.py --out /tmp/cubic-contracts.json --receipt /tmp/cubic-generator-receipt.json
python -m pip install -r research-engine/iqp-cubic-stabilizer-spoofing-v1/requirements-mps.txt
python -m unittest discover -s research-engine/iqp-cubic-stabilizer-spoofing-v1/tests -v
python research-engine/iqp-cubic-stabilizer-spoofing-v1/mps-sweep.py --contracts /tmp/cubic-contracts.json --out /tmp/mps-receipt.json --out-dir /tmp/mps-output
python research-engine/iqp-cubic-stabilizer-spoofing-v1/attack-screen.py --contracts /tmp/cubic-contracts.json --out /tmp/attacker-receipt.json --mps-receipt /tmp/mps-receipt.json
python research-engine/iqp-cubic-stabilizer-spoofing-v1/independent-verifier.py --contracts /tmp/cubic-contracts.json --receipt /tmp/attacker-receipt.json --mps-receipt /tmp/mps-receipt.json --mps-samples /tmp/mps-output --ci-receipt /tmp/ci-receipt.json
```

CI PASS means code, receipt integrity, and raw-output checks passed. The benchmark verdict remains ABSTAIN until exact-reference comparisons and the other scientific gates are independently established.
