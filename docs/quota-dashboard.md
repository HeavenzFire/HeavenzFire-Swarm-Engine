# Quota dashboard

The read-only CLI aggregates the append-only routing ledger and inference receipt
JSONL files into Markdown and JSON. It does not route work, mutate quotas, call
providers, or infer that an empty/missing receipt set represents successful work.

## Run

From the repository root:

```sh
python3 tools/quota_dashboard.py \
  --ledger ledger/quota-ledger.jsonl \
  --receipts inference-gemma-receipts.jsonl \
  --receipts inference-qwen-receipts.jsonl \
  --receipts inference-llama-receipts.jsonl \
  --json-out quota-dashboard.json \
  --markdown-out quota-dashboard.md
```

Repeat `--ledger` or `--receipts` to aggregate multiple files. Input JSONL rows
must be JSON objects; malformed rows and invalid numeric metrics fail closed with
the file and line number. Empty input is represented as zero observed rows, not
as proof of zero spend or successful inference.

The routing table reports decision counts and summed estimated cost by lane.
The receipt table reports observed success/failure counts, summed latency and
characters, per-receipt character throughput, and explicit `paid_usd` values.
Router estimates are not provider billing, and absent `paid_usd` values are not
evidence that external billing was zero.

## Test

```sh
python3 -m unittest discover -s tests -p 'test_quota_dashboard.py' -v
```
