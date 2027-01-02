# Swarm rotation handoff runbook

**Scope:** operational handoff for a completed or interrupted swarm run. This runbook does not authorize a new run, increase provider quotas, enable billing, or bypass admission controls.

## 1. Capture the source of truth

1. Record the GitHub Actions workflow name, run URL/ID, event, conclusion, and head commit SHA.
2. Confirm the run's head SHA matches the intended branch. Do not substitute the current default-branch SHA.
3. Open the run's jobs and preserve job conclusions, timestamps, and relevant artifact links.
4. Record planned, completed, failed, and skipped task counts from the actual run output or durable receipt. Never infer completion from a queued job, registered worker, dashboard, or dispatch acknowledgement.
5. Record each engine/model that actually returned a successful inference response. Separate fixture/mock runs from provider inference.

## 2. Generate the handoff packet

Prepare a JSON receipt using the contract shown by:

```sh
node scripts/generate-handoff.mjs --help
```

Example:

```sh
node scripts/generate-handoff.mjs --input ./run-receipt.json --output ./handoff.md
```

The generator validates required provenance, full commit SHA, UTC timestamps, task accounting, engine names, and allowed fields. It rejects unknown fields (including accidental credential fields), refuses to overwrite an existing packet unless `--force` is supplied, and can write to stdout by omitting `--output`.

Do not put secrets, tokens, API keys, environment dumps, private user data, or raw provider payloads in the receipt. Keep the receipt minimal and non-sensitive.

## 3. Rotation checklist

- [ ] Incoming operator acknowledges the exact run ID, branch, and head SHA.
- [ ] Incoming operator independently opens the workflow run and checks the final conclusion.
- [ ] Incoming operator verifies task totals; unresolved tasks remain explicitly unaccounted.
- [ ] Incoming operator distinguishes live provider inference from fixtures, cached results, and simulated workers.
- [ ] Incoming operator checks quota/budget state from authoritative provider limits before any separately authorized run.
- [ ] Failed, cancelled, partial, and abstained work is carried forward as such; no silent promotion to success.
- [ ] Artifacts and logs are linked by URL/ID, not copied with secrets.
- [ ] The outgoing operator lists blockers, retries already attempted, and the next safe action.

## 4. Evidence labels

Use these labels in operator notes:

- **VERIFIED:** directly checked against the workflow run, commit, artifact, or durable receipt.
- **INFERRED:** derived from verified data; state the derivation.
- **UNKNOWN:** unavailable or not independently checked.
- **ABSTAIN:** insufficient evidence to claim pass/fail.

A successful handoff document is not itself proof that a run succeeded. The packet generator formats a supplied receipt; it does not authenticate the receipt, query GitHub, inspect provider billing, validate quotas, or certify live inference. Attach independently verifiable run links and checks.

## 5. Failure and recovery

- **No workflow run:** report that dispatch was not confirmed; do not fabricate a run ID.
- **Queued/in-progress:** hand off as pending, not passed. Do not poll indefinitely; resume when a real state transition or artifact is available.
- **Failed/cancelled:** preserve the original conclusion and failed-task counts. Retry only under the repository's existing workflow policy and explicit operator authorization.
- **Missing artifact/receipt:** mark the evidence UNKNOWN and identify the missing source. Do not reconstruct counts from dashboard estimates.
- **Quota or billing uncertainty:** stop before provider calls. No paid fallback, quota bypass, or implicit spend approval.

## 6. Branch and change control

All lane work stays on `docs/swarm-handoff-20270102`. Do not write to `main`, merge, create a PR, or alter repository settings as part of this runbook. Any promotion requires Zach's separate explicit authorization.
