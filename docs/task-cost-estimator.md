# Receipt-based Task Cost Estimator

Run from the repository root:

```bash
python3 tools/cost_estimator.py path/to/receipts.jsonl --min-samples 3
```

Multiple JSONL files can be supplied. Output groups successful receipt costs by
`(lane, kind)`, reporting sample count, arithmetic mean, median, nearest-rank
p90, success rate, and available token/latency averages.

## Evidence rules

- Costs come only from receipt fields: `measured_cost_usd`, `cost_usd`,
  `estimated_cost_usd`, or `cost` (in that precedence order).
- A group needs at least three successful cost-bearing receipts by default.
  Otherwise the estimator returns `abstain_insufficient_cost_samples` and
  null cost estimates. Change the threshold with `--min-samples`.
- Failed receipts count toward reliability but do not contribute cost samples.
- Injected/test transports are excluded by default. Use
  `--include-test-transports` only for explicit test analysis.
- A receipt's `estimated_cost_usd` remains an estimate from its producer;
  this tool does not turn it into a measured invoice or live provider price.
- Missing lane or kind is grouped as `unknown`; the estimator does not guess.
- The tool is stdlib-only, read-only, and makes no network or provider calls.

Write a report with `--output cost-estimates.json`. Input JSONL files are never
modified.
