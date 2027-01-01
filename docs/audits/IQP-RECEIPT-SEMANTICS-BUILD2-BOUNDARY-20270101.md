# Independent receipt-semantics and Build 2 boundary audit

**Review base:** `b0ba988bdc40509b66b0a7d86a861ba6106fb1bd`  
**Repository:** `HeavenzFire/HeavenzFire-Swarm-Engine`  
**Branch:** `audit/iqp-vortex-verifier-independent-suite-20270101-r5`  
**Review type:** read-only source and artifact review; this note is the only change in this slice.  
**Execution status:** no new tests run; no Build 2 receipt generated.

## Executive result

- **Build 1 contract receipts:** PASS is supported for the narrow deterministic contract/test scope recorded by CI run `53103932124`. This is not a general experiment PASS and does not certify sampler-versus-attacker comparison.
- **Build 1 n=20 attacker integration:** the supplied MPS run artifact was independently downloaded; its ZIP SHA-256 matches GitHub's artifact digest. The independent receipt itself reports overall **ABSTAIN**, specifically because there is no Build 1 sampler output and hardware equivalence is not established.
- **Build 2 chi-density extension:** **ABSTAIN / evidence incomplete**. The repository records owner-supplied summary values only. It contains no raw Build 2 run IDs, per-seed observations, confidence intervals, resource ledgers, or source artifact hashes for those values.
- **Receipt integration code:** the generic receipt module currently verifies hash/link integrity, not full receipt semantics. There are concrete cases where a hash-valid semantically invalid PASS can be accepted by `verifyReceipt`, and its canonicalizer is not safe for every JavaScript value accepted at its API boundary.

No scientific-advantage claim follows from any result reviewed here.

## 1. Build 1 receipt semantics

### 1.1 Specialized verifier receipt — narrow PASS is justified

Reviewed artifact:

- CI run: [53103932124](https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine/actions/runs/53103932124)
- Artifact: `18387386501`
- Artifact ZIP digest: `sha256:19ef71bbc2d72ae42e7b08d054ab8373508095ad801f7551f1a5ba27bdc865f9`
- Artifact was downloaded and its local SHA-256 matched the GitHub digest.

The artifact contains six files: the vortex contract, control contract, standalone n=20 contract, generator-verification receipt, control-verification receipt, and exact-sampler receipt.

The generator-verification receipt records:

- nine sizes and 27 control circuits independently regenerated;
- all byte-identity flags true and discrepancies empty;
- full suite 39/39, generator suite 17/17, verifier-only suite 12/12;
- all three test process return codes zero;
- all three suite statuses PASS.

The sampler receipt records n=20, 1,048,576 probabilities, 1,024 samples, PCG64 seed 20270101, normalization `0x1.fffffffffffffp-1`, probability-vector SHA-256 `82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e`, and sampler verdict PASS.

**Scope limitation:** these are purpose-built Build 1 receipts. They do not embed the Git commit, branch, Actions run ID, artifact digest, or raw test output; the external GitHub run/artifact metadata currently supplies the binding between artifact and source HEAD. The receipts contain test-output hashes, not the output bytes needed to independently recompute those hashes. Preserve the external run/artifact record alongside the receipts.

The Build 1 verifier receipt is not an instance of `research-engine/schemas/experiment-receipt.schema.json`. That is not automatically a defect—the specialized schema names its own purpose—but consumers must not treat its `verdict: PASS` as a general experiment or comparison PASS.

### 1.2 PASS / FAIL / ABSTAIN interpretation

The current Build 1 verifier implements a sound narrow split:

- **PASS:** all nine vortex circuits and all 27 controls independently regenerate byte-identically, and all three required suites meet their minimum counts and return zero.
- **FAIL:** contract/control discrepancies or a required suite marked FAIL.
- **ABSTAIN:** a required suite is unavailable or incomplete, with no discrepancies that independently establish FAIL.

A detail to harden: `execute_test_suite` labels a run NOT_RUN when the observed test count is below minimum before it checks the process return code. A process that actually starts and exits nonzero after discovering too few tests is therefore represented as NOT_RUN/ABSTAIN rather than as a distinct execution failure. Preserve both facts separately (process_started, return_code, discovered_count, count_gate) in a future receipt version. Do not silently turn a low-count failed run into PASS; current code does not do that.

