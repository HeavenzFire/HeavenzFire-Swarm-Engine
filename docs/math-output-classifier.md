# Math-vs-prose output classification

## Contract

`classifyOutput(output)` returns exactly one label:

- `∅`: output is empty or whitespace-only.
- `refusal`: output begins with an explicit refusal phrase.
- `structured`: valid JSON object/array (including a JSON fence), balanced single-root XML, or a Markdown table with a separator row.
- `partial`: every other non-empty output, including ordinary prose and malformed/truncated structured text.

Classification is deliberately conservative and syntactic. It does not judge correctness, completeness, semantic validity, or whether a response answers the task. Refusal is checked before structure.

## Receipts

Each JSON-compatible receipt contains `schemaVersion`, `taskId`, `condition` (`math` or `prose`), `classification`, `outputSha256`, and `outputChars`. Raw model output is never persisted by this helper. Write one receipt per task/condition as JSONL. Duplicate task/condition receipts are rejected.

## Estimand

For each arm, the observed estimate is `P_hat(structured | arm) = structured_count / observed_count`. The comparison reports the math-minus-prose risk difference and math/prose rate ratio. If an arm has no observations, the probability and difference are `null`; a zero prose rate makes the ratio `null`. These are descriptive sample rates, not causal claims or population probabilities. Use paired task IDs and identical task sets for a valid A/B comparison; report missing pairs and do not silently treat them as successes.

## Run

`node --test tools/output_classifier.test.mjs`

The helper is deterministic and has no network, model, paid API, or secret dependency.
