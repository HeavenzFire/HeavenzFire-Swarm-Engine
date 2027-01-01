# IQP Vortex Benchmark v1 — Frozen Specification

Status: contract frozen; implementation and results not yet certified.
Build 1: quadratic IQP only. Build 2: separate cubic interface, excluded from all Build 1 hashes, results, and verdicts.
This is an emulator benchmark specification, not a quantum-advantage claim.

## 1. Circuit contract

For n in {20,30,40,50}, z in {0,1}^n, define s_j(z)=(-1)^z_j and

f2(z) = sum_j theta_j s_j(z) + sum_(j,k) in E, j<k theta_jk s_j(z)s_k(z).

U2 = H^tensor-n diag(exp(i f2(z))) H^tensor-n
p2(x) = |<x|U2|0^n>|^2
      = 2^(-2n) |sum_z (-1)^(x dot z) exp(i f2(z))|^2.

Vertex indices are 0-based. Serialized bitstrings are exactly n bits, qubit 0 most-significant. Implementations using another internal convention must convert explicitly and test it.

Angles have exact integer representation phase_k in {0,...,8}, interpreted as theta=2*pi*phase_k/9 modulo 2*pi. No floating-point number is permitted in a circuit contract. Floating-point arithmetic is permitted in numerical evaluation, with precision and libraries recorded.

### Build 2 cubic interface (not Build 1)

Build 2 adds T subset {(j,k,l):j<k<l} and sum_(j,k,l) in T theta_jkl s_j s_k s_l. Its family identifier is iqp_cubic and version identifier iqp-vortex-cubic-v2. It has a separate schema and hash namespace. Build 1 validators MUST reject cubic coefficients, nonempty T, or any family other than iqp_quadratic. No Build 2 data may enter Build 1 receipts or tables.

## 2. Deterministic vortex generator

Fixed UTF-8 seed:
HEAVENZFIRE-IQP-VORTEX-BENCHMARK-V1-20261231

Material residue cycle: [1,2,4,8,7,5].
Oscillation residue cycle: [3,6].
Vertex label word W: [1,2,4,8,7,5,3,6], repeated. For vertex j, r_j=W[j mod 8]. Residue 9 is 0 mod 9, a fixed point, not a nonzero vertex label.

### Topology

Let M=[1,2,4,8,7,5]. Let I_M be increasing vertex indices whose labels are in M. Add edges between consecutive I_M entries, including last-to-first wrap. For each complete eight-vertex block b, add one oscillation edge between its local-label-3 vertex and local-label-6 vertex. Ignore an incomplete final block for this pairing. Edges are unordered pairs with lower endpoint first, duplicates removed, and final edge list lexicographically sorted. Both edge classes create diagonal ZZ terms. No XX terms occur in this IQP diagonal layer.

### Coefficients

Use SHA-256, domain separated. For a one-body coefficient, hash UTF-8 bytes:
"HF-IQPV1|SEED|" + seed + "|ONE|" + decimal(vertex_index)

For an edge coefficient, hash:
"HF-IQPV1|SEED|" + seed + "|TWO|" + decimal(lower_index) + "|" + decimal(higher_index)

Interpret the first eight digest bytes as unsigned big-endian integer q; phase_k=q mod 9. Include every vertex and every edge in the coefficient table, including zero phases. No PRNG, platform RNG, clock, process ID, agent vote, float, or hidden state may affect generation. This expander ensures determinism, not cryptographic unpredictability.

## 3. Generator controls

Each control is a separate circuit instance and receives its own full contract and hash.

1. Vortex: Section 2 topology and coefficients.
2. Uniform-topology: m=number of vortex edges. Enumerate every unordered pair (j,k), j<k. Sort by SHA-256 digest of UTF-8 "HF-IQPV1|RANDOM-EDGE|" + seed + "|" + decimal(j) + "|" + decimal(k); digest ties break lexicographically. Select first m. Assign phases using the Section 2 coefficient derivation.
3. Structured graph: enumerate undirected circulant candidates (j,(j+d) mod n), d=1 then 2, discard self-edges, canonicalize, deduplicate, order by (d,j,lower,higher), select first m, then lexicographically sort. Assign phases using Section 2 coefficient derivation.

Report graph properties, including edge count, degree distribution, connected components, and treewidth estimate. Equal edge count does not imply equal spectral or treewidth properties.

## 4. Canonical serialization and circuit identity

Use RFC 8785 JSON Canonicalization Scheme (JCS), UTF-8, no BOM, no trailing newline, no insignificant whitespace. Object keys follow JCS. Array order is fixed by this specification. Integers are JSON integers; circuit-contract JSON contains no floating-point numbers. Strings are Unicode NFC; identifiers and seed are ASCII.

circuit_sha256 = "sha256:" + lowercase hex SHA-256(JCS_UTF8(circuit_object_without_top_level_circuit_sha256)).

