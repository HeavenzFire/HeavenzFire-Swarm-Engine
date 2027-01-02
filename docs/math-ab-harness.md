# Paired Math-Only vs Prose A/B Harness

## Purpose

Evaluate two encodings of the same task using already-collected responses. Each input row contains one task and one response per arm. The harness is deterministic, Python-stdlib-only, offline, and makes no model/provider calls. It does not generate prompts or responses and does not claim live inference.

## Input JSONL

One JSON object per task with task_id, task, prose_response, and math_response. Responses may be empty strings. Optional expected_contains is a string array of required literal markers applied equally to both arms. Example:

    {"task_id":"algebra-01","task":"Solve 2x+3=11","prose_response":"Subtract 3, then divide by 2. x=4.","math_response":"2x+3=11; 2x=8; x=4","expected_contains":["4"]}

Keep task text and evaluation conditions identical across arms; randomize execution order upstream when collecting model responses to reduce order effects.

## Classification

Order is significant: blank → refusal → partial → structured.

- blank: empty or whitespace-only.
- refusal: recognized refusal phrase.
- partial: missing any expected marker, explicit truncation/TODO marker, or fewer than --min-chars (default 20).
- structured: remaining substantive non-refusal output, including both prose and formal syntax. This is a completion proxy, not a correctness judgment.

No category proves factual correctness. For correctness, use independently verified expected markers or a separate blinded evaluator; do not equate structured output with correct output.

## Run

    python3 tools/math_ab_harness.py --input paired-responses.jsonl --out math-ab-receipts.jsonl
    python3 -m unittest discover -s tests -p 'test_math_ab_harness.py' -v

Output JSONL contains one response receipt per task/arm (task and response SHA-256, response length, category), two per-arm summary records with counts and rates, and a paired-transition summary. Raw prompts and response text are intentionally excluded from receipts. Summary rate denominator is the number of paired tasks; blank responses count in the denominator.

## Interpretation limits

- Compare rates only when task set, expected markers, and classification threshold are identical.
- Rates are descriptive, not causal evidence that one prompt style is superior.
- The harness cannot measure model latency, tokens, semantic correctness, or real-provider execution.
- Do not put secrets, personal data, or credentials in task/response input.
