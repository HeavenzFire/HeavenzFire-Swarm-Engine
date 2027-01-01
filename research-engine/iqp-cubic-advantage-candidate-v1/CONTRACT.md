# IQP Cubic Advantage Candidate v1

Status: exploratory candidate contract; **NOT a quantum-advantage claim**. This version is separate from and does not alter frozen Build 1 or Build 2 artifacts.

## Frozen candidate targets

- Primary sizes: n = 30, 40, 50. Larger sizes are considered only after explicit resource/noise feasibility review.
- Cubic interaction density: |T| / C(n,3) >= 0.25.
- Primal-graph treewidth lower bound: >= 25, certified by a K26 clique witness. A deterministic elimination ordering also supplies a valid upper bound; the interval is reported, not silently treated as exact treewidth.
- Nested cubic terms: forbidden. Terms are unique, fixed-cardinality 3-subsets; proper-subset nesting is rejected. Overlap in one or two vertices is allowed and is necessary for a connected high-treewidth primal graph.
- MPS screening ceiling: chi = 4096. If a competitive MPS arm reaches the target quality at or below this cap, this candidate fails the declared hardness screen. A failure to execute is NOT RUN, not a pass.
- delta target: decimal string "0.15".
- a target: decimal string "0.498".
- anticoncentration target: decimal string "2.000".

The meanings of a and delta were supplied as numeric targets but no mathematical observable or coefficient map was specified. They are preserved as contract parameters and are **not assigned invented semantics**. Their acceptance gates remain ABSTAIN until the experiment protocol defines the observable, estimator, uncertainty and acceptance interval before results are viewed.

## Deterministic cubic generator

The versioned generator creates a 3-uniform hypergraph. The generator includes the 300 triples (i,j,25) for every 0<=i<j<25, which cover every pair among vertices 0..25 and certify a K26 primal subgraph. Remaining terms are selected by SHA-256 rank until the requested density is met. For all nine frozen n/density combinations in this version, the resulting primal graph is independently verified to be the complete graph K_n. Therefore its exact graph treewidth is n-1 (29, 39 or 49); the independent elimination ordering supplies a matching upper-bound certificate. This is a graph-structure result, not evidence that the resulting IQP distribution is hard to sample.

Each triple receives an integer phase label in [0, 8] from a domain-separated SHA-256 derivation. The phase labels are deterministic contract identifiers; physical angle semantics must be fixed in the device protocol before hardware use. The generator uses integer-only circuit fields, RFC 8785-compatible canonical JSON for the supported JSON subset, and SHA-256 identity.

## Treewidth certification

The primal graph joins two vertices when they occur together in at least one cubic term. The lower-bound certificate is the full K_n primal graph: the verifier checks that every unordered vertex pair occurs together in at least one cubic term. A deterministic min-fill elimination ordering is emitted and replayed as an upper-bound certificate. Since the primal graph is complete, the exact treewidth is n-1; the independently replayed elimination width must match it.

## Anticoncentration estimator

For a supplied normalized ideal probability vector p over all 2^n outcomes, compute the collision moment A2 = 2^n * sum_x p(x)^2. For N retained IID samples, let K = sum_x C(N_x,2) be the total number of unordered equal-output sample pairs, where N_x is the multiplicity of outcome x. The unbiased collision estimator is A2_hat = 2^n * 2K / (N(N-1)). This estimator is only valid when sample provenance and independence are established. At n=30/40/50 full-vector evaluation is not presumed feasible. Missing independently validated probabilities or valid IID sample streams means UNAVAILABLE/ABSTAIN. The target 2.000 is recorded; no tolerance or confidence gate is invented here.

## Required classical screening

Required arms are:
1. MPS, chi sweep including chi=4096; record truncation, discarded weight, sampling method, peak memory and wall time.
2. General tensor-network contraction/sampling; record contraction order, peak intermediate, slicing and error bounds.
3. Pauli-path/quasiprobability truncation; record cutoff, path ordering, omitted mass and error bounds.

These must be genuine implementations and executions against identical frozen instances, sample targets and resource caps. This initial slice does not contain those attacker implementations; all three arms are NOT IMPLEMENTED / NOT RUN. CI must never convert their absence into PASS.

## Noise, XEB/TVD and device protocol

Run a preregistered density/noise sweep. Density points are deterministic generator outputs at the minimum density satisfying >=0.25 and additional preregistered densities; noise points must come from timestamped backend calibration or a declared simulator model. Preserve all attempts and raw samples. XEB requires independently computed ideal probabilities. TVD is gated only where a complete independently validated distribution and bias-aware uncertainty method exist. Device-vs-classical comparison uses paired replicates and identical quality/resource budgets. No device advantage claim is permitted until a measured device beats every required classical arm under the preregistered statistical and resource gates.

## Receipt verdict

PASS only when every deterministic, independent-verification, graph-certificate, parameter, anticoncentration, classical-screening, noise, XEB/TVD, raw-output and resource-ledger gate is measured and independently verified. FAIL on a falsified deterministic/integrity/quality gate. ABSTAIN on missing, unexecuted, unavailable or statistically inconclusive evidence. This initial implementation must emit ABSTAIN.

## Version boundary

All files live under `research-engine/iqp-cubic-advantage-candidate-v1/`. Build 1 remains at `research-engine/iqp-vortex-benchmark-v1/`; no Build 1 files or hashes are changed by this branch.
