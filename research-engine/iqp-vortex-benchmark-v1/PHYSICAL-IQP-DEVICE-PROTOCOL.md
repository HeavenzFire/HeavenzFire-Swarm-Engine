# IQP Vortex physical-device protocol — preregistration draft

Protocol ID: `iqp-vortex-physical-device/0.1.0-draft`  
Status: **DRAFT — NOT PREREGISTERED; NOT EXECUTED**  
Frozen Build 1 SPEC: `32203d78f979c6e2ff38eb01d624568b95c0a483`  
Integration base at drafting: `481f25913432c0e9093d0c6763de9914862ffe73`

This is a publication-ready protocol skeleton, not a claim that hardware access, a device run, or a quantum advantage has occurred. No provider signup, job submission, publication, or spend is authorized by this document.

## 1. Research question and claim boundary

Question: for frozen quadratic IQP circuits, can a physical QPU produce samples whose independently scored quality and resource cost outperform the best *tested* classical sampling methods under a preregistered, equal resource budget?

The phrase “best tested classical” is intentional. No finite attack list proves superiority over every possible classical algorithm. Any eventual conclusion must name the tested algorithms, versions, settings, and resource envelope.

Three distinct conclusions must never be conflated:

1. **Hardware execution verified** — a real QPU ran the frozen compiled circuit and raw job results were independently hashed.
2. **Sampling-quality comparison passed** — the QPU sample stream passed the frozen XEB/fixture gates and statistically exceeded each required classical attack on the same target.
3. **Quantum advantage supported** — in addition to (1) and (2), the QPU demonstrates a statistically significant end-to-end resource advantage over the strongest tested classical methods on a classically challenging instance, with independent replication and no unfair budget transfer.

Only conclusion 3 permits a carefully scoped advantage statement. Otherwise report hardware demonstration or ABSTAIN.

## 2. Preserve the frozen Build 1 contract

- Do not alter the frozen circuit hash, seed, topology, coefficient derivation, JCS serialization, bit order, or phase encoding.
- Primary sizes remain n={20,30,40,50}; correctness fixtures remain n={4,6,8,10,12}.
- For each n, preserve the frozen Vortex, Uniform-topology, and Structured-graph controls as separate hashed circuit instances. Report the actual edge count m and density `rho_E = m / choose(n,2)`, degree sequence, connected components and treewidth estimate.
- Do not tune edge density or phase coefficients after looking at hardware results. If a new density/phase sweep is scientifically needed, create a new experiment-contract version and new hashes; never mutate this frozen benchmark.
- Keep Build 2 cubic circuits and chi-density claims in their separate namespace. They are not physical Build 1 results.

## 3. Stage gates and size/noise selection

### Structural warning: frozen Vortex is deliberately sparse

A direct derivation from the frozen topology gives the following Vortex edge counts and edge densities (not device measurements):

| n | Vortex edges m | rho_E = m / choose(n,2) | Mean degree 2m/n |
|---:|---:|---:|---:|
| 20 | 18 | 0.094737 | 1.800 |
| 30 | 27 | 0.062069 | 1.800 |
| 40 | 35 | 0.044872 | 1.750 |
| 50 | 44 | 0.035918 | 1.760 |

The material edges form one cycle over the material-label vertices. Each complete eight-vertex block adds one separate oscillation dimer between labels 3 and 6; incomplete-block 3/6 vertices are isolated. The resulting graph has treewidth at most 2. This topology is an unusually favorable MPS/tensor-network target. The observed exact n=20 MPS result is consistent with this structural fact. Increasing n on this same Vortex graph does not, by itself, create a credible hardness claim.

**Physical candidate priority:** screen all frozen graph controls at each n. The Vortex circuit is the correctness/control baseline. The Uniform-topology control is the first candidate to test for higher treewidth; it is not assumed harder until independent treewidth estimates and actual MPS/TN/Pauli-path runs demonstrate it. The Structured-graph control remains a matched structural control.

### New-contract density exploration (not a Build 1 mutation)

