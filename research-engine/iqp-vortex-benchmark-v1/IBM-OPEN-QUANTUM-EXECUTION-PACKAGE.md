# IBM Quantum / Open Quantum execution package — Build 2 candidate lane

Package ID: `iqp-vortex-ibm-openquantum/0.1.0-draft`  
Status: **DRY-RUN PACKAGE ONLY — NOT PREREGISTERED — NO DEVICE JOB AUTHORIZED**  
Parent protocol commit: `60565bb52c2324d353e1629b2fdaa3a610215b86`  
Frozen Build 1 SPEC remains separate: `32203d78f979c6e2ff38eb01d624568b95c0a483`.

This package is a separate IBM/Open Quantum access and submission lane. It does not alter Build 1, Build 2 generator code, prior receipts, or incident `757b2b9`. It makes no hardware, simulator, advantage, or provider-access claim.

## 1. Immutable candidate contract

The following values are copied from the owner instruction and are hard gates. They are not tuning suggestions.

| Field | Required value | Gate behavior |
|---|---:|---|
| Certified treewidth | >= 25 | Reject candidate without an independently checkable certificate |
| Cubic density | >= 0.25 | Reject below threshold; exact density formula must be bound to the versioned generator contract before preregistration |
| Nested cubic structures | Forbidden | Reject any candidate containing a nested cubic structure under the generator's formal predicate |
| delta | 0.15 | Exact parameter; semantics must match the frozen generator/verifier contract |
| a | 0.498 | Exact parameter |
| Anticoncentration target | 2.000 | Exact target and scoring definition must be frozen before results |
| MPS bond dimension | chi=4096 | Mandatory attacker threshold; no claim of hardness if MPS reaches the target within equal caps |

**Semantic hold:** the supplied values do not define the mathematical predicates for cubic density, nested cubic, delta, or the anticoncentration statistic. This package preserves the values without inventing definitions. Before preregistration, bind each to the independent generator/verifier implementation and publish the canonical JCS+SHA-256 contract. Undefined semantics => **ABSTAIN**, not a guessed interpretation.

The candidate is not eligible for physical execution until its generator receipt, independent structural certificate, canonical contract digest, and MPS chi=4096 attack receipt are independently verified.

## 2. IBM Quantum Open Plan — access and hard budget

Candidate backend: IBM Heron r2 `ibm_kingston`, documented at 156 programmable qubits. IBM Open Plan documents up to **10 QPU minutes per rolling 28-day window** in us-east. Access is subject to account eligibility, current backend availability, service limits, and fair-share queueing; a completed job or queue time is not guaranteed.

Budget policy for this project:

- Maximum possible Open Plan allocation: 600 QPU seconds per rolling 28 days.
- Authorized QPU seconds now: **0**.
- Authorized job submissions now: **0**.
- Authorized account signup/linking now: **false**.
- Authorized spend: **$0.00**; paid instances and paid fallback are forbidden.
- No use of conditional 180-minute promotional allocation is assumed.
- A future pilot must specify a per-job shot cap, estimated QPU seconds, transpilation cap, and total rolling-window reservation in the preregistration. The sum must not exceed the remaining verified free allocation.
- Queue wait, compile time, classical preprocessing, simulator time, and QPU execution time must be separately measured. Never convert wall time into QPU time.
- If the free quota, device, or job limits cannot meet the frozen pilot, record NOT RUN/ABSTAIN. Do not silently switch plan, region, provider, backend, or billing mode.

The 600-second figure is a provider-plan ceiling, **not** a reservation, entitlement verification, or authorization to consume it.

## 3. Open Quantum alternative — explicit disclosure gate

Open Quantum Public Compute is an optional alternative only. Current desk research documents a $50 Spark credit promotion per account, refreshed every 90 days, with no card stated, for the Public execution plan. Pricing is quoted before submission and varies by backend and shots.

**Privacy/terms boundary:** Public Compute is routed through qBitTensor Labs. Provider material describes anonymized circuits, results, and metadata being contributed to a shared repository; the platform paper requests/requires citation in resulting publications. This is not private, confidential, or zero-disclosure execution.

Therefore:

- Open Quantum account creation, credit claim, account linking, quote request that requires account creation, and job submission are all unauthorized.
- No circuit, seed, raw sample, metadata, or unpublished research artifact may be sent to Open Quantum under this package.
- Future use requires Zach's explicit written acceptance of the public-network disclosure and citation terms, plus a separately approved zero-spend job budget.
- A $50 credit display is not proof that a particular backend/job is free. Capture the provider's exact pre-submit quote and confirm the plan, credit expiry, backend, shot count, and expected charge before any separately authorized job.

## 4. Circuit package and dry-run boundary

The package must be generated from the independently verified canonical candidate contract; do not hand-edit circuit coefficients after seeing simulator or hardware outputs.

Required immutable package members before any future submission:

