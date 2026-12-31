# Gemma task-quality contract v0.1

## Task construction

The runner creates deterministic, task-specific microtasks from `runId`, `wave`, and sequence number. Each task has a unique task ID and agent ID, a task-type label, a context hash, a prompt, and a verifier-only expected answer.

The expected answer is **not included in the model prompt**. It is retained in the local task object and receipt so an independent verifier can reproduce the expected result from the run ID, wave, and sequence.

The ten benchmark task types are:

1. Addition
2. Parity
3. Ordering
4. Key/value extraction
5. Severity triage
6. Numeric comparison
7. Lowercase conversion
8. Multiplication
9. Minutes-to-seconds conversion
10. Incident classification

These are deterministic microtasks for measuring basic instruction following and exact-answer reliability. They are not a representative corpus of production knowledge-work tasks and do not establish general reasoning quality.

## Output and normalization

The model must return a JSON object with exactly one string field named `answer`.

- Numeric answers and lowercase conversion are exact and case-sensitive.
- Triage and incident labels are compared case-insensitively.
- Ordering answers ignore whitespace around comma separators, but values and order must still match.
- Extra JSON fields, invalid JSON, wrong values, and wrong ordering fail.

## Independent verification

`verify-ollama-wave.mjs` contains a separate implementation of the deterministic task generator, answer canonicalization, SHA-256 receipt-chain validation, and checkpoint verification. It does not import the runner. Contract tests cross-check the runner and verifier across all four configured wave sizes.

## Perfection gate

A wave passes only when every unique task has a completed, exact-answer receipt; the DLQ is empty; receipt and checkpoint chains validate; one model digest and the local Ollama route are used; and Gemini and paid-call counters remain zero.

A successful microtask benchmark is a transport and bounded-task reliability result. It is not a substitute for a separate semantic-quality benchmark using representative production tasks.