The hashed circuit object includes schema/version, family, seed, n, bit order, residue word, material and oscillation cycles, vertex labels, edge classes, complete sorted edge list, all one-body and two-body phase_k entries, angle encoding, and generator algorithm identifiers. It excludes runtime, samples, environment, results, and all Build 2 fields.

The experiment-contract hash uses the same construction over the full frozen experiment configuration, excluding only its own experiment_contract_sha256 field. Circuit and experiment hashes are separate.

Tests must establish: same seed/n gives byte-identical JCS and hash; object-key reordering does not change JCS; mutation of any circuit-defining field changes the hash; Build 2 fields are rejected.

## 5. Sizes and sampler matrix

Primary sizes: exactly n={20,30,40,50}. Separate correctness fixtures: n={4,6,8,10,12}; fixtures are not primary performance points.

| n | Exact reference | Approximate arms |
|---|---|---|
| 20 | Complex128 statevector; raw vector 16 MiB | MPS and tensor-network comparison arms |
| 30 | Not default. Raw complex128 vector is 16 GiB before overhead; only exceptional resource-gated exact run | MPS and tensor-network |
| 40 | No ordinary exact statevector; raw vector 16 TiB | MPS and tensor-network |
| 50 | No ordinary exact statevector; raw vector 16 PiB | MPS and tensor-network |

No approximation may be silently substituted for an exact run. Every output is labeled exact or approximate. Approximate samplers report method, truncation, discarded weight/error estimates, and sample independence/correlation status.

## 6. Classical attackers

Required arms:
- Uniform independent bitstrings.
- MPS at bond dimensions chi={64,128,256}; record boundary conditions, truncation and sampling method.
- Tensor-network contraction/sampling; record contraction order, peak intermediate, slicing, truncation and backend.
- Stabilizer methods only if a machine-checkable predicate proves the circuit belongs to the supported Clifford/stabilizer family; otherwise NOT_APPLICABLE with predicate failure.
- Pauli-path/quasiprobability truncation; record cutoff, path ordering and omitted-mass/error estimate.

Every applicable attacker receives the same circuit contract, sample target, scoring version, wall cap, memory cap and retry policy. Inability to run is FAILED or NOT_APPLICABLE, never omitted. An incomplete required attacker causes comparative ABSTAIN.

## 7. Sample counts and scoring thresholds

For each primary circuit/arm: target N=10,000 retained samples; maximum three attempts total (one initial plus at most two retries). Preserve every attempt, partial output and failure. Retries never erase failed work. For each small validation fixture: target N=100,000 samples per arm.

Linear XEB:
F_XEB = 2^n * mean_i(p_ideal(x_i)) - 1.

Report point estimate, N, standard error and two-sided 95% percentile-bootstrap interval using 10,000 resamples and bootstrap seed HF-IQPV1-XEB-CI-20261231. Resample the retained sample multiset; duplicates remain repeated observations.

XEB quality gate: point estimate >0.01 AND lower endpoint of 95% interval >0.01. This is an engineering threshold, not a definition of quantum advantage.

Ideal probabilities must come from an independent probability implementation that shares no sampler probability code, amplitudes, or contraction outputs. Full exact probabilities are required only for small fixtures and the n=20 exact-reference cell. If ideal probabilities are unavailable or only estimated by the sampler under test, XEB=UNAVAILABLE and comparative verdict cannot PASS.

For small fixtures with fully enumerated exact distributions, report TVD=0.5*sum_x |p_hat(x)-p(x)|. Gate: TVD<=0.05; report a 95% multinomial-bootstrap interval. This is a finite-sample engineering gate, not a hardness result.

For primary sizes also report Hamming-weight histogram, bit marginals, pairwise correlations, collision rate, duplicate fraction, and applicable predeclared goodness-of-fit statistics. These do not replace XEB or prove closeness.

The proposed 10^4 attacker/sampler runtime ratio with sampler F_XEB>0.01 is exploratory only, not a PASS criterion for quantum advantage. It is interpretable only under matched task, sample count, hardware class, caps and scoring availability.

## 8. Resource ledger and budget equality

Every sampler and attacker attempt records: monotonic wall time and UTC start/end; CPU, core/thread limits, RAM limit, accelerator and VRAM; peak host/accelerator memory; CPU/accelerator time if measurable; energy joules only from a named physical meter or documented hardware counter; requested/emitted/retained/rejected samples; attempts/retries/timeouts/crashes/failure reason; input/output bytes and token counts for model-based methods; all parameters, logs and output hashes.

Frozen per-arm caps: 3,600 seconds wall time, 32 GiB host RAM, one accelerator if present, 10,000 retained samples, three total attempts. Same machine or independently verified hardware-equivalent runner class and same caps for every arm in a comparison block. No budget transfer. Failures consume actual budget. Energy is null with reason if no valid meter/counter exists; never invent estimates.

Unverified hardware equivalence, material missing resource fields, unaccounted attempts or exceeded caps prevent comparative PASS.