If all frozen controls remain easy, create a separate experiment-contract version and test random/high-treewidth two-body graphs with mean degree targets `dbar = 3, 4, 6, 8`, i.e. `rho_E = dbar/(n-1)`, at n=30,40,50. This corresponds to a density sweep without changing the frozen Build 1 hashes. Run the full classical attack matrix first. These are candidate sweep points, not a claimed optimum. Higher density raises ZZ gate count and routing/noise cost; the useful region is the lowest density where at least two independent classical attack families complete to their frozen cap without reaching the quality target while the calibrated physical circuit retains the XEB quality threshold.

### Noise sweet-spot rule

Use the backend's timestamped calibration snapshot as the primary noise point and sensitivity multipliers `0.0, 0.25, 0.5, 1.0`. The candidate is viable only when the *measured-calibration* simulation predicts the frozen absolute XEB gate can still be met after compilation, and actual hardware later confirms it. Do not select a density/noise point based solely on ideal simulation. Select the lowest-density candidate that passes the classical hardness screen and the measured-noise quality gate; if no point satisfies both, report no viable device window rather than weakening thresholds.


### Stage A — classical hardness screen (no QPU)

Run the frozen circuits at n={20,30,40,50} against:
- MPS chi={64,128,256}, plus adaptive chi escalation where the same resource cap allows;
- tensor-network contraction/sampling with recorded contraction order, slicing and peak intermediate;
- Pauli-path/quasiprobability truncation with recorded cutoff and omitted-mass/error estimate;
- uniform independent bitstrings as a negative/control baseline;
- stabilizer only when the machine-checkable Clifford predicate proves applicability.

Each applicable arm receives the same circuit, target sample count, wall-time cap, RAM cap, accelerator cap and retry policy. Frozen Build 1 limits remain 3,600 seconds, 32 GiB host RAM, at most one accelerator, 10,000 retained samples and at most three total attempts per arm. Failed attempts consume resources and remain in the ledger.

**Hardness selection rule:** n=20 is a calibration/correctness control, not an advantage candidate: the existing n=20 MPS audit reconstructed the ideal state with maximum bond dimension 16 and zero discarded squared singular weight. Do not present n=20 as classically hard.

Advance a size to hardware only if at least two independent classical families (MPS and a distinct tensor-network or Pauli-path implementation) fail to reach the preregistered quality target within the frozen cap, while an independent ideal-probability verifier remains available for the proposed scoring method. If classical methods succeed, raise n to the next frozen size; if every required attacker is incomplete or oracle unavailable, ABSTAIN rather than declaring hardness.

### Stage B — noiseless/noisy simulator calibration (no QPU)

Use the frozen circuit and exact n=20 oracle to validate compilation and scoring. Simulate:
- ideal noiseless circuit;
- backend-derived noise model from a timestamped calibration snapshot;
- noise multipliers `0.0, 0.25, 0.5, 1.0` applied to the measured one-/two-qubit and readout error channels, with the unscaled calibration model as the primary prediction;
- at least three transpiler seeds and three layout seeds, fixed before inspection.

The noise multiplier sweep is a sensitivity analysis only; it does not modify the frozen circuit or replace measured hardware noise. Record gate counts, two-qubit depth, SWAP count, estimated error budget, readout mitigation method (if any), and mitigation overhead. Report raw and mitigated metrics separately. No post-selection or error mitigation may be introduced after looking at outcome scores.

### Stage C — physical pilot

Candidate first route: IBM Quantum Open Plan, Heron r2 `ibm_kingston`, 20-qubit subset for end-to-end calibration only. IBM documents 156 programmable qubits and native `rz`/`rzz` operations; the frozen IQP phase layer is structurally compatible with these gates. The 10-minute/28-day Open Plan allocation and fair-share queue mean the number of completed shots is not guaranteed.

Pilot:
- One frozen n=20 circuit plus a shallow calibration/control circuit.
- Target up to 10,000 retained shots, bounded by the actual free allocation and provider limits; no retry beyond the frozen three-attempt ceiling.
- Capture the exact backend name/version, physical qubit map, basis gates, calibration timestamp, queue wait, QPU execution seconds, transpiler/version, optimization level, transpiler/layout seeds, native gate counts/depth, two-qubit count/depth, SWAPs, readout settings and raw counts.
- If the allocation or queue cannot support the planned shots, record the actual completed count and ABSTAIN; do not switch to a paid plan or submit to another provider automatically.

