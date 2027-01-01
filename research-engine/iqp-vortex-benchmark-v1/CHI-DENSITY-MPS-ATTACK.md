# CHI-density / MPS adversarial audit — 2027-01-01

Status: **ABSTAIN — execution blocked by missing reproducible Build 2 inputs**

## Scope and immutable boundary

- Repository: `HeavenzFire/HeavenzFire-Swarm-Engine`
- Audit branch: `audit/iqp-vortex-chi-density-mps-20270101`
- Audit base: Build 1 commit `4a44b3501f3b5193ed83d4906c5ff920cae98af9`
- Frozen Build 1 SPEC commit supplied and resolved: `32203d78f979c6e2ff38eb01d624568b95c0a483`
- Build 1 is quadratic only. Its deterministic contract generator/verifier is not a chi-density or MPS implementation.
- Build 2 cubic chi-density is a separate family and must remain outside Build 1 circuit hashes, generator receipts, and verdicts.

This audit makes no quantum-advantage claim and does not promote Build 2 measurements into Build 1 evidence.

## Independently checked repository facts

1. GitHub resolves the repository `HeavenzFire/HeavenzFire-Swarm-Engine`.
2. GitHub resolves the supplied Build 1 commit `4a44b3501f3b5193ed83d4906c5ff920cae98af9`.
3. Workflow run `53101361391` is completed with conclusion `success`, head SHA `4a44b3501f3b5193ed83d4906c5ff920cae98af9`, and one completed job. Its steps include deterministic/rejection tests, generation of all frozen quadratic contracts, independent byte regeneration/comparison, receipt writing, and artifact upload.
4. The current remote Build 1 branch ref has advanced beyond the supplied commit to `2f6150c4f7220755992c70938a0214fc39994c76`. This audit intentionally branches from the explicitly supplied and verified Build 1 commit, not the moving ref.
5. The current remote frozen-SPEC branch ref resolves to `d1231613def1cf43d8057e4559e5a3916cd10ab6`, while the supplied frozen SPEC commit `32203d78f979c6e2ff38eb01d624568b95c0a483` independently resolves. The audit pins the supplied commit as its reference.
6. The Build 1 package contains `SPEC.md`, `vortex-generator.py`, `independent-verifier.py`, tests, `README-BUILD1.md`, and `BUILD2-MEASURED-EXTENSION.md`. The inspected Build 1 README explicitly says no sampler, attacker, probability oracle, XEB calculation, runtime comparison, or quantum-advantage test is implemented.
7. `BUILD2-MEASURED-EXTENSION.md` records delta 0.15, nested cubic densities 1, 1/3, 1/10, reported (a_{1/10}=0.498) PASS, anticoncentration 2.000, and n=30, chi=4096 ABSTAIN. It explicitly says these are owner-supplied measurements and that raw run identifiers, per-seed observations, confidence intervals, resource ledgers, and source artifact hashes were not included.

## Exact execution blocker

The available Build 2 extension is a summary, not a reproducible experiment input. It does not specify or supply:

- the exact cubic circuit/instance definitions, seeds, coefficient tables, or raw per-instance inputs;
- the mathematical definition and normalization of “chi-density” and the estimator used for each reported density;
- the MPS tensor-network mapping, site/qubit ordering, boundary conditions, gauge/canonicalization convention, contraction/evolution algorithm, and sampling method;
- the chi sweep, singular-value truncation policy, discarded-weight history, convergence traces, and raw observables;
- per-run resource ledgers, attempt/retry records, output hashes, and environment/dependency pins;
- the actual n=30, chi=4096 run output behind ABSTAIN.

Without these inputs, implementing a new MPS run would mean inventing a different experiment. It could not falsify or reproduce the reported measurements. Therefore the MPS attack is **NOT RUN**, not passed.

## Adversarial protocol required before execution

The following are required inputs and tests, not claims that they have already run.

### A. Freeze the target

Create a new Build 2 experiment ID and pin every cubic circuit instance, seed, coefficient table, density definition, estimator, source commit, dependency/backend versions, and raw input hash. Do not modify Build 1 contracts or receipts.

### B. Independent MPS convergence attack

For every frozen instance:

- Independently construct the MPS representation from the pinned cubic circuit definition; do not import the producer's tensor construction, amplitudes, sampler, or density estimator.
- Sweep at least chi = 64, 128, 256, and the reported chi=4096 where resource-feasible. Record every attempted chi, including failed or incomplete attempts.
- Record site ordering, boundary conditions, canonicalization, truncation rule, singular spectra, discarded weight per bond and cumulatively, normalization drift, observable estimates, uncertainty, runtime, peak memory, and output hashes.
- Compare against exact statevector/enumeration on all feasible small fixtures. An exact small-fixture mismatch beyond a preregistered numerical/statistical tolerance is FAIL.
- For larger instances, require a preregistered convergence criterion and uncertainty procedure before examining results. A result that changes beyond that criterion as chi increases falsifies convergence for that instance. Failure to reach the criterion within the frozen resource cap is ABSTAIN, not evidence for the density claim.
- Repeat with at least one independently implemented contraction/order path. Agreement between two wrappers around the same core implementation does not count as independent replication.

### C. Density and anticoncentration falsification

- Define the density numerator, denominator, normalization, sampling population, and estimator mathematically before computation.
- Recompute every reported density from raw observations; preserve per-instance values rather than only aggregate means.
- Recompute (a_{1/10}) and anticoncentration from independently generated MPS outputs and independently evaluated probabilities, with uncertainty intervals and effective sample counts.
- Test sensitivity to chi, site ordering, truncation, finite sample count, and seed. Do not select fitting windows or discard runs after observing outcomes.
- A reproducible violation of the preregistered density relation or quality threshold is FAIL. Missing raw data, unstable convergence, unbounded estimator bias, or inadequate precision is ABSTAIN.

### D. Verdict discipline

- **PASS:** only after independent reproduction, convergence, predeclared statistical gates, exact-small-fixture checks, and complete resource accounting all pass.
- **FAIL:** a reproducible counterexample violates a frozen mathematical or numerical requirement.
- **ABSTAIN:** incomplete execution, missing oracle/raw data, unverified convergence, or resource/precision insufficiency.
- Do not convert the Build 1 generator receipt into a Build 2 or MPS receipt.
- No runtime ratio, chi value, density sequence, or XEB statistic alone establishes quantum advantage.

## Claimed versus measured versus executed

| Item | Evidence status |
|---|---|
| Build 1 deterministic quadratic generator and independent verifier | GitHub workflow success observed for run 53101361391 at the supplied Build 1 SHA |
| Build 1 receipt: 9 sizes, byte-identical, discrepancies [] and digest supplied by owner | Owner-reported details; artifact bytes not independently downloaded/hashed in this audit |
| Build 2 delta/density/(a_{1/10})/anticoncentration values | Owner-reported in the committed extension summary; raw measurements not present |
| n=30, chi=4096 ABSTAIN | Owner-reported; underlying run not present |
| Independent MPS execution | **NOT RUN** |
| MPS convergence | **NOT RUN** |
| Independent density recomputation | **NOT RUN** |
| Independent receipt | **NOT ISSUED** |
| Audit tests | **NOT RUN** (documentation-only commit) |

## Exit criteria / next concrete input

Resume execution only when the Build 2 producer supplies a pinned reproducible bundle containing exact cubic instances and seeds, the formal chi-density/anticoncentration definitions, raw per-run outputs, MPS configuration and truncation traces, and complete resource metadata. Then implement the independent MPS path on this audit branch and issue a separate Build 2 audit receipt.

Current verdict: **ABSTAIN — exact blocker documented above.**