The control receipt reuses all three suite results and independently gates control byte identity. The overall verifier still returns nonzero for every non-PASS verdict. This is appropriate for a CI gate, but consumers should read the receipt verdict/reason rather than infer FAIL from the nonzero process exit: ABSTAIN also exits nonzero.

### 1.3 Generic integration receipt module — semantic validation gap

Reviewed at this HEAD:

- `research-engine/core/receipt.mjs`
- `research-engine/core/receipt.test.mjs`
- `research-engine/schemas/experiment-receipt.schema.json`

The generic module currently provides canonical serialization, hashing, predecessor linkage, and tamper detection. It does **not** load or enforce the JSON Schema and does not check that verdict semantics agree with verification status.

Concrete reproducible review vectors (not executed in this slice):

1. Construct a receipt payload with `verdict: "pass"` and `verification: { status: "not_run", independent: false, checks: [] }`; pass it through `createReceipt`, then `verifyReceipt`. The module hashes the fields and accepts the hash/link as valid. The separate JSON Schema would reject this PASS because it requires verified status, independence, and nonempty all-PASS checks. The module does not invoke that schema.
2. `canonicalize` sorts object keys and uses `JSON.stringify` for primitive serialization, but it does not reject lone UTF-16 surrogates. RFC 8785 requires invalid Unicode data to be rejected rather than canonicalized as an escaped lone surrogate.
3. Sparse JavaScript arrays are not rejected. Array `.map()` skips holes and `.join()` can serialize a sparse array to the same string as a different array (for example, a one-hole array can serialize as `[]`). This creates a canonicalization collision at the JS API boundary. Parsed JSON cannot contain holes, but callers can pass them to `createReceipt`.
4. `verifyReceiptChain` resets the expected predecessor to null after an invalid entry and continues. The chain's overall `valid` remains false, but a later receipt that starts from null can be marked individually valid within the same supplied chain. Consumers must use the top-level chain result; a future version should mark descendants after a break as chain-invalid or require an explicit new-chain boundary.

**Recommended correction before relying on generic PASS receipts:** validate payloads against the versioned schema in both creation and verification; make canonicalization accept only plain JSON values (reject sparse arrays, undefined array/object values, accessors/non-plain objects, and lone surrogates); and ensure chain verification cannot silently resume after a broken link. Add regression tests for the four vectors above. Do not retrofit a PASS onto existing receipts; issue a new receipt/version after fixes.

The current three generic receipt tests cover key-order stability, hash tampering/predecessor mismatch, and unsupported/non-finite values. They do not cover semantic PASS consistency, schema enforcement, invalid Unicode, sparse arrays, or broken-chain continuation.

## 2. Build 2 boundary

### 2.1 Build 1 verifier isolation — source review PASS

At the reviewed HEAD, `independent-verifier.py`:

- requires `family == "iqp_quadratic"`;
- explicitly rejects top-level `cubic_terms`, `T`, `triple_phase_k`, and `cubic_density`;
- regenerates the complete expected Build 1 object and compares canonical bytes, so other unexpected fields—including nested or differently named additions—also fail exact comparison;
- applies equivalent family/field/exact-object checks to topology-control contracts.

This is a fail-closed boundary in the implementation. The current 12 verifier-only tests establish independent regeneration and malformed bundle handling, but they do not contain a dedicated test matrix proving each Build 2 field/family rejection. Add explicit regression tests before treating the boundary as fully regression-covered.

### 2.2 Build 2 evidence status — ABSTAIN

`BUILD2-MEASURED-EXTENSION.md` records:

- density spacing `delta = 0.15`;
- nested cubic densities `1`, `1/3`, and `1/10`;
- `a_(1/10) = 0.498`, reported PASS;
- anticoncentration metric `2.000`;
- `n=30, chi=4096`, reported ABSTAIN.

The same file explicitly says these are owner-supplied values and that raw run identifiers, per-seed observations, confidence intervals, resource ledgers, and source artifact hashes were not included. The repository tree at the reviewed HEAD has no separate Build 2 cubic contract/verifier/receipt implementation. The measured-extension Markdown is a continuity record, not a machine-verifiable experiment receipt.

Therefore:

- `a_(1/10)=0.498` cannot independently earn PASS until its definition, threshold, raw observations, and uncertainty calculation are supplied and independently recomputed.
- `anticoncentration=2.000` cannot be accepted as a gate until the metric definition, estimator, sample basis, and threshold are frozen.
- `n=30, chi=4096` remains ABSTAIN; do not infer completion from a separate n=20 Build 1 attacker run.
- `delta` and the density values are configuration parameters, not evidence that the corresponding experiments completed.

