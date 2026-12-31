# HeavenzFire Swarm Engine

Dedicated engine repository for the HeavenzFire swarm runtime, online Gemini inference admission, durable execution evidence, and the 16-role Avatar Body.

## Source lineage

- Source repository: `HeavenzFire/HeavenzFire`
- Source branch: `hardbake/gemini-canary-finish-20261230`
- Source commit: `d0c23ce4f70ce90f3844c5ca513dcb4b8d3c86ec`

The bootstrap preserves the repository's pre-existing UI, server, TypeScript engine, and workflow scaffold. It adds the Gemini runner and tests, Avatar Body runtime and minimal dependencies, Sensory Engine contract, DevPlugin integration and BOM-tolerant tests, and a separate zero-default cloud workflow. It does not certify the pre-existing 10k runner, UI, federation, or any registered worker as live inference.

## Engine layout

- `UnifiedField/OnlineSwarm/gemini-canary-runner.mjs` — direct Gemini REST client, model metadata admission, token pre-reservation, RPM pacing, TPM and estimated-budget enforcement, task concurrency, WAL, DLQ, and hash-chained receipts.
- `UnifiedField/AvatarBody/` — 16-role Avatar Body runtime, embodiment registry, API server, container definition, and contract/security tests.
- `UnifiedField/SensoryEngine/` — bounded sensory state contract mounted by Avatar Body.
- `UnifiedField/QuantumLab/` and `UnifiedField/LocalOrchestrator/` — minimal role/state dependencies required by Avatar Body.
- `companion_safety/runtime_gate.cjs` — movement safety gate. Physical actuation remains disabled.
- `integrations/DevPlugin/` — DevPlugin adapter, manifest, schemas, and tests.
- `.github/workflows/gemini-online-swarm.yml` — 20-task / one-shard online canary workflow.
- `.github/workflows/gemini-cloud-canary.yml` — disabled on this feature branch only. The untouched `main` copy remains active, has nonzero RPM/TPM defaults, and performs a live Gemini preflight; do not dispatch that legacy workflow.

## Gemini → Avatar Body contract

The workflow starts Avatar Body inside the GitHub Actions runner and checks `GET /health` before provider admission. The runner sends the generated JSON result plus task/model metadata and a SHA-256 response digest to `POST /api/perception` for the `architect` agent. Avatar delivery failure is recorded in the DLQ and makes the integrated canary fail. Avatar Body is loopback-bound inside the job; no public listener is opened.

A successful test fixture is not a live Gemini call. Test summaries explicitly mark injected transports as `real_provider_inference=false`. Only successful responses from Google's live API may be counted as real inference.

## Fail-closed launch policy

The new workflow defaults every quota and budget input to zero:

| Dispatch input | Required value |
|---|---|
| `approve_live_inference` | `true` |
| `confirm_free_tier_no_billing` | `true` — operator attestation only; workflow does not inspect Google Cloud Billing |
| `confirm_project_quota_limits` | `true` — operator confirms current project limits |
| `authorize_main_branch` | `true` |
| `mode` | `canary` |
| `shard_count` | `1` |
| `tasks_per_shard` | `20` |
| `max_parallel` | `32` |
| `total_rpm` | Exact verified project RPM cap; zero blocks |
| `total_tpm` | Exact verified project TPM cap; zero blocks |
| `total_rpd` | At least 22 remaining requests for model metadata, countTokens, and 20 generations; zero blocks |
| `budget_usd` | Explicit positive hard estimated-cost ceiling; zero blocks |

The runner's model identifier is `gemini-3.5-flash-lite`. It is a selected candidate, not a verified project entitlement. The runner checks model metadata at execution time and stops before generation if the provider does not report `generateContent` support. Its token-price constants are static estimates inherited from the source runner, not a live price feed; verify current pricing before setting a budget cap. No paid fallback is implemented.

