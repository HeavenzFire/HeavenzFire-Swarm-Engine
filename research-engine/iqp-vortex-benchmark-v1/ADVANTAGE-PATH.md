# IQP Vortex advantage-path audit plan

Status: **comparison harness committed; CI execution NOT RUN / not yet observed; no advantage verdict**.

## Immutable evidence inputs

- Repository: `HeavenzFire/HeavenzFire-Swarm-Engine`
- Audit branch: `audit/iqp-vortex-chi-density-mps-20270101`
- Frozen quadratic SPEC: `32203d78f979c6e2ff38eb01d624568b95c0a483`
- Exact n=20 sampler source: `70aeb4bd4c9595e3e7a9d1a513ccd110032a4ff7`
- Sampler run/artifact: `53103419515` / `18386709487`
- Sampler archive digest: `sha256:39e7078552b63df54b288ea37355acebd1a72944ef32d33ed3272fdf35f1eafa`
- Sampler probability-vector digest supplied with the receipt: `82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e`
- Direct MPS/uniform audit HEAD: `f9633f317a8a5a19e484bb834f6140e6479a0734`
- Attacker run/artifact: `53103732508` / `18386844394`
- Attacker archive digest: `sha256:3b7dbb7a5548dd824e4f9fd1882e61aaa0c221c57ae75f7d4db6ab77bb29527b`

Build 1 remains quadratic. Build 2 cubic-density claims remain a separate experiment family. No Build 2 numbers are imported into Build 1 receipts.

## Current strongest classical baseline

The existing n=20 direct circuit-to-MPS implementation is the strongest measured classical attack in this repository slice. Its receipt reports chi 64/128/256, maximum bond dimension 16, zero discarded squared singular weight, fidelity approximately 1, full-state TVD approximately 2.67e-15, and XEB around 14.1. The exact reference is used for scoring, not as the MPS input. This result means the tested n=20 instance is classically tractable by this construction. It does not establish a general scaling law or quantum advantage.

Uniform independent bitstrings are retained as a weak spoofing/control baseline, not treated as the strongest attacker.

## Added comparison harness

- `compare_n20_artifacts.py` downloads the two pinned GitHub Actions artifacts by immutable artifact ID, verifies the archive SHA-256 digests, reconstructs the n=20 exact probability vector from the frozen quadratic contract, checks the supplied probability-vector digest, extracts the sampler's 1,024 draws, and independently recomputes sampler/uniform/MPS XEB and empirical TVD.
- It reports sampler-minus-classical XEB and pairwise empirical TVD between the sampler and each classical arm. It independently reconciles the existing uniform and MPS scores before issuing a receipt.
- `tests/test_compare_n20_artifacts.py` covers stream extraction, ambiguous/invalid streams, XEB/TVD calculation, and pairwise TVD.
- `.github/workflows/iqp-vortex-n20-comparative.yml` runs the tests, performs the artifact-backed comparison, and uploads `n20-comparative-receipt.json`.
- Expected output verdicts are intentionally split: comparison execution may PASS when all inputs and recomputations reconcile; quantum advantage remains ABSTAIN because these inputs are all classical and no matched physical-device run exists.

**Execution state:** workflow source is committed, but no workflow run or comparative receipt has yet been observed for this audit branch. The connected GitHub action interface exposes run/artifact inspection and reruns, but no workflow-dispatch operation. The branch push did not return a run in the available run lookup. Therefore CI tests and numerical comparison remain **NOT RUN** in this audit record; do not infer PASS from the workflow definition.

## Strongest-classical baseline ladder

Each arm must consume the same pinned circuit contract, report the same sample budget where sampling applies, and produce a separately verifiable receipt. Keep independent implementations genuinely independent.

1. **Direct MPS / TEBD** — existing circuit-to-MPS path; sweep chi 16, 32, 64, 128, 256, 512, 1024 and resource-bound higher values. Record singular spectra, per-gate discarded weight, canonicalization/gauge, norm drift, max bond, contraction order, sample-generation and scoring time, peak RSS, CPU, and energy only where a validated meter exists.
2. **Independent tensor-network contraction** — derive a contraction network directly from the frozen gate/graph contract; use a separately implemented contraction-order search and contraction kernel. Record induced width, peak intermediate tensor size, FLOPs/estimated FLOPs, measured wall time and memory. Compare small fixtures against exact enumeration and n=20 against the exact probability oracle.
3. **Stabilizer / stabilizer-rank baseline** — characterize the non-Clifford phase gates from the actual phase polynomial before selecting a decomposition. Use exact Clifford simulation for the Clifford subset and a documented stabilizer-rank or quasiprobability decomposition for the residual gates. Record rank growth, sampling overhead, variance, and failed resource-limited attempts. Do not label an unsupported Clifford approximation an exact simulator.
4. **Low-rank / Fourier / meet-in-the-middle baselines** — test truncated Fourier representations, graph separators, low-rank phase-matrix factorization, and meet-in-the-middle contraction. Freeze truncation/rank selection before looking at held-out scores; publish approximation error and score bias.
5. **Spoofing controls** — uniform, product-of-marginals, low-order correlator, heavy-output / top-k, and fixed-seed memorization controls. These are controls to falsify weak scoring protocols, not presumed strongest simulators. Keep training/calibration samples disjoint from held-out scoring samples.
6. **Cross-checks** — independent XEB, confidence intervals, empirical-vs-ideal TVD where a full oracle exists, pairwise empirical TVD, collision statistics, marginal/correlator checks, and a second verifier that does not import producer code.

## Scale and density/noise plan

- Build 1 sizes are n=20/30/40/50 for the scale-out stage, but the current exact full-distribution oracle is capped at n=20. For n>20, report only observables with a valid independent oracle or preregistered unbiased estimator; full-distribution TVD is **NOT AVAILABLE** unless an exact probability vector or rigorous estimator is supplied.
- Run all classical baselines at n=20 first, then n=30/40/50 under fixed CPU, wall-time, and memory caps. Record every attempted configuration, including failures and incomplete runs. Never compare a completed device run to a classical run that silently exceeded a cap.
- Noise/delta sweep at delta=0.15 is not currently a frozen Build 1 contract. Define the noise channel, placement, calibration, sampling process, and output scoring before execution.
- The cubic-density sequence 1, 1/3, 1/10 and the reported a_{1/10}=0.498 / anticoncentration 2.000 belong to Build 2 only. The current Build 2 summary does not provide exact cubic instance definitions, seeds, coefficient tables, formal density/estimator definitions, raw per-instance outputs, chi/truncation traces, uncertainty intervals, or complete resource ledgers. These are the exact missing inputs. Deterministic generation is allowed only if a frozen Build 2 SPEC formally defines the instance family and generation procedure; the available Build 2 summary does not establish that permission. Therefore Build 2 raw-input regeneration and the n=20/30/40/50 cubic sweep are **NOT RUN**.

## Advantage gate

No advantage claim until all of the following are satisfied:

- A physical-device sample set is tied to the same frozen circuit contract and independently verified.
- The strongest applicable classical baselines above are run under preregistered, comparable resource caps, with failed and incomplete attempts retained.
- Device and classical XEB estimates use the same ideal-probability definition and independent confidence procedures. TVD is reported only where mathematically supported.
- Device noise, calibration, shots, runtime, memory, energy, and total resource accounting are measured rather than inferred.
- The device result beats the best classical baseline by a preregistered margin with uncertainty intervals that exclude the no-advantage region.
- Independent verifiers reproduce the receipt from raw streams and pinned inputs.

Until then: **ADVANTAGE = ABSTAIN**. A strong classical result is useful evidence, not a failure of the project.