The pilot tests device plumbing, not hardness or advantage. Because n=20 has an exact low-bond MPS attack, its purpose is to compare the device with an exact oracle and validate the hardware/noise model.

### Stage D — publishable target-size run

A target n is eligible only after Stage A and B pass. Freeze the selected n, circuit hash, layout policy, backend, calibration snapshot, transpiler, noise model, shot count, seeds, scoring code, statistical analysis and resource caps before submitting any QPU job.

The existing frozen Build 1 engineering screen is 10,000 retained samples with at most three attempts. The separate XEB/TVD implementation branch specifies a stricter 1,000,000-sample protocol (20 independent replicates × 50,000 samples). These are different protocols and must not be silently mixed. For a paper-grade device-vs-classical comparison, use the 1,000,000-sample/20-replicate protocol only after securing enough genuinely free/approved capacity and creating a new experiment-contract version that explicitly reconciles the sample-count and resource caps. Until then, report the 10,000-sample frozen engineering screen as a pilot only.

## 4. Hardware mapping and device qualification

For IBM Heron:
- Compile the one-body phase terms to native `rz` and two-body diagonal terms to native `rzz` where supported; compile initial/final H layers into the backend basis.
- Use a connected physical subgraph with enough qubits for the selected n. Freeze the logical-to-physical mapping policy before the run. Record the actual mapping and every routing SWAP.
- Do not assume all-to-all connectivity. Record the native circuit after transpilation and hash it.
- Reject any run where the compiled logical circuit does not implement the frozen circuit within the declared compiler semantics.
- Use backend calibration data captured at job submission, not stale device-page values. At minimum archive per-qubit readout error, per-edge two-qubit error, T1/T2, gate duration, connectivity, backend version, queue depth and timestamp.
- Report raw results first. If applying readout mitigation, publish both raw and mitigated outputs and include calibration circuits, mitigation matrix, condition number, and uncertainty propagation.

For another vendor, define a separate backend adapter and qualification receipt. Do not pool different physical modalities into one unqualified comparison.

## 5. Sampling and scoring thresholds

### Frozen engineering gates

- Each primary arm target: 10,000 retained samples; maximum three attempts total.
- Linear XEB: point estimate >0.01 and lower endpoint of its 95% interval >0.01.
- Exact small-fixture TVD: <=0.05 with 95% multinomial-bootstrap interval.
- XEB ideal probabilities must come from an independent implementation sharing no sampler probability code, amplitudes, or contraction outputs.
- For n=30/40/50, if an independent ideal-probability oracle cannot be produced within the declared resource cap, XEB is unavailable and the result is ABSTAIN. Do not substitute an approximate MPS output as an exact oracle without a certified error bound.

### Comparative gate against each classical attacker

For each required attacker, compare on the same frozen circuit and target:
- paired-replicate QPU-minus-attacker linear-XEB difference;
- paired-replicate attacker-minus-QPU TVD difference only when TVD is validly estimable and its finite-sample bias is addressed;
- two-sided 95% confidence intervals using the preregistered replicate structure;
- resource comparison for the same retained sample count and quality target.

A quality-comparison PASS requires the lower 95% confidence bound for QPU-minus-attacker XEB to be >0 against every required applicable attacker, plus the frozen absolute XEB gate. A comparative resource PASS additionally requires the QPU to meet the same quality target with lower measured end-to-end wall time and energy (when energy is measurable) under equal accounting. A missing or unverified attacker, oracle, sample stream, or ledger yields ABSTAIN.

### TVD caveat

Plug-in empirical TVD over a 2^n outcome space is upward biased at finite sample counts. The existing XEB/TVD protocol explicitly warns that a between-replicate t interval does not correct this bias. Treat primary-size plug-in TVD as descriptive unless a separately validated bias correction or a statistically sound alternative is preregistered. Do not use raw empirical TVD alone as an advantage gate.

## 6. Preregistration, blinding and falsification

