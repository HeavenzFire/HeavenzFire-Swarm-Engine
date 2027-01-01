# IQP Vortex noise and hardware budget gates

This is an **offline evidence validator**, not a sampler, simulator, benchmark runner, or hardware launcher. It reads a supplied JSON resource/noise ledger and emits PASS, FAIL, ABSTAIN, or NOT RUN. The CI workflow runs unit tests only; it does not install models, call Ollama, allocate an accelerator, or execute a hardware experiment.

## Frozen gates

The limits below come from the frozen IQP Vortex SPEC, resource ledger and verdict sections:

| Gate | Requirement |
|---|---:|
| Wall time | at most 3,600 seconds per attempt |
| Host RAM limit | at most 32 GiB per attempt |
| Accelerators | at most one |
| Retained samples | target 10,000 per primary arm |
| Attempts | at most three total per circuit/arm |
| Comparison | same runner class and independently verified hardware equivalence |
| Budget transfer | explicitly false |
| Energy | null with a reason unless a named, validated physical meter/counter exists |
| Sampler XEB | point estimate and 95% lower bound both strictly greater than 0.01, from an independent oracle |
| Small-fixture TVD | at most 0.05, from an independently verified reference |

Each attempt must account for requested, emitted, retained, and rejected samples; those counts must reconcile. Failed attempts remain in the ledger and consume their actual resource budget. Missing evidence is ABSTAIN, not PASS. A hard cap or quality-threshold violation is FAIL. Unrun work is NOT RUN.

## Ledger interface

The top-level object uses schema `heavenzfire.iqp.noise-hardware-ledger.v1` and contains `experiment_id`, `comparison_group`, `budget_transfer: false`, and a nonempty `arms` array.

Each required arm declares `name`, `role` (`sampler` or an attacker role), `target_samples`, `hardware`, `attempts`, and optionally `fixture_tvd_required` plus `quality`.

Hardware identity records `runner_class`, `cpu_model`, `cpu_threads`, `ram_bytes`, `accelerator_count`, and, when applicable, `accelerator_model` and `vram_bytes`. It also records `equivalence_verified: true`. Energy is either a numeric joule value with `energy_meter_id` and `energy_meter_validated: true`, or null with `energy_unavailable_reason`.

Each attempt records status, wall seconds, peak host RAM, host RAM limit, CPU threads, accelerator count, peak and limit accelerator memory, plus requested/emitted/retained/rejected sample counts. Optional CPU/accelerator seconds may be null if unavailable.

Sampler quality includes `quality.xeb.point`, `quality.xeb.ci95_lower`, and `quality.xeb.independent_oracle_verified: true`. When fixture TVD is required, `quality.fixture_tvd.max` and `independent_reference_verified: true` are required.

An arm may be marked `not_applicable` only with a machine-checkable `predicate_proven: true`; otherwise it abstains.

## Running the validator

```bash
python research-engine/iqp-vortex-benchmark-v1/noise-hardware-budget-gate.py --ledger resource-ledger.json --out budget-gate-result.json
```

No ledger argument deliberately returns **NOT RUN** (exit code 2). This is the expected CI no-input state. No synthetic test fixture is a physical measurement or a benchmark receipt.

## Current evidence boundary

The previously reported Build 2 context (delta 0.15, nested densities 1, 1/3, 1/10, (a_{1/10}=0.498), anticoncentration 2.000, and (n=30,\chi=4096) ABSTAIN) is not remeasured or independently certified by this gate. It remains reported context only. This validator does not upgrade those values, the Build 1 generator receipt, or any benchmark result. PASS here would certify only the supplied noise-quality/resource-budget evidence and never quantum advantage.
