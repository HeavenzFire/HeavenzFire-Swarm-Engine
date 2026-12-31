# Main-promotion-ready workflow handoff

## Proposed PR title

Add isolated per-agent Gemini execution with fail-closed quota admission

## PR description

### What changes
- Assign every Gemini task a deterministic unique `agent_id`, `task_id`, and context hash.
- Give each request a fresh single-task prompt/context; no chat history, shared mutable context, fixture result reuse, or cross-agent result injection.
- Persist one hash-chained WAL receipt per successful provider response, including agent/task identity and response SHA-256.
- Keep RPM pacing and TPM/RPD/budget reservations fail-closed; all caps default to zero.
- Add a `workflow_dispatch` workflow with explicit approvals, model/tasks/shards/concurrency inputs, and secret-name-only availability checks.
- Keep Avatar Body code unchanged and out of this execution path.

### Verification
- Run `node --test UnifiedField/OnlineSwarm/independent-agent-task.test.mjs`
- Run `node --test UnifiedField/OnlineSwarm/gemini-canary-runner.test.mjs`
- Run `node --test UnifiedField/OnlineSwarm/workflow-contract.test.mjs`
- Run the full existing repository test commands from README.

### Safety
- No Gemini calls are made by test transports; test receipts must identify `injected_test_transport` and `real_provider_inference=false`.
- Live inference requires explicit dispatch approvals, nonzero operator-verified RPM/TPM/RPD/budget caps, and either `GEMINI_API_KEY` or `GOOGLE_API_KEY`.
- The secret check reports only which secret name is present; values are never echoed, copied, or read by code.
- This branch does not change `main`, merge, dispatch the legacy workflow, or assert free-tier/billing status.

## Exact promotion sequence (owner-controlled)
1. Review this branch's diff and test receipts independently.
2. Verify current Google project model access, RPM, TPM, RPD, and billing status outside this repository.
3. Verify the GitHub Actions secret name is configured using repository Settings or a permitted metadata API; do not reveal the value.
4. Zach explicitly authorizes a PR targeting `main` and confirms the exact caps/secret name.
5. Only then open the PR and have the owner review/merge it. Do not dispatch the legacy `gemini-cloud-canary.yml`.
6. After promotion, dispatch `gemini-independent-agents.yml` on `main` with approvals true and exact caps. Keep a one-shard, 20-task canary first.