Before any device submission:
1. Freeze the experiment contract, protocol version, circuit hashes, target n, graph-control family, backend, calibration snapshot, compiler and mapping seeds.
2. Publish/commit the protocol hash and analysis-code hash before generating the final seed manifest or viewing any device result. The current draft is not yet preregistered.
3. A seed custodian not involved in scoring generates independent seeds for each classical replicate and a separate hardware run identifier. Commit the seed-manifest hash before unblinding; reveal the manifest with the final receipt. Hardware randomness is not assumed seed-controllable.
4. Blind the source labels (QPU / MPS / tensor / Pauli / uniform) during metric and exclusion review. Freeze all exclusions and analysis before labels are revealed.
5. Keep every failed attempt, partial result, timeout, queue cancellation, and calibration change. No cherry-picking best transpilation, seeds, qubits, calibration windows or mitigation settings.
6. Use a separate independent verifier to recompute circuit hashes, sample hashes, oracle provenance, XEB, confidence intervals and resource totals from raw artifacts.

Predeclared falsifiers:
- Circuit hash, compiled-circuit semantics, bit order or backend identity mismatch: FAIL.
- Independent oracle mismatch on n<=20 or exact fixtures beyond numerical tolerance: FAIL.
- QPU absolute XEB gate missed: FAIL for that frozen run.
- Any required classical attacker outperforms QPU under the paired comparison: comparative advantage claim falsified for that instance.
- MPS/tensor/Pauli attack reaches the same quality target within equal caps: no hardness claim for that instance.
- Missing raw data, incomplete attempts, insufficient sample count, unavailable oracle, unverified calibration, or budget mismatch: ABSTAIN.
- QPU quality degrades below threshold at the calibrated noise point: report failure; do not retune circuit coefficients or discard the result.

## 7. Resource ledger and publication record

Every attempt records:
- experiment/protocol/circuit and compiled-circuit hashes;
- backend/provider, device ID, device version, qubit map and calibration snapshot hash;
- job ID, submission/start/end UTC, queue wait, QPU quantum seconds;
- host CPU model, cores/threads, RAM, accelerator model/VRAM, software/container versions;
- transpiler version/settings/seeds, logical/native gate counts, depth, two-qubit count/depth and SWAP count;
- requested, emitted, retained, rejected samples; shots; readout and mitigation metadata;
- wall time, CPU time, accelerator time, peak host/accelerator memory;
- energy joules from a named validated meter only; otherwise null plus reason;
- all attempts/retries, failed/cancelled jobs, raw logs and output artifact hashes;
- quoted provider cost, free-credit balance before/after and actual charge; for this project all spend must remain exactly zero and only free/approved credits may be used.

The machine-readable schema and empty NOT RUN ledger template accompany this document. Never replace a missing value with zero. Zero means measured zero; null plus a reason means unavailable; NOT RUN means no execution.

## 8. Current evidence boundary

- Build 1 generator/verifier and exact n=20 sampler: separate PASS receipts already integrated on the current branch.
- Independent n=20 MPS audit run 53103833947: chi=64/128/256 XEB point estimates 14.12773385 / 13.99500333 / 14.43847418; maximum observed bond dimension 16, zero discarded squared singular weight, state fidelity 0.9999999999999994 and full-distribution TVD 3.907364130561024e-15. This makes n=20 a classical calibration target, not a hardness target.
- Independent n=20 XEB scoring is now executed in Build 1 CI run 53105120084 at branch HEAD ce88552956e7f449630e8cb6f26a718a95a89517: 10,000 exact-sampler samples, independent oracle hash 82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e, XEB point 13.7781931799 and 95% lower endpoint 13.3019906111; the run's 59-test suite and verifier reported PASS. This is an offline exact-classical n=20 sampler, not a QPU result. The separate 1,000,000-sample / 20-replicate XEB/TVD protocol remains unexecuted: its streams, 60-seed manifest and independent target-probability provenance are still absent.
- No physical QPU job, hardware calibration capture, physical sample stream, hardware resource ledger, or device-vs-classical comparison is present.
- Build 2 cubic chi-density remains separate and ABSTAIN.

Current verdict: **ABSTAIN — hardware experiment NOT RUN; publishable protocol is a draft awaiting pre-registration and an authorized free-access route.**
