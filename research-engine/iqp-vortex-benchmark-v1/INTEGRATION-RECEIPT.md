# IQP Vortex integration receipt — evidence contract

This receipt composes the frozen Build 1 generator/verifier, n=20 sampler, uniform baseline, MPS and other required classical attackers, fixture TVD, independent XEB, and the noise/hardware resource ledger. Build 2 cubic chi-density/MPS evidence remains a separate required audit component and may not be imported into Build 1 hashes or scores.

## Required subreceipts

- Build 1 generator/verifier: exact frozen SPEC identity, source commit, GitHub run/artifact IDs, locally available artifact archive and verified SHA-256, nine sizes, byte-identical independent regeneration.
- Sampler: a real, nonempty, fully pinned `requirements.txt`; verified dependency installation; n=20 raw samples and independently recomputed XEB with point estimate and 95% lower bound both above 0.01.
- Fixture validation: independent exact-reference TVD no greater than 0.05, including uniform baseline and each required approximate arm.
- Required arms: uniform independent bitstrings; MPS chi 64/128/256; tensor-network; Pauli-path. Stabilizer may be NOT_APPLICABLE only with a proven machine-checkable predicate.
- Resource ledger: actual per-attempt records evaluated by the separate noise/hardware budget gate. No missing attempt, hidden retry, budget transfer, or unverified hardware equivalence.
- Build 2 MPS audit: separate cubic inputs, exact instance/seed/coefficients, density definition, MPS config, raw observables, convergence traces and resource evidence. It cannot inherit Build 1 evidence.

## Verdict rules

- PASS only when every required subreceipt is PASS, its local receipt/raw-data/archive bytes match the declared SHA-256, independent verification is explicit, the sampler dependency lock is verified, all required arms are scored, fixture TVD passes, sampler XEB passes, and the resource gate passes.
- FAIL for schema/frozen-spec mismatch, content hash mismatch, path traversal, a failed subreceipt, or an exceeded quality threshold.
- ABSTAIN for missing/unverified evidence, missing required arms, unavailable scoring, or incomplete resource accounting.
- NOT RUN when no integration receipt is supplied.

The validator does not execute the sampler, MPS, attacker methods, or hardware. Its synthetic unit-test fixtures are not benchmark evidence.

## Current sampler dependency blocker

At the inspected Build 1 and MPS-audit refs, no `sampler.py`, root `requirements.txt`, package `requirements.txt`, or sampler requirements file exists. The Build 1 README explicitly says no sampler or XEB calculation is implemented. Therefore no dependency list can responsibly be inferred or invented. This integration gate makes the missing file a blocking ABSTAIN; once a concrete sampler implementation is supplied, its actual imports and versions must be inspected, pinned, installed, and tested before the dependency check can pass.

## Build 2 MPS blocker

The MPS audit branch contains the audit report, not a runnable MPS implementation or reproducible Build 2 inputs. Its status remains ABSTAIN / execution NOT RUN. The reported delta/density/a_1/10/anticoncentration values remain owner-supplied context, not independently verified integration evidence.