The free-tier checkbox is not proof of billing status. Do not interpret a successful workflow gate as a provider-side guarantee of zero charges. The budget input is an application-level estimated-cost ceiling, not a billing-system lock.

## Dispatch availability constraint

GitHub's `workflow_dispatch` event requires the workflow file to exist on the repository's default branch. This branch-only bootstrap does not write to or merge into `main`. The `main` branch remains at its original commit and still contains the legacy `gemini-cloud-canary.yml` workflow (RPM default 14, TPM default 250000, with a live preflight call). That legacy workflow was not changed on `main`; do not dispatch it. The new `gemini-online-swarm.yml` exists only on this feature branch. GitHub requires a `workflow_dispatch` file to exist on the default branch before manual dispatch is available. The new canary therefore cannot be dispatched until Zach separately authorizes making this workflow available on the default branch. Do not bypass that requirement.

## Exact test commands

From the repository root with Node.js 22+:

```powershell
node --test UnifiedField/OnlineSwarm/gemini-canary-runner.test.mjs
node --test UnifiedField/OnlineSwarm/workflow-contract.test.mjs
node --test UnifiedField/OnlineSwarm/gemini-avatar-http.integration.test.mjs
node --experimental-strip-types --test src/engine/*.test.ts
node --test UnifiedField/AvatarBody/agent-embodiment-registry.test.cjs UnifiedField/AvatarBody/agent-body-runtime.test.cjs UnifiedField/AvatarBody/agent-body-server.test.cjs UnifiedField/AvatarBody/avatar-body.test.cjs UnifiedField/AvatarBody/avatar-body-server.security.test.cjs
node --test integrations/DevPlugin/tests/*.test.cjs
node --test UnifiedField/SensoryEngine/sensory-engine.test.cjs
node --test UnifiedField/SensoryEngine/sensory-engine.test.cjs
```

## Current launch state

- Real Gemini inference: **0**
- Real Avatar Body deliveries from Gemini: **0**
- Canary workflow dispatches: **0**
- Spend claimed: **none**
- Secrets or credential values committed: **none**
- Paid fallback: **disabled**
- Main branch writes, merges, and PR merges: **none**

Launch blockers: exact project RPM, TPM, RPD, and budget caps; independent verification of model access and project billing status; Actions credential availability by secret name; and explicit authorization for main-branch workflow availability/dispatch. No live request is made by this bootstrap.

## Independent Gemini agent execution (new branch lane)

- `.github/workflows/gemini-independent-agents.yml` is the main-promotion-ready workflow. It supports safe branch CI on `hardbake/swarm-engine-bootstrap-20261230` and manual dispatch after it is promoted to the default branch.
- `UnifiedField/OnlineSwarm/independent-agent-task.mjs` gives every logical task a deterministic unique `agent_id`, `task_id`, and context SHA-256. Each task is sent as one fresh Gemini request with no conversation history or shared mutable context.
- Successful provider responses receive independent hash-chained WAL receipts containing agent/task identity and response SHA-256. The existing RPM pacing and TPM/RPD/budget reservations remain fail-closed; zero defaults block generation.
- The independent-agent workflow does not call or require Avatar Body. Existing Avatar Body files and the separate Avatar-integrated workflow are retained unchanged.
- Live job gates require `main`, all four explicit approvals, nonzero project RPM/TPM/RPD/budget caps, a remaining RPD allocation of at least tasks + 2, and a present Actions secret named `GEMINI_API_KEY` or `GOOGLE_API_KEY`. The secret check emits only the configured secret name, never its value.
- Model is allowlisted to `gemini-3.5-flash-lite` in the runner. Provider access to that model remains unverified until an authorized live preflight.
- Branch CI tests use injected transports only. They must report `real_provider_inference=false`; they are not counted as live Gemini calls.

See [docs/MAIN-PROMOTION-READY.md](docs/MAIN-PROMOTION-READY.md) for the exact promotion/PR handoff. No `main` write, merge, legacy dispatch, or Gemini API call is performed by this branch work.
