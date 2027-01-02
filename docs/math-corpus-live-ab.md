# Live inference on the 100-item math corpus

This runner uses the preregistered \`data/math-corpus-v1.jsonl\` dataset and
executes both encodings against the same already-installed local Ollama model.
It does not call hosted APIs, download models, use paid inference, or permit
non-loopback endpoints.

## Dataset and prompt controls

The corpus has 100 items across 10 arithmetic/algebra families. Each record
contains an ID, task family, prose task, math expression, and reference answer.
For each task, the runner wraps both task forms in the same output contract:
one JSON object with a single string-valued \`answer\` key. Only the task
encoding changes. Pair order is randomized using a recorded seed.

## Run

Install/pull a model separately, then:

\`\`\`sh
ollama pull qwen2.5:0.5b
python3 tools/math_corpus_ab.py --dataset data/math-corpus-v1.jsonl --model qwen2.5:0.5b --seed 20270102 --num-predict 128 --temperature 0
\`\`\`

The endpoint is restricted to HTTP loopback (127.0.0.1, localhost, or ::1).
No model installation or download occurs inside the runner.

Outputs:
- \`math-corpus-ab-outputs.jsonl\`: raw response, parsed answer, classification,
  and correctness result for each successful inference.
- \`math-corpus-ab-receipts.jsonl\`: SHA-256 chained per-call receipts, including
  model, task, arm, prompt/output hashes, settings, latency, and status.
- \`math-corpus-ab-report.json\`: per-arm classification rates, correctness on
  structured responses, complete-pair count, and paired correctness delta.

## Classification and correctness

- blank: empty output.
- refusal: recognized refusal text.
- structured: valid JSON with exactly one \`answer\` field.
- partial: all other output, including malformed JSON or missing fields.

Correctness is measured separately from structure. Numeric answers use a
relative/absolute tolerance of 1e-6; nonnumeric answers use normalized exact
comparison. Structured-but-wrong outputs remain structured and incorrect.
Correctness on structured responses is not a full measure of reasoning quality;
raw outputs must be inspected independently.

A failed local inference is recorded as a failed receipt and stops the run. It
is not mislabeled as a blank model response. Receipt-chain validity proves
recorded-sequence integrity, not truth. The CI tests use injected fake
transports and never call a model.