1. Canonical JCS contract and SHA-256.
2. Generator source commit, deterministic seed manifest commitment, and candidate graph/cubic-structure certificate.
3. Circuit IR/QASM export, circuit SHA-256, logical qubit count, gate inventory, and bit-order declaration.
4. Backend qualification snapshot: provider, backend ID/version, basis gates, connectivity, calibration timestamp, per-qubit/readout and per-edge two-qubit errors, T1/T2, gate durations.
5. Transpiled circuit, compiler/version/settings, optimization level, layout/transpiler seeds, physical-qubit map, native gate counts/depth, two-qubit count/depth, and SWAP count.
6. Independent circuit-semantics equivalence receipt.
7. Classical attack receipts including MPS chi=4096, plus equal-resource accounting.
8. Preregistration hash, blinded analysis plan, thresholds, exclusion policy, and independent verifier identity/receipt.
9. Per-attempt resource ledger and raw artifact hashes.

### Offline dry-run

The dry-run must validate manifest completeness, contract constants, structural-certificate presence, resource ceilings, provider policy, and authorization flags. It must not import credentials, contact provider endpoints, create accounts, request quotes, submit jobs, or write provider state.

A simulator run is a distinct local-only action. It must identify simulator/version, noise model and source, seed, resource cap, output hash, and `real_qpu_execution=false`. Simulator output cannot satisfy the physical execution gate or be called hardware data. Do not run a simulator until the exact candidate circuit and pinned simulator environment are available.

### IBM mapping notes

The existing Build 1 IQP protocol documents Heron native `rz`/`rzz` compatibility for diagonal one-/two-body phases, with Hadamards transpiled into the backend basis. This does not prove the Build 2 candidate's circuit is supported or shallow. The Build 2 compiler adapter must independently verify gate support, connectivity, routing overhead, and circuit semantics. Any cubic/non-native terms require a declared exact decomposition or the candidate is ineligible.

Open Quantum requires a separate backend adapter and qualification receipt; do not reuse IBM calibration or compiler evidence across vendors.

## 5. Preregistration and statistical gates

Preregistration status remains `DRAFT_NOT_PREREGISTERED`. Before any physical job, freeze and hash:

- contract/generator/verifier commits and canonical JCS digest;
- selected candidate ID, graph certificate, circuit hash and target size;
- backend, device version, calibration snapshot, compiler, layout and transpiler seeds;
- shot count, attempt count, retry policy and exact QPU-second budget;
- independent probability/scoring method, anticoncentration statistic and threshold;
- classical attack matrix, including MPS chi=4096, equal wall/RAM/accelerator/sample caps;
- replicate count, confidence interval method, blinding, exclusions and falsifiers;
- resource-ledger schema and independent verification procedure.

Hard thresholds: treewidth >=25; cubic density >=0.25; nested cubic forbidden; delta=0.15; a=0.498; anticoncentration target=2.000; MPS chi=4096. No post-hoc relaxation is allowed. The statistic's formula, normalization, finite-sample estimator, uncertainty interval, and pass inequality must be made explicit in the frozen analysis code before preregistration. Missing definition or oracle => ABSTAIN.

A hardware advantage claim additionally requires independently verified raw QPU samples, independent scoring, all required classical attackers, paired uncertainty analysis, and measured equal-quality resource advantage. Passing a structural gate, a simulator, or an IBM job alone is not quantum advantage.

## 6. Fail-closed decision states

- **PASS**: every applicable structural, circuit, hardware, scoring, attacker, and ledger gate independently verifies.
- **FAIL**: a deterministic falsifier is observed, such as contract/hash mismatch, forbidden nested cubic, density/treewidth below threshold, circuit semantic mismatch, or a frozen score threshold miss.
- **ABSTAIN**: required oracle, certificate, attacker, calibration, raw sample, budget, or independent verifier evidence is missing.
- **NOT RUN**: no corresponding simulator/device execution occurred. Never replace this with zero samples or a successful dry-run.

## 7. Current authorization state

| Action | State |
|---|---|
| Create this branch/package | Permitted |
| Offline manifest validation | Not yet run |
| Local simulator | NOT RUN |
| IBM account signup/linking | NOT AUTHORIZED |
| IBM QPU job submission | NOT AUTHORIZED |
| Open Quantum signup/credit claim | NOT AUTHORIZED |
| Open Quantum data disclosure/job | NOT AUTHORIZED |
| Spend / paid fallback | $0 authorized |
| External contact | NOT AUTHORIZED |
| Publication | NOT AUTHORIZED |
| Incident `757b2b9` modification | FORBIDDEN |
| Main write / merge / PR | FORBIDDEN |

## 8. Source references

Access terms were captured in the parent branch's desk-research document dated 2027-01-01. Recheck primary sources immediately before any future action:

- IBM plans and Open Plan limits: https://qiskit.qotlabs.org/docs/guides/plans-overview
- IBM Open Plan / Heron r2 announcement: https://www.ibm.com/quantum/blog/open-plan-updates
- IBM `ibm_kingston` backend and calibration: https://quantum.cloud.ibm.com/computers?system=ibm_kingston&type=Heron
- IBM fair-share scheduler: https://quantum.cloud.ibm.com/docs/en/ibm-quantum-platform/fair-share-scheduler
- IBM job limits: https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/job-limits
- Open Quantum credits: https://docs.openquantum.com/concepts/credits/
- Open Quantum pricing and public/private plans: https://www.openquantum.com/pricing
- Open Quantum public-data description: https://www.openquantum.com/Open_Quantum__Democratizing_Access_to_Quantum_Computing_Resources_Final.pdf

Current result: **package draft only; no signup, quote, simulator run, QPU job, or physical evidence.**
