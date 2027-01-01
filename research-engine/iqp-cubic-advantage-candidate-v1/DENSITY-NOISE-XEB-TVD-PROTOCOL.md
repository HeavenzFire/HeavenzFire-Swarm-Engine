# Density, noise, XEB and TVD protocol — candidate v1

## Frozen sweep axes
- Sizes: n=30, 40, 50.
- Cubic term density targets: 0.25, 0.30, 0.35 (integer basis-point encodings 2500, 3000, 3500).
- Noise multipliers: 0, 0.25, 0.5, 1.0 relative to the timestamped backend calibration model. The calibration snapshot and noise model must be hashed before results.
- MPS chi sweep: 64, 128, 256, 512, 1024, 2048, 4096.
- Required independent classical arms: MPS, general TN, Pauli-path. No arm may be silently omitted.

## Anticoncentration
For normalized ideal probabilities, report A2 = 2^n sum_x p(x)^2. For independently verified IID samples, estimate A2 with 2^n times the unbiased pair-collision frequency. The estimator refuses to run unless IID provenance is explicitly attested. Report deterministic-seed bootstrap interval, N, duplicates and provenance. A2 target 2.000 is recorded, but no acceptance tolerance is specified by the request; therefore its gate remains ABSTAIN until the tolerance and estimator provenance are preregistered.

## XEB/TVD
Linear XEB is 2^n mean_i[p_ideal(x_i)] - 1. Ideal probabilities must be produced by an independent implementation, not the sampler or attack being scored. Report point estimate, replicate-level uncertainty, raw samples and hashes. TVD = 0.5 sum_x |p_hat(x)-p(x)| is used only where the complete distribution can be independently enumerated and the finite-sample estimator is valid; otherwise report UNAVAILABLE. Primary-size plug-in TVD is descriptive only unless a bias-aware estimator is preregistered.

## Comparative gate
Every required classical arm and the device must use the same frozen instance, retained sample target, retry ceiling, quality target and resource caps. Use paired replicates. A comparative PASS requires the lower 95% confidence bound for device-minus-each-classical-arm XEB to exceed zero and the absolute quality gate to pass; a resource claim additionally requires measured lower end-to-end wall time and energy under equal accounting. Missing arms/oracles/streams/calibration/ledger => ABSTAIN. Any classical arm reaching the declared quality at chi<=4096 falsifies the MPS hardness screen for that instance.

## Current execution status
This file specifies the sweep only. No MPS, TN, Pauli-path, noise, XEB/TVD or device sweep is executed by the contract-generation CI. These gates remain NOT RUN and receipt ABSTAIN.
