# Build 2 cubic extension — deterministic experiment contract

Status: versioned computational experiment contract for the cubic-v2 MPS study.
This extension does not alter the frozen Build 1 contract or any Build 1 receipt.

## 1. Mathematical family

For n qubits, let s_j(z)=(-1)^{z_j}. The diagonal phase is

`f_3(z)=sum_j theta_j s_j(z)+sum_(j,k) in E theta_jk s_j(z)s_k(z)+sum_(j,k,l) in T theta_jkl s_j(z)s_k(z)s_l(z)`.

The output is `H^tensor-n diag(exp(i f_3(z))) H^tensor-n |0^n>`.
All supports are unordered and have one, two, or three distinct 0-based indices.
Qubit 0 is the most-significant bit in serialized basis indexing.

Every coefficient is discrete:
`theta_S=2*pi*phase_k/9`, where `phase_k in {0,...,8}`.
The operator for support S is `exp(i*theta_S*product_{q in S} Z_q)`.
In particular, it applies a sign-dependent phase to every computational basis
pattern; it is not a controlled phase only on the all-ones pattern.

## 2. Base one-body and two-body structure

The base topology follows Build 1:
- Vertex label word `[1,2,4,8,7,5,3,6]`, repeated.
- Material labels `[1,2,4,8,7,5]`.
- Add edges between consecutive material-label vertex indices, including the
  last-to-first wrap; canonicalize, deduplicate, and sort.
- For each complete eight-vertex block, add one edge between its label-3 and
  label-6 vertices. Ignore incomplete final blocks.
- Add one-body terms for every vertex and two-body terms for every edge.

For a replication seed string `seed`, one-body phases use SHA-256 over
`HF-IQPV1|SEED|{seed}|ONE|{j}`; two-body phases use
`HF-IQPV1|SEED|{seed}|TWO|{j}|{k}` with j<k.
Interpret the first eight digest bytes as an unsigned big-endian integer q;
`phase_k=q mod 9`. The seed namespace is an explicit experiment input.

## 3. Cubic extension

For every unordered triple 0<=i<j<k<n, compute SHA-256 over
`HF-IQPV2|CUBIC-KEEP|{seed}|{i}|{j}|{k}`.
Interpret the first eight bytes as unsigned big-endian integer q and set
u=q/2^64. Include the triple in T exactly when u is less than the declared
cubic density d in [0,1].

For each included triple, derive its phase from SHA-256 over
`HF-IQPV2|CUBIC|{seed}|{i}|{j}|{k}`; interpret the first eight bytes as
unsigned big-endian integer q and set `phase_k=q mod 9`.

This is deterministic pseudorandom sparse hypergraph generation, not a claim
of cryptographic unpredictability. Density controls expected inclusion rate,
not an exact triple count.

## 4. Circuit identity

The circuit contract contains schema/version, family, seed, n, bit order,
spin definition, phase encoding, vertex labels, material labels, sorted edges,
all one-body phases, all two-body support/phase pairs, density as a decimal
string, and all sorted cubic support/phase pairs.

Serialize as UTF-8 JSON with sorted object keys and compact separators.
The circuit SHA-256 is over these bytes. Results, runtime, software versions,
and measurement values are excluded from the circuit identity.

## 5. Benchmark grid

The current exploratory replication grid uses:
- n = 8,10,12,14,16,18;
- cubic density = 0.1 and 1/3;
- chi = 64,128,256;
- orderings = natural, reverse, and deterministic pair-swap local minimum;
- three distinct seed namespaces.

The full grid contains 324 measurements over 36 distinct circuits. A completed
grid is not independent hardware replication. Fidelity, linear XEB, truncation,
norm drift, and runtime are reported per circuit and MPS configuration.

## 6. Claim limits

This is a classical MPS approximation study with exact statevector comparison
through n=18. Linear XEB is a distribution-overlap diagnostic, not sampled
hardware XEB. The experiment does not demonstrate physical quantum hardware,
quantum advantage, or a new complexity-theoretic hardness result.
