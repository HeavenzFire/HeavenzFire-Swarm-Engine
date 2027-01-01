# Unified Inference Mesh

Status: architecture contract / implementation plan. This document does not claim that any engine is installed, reachable, licensed for redistribution, or operational.

## Goal

Provide one self-hosted-first inference fabric for heterogeneous model engines. Engines remain independently deployable; the mesh connects them through provider adapters and routes work by declared capability, measured health, resource budget, and policy.

## Repository boundary

This repository owns:
- provider contracts and adapters;
- engine/model registry metadata;
- admission and live-inference verification;
- routing, fan-out, consensus, abstention, and receipt formats;
- reproducible evaluation harnesses.

The main HeavenzFire repository consumes the mesh through a versioned API/MCP contract. Model weights are not committed to Git. No API keys, credentials, private endpoints, or user data belong in the repository.

## Provider contract

Every adapter implements:
- `listModels()`: enumerate models exposed by the provider;
- `probe()`: check endpoint and model identity;
- `infer(request)`: perform one real generation and return output plus provider/model/version, latency, and usage when available;
- `capabilities()`: report context limit, modalities, tool support, streaming, and structured-output support when known;
- `health()`: report admitted/degraded/offline/unverified with evidence and timestamp.

A model is **admitted** only after both model discovery and a real inference request succeed. Configuration, a registered worker, a successful HTTP health check, or a queued task is not proof of inference.

## Initial engine catalog

All entries below are targets, not operational claims. Runtime endpoints and credentials are deployment configuration, never committed here.

| Engine family | Initial model target | Adapter | Initial status |
|---|---|---|---|
| Meta Llama | Llama 3.1 8B Instruct | Ollama / llama.cpp / OpenAI-compatible | planned; live inference not verified |
| Meta Llama | Llama 3.2 1B | Ollama / llama.cpp / OpenAI-compatible | planned for mesh admission |
| Qwen | Qwen 2.5 family | Ollama / llama.cpp / OpenAI-compatible | planned for mesh admission |
| Qwen | Qwen 3 family | Ollama / llama.cpp / OpenAI-compatible | planned for mesh admission |
| Google Gemma | Gemma 3 family | Ollama / llama.cpp / OpenAI-compatible | planned for mesh admission |
| Gemini API | explicitly configured Gemini model IDs | Gemini adapter | optional external provider; disabled unless explicitly configured |
| Additional compatible engines | model declared by deployment | OpenAI-compatible adapter | opt-in, unverified until live inference |

Do not infer that a model is available from its family name. Registry entries must carry exact provider model IDs and a version/digest where the provider exposes one.

## Routing and coordination

1. Validate request policy and data classification before dispatch.
2. Filter to enabled, admitted nodes with matching capabilities.
3. Apply resource-aware concurrency limits and per-node backpressure.
4. Route one task to one engine by default; use parallel independent proposals only when the task policy requests it.
5. Preserve each engine's raw response and provenance in a content-hash receipt.
6. Run independent validation and cross-review; disagreements remain visible.
7. Return `allow (+1)`, `abstain (0)`, or `deny (-1)` where the task contract requires a ternary verdict. The verifier must not grade its own output.
8. Never convert queued, simulated, mocked, or merely registered work into a completed inference count.

## Privacy and operations

- Zero telemetry by default. Operational counters stay local to the deployment unless an owner explicitly enables export.
- No prompt or completion content in ordinary logs. Hashes and minimal timing/status metadata only.
- Egress is deny-by-default; each provider endpoint must be explicitly configured.
- Secrets are injected by the deployment environment and are never stored in Git or returned by status endpoints.
- No paid provider is enabled by default. External providers require explicit owner configuration and spend limits outside this repository.
- Model weights remain subject to their respective licenses and acceptable-use terms. This repository does not relicense weights.

## Verification gates

A model/provider pair moves through:
- `unverified`: configured or discovered, no successful live inference proof;
- `probing`: an admission test is running;
- `admitted`: discovery and a real generation succeeded;
- `degraded`: provider is reachable but capacity/capabilities are reduced;
- `offline`: endpoint or inference failed.

Admission evidence records exact provider, model ID, model digest if available, test prompt hash, output hash, latency, timestamp, and test result. Do not store sensitive prompt text in the evidence record.

## Implementation sequence

1. Normalize the provider adapter interface and tests.
2. Make provider model discovery exact; reject a configured model not returned by the provider.
3. Add Llama 3.1 8B Instruct as a registry target without downloading or claiming it is active.
4. Add resource-aware scheduling and per-provider concurrency limits.
5. Add independent multi-engine evaluation and disagreement reports.
6. Add the versioned main-repository integration contract.
7. Run live inference admission tests against each explicitly configured endpoint; publish measured counts only.

## Definition of done

The mesh is not complete until each claimed engine has a successful live inference receipt, adapter contract tests pass, routing tests prove selection/fallback behavior, and a separate verifier validates the receipts. Registry presence alone is not completion.
