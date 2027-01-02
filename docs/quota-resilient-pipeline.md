# Quota-Resilient Pipeline

Status: branch prototype. No merge to main without explicit authorization.
No quota bypass, credential sharing, account rotation, or ToS evasion: every
lane is used only through its legitimate account/API, within its published
limits. When a lane is exhausted, work waits or reroutes; it never circumvents.

## Provider API wiring (lane 2)

`tools/provider_clients.py` supplies real HTTPS clients for:
- GPT: OpenAI Chat Completions API, `OPENAI_API_KEY`.
- Gemini: Google Gemini generateContent API, `GEMINI_API_KEY` sent in the
  `x-goog-api-key` header (never in the URL).
- Perplexity: Perplexity Chat Completions API, `PERPLEXITY_API_KEY`.

Optional model overrides: `OPENAI_MODEL`, `GEMINI_MODEL`, and
`PERPLEXITY_MODEL`. Defaults are `gpt-4.1-mini`, `gemini-2.5-flash`,
and `sonar`. Set keys only in the runtime secret store/environment; never
commit them, print them, or include them in receipts. `.env.example` lists
names only. No client is constructed when its key is absent or blank; a task
with no configured eligible provider is deferred before network access.

The clients accept an injectable transport. Unit tests use a fake transport
and make zero network calls. Production transport uses TLS HTTPS, finite
timeouts, provider-specific request formats, and rejects malformed/empty
responses. Error receipts contain provider/status class, not response bodies,
authorization headers, or key values.

### Quota and 429 behavior

Dispatch consults the existing lane capability and reserve rules before any
request. A successful response debits the estimated task cost. HTTP 429 opens
that lane's circuit until the provider's `Retry-After` (seconds or HTTP date);
missing/invalid headers use a conservative 60-second cooldown. The failed
lane is not debited, is skipped for the rest of that dispatch, and the task
tries only configured eligible alternates. If no alternate succeeds, it is
deferred. There is no automatic retry loop, key rotation, account switching,
quota bypass, or paid fallback. A subsequent dispatch may use the lane after
its cooldown expires, subject to its reserve floor.

GPT, Gemini and Perplexity APIs are billable services depending on account
and plan. This code does not enable spending or bypass limits. Operators must
configure legitimate keys and budgets themselves; absent keys remain disabled.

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
  No retry storm: bounded retries are not implemented in this API adapter;
  a 429 causes immediate alternate routing or defer.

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
| research       | Perplexity | Gemini      | GPT          |
| bulk_inference | swarm      | GPT         | Gemini       |
| review         | Muse     | GPT         | Gemini       |

*Muse as alternate only when GREEN; in RED Muse accepts coordinate/review.

## Batching, ledger and handoff

Existing quota-router batching, payload dedupe, idempotency keys, in-memory
ledger, and handoff shape remain unchanged. API dispatch is a single-task
entry point; it does not claim durable receipts or batch-level checkpoints.
Those require a later integration with the repository's persistent ledger.

## Validation

Run `python3 -m unittest discover -s tests -v` and
`python3 tools/quota_router.py`. Provider tests are fake-transport only.
A separate branch CI workflow runs the Python unit suite and compile check;
it does not call billable APIs or require secrets.
