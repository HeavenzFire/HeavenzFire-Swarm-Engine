# Fail-closed lane health

`tools/lane_health.py` provides deterministic health decisions for configured
inference lanes. A lane is healthy only when its probe explicitly succeeds.
Missing configuration, transport errors, timeouts, malformed payloads, empty
model inventories, model mismatches, missing timestamps, future timestamps,
and stale evidence all fail closed.

## Built-in Ollama probe

```sh
python3 tools/lane_health.py --endpoint http://127.0.0.1:11434 --model gemma3:1b
```

The built-in adapter only accepts HTTP loopback endpoints and reads
`/api/tags`. It does not call external providers, use credentials, or provide
a paid fallback. Exit status is 0 only for a validated healthy result; otherwise
it exits 1.

## Adapter contract

Provider adapters can be evaluated with `evaluate_probe(lane, response)`.
A response must be an object containing `ok: true` and a numeric Unix
`checked_at` timestamp no older than 30 seconds by default. The helper
`healthy_lane_names` accepts only literal boolean `healthy: true`, not
truthy values such as 1.

The probe module reports health; callers must intersect eligible routing lanes
with `healthy_lane_names(results)` before dispatch. Unknown health is never
treated as healthy. This commit does not silently change quota routing policy.