## 9. Independent verifier and receipt

The verifier is independently implemented from sampler probability/amplitude code. It must:
1. Validate schema and reject Build 2.
2. Recompute JCS bytes and circuit/experiment hashes.
3. Independently regenerate topology and coefficients and compare every field.
4. Validate sample bit width/alphabet/count/provenance, attempt grouping and output hashes.
5. Recompute XEB only from independent ideal probabilities; otherwise mark unavailable.
6. Recompute fixture TVD from independently enumerated distributions.
7. Reconcile samples, attempts, retries, failures, resource caps and budget equality.
8. Preserve discrepancies and original outputs; never overwrite.

experiment-receipt.json must identify schema/version, experiment ID/family, circuit and experiment hashes, seed/n/bit order, labels, graph and phase table, sampler/attacker identities and versions, parameters/applicability, raw sample paths and hashes, attempt IDs/counts, XEB/interval/TVD or unavailable reasons, sample statistics, per-attempt and aggregate resource ledgers, hardware, verifier identity/version, independent recomputation, discrepancies, failed checks, abstentions, verdict and machine-readable reasons.

### Verdicts

PASS only if all required arms completed or were validly NOT_APPLICABLE under the frozen predicate; hashes and raw outputs verify; all required scores are independently computable; sampler XEB gate and fixture validation gates pass; and budget/hardware equivalence is established. PASS means only that the benchmark protocol and declared quality/comparability gates passed. It does not mean quantum advantage.

FAIL if deterministic-contract, circuit/hash, raw-output integrity, verifier, sample-validity or predeclared quality checks fail, or a resource cap is exceeded. A legitimate inability to complete within cap is incomplete and yields comparative ABSTAIN, not an automatic attacker FAIL.

ABSTAIN if ideal probabilities are unavailable, an attack is incomplete, methods cannot fairly run, hardware/budgets cannot be equalized, resource accounting is insufficient, statistical uncertainty prevents a decision, or evidence is missing. ABSTAIN is terminal for that receipt. New evidence requires a new experiment ID and receipt; no retrospective upgrade.

A sampler may be described as having passed its own checks while an incomplete attacker comparison remains ABSTAIN.

## 10. Package layout

iqp-vortex-benchmark-v1/
- circuit-contract.json
- vortex-generator.py
- iqp-circuit.py
- sampler.py
- classical-attackers/uniform.py
- classical-attackers/mps.py
- classical-attackers/tensor_network.py
- classical-attackers/stabilizer.py
- classical-attackers/pauli_path.py
- independent-verifier.py
- resource-ledger.json
- experiment-receipt.json
- tests/test_deterministic_generation.py
- tests/test_circuit_equivalence.py
- tests/test_probability_normalization.py
- tests/test_known_small_distributions.py

Missing modules must be explicitly marked not implemented. Do not create placeholder executables that claim to run.

## 11. Smallest first implementation slice

Implement only deterministic quadratic contract generation for n={4,6,8,10,12,20,30,40,50}, JCS serialization, circuit hash, and a second independently coded regeneration/verifier. Tests cover exact labels, graph edges, phase derivation, byte identity, mutation sensitivity, and Build 2 rejection.

Emit circuit-contract.json plus a generator-verification receipt with seed, n, full graph/phase table, canonical-byte hash, circuit hash, generator/verifier versions, test counts and discrepancies. PASS only if independent regeneration is byte-identical for every frozen n; FAIL for deterministic mismatch/invalid contract; ABSTAIN if verifier or required test execution is unavailable. No sampler, attacker, XEB, speedup or quantum-advantage claim belongs to this slice.

## 12. Explicit open items

1. Hardware/runner identity: close by selecting and recording concrete CPU, RAM, accelerator and meter identifiers. Until then caps are frozen but hardware equivalence is unverified.
2. Independent XEB oracle at n=20: close with an independent probability implementation cross-checked against exact small fixtures and a separately written statevector. Until then XEB is unavailable and comparison ABSTAIN.
3. Ideal probabilities at n=30/40/50: no exact oracle assumed. Close only with an independently validated method and bounded approximation error included in uncertainty; otherwise XEB unavailable.
4. Attacker versions: pin source commits, dependencies, compiler/backend and parameters before execution.
5. Energy: name and validate a physical meter/counter; otherwise null.
6. Heterogeneous hardware equivalence: preregister equivalence classes and calibration benchmark; otherwise no cross-hardware comparative PASS.
7. Classical hardness: requires a separate theorem/assumption package and competitive classical-algorithm review. Runtime ratios do not prove exponential sampling complexity.

## 13. Claim discipline

Exact-amplitude #P-hardness is not by itself approximate-sampling hardness. XEB is not complete distribution verification or proof of quantum origin. Packet trace/energy/entropy accounting is not sample-authenticity proof. Treewidth is not a complete classical simulation cost model. Emulator comparison is not physical quantum advantage. No Build 1 result may be described as quantum advantage.