### 2.3 Cross-check of the supplied MPS artifact — Build 1 only

GitHub run [53103732508](https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine/actions/runs/53103732508) is on branch `audit/iqp-vortex-chi-density-mps-20270101`, HEAD `7e1b18d5fd4277ae595f08c8db8259f21f96989c`. Its artifact `18386844394` was downloaded; local SHA-256 matched the reported digest:

`sha256:3b7dbb7a5548dd824e4f9fd1882e61aaa0c221c57ae75f7d4db6ab77bb29527b`.

The artifact is explicitly a **Build 1 n=20 quadratic** attacker receipt, not Build 2 cubic evidence. It contains three MPS arms labelled chi 64/128/256, but the independent receipt reports maximum observed bond dimension 16 for all three and zero discarded-weight sum. The attack receipt reports the MPS convergence-threshold gate ABSTAIN because the frozen specification has no numerical convergence tolerance. The independent receipt reports:

- contract verifier PASS;
- MPS tensor reconstruction and discarded-weight reconciliation PASS;
- sample/hash/XEB/TVD recomputation PASS;
- hardware equivalence ABSTAIN;
- sampler comparison ABSTAIN because no Build 1 sampler output was present in that experiment.

The overall attacker receipt is ABSTAIN. This is not a negative result for MPS; it is an incomplete comparative verdict. It also does not verify the separate Build 2 `chi=4096` statement.

## 3. Required Build 2 receipt boundary

Build 2 must use a distinct schema, family/version identifiers (`iqp_cubic` / `iqp-vortex-cubic-v2`), and domain-separated contract/experiment hashes. Build 1 receipt schemas and hashes must never contain Build 2 density, cubic coefficient, chi, or XEB fields.

Before a Build 2 PASS is considered, its receipt should bind at minimum:

- exact repository, branch, HEAD, frozen Build 2 spec commit, workflow run ID, artifact ID, and artifact digest;
- cubic circuit contract schema/version, complete T triples and phase table, seed, density definition and exact density parameters;
- per-seed raw observations and output hashes for each density/chi cell;
- sampler and attacker identities, source commits, dependency/backend versions, parameters, and all attempts including partial/failed runs;
- metric definitions and preregistered thresholds for `a_delta`, anticoncentration, XEB, convergence, and any other reported gate;
- independent recomputation, confidence intervals/uncertainty, and all discrepancies;
- per-attempt wall/CPU/memory/accelerator ledger, cap enforcement, and hardware-equivalence evidence;
- explicit PASS/FAIL/ABSTAIN verdict and machine-readable reasons.

Use the frozen verdict policy: PASS only when all required arms and independently computable scores pass, raw artifacts and hashes verify, and resource/hardware comparability is established; FAIL for integrity, deterministic, validity, predeclared quality, or cap violations; ABSTAIN for missing evidence, unavailable oracle, incomplete required arm, unverified hardware equivalence, or missing preregistered threshold. ABSTAIN is terminal for that receipt; new evidence gets a new experiment ID and receipt.

## 4. Regression test plan — NOT RUN

The following tests are recommended and were **not run** in this review:

1. Build 1 verifier rejects `family="iqp_cubic"`.
2. Build 1 verifier rejects each of `cubic_terms`, `T`, `triple_phase_k`, and `cubic_density` on both vortex and control contracts.
3. Build 1 verifier rejects an unknown nested cubic payload, not only the four named top-level fields.
4. Generic receipt creation/verification rejects `verdict="pass"` with `verification.status="not_run"`, `independent=false`, or an empty/non-PASS checks list.
5. Generic receipt canonicalization rejects lone surrogates, sparse arrays, and undefined array elements; equivalent valid JSON values retain stable hashes.
6. Chain verifier marks every descendant after a broken predecessor as invalid unless an explicit new-chain boundary is provided.
7. Build 2 validator accepts only its cubic schema/family and refuses Build 1 contracts; Build 1 verifier continues to reject Build 2 inputs.

## 5. Change and execution ledger

This audit note is the only intended file addition for this slice. It is under `docs/audits/`, outside the IQP workflow's watched `research-engine/iqp-vortex-benchmark-v1/**` paths, so it does not intentionally trigger another Actions run.

No tests were run, no new receipt was generated, and no Build 2 code or result was promoted. No workflow was dispatched. No merge, PR, main write, publication, spend, delete, or revert was performed.
