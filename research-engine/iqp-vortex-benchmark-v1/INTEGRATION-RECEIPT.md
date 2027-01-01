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


## Free hardware access and physical protocol update — 2027-01-01

A separate desk-research and preregistration package is now present:

- `QUANTUM-ACCESS-ROUTES-2027-01-01.md`: IBM Open Plan, Open Quantum, qBraid QUEST, IonQ academic credits, NERSC QCAN, AQT status, and free simulators, with provider-source links and terms.
- `PHYSICAL-IQP-DEVICE-PROTOCOL.md`: staged classical hardness screening, simulator noise sweep, IBM Heron mapping, physical pilot, publishable sample design, blinding, falsification, and explicit claim gates.
- `physical-resource-ledger.schema.json` and `physical-resource-ledger.template.json`: machine-readable ledger contract and empty NOT RUN ledger.
- `physical-preregistration.template.json`: draft-only preregistration; signup, linking, job submission, spend, contact and publication remain unauthorized.

The current strongest immediate individual QPU route found is IBM Quantum Open Plan (10 minutes per 28-day rolling window; fair-share queue has no guaranteed execution time). Open Quantum advertises $50 of Spark credits every 90 days with no card, but Public Compute routes through qBitTensor Labs and its platform paper says anonymized circuits/results/metadata are contributed to a shared repository and publications should cite the platform paper. It is not a zero-disclosure/private route. Academic programs have eligibility requirements; AQT currently reports its user program is being restructured.

The physical protocol explicitly treats n=20 as a calibration-only point because the separate MPS audit reports an exact low-bond reconstruction there. The frozen n={20,30,40,50} sizes and three graph controls remain unchanged. A new density sweep would require a new experiment contract. The current 10,000-sample frozen engineering screen is kept distinct from the separate XEB/TVD evaluator's 1,000,000-sample / 20-replicate protocol; they must not be silently combined.

**No account was created, no free credits claimed, no provider contacted, no QPU job submitted, no publication made, and no spend incurred.** The physical ledger remains NOT RUN and the integration verdict remains ABSTAIN.

## Independent XEB execution update

Build 1 CI run `53105120084` completed successfully on `feat/iqp-vortex-build1-generator-20270101`, HEAD `ce88552956e7f449630e8cb6f26a718a95a89517`. Its workflow generated 10,000 exact-classical n=20 samples and independently scored them against probability-vector SHA-256 `82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e`. The independent XEB receipt reports point `13.778193179911515`, 95% lower endpoint `13.301990611148172`, and PASS for the frozen absolute XEB engineering threshold. The workflow reports 59 tests PASS, 9 sizes verified, and 27 controls verified.

This does not fill the physical-device or comparative-advantage subreceipts. The separate n=20 MPS attack run `53103833947` reports XEB points 14.12773385 / 13.99500333 / 14.43847418 for chi 64/128/256, maximum bond dimension 16, zero discarded squared singular weight, state fidelity approximately 1, and full-distribution TVD 3.907364130561024e-15. The n=20 circuit is therefore classically reproducible by the tested MPS implementation. These are offline classical results, not hardware results.

The independent 1,000,000-sample / 20-replicate XEB/TVD publication protocol remains NOT RUN. The integration receipt remains ABSTAIN because no physical QPU samples, uniform/MPS/TN/Pauli full comparative receipts, matched resource ledger, or Build 2 raw inputs are present.
