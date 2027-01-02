# Live paired math/prose inference

This runner is the live-inference companion to \`math_drift.py\`. It calls one
already-installed Ollama model through HTTP loopback only. It does not install
models, use remote inference, access paid services, or fall back to another
provider.

## Dataset

One JSONL row per task:

\`\`\`json
{"task_id":"task-001","expected":{"Psi":"0.7","chi":"0.2","Q":3,"L":"D-A","S":"-Tr(rho log rho)"},"math_prompt":"Return JSON with invariants Ψ=0.7, χ=0.2, Q=3, L=D-A, S=-Tr(ρlogρ).","words_prompt":"Return JSON with invariants psi 0.7, chi 0.2, Q 3, L D minus A, S negative trace of rho log rho."}
\`\`\`

Use a preregistered task set. Each task must have one shared expected contract,
a non-empty prompt for each arm, and an integer Q. Do not tune prompts after
seeing outputs. Keep system instructions, model version, decoding parameters,
and output budget fixed across both arms.

## Run against an installed local model

\`\`\`sh
python3 tools/math_ab_inference.py --tasks data/math-ab-tasks.jsonl --model qwen2.5:0.5b --seed 20270102 --num-predict 256 --temperature 0 --evaluations math-ab-evaluations.jsonl --receipts math-ab-receipts.jsonl
python3 tools/math_drift.py math-ab-evaluations.jsonl --report math-ab-report.json --receipts math-ab-drift-receipts.jsonl
\`\`\`

The runner randomizes math/words order within each task using a recorded seed.
It emits evaluation JSONL containing the actual model outputs and a separate
receipt chain containing model, task, arm, prompt hash, output hash, latency,
and sampling settings. A failed inference is receipted and stops the run;
transport failures are not mislabeled as blank model responses.

The endpoint must be plain HTTP loopback (127.0.0.1, localhost, or ::1).
Install/pull the model separately before running. The runner never starts
Ollama or downloads a model.

## Interpretation and limits

Compare paired tasks only. Report blank, refusal, partial, and structured rates
alongside lexical drift. A lower lexical drift is not proof of semantic
equivalence, mathematical correctness, or general intelligence. Inspect raw
outputs independently and report failures, exclusions, and uncertainty. Do not
declare a winner from synthetic fixtures or a single model run.

Receipt-chain validity proves the recorded sequence was not changed after
sealing; it does not prove that a model response is true.
