# Quota-Resilient Pipeline

Status: branch prototype. No merge to main without explicit authorization.
No quota bypass, credential sharing, account rotation, or ToS evasion: every
lane is used only through its legitimate account/API, within its published
limits. When a lane is exhausted, work waits or reroutes; it never circumvents.

## Roles

- Muse seats: coordination only. Planning, routing decisions, review,
  handoff packets, final synthesis. Muse quota is the scarcest resource and
  is never spent on bulk generation, long-context ingestion, or retries.
- Swarm (local Ollama Gemma/Qwen/Llama): heavy bulk inference, 100-gate
  receipts, classification, drafting, dedupe, embeddings-style hashing.
  Free and loopback-only; default first lane for volume.
- GPT lane: heavy code generation/refactor and structured transforms.
- Gemini lane: heavy long-context ingestion and multimodal review.
- Perplexity lane: heavy research/search with citations.
- GitHub: ledger and handoff. Branch commits, Actions receipts/artifacts,
  and handoff packets are the durable record; chat is not.

## Reserve thresholds (per lane, fraction of quota remaining)

- GREEN > 40%: normal routing, batches allowed.
- AMBER 20-40%: batch and defer non-urgent work; prefer swarm; shrink prompts.
- RED < 20%: reserve. Muse: coordination/review only, no heavy tasks.
  Other lanes: only priority >= 8 tasks, single (unbatched) dispatch.
- EXHAUSTED 0% or HTTP 429: circuit-break until reset_at / Retry-After.
  No retry storm: exponential backoff with jitter, max 3 attempts, then defer
  to the ledger for the next window.

Reserve floor is enforced before dispatch: usable = remaining - reserve,
where reserve = reserve_fraction * quota_total (default 0.20 for Muse,
0.10 for heavy lanes, 0.0 for swarm). A task that would dip into reserve is
rerouted or deferred, never forced.

## Alternate lanes (capability routing)

| Task kind      | Primary    | Alternate 1 | Alternate 2 |
|----------------|------------|-------------|-------------|
| coordinate     | Muse     | GPT         | swarm       |
| code           | GPT        | Muse*      | swarm       |
| long_context   | Gemini     | GPT         | swarm       |
| research       | Perplexity | Gemini      | GPT         |
| bulk_inference | swarm      | GPT         | Gemini      |
| review         | Muse     | GPT         | Gemini      |

*Muse as alternate only when GREEN; in RED Muse accepts coordinate/review.

## Batching

- Coalesce tasks by (kind, lane) into batches (default max 20) before dispatch.
- Dedupe by payload_sha256: identical payloads dispatch once, receipts fan out.
- Checkpoint to the ledger after every batch; a crashed seat resumes from the
  last checkpoint instead of re-spending quota.
- Idempotency key per task: sha256(kind + payload_sha256). Re-dispatch of a
  completed key is a no-op returning the stored receipt.
- Prompt budget: strip context to the handoff packet; never resend full history.

## GitHub ledger

Append-only JSONL (ledger/quota-ledger.jsonl in production; prototype emits
entries in-memory). One entry per routing decision:

    {ts, task_id, kind, lane, decision: dispatch|defer|reroute,
     est_cost, quota_remaining_before, quota_remaining_after,
     reserve_fraction, batch_id, idempotency_key, reason}

Actions artifacts hold receipts (see swarm-continuous live-inference jobs:
100 receipts/engine with latency and throughput). Ledger + receipts make every
quota spend auditable and replayable without re-running inference.

## Handoff packet

The only context a seat needs to resume (committed to the branch):

    {goal, branch, head_sha, done: [...], next: [...],
     lanes: {name: {remaining_fraction, state, reset_at}},
     deferred_task_ids: [...], ledger_tail: [...], constraints: [...]}

## Failure handling

- 429 / quota error: mark lane EXHAUSTED until reset, reroute batch to
  alternate lane, record in ledger. Stop dispatching to that lane.
- Timeout/5xx: backoff 2^n * 5s + jitter, max 3, then defer.
- Empty/invalid output: one repair attempt on swarm, then defer with reason.
- Any lane failure never blocks coordination: Muse re-plans from the ledger.

## Prototype

tools/quota_router.py implements thresholds, capability routing, batching,
dedupe, ledger entries, and handoff packets (pure stdlib, no network).
tests/test_quota_router.py covers reserve enforcement, reroute on exhaustion,
batching/dedupe, and handoff shape. Wiring real lane clients is a later phase
and must use each provider's legitimate API/account only.
