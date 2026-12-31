# 10,000-task inference benchmark: evidence and claim boundaries

**Status:** the original 10,000-task benchmark passed its original gate, and a stricter verifier has since replayed all 10,000 persisted receipts across all 40 shards successfully. This is benchmark evidence, not a claim of general intelligence or production readiness.  
**Purpose:** portfolio and grant evidence. This document is not a claim of general intelligence or production readiness.

## Verified execution record

### GitHub Actions run 39

- Repository: `HeavenzFire/HeavenzFire-Swarm-Engine`
- Workflow run: [53032522592](https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine/actions/runs/53032522592)
- Workflow: `.github/workflows/ollama-10k-swarm.yml`
- Run head branch: `fix/ollama-10000-after-1000`
- Run head commit: `e5fe37cd9fbbf390dc0bc856da4d451ee793c1d2`
- Event: `workflow_dispatch`
- Run result: success; 50 jobs total.
- The 40 `wave10000 / inference` matrix jobs all completed successfully.
- `gate10000` completed successfully.
- `publish-network-evidence` completed successfully.
- The 40 inference jobs consumed 50.15 aggregate runner-minutes and spanned 5.73 minutes from first shard start to last shard completion. The overall workflow ran for 7 minutes 37 seconds.

**Logical-run distinction:** the persisted evidence summary is under logical run `run-53029965280`, not `run-53032522592`. Run 39 resumed/reused that logical evidence namespace. Do not conflate the GitHub Actions invocation ID with the logical evidence run ID.

### Persisted logical-run summary

Source: [network-summary.json](https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine/blob/evidence/ollama-network-53032522592/swarm-evidence/run-53029965280/network-summary.json)  
Evidence branch: `evidence/ollama-network-53032522592`  
Summary source commit: `b721c9887456a03e576622b0c8a45379154931d5`

The published summary reports:

| Measure | Reported value |
|---|---:|
| Wave size | 10,000 tasks |
| Receipt files | 40 |
| Receipts | 10,000 |
| Inference executions | 10,000 |
| Attempted tasks | 10,000 |
| Completed tasks | 10,000 |
| Failed-attempt receipts | 0 |
| Dead-letter queue | 0 |
| Actual concurrent inference | 20 |
| Actual concurrent shards | 20 |
| Summary elapsed time | 851,103 ms |
| Throughput | 11.749 tasks/second |
| P50 latency | 1,019 ms |
| P95 latency | 1,663 ms |
| P99 latency | 1,797 ms |
| Model | `gemma3:1b` |
| Gemini calls | 0 |
| Paid inference calls | 0 |
| Checkpoints | 40 |

The summary contains a SHA-256 for each receipt file and checkpoint. The run-39 `gate10000` job successfully ran the repository's then-current verifier over the 10,000-task evidence set.

## Cost interpretation

The benchmark used zero paid inference calls and zero Gemini calls, according to the persisted evidence summary. The repository is public and the run used standard GitHub-hosted Ubuntu runners. GitHub's published billing policy says standard GitHub-hosted runner usage in public repositories is free to the repository owner: [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

This supports a narrow statement: **the measured run used no paid model API calls, and standard public-repository runner usage is not billed to the repository owner under GitHub's published policy.**

It does **not** mean the compute had zero economic cost. GitHub supplied the runner infrastructure. Hardware depreciation, electricity, platform operations, storage, engineering time, and the opportunity cost of donated infrastructure remain real costs. No account billing dashboard was inspected here.

## What this proves—and does not prove

### Supported

- A 10,000-task inference workload was run through 40 shards with up to 20 concurrent inference jobs.
- GitHub Actions recorded all 40 shard jobs as successful and the 10,000-task gate as successful.
- The persisted summary reports 10,000 inference executions, 10,000 completions, zero DLQ, zero paid inference calls, and zero Gemini calls.
- The run has durable receipt/checkpoint evidence and a published summary with file hashes.

### Not established

- 10,000 simultaneous workers. The measured concurrency was 20; 10,000 is the task count.
- General intelligence, frontier-model parity, broad reasoning ability, or superiority to commercial systems.
- A production-grade service-level objective, long-duration reliability, or independent third-party audit.
- Zero total economic cost.
- That intelligence universally outperforms profit or money. No matched paid-provider baseline has yet been run.

The workload is a deterministic synthetic task mix (field extraction, lowercase conversion, and multiplication). Results should be described as benchmark performance on that task mix, not as a universal intelligence score.

## Strict verification status

**<badge> VERIFIED: full persisted-evidence replay passed </badge>**

