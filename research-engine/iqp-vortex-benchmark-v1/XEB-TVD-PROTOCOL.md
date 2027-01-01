# IQP Vortex XEB/TVD protocol — n=20

Protocol ID: `iqp-vortex-xeb-tvd-n20/1.0.0`

## Scope and non-claims

This protocol compares three *sample streams* against one frozen ideal probability vector derived from the exact Build-1 n=20 circuit contract:

1. `iqp_sampler`: candidate sampler under test.
2. `uniform_attacker`: uniform computational-basis sampler.
3. `mps_attacker`: declared bond-dimension-64 matrix-product-state approximation.

It does not establish quantum advantage, computational supremacy, hardness, or superiority over all classical algorithms. A PASS is limited to the exact input streams, target vector, and attacker definitions recorded in the receipt.

## Target distribution

The target is (p_{ideal}(x)=|\langle x|U_{IQP}|+\rangle^{\otimes20}|^2), with the one- and two-body phase coefficients taken from the frozen n=20 quadratic contract. The probability vector must contain exactly (2^{20}=1,048,576) values, indexed by the canonical unsigned integer represented by the contract's most-significant-bit-first bit order.

The evaluator accepts the vector as exactly 8,388,608 bytes of little-endian IEEE-754 float64. It checks finiteness, non-negativity, length, and normalization to absolute tolerance (10^{-10}). The vector's SHA-256 is recorded. **These checks do not independently prove that the vector was correctly derived from the circuit.** The vector producer and an independent statevector reproduction must be separately identified and verified before interpreting a metric result.

## Attacker definitions

- **Uniform:** each outcome is an independent uniform 20-bit integer, generated from a recorded independent seed for each replicate.
- **MPS:** truncate the exact n=20 statevector to maximum bond dimension (chi=64) using left-to-right sequential Schmidt SVD; retain the largest 64 singular values at each cut (or all available if fewer), renormalize after each truncation, and sample from the resulting normalized MPS Born distribution. Record the MPS implementation/version, linear algebra backend/version, truncation convention, and one independent seed per replicate. This protocol does not silently equate a generic tensor-network simulator or an untruncated statevector with the MPS attacker.

The candidate sampler's implementation/version and independent seed for each replicate must likewise be recorded. Sample files alone do not prove which algorithm generated them.

## Samples and confidence intervals

- (1,000,000) outcomes per source.
- 20 independently seeded replicates per source.
- 50,000 outcomes per replicate; concatenate replicates in seed-manifest order.
- Each outcome is one canonical base-10 integer in ([0,2^{20}-1]), one per UTF-8 line. Blank lines, signs, leading zeroes, non-decimal encodings, out-of-range values, or wrong counts are rejected.
- 95% confidence intervals are Student-t intervals over the 20 replicate-level estimates, (df=19), (t_{0.975,19}=2.093024054). The evaluator's batch-alignment comparison assumes replicate index (j) denotes the corresponding independent replicate for each source; record seeds and do not reuse a seed within a source.

## Estimators

For observed outcomes (x_1,ldots,x_m), **linear XEB** is

[
\widehat{F}_{XEB}=2^{20}\left(\frac{1}{m}\sum_{i=1}^{m}p_{ideal}(x_i)\right)-1.
]

Higher is better relative to this frozen target. Uniform sampling has expectation zero under the ideal target, up to finite-sample noise.

For empirical frequencies (\hat q(x)), **plug-in TVD** is

[
\widehat{D}_{TV}=\frac12\sum_x|\hat q(x)-p_{ideal}(x)|
=1-\sum_x\min(\hat q(x),p_{ideal}(x)).
]

Lower is better. This estimator is upward biased at finite sample size, especially with a million-outcome support and one million samples. The reported between-replicate t interval does **not** remove this bias. Treat TVD as descriptive unless a separately validated bias analysis is supplied.

## Failure and abstention gates

- **FAIL:** malformed sample stream, wrong sample count, invalid probability vector length/value/normalization, or malformed contract digest.
- **ABSTAIN:** required source file absent; target vector provenance not independently verified; seed/implementation manifest missing; fewer than 20 independent replicates; or confidence intervals do not establish both metric comparisons.
- **PASS (comparison only):** the lower 95% paired-replicate CI bound for candidate-minus-attacker XEB is greater than zero **and** the lower 95% paired-replicate CI bound for attacker-minus-candidate TVD is greater than zero, separately against both uniform and MPS.

A protocol PASS is not a general advantage claim. The TVD finite-sample bias warning remains attached to the result.

## Receipt requirements

The machine receipt records protocol ID, n/dimension, frozen contract bundle byte length/hash and the recomputed n=20 circuit identity, evaluator source hash, target-vector byte length/hash/normalization, run-manifest hash and source definitions, each sample file name/hash/count, per-source XEB and TVD estimates/CIs, paired comparison CIs, exact sample and replicate counts, estimator definitions, and the verdict. The receipt is valid only when accompanied by the independently verified target-vector provenance and a manifest recording all 60 source/replicate seeds and software versions.

## Current execution status

The branch now contains a CI stream-generation workflow and deterministic generator for 20 independently seeded 50,000-sample replicates per source (1,000,000 samples/source total). It pins the exact sampler source revision and the MPS reference implementation revision, verifies the ideal probability-vector digest against the phase-audit value, checks independent MPS amplitudes against the sampler probability vector, and writes per-replicate sample/receipt hashes plus a 60-seed manifest. The workflow uploads the complete streams and evaluator receipt, including ABSTAIN outcomes.

A green generator/unit-test workflow is not an experiment receipt. Until the current branch's stream-generation workflow completes and its artifact is independently inspected, the XEB/TVD experiment remains **NOT RUN**. No performance conclusion or advantage claim is authorized.
