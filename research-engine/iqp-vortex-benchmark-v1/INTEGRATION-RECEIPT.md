# IQP Vortex integration receipt — evidence contract

This receipt composes the frozen Build 1 generator/verifier, n=20 sampler, uniform baseline, MPS and other required classical attackers, fixture TVD, independent XEB, and the noise/hardware resource ledger. Build 2 cubic chi-density/MPS evidence remains a separate required audit component and may not be imported into Build 1 hashes or scores.

## Required subreceipts

- Build 1 generator/verifier: exact frozen SPEC identity, source commit, successful GitHub run/artifact metadata, independently downloaded archive rehashed against GitHub's artifact digest, nine sizes, byte-identical independent regeneration.
- Sampler: a real, nonempty, fully pinned `requirements.txt`; verified dependency installation; n=20 exact distribution and deterministic sample receipt bound to the successful GitHub artifact digest; independently recomputed XEB with point estimate and 95% lower bound both above 0.01.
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

## Sampler phase-audit update

The exact n=20 sampler now exists on `feat/iqp-vortex-exact-sampler-n20-v2-phase-audit-20270101`, HEAD `70aeb4bd4c9595e3e7a9d1a513ccd110032a4ff7`. GitHub run `53103419515` succeeded with 29/29 tests. Its artifact `18386709487` was downloaded and its archive SHA-256 independently recomputed as `39e7078552b63df54b288ea37355acebd1a72944ef32d33ed3272fdf35f1eafa`, matching GitHub metadata. The artifact contains the exact n=20 receipt, a 1,048,576-entry probability vector, and 1,024 deterministic sample indices. The probability-vector SHA-256 remains `82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e`; observed normalization is `0x1.fffffffffffffp-1`. Pinned dependency is `numpy==2.2.3`.

The integration receipt now marks the Build 1 generator/verifier and exact n=20 sampler subreceipts PASS. The sampler's XEB point/95% lower confidence bound and independent exact-fixture TVD are not supplied by this sampler artifact and remain ABSTAIN. No uniform baseline, MPS chi 64/128/256, tensor-network, Pauli-path, resource ledger, or Build 2 cubic MPS execution is inferred from the sampler run.

The originally supplied sampler branch label and long SHA did not resolve exactly. GitHub identifies the actual run branch as `feat/iqp-vortex-exact-sampler-n20-v2-phase-audit-20270101` and the exact 40-character HEAD above; the integration receipt records the verified values, not the malformed alias.

## Build 2 MPS blocker

The MPS audit branch contains the audit report, not a runnable MPS implementation or reproducible Build 2 inputs. Its status remains ABSTAIN / execution NOT RUN. The reported delta/density/a_1/10/anticoncentration values remain owner-supplied context, not independently verified integration evidence.