The branch `hardening/strict-10k-receipt-contract-20261231` contains the strict verifier and six adversarial contract tests.

- Branch HEAD: `500de92729aa5c1216871ba6cd8043e25cb07e4f`
- Strict replay workflow: [run 53048649853](https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine/actions/runs/53048649853)
- Run event: `push`
- Run conclusion: `success`
- Job: `replay-real-evidence` — success
- Adversarial contract tests: **6 passed, 0 failed**
- Evidence retrieval: all 40 persisted shard branches fetched successfully
- Full replay: all 10,000 receipts and 40 checkpoints passed the strict verifier

The replay recomputed the receipt-chain integrity, task identity and expected outputs, model identity, inference execution markers, shard assignment, checkpoint/WAL hashes, completed-task sets, DLQ consistency, latency intervals, and concurrency from the persisted evidence.

### Strict replay result

| Measure | Independently replayed result |
|---|---:|
| Attempted tasks | 10,000 |
| Completed tasks | 10,000 |
| Inference executions | 10,000 |
| Receipt records | 10,000 |
| Failed tasks | 0 |
| DLQ entries | 0 |
| Shards | 40 |
| Checkpoints | 40 |
| Maximum overlapping inferences | 20 |
| Maximum overlapping shards | 20 |
| Throughput | 11.749459 tasks/sec |
| P50 latency | 1,019 ms |
| P95 latency | 1,663 ms |
| P99 latency | 1,797 ms |
| Gemini calls | 0 |
| Paid inference calls | 0 |

The strict verifier also independently classified exactly 1,000 successful tasks in each of the ten task categories: eight structured-field extraction tasks, lowercase conversion, and multiplication.

The replay's aggregate receipt-chain digest is:

`49c10cf50072535d1628706917b06d7d86ee3fd2842344b1ad883de3b3fda3e1`

The GitHub Actions run ID and logical evidence run ID are intentionally distinct:

- Verification workflow run: `53048649853`
- Original inference workflow run: `53032522592`
- Logical run represented by the 40 persisted shards: `run-53029965280`

This is now stronger than the original summary-only evidence: the strict verifier successfully fetched and rechecked the real persisted receipts rather than relying on the summary's counts. The six adversarial tests validate selected rejection cases; they do not constitute exhaustive formal verification.

## The fair economic comparison we still need

To test whether this approach delivers more useful intelligence per dollar than a paid alternative, run the same task corpus against at least one paid API baseline and compare:

1. Identical task IDs, prompts, input data, output schema, and deterministic answer checker.
2. Verified completions and quality rate—not raw response count.
3. End-to-end latency (P50/P95/P99), throughput, retries, and DLQ.
4. Direct model/API charges, runner or hardware cost, storage, network egress, and operator time.
5. Privacy and data-retention exposure, with claims limited to what can actually be inspected.

Primary comparison metric: **cost per independently verified completion**. Also report verified completions per dollar and latency/quality trade-offs. If the open/self-hosted path is cheaper only because a platform subsidized the compute, say so explicitly.

## Reproduction outline

The original workflow's gate fetched the 40 shard evidence branches and ran the verifier. The hardened verifier replay should use the same logical evidence namespace:

```bash
mkdir -p evidence
for shard in $(seq 0 39); do
  branch="evidence/ollama-run-53029965280-w10000-s${shard}"
  git fetch origin "refs/heads/${branch}:refs/remotes/origin/${branch}"
  mkdir -p "evidence/wave-10000/shard-${shard}"
  git archive "origin/${branch}" \
    "swarm-evidence/run-53029965280/wave-10000/shard-${shard}" |
    tar -x --strip-components=4 -C "evidence/wave-10000/shard-${shard}"
done
node verify-ollama-wave.mjs \
  --run-id="run-53029965280" --wave=10000 --shard-count=40 --root=evidence
```

This command is a reproduction outline; the hardened verifier's compatibility with the persisted evidence remains pending until the replay is executed and passes.

## Portfolio and grant framing

The strongest honest positioning is:

> Built and tested a zero-paid-inference distributed inference workflow that processed a 10,000-task synthetic benchmark across 40 GitHub-hosted shards, with a measured concurrency of 20, durable hash-chained receipts, checkpoint verification, and a successful 10,000-task CI gate. The next engineering step is replaying the raw evidence with a stricter independent verifier and publishing a matched cost/quality comparison against a paid API baseline.

This is suitable as an engineering portfolio case study once the strict replay and reproducibility steps are complete. Grant applications should additionally include a public-interest use case, governance and privacy boundaries, a realistic compute-sustainability plan, and a budget that distinguishes cash expenditure from donated or subsidized infrastructure.
