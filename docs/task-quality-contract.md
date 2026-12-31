# Gemma task-quality contract v0.1

## Task construction

The runner creates deterministic, task-specific microtasks from `runId`, `wave`, and sequence number. Each task has a unique task ID and agent ID, a task-type label, a context hash, a prompt, and a verifier-only expected answer.

The expected answer is **not included in the model prompt**. It is retained in the local task object and receipt so an independent verifier can reproduce the expected result from the run ID, wave, and sequence.

The ten benchmark task types are:

1. Extract ticket ID
2. Extract status
3. Extract owner
4. Extract region
5. Extract priority
6. Extract service
7. Extract queue
8. Extract environment
9. Lowercase conversion
10. Small-integer multiplication

These are deterministic ETL and transformation microtasks for measuring structured extraction, simple transformation, and exact-answer reliability. They are not a representative corpus of production knowledge-work tasks and do not establish general reasoning quality.

## Output and normalization

The model must return a JSON object with exactly one string field named `answer`.

- Extracted field values are exact.
- Numeric multiplication answers are exact.
- Lowercase conversion is case-sensitive.
- Only surrounding whitespace is trimmed; values are otherwise compared exactly.
- Extra JSON fields and invalid JSON fail.

## Independent verification

`verify-ollama-wave.mjs` contains a separate implementation of the deterministic task generator, answer canonicalization, SHA-256 receipt-chain validation, and checkpoint verification. It does not import the runner. Contract tests cross-check the runner and verifier across all four configured wave sizes.

## Perfection gate

A wave passes only when every unique task has a completed, exact-answer receipt; the DLQ is empty; receipt and checkpoint chains validate; one model digest and the local Ollama route are used; and Gemini and paid-call counters remain zero.

A successful microtask benchmark is a transport and bounded-task reliability result. It is not a substitute for a separate semantic-quality benchmark using representative production tasks.
