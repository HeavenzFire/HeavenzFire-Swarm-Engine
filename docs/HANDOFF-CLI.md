# Handoff packet CLI

`tools/handoff_cli.py` creates JSON and Markdown handoff artifacts from the
current checkout's Git metadata and an optional append-only quota ledger.
It uses only the Python standard library and local Git commands. It does not
write Git refs, call providers, contact services, or spend quota.

## Generate both formats

From the repository root:

```sh
python3 tools/handoff_cli.py \
  --ledger ledger/quota-ledger.jsonl \
  --goal "Resume the swarm work" \
  --done "Provider receipts validated" \
  --next "Review the remaining CI failures" \
  --constraint "branch-only; never merge without owner authorization" \
  --constraint "no paid fallback or quota bypass" \
  --json-out handoff.json \
  --markdown-out HANDOFF.md
```

Repeat `--done`, `--next`, and `--constraint` to add multiple entries.
If the ledger file does not exist, the packet records an empty ledger. A
malformed JSONL record or non-object record is an error; the CLI does not
silently skip corrupt evidence. Use `--tail N` to control the number of
recent ledger records included (default 20; zero omits the tail).

## Packet contents

- Repository, current branch, exact HEAD SHA, and tracked/untracked working
  tree paths from Git.
- Goal, completed work, next actions, and explicit constraints supplied by
  the operator.
- Ledger entry and decision counts, per-lane dispatch/reroute/defer/dedupe
  counts, latest recorded quota balance per lane, and a bounded ledger tail.
- UTC generation timestamp and schema version for downstream consumers.

The ledger summary is derived from records as stored; it is not a live provider
quota query and does not claim that a task was executed merely because a
routing decision exists. Preserve the original ledger and receipts as the
authoritative evidence.

## Verify

```sh
python3 -m py_compile tools/handoff_cli.py
python3 -m unittest discover -s tests -v
```

The `handoff-cli` GitHub Actions workflow runs these checks and a packet
smoke test on this feature branch and on pull requests targeting `main`.
