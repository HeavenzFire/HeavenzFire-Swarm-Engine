# Pauli-path execution blocker — cubic candidate matrix

Status: **ABSTAIN — Pauli-path execution NOT RUN**.

This is a feasibility accounting note, not a sampler, attack result, or quantum-advantage claim. It preserves the frozen Build 1 specification and the separate cubic Build 2 contract. No device, provider, paid service, or remote inference job is involved.

## Pinned inputs

- Repository: `HeavenzFire/HeavenzFire-Swarm-Engine`
- Main baseline: `d2528660fdfae7ac2bfd6b5b101b2304420f5bef`
- Candidate generator: `research-engine/iqp-cubic-advantage-candidate-v1/cubic-generator.py`
- Generator version: `hf-iqp-cubic-candidate-generator/1.0.1`
- Seed: `HEAVENZFIRE-IQP-CUBIC-ADVANTAGE-CANDIDATE-V1-20270101`
- Required sizes: n=30, 40, 50
- Density sweep: 0.25, 0.30, 0.35
- Pauli-path cutoff, path ordering, omitted-mass/error bound: **UNSPECIFIED**
- Pauli-path implementation and measured resource ledger: **NOT PRESENT**

## Deterministic expansion accounting

For each diagonal cubic term, the formal Pauli expansion is

`exp(i theta_k ZZZ) = cos(theta_k) I + i sin(theta_k) ZZZ`,
where `theta_k = 2*pi*k/9`.

For `k=0`, the gate is identity and contributes one nonzero branch. For each nonzero `k in {1,...,8}`, both coefficients are nonzero and the uncompressed expansion has two branches. Therefore the uncompressed branch count for a circuit is `2^q`, where `q` is the number of terms with nonzero `phase_k`.

The following counts were independently recomputed from the pinned generator algorithm (enumerated 3-subsets, domain-separated SHA-256 ranking, and SHA-256 phase assignment). They are combinatorial expansion counts, **not executed path counts, not distinct-after-combination terms, and not measured runtimes**.

| n | density | cubic terms | phase_k=0 terms | nonzero-phase terms q | uncompressed branches |
|---:|---:|---:|---:|---:|---:|
| 30 | 0.25 | 1,015 | 122 | 893 | 2^893 |
| 30 | 0.30 | 1,218 | 142 | 1,076 | 2^1,076 |
| 30 | 0.35 | 1,421 | 162 | 1,259 | 2^1,259 |
| 40 | 0.25 | 2,470 | 267 | 2,203 | 2^2,203 |
| 40 | 0.30 | 2,964 | 308 | 2,656 | 2^2,656 |
| 40 | 0.35 | 3,458 | 358 | 3,100 | 2^3,100 |
| 50 | 0.25 | 4,900 | 540 | 4,360 | 2^4,360 |
| 50 | 0.30 | 5,880 | 640 | 5,240 | 2^5,240 |
| 50 | 0.35 | 6,860 | 748 | 6,112 | 2^6,112 |

## Exact blocker

The repository has no Pauli-path engine for this cubic contract, no frozen cutoff/path-ordering policy, no independently checked omitted-mass/error bound, no raw sample stream, and no per-attempt resource ledger. Running the uncompressed expansion is not a meaningful substitute for a bounded/pruned Pauli-path algorithm. Conversely, inventing a cutoff or pruning rule now would change the experiment after seeing the instance matrix.

The counts above show why a naive full expansion is not a credible execution route under the existing 3,600-second / 32-GiB resource caps. They do **not** prove that every optimized Pauli-path method is infeasible: cancellations, merging, ordering, and bounded approximations require a separately specified and independently validated implementation.

## Required next input

Before execution, freeze:
1. exact path representation and ordering;
2. deterministic cutoff/pruning rule;
3. a mathematically valid omitted-mass or approximation-error bound;
4. numerical precision and accumulation policy;
5. exact small-instance fixtures with independently computed amplitudes/probabilities;
6. per-instance raw outputs, hashes, runtime, peak memory, attempts/retries, and measured resource ledger.

Until those exist, all nine Pauli-path cells remain **NOT RUN**, XEB/TVD remain **UNAVAILABLE**, and the benchmark verdict remains **ABSTAIN**.