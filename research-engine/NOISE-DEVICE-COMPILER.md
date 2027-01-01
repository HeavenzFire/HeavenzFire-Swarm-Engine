# Noise/device compiler lane — contract v1

Status: **estimator implemented; backend-native transpilation and hardware execution NOT RUN**.
Branch: feat/noise-device-compiler-20270101.
Base protocol commit: 60565bb52c2324d353e1629b2fdaa3a610215b86.

## Frozen candidate contract

This lane is separate from frozen Build 1 and does not mutate its circuit hashes or evidence.

| Gate | Requirement |
|---|---:|
| Certified treewidth lower bound | >= 25 |
| Cubic graph density | >= 0.25 |
| Nested cubic structures | forbidden |
| delta | exactly 0.15 |
| a | exactly 0.498 |
| Anticoncentration target | exactly 2.000 |
| MPS chi threshold | 4096 |

The treewidth field must be a lower-bound certificate independently verified by a separate verifier. A min-fill upper bound or heuristic estimate is not a certificate of treewidth >=25. Candidate generation and proof production are outside this compiler estimator.

## Compiler and noise model

The Python implementation accepts a logical graph, logical-to-physical mapping, device coupling graph, and timestamped calibration snapshot. It deterministically routes each logical ZZ interaction along a shortest path, counts estimated SWAPs, estimates native ZZ/one-qubit/two-qubit gate totals, and emits a conservative serial two-qubit-depth upper bound. It evaluates noise multipliers 0, 0.25, 0.5 and 1.0, with the unscaled measured calibration point as primary.

The noise calculation is first-order: it sums calibrated one-qubit, two-qubit and readout error probabilities and reports exponential attenuation. This is a screening estimate, not a density-matrix simulation, backend-native transpilation, calibrated XEB prediction, or device result. A backend adapter must independently compile and hash the actual circuit before any hardware claim.

## Density/noise sweet spot

Do not pick a density by ideal simulation or post-result tuning. The selected point is the **lowest density >=0.25** that satisfies all of the following on the same frozen candidate family:

1. independently verified treewidth lower bound >=25; nested cubic is false;
2. MPS chi=4096 and at least one independent tensor-network or Pauli-path attack each run under equal caps; at least two independent classical attack families fail to reach the frozen quality target;
3. timestamped measured-calibration noise scenario retains the absolute quality gate;
4. independent raw-sample scoring confirms XEB point >0.01 and its 95% lower confidence endpoint >0.01;
5. no missing oracle, samples, calibration, attempt, or resource ledger.

Until all five are evidenced, density selection is NOT SELECTED and verdict is ABSTAIN. A missing measurement is never interpreted as zero.

## Thresholds and resource ledger

The retained engineering thresholds are XEB point >0.01 and 95% lower endpoint >0.01. The ledger retains max three attempts, 3,600 seconds, 32 GiB host RAM and at most one accelerator. Failed/partial attempts remain recorded. No budget transfer is allowed. noise-device-compiler-ledger.template.json is an empty NOT RUN receipt template; null means unmeasured.

## Reproduction

From repository root, with Python 3.11+:

    python -m unittest research-engine/test_noise_device_compiler.py
    python research-engine/noise-device-compiler.py --candidate candidate.json --device calibration.json --out compiler-receipt.json

The test fixture exercises contract validation, deterministic routing, gate accounting, noise scaling, abstention and canonical JSON hashing. It is synthetic test data only. The CLI requires a timestamped calibration snapshot; it never connects to a provider or submits a job.

## Explicit non-actions and current receipt

- Provider signup/account linking: not authorized; not performed.
- Job submission / QPU access: not authorized; not performed.
- Spend: $0; no spend action performed.
- Publication/contact: not authorized; not performed.
- Incident 757b2b9: untouched.
- Backend-native transpiler, actual calibration capture, QPU run, raw sample XEB and CI receipt: NOT RUN.
