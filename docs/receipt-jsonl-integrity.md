# Swarm receipt JSONL integrity

This branch adds a stdlib-only validator for the existing receipt streams emitted by
`tools/swarm_verifier.py`, `tools/inference_swarm.py`, and
`tools/quota_router.py`.

## Supported record families

- `verifier_gate`: deterministic seed, gate kind, boolean result, and detail.
- `verifier_summary`: gate summary, pass count, and explicit quantum-advantage
  `ABSTAIN` marker.
- `inference_receipt`: engine/model/shard/result. Successful records must carry
  `output` and an `output_sha256` matching the UTF-8 output bytes. Failed records
  must carry an error string.
- `inference_summary`: tagged local-inference summary; nonzero `paid_usd` is
  rejected.
- `quota_summary`: tagged quota-router summary and lane-state object.

The parser accepts the current tagged summary lines
(`INFERENCE_SWARM_100_GATE`, `LIVE_INFERENCE_GATE`, and
`QUOTA_ROUTER_GATE`) and normalizes them into typed JSON objects. Unknown
prefixes, unknown shapes, malformed JSON, blank lines, and invalid schemas fail
closed.

## Digest contract

`receipt_sha256` is SHA-256 over canonical UTF-8 JSON for the record with
`receipt_sha256` omitted: keys sorted, compact separators, Unicode preserved,
and non-finite numbers forbidden. The `record_type` discriminator is included
in the digest. This is an integrity checksum, not a signature or proof of
origin; an editor able to rewrite a receipt can also recompute its checksum.

The inference producer's existing `output_sha256` is separately checked against
the exact UTF-8 bytes of `output`.

## Commands

```sh
# Validate schema and verify digests when present (legacy-compatible).
python tools/receipt_integrity.py --validate swarm-receipt.jsonl

# Seal validated records into normalized JSONL with per-record digests.
python tools/receipt_integrity.py --seal swarm-receipt.jsonl --output swarm-receipt.sealed.jsonl

# Require every record to have a valid digest.
python tools/receipt_integrity.py --verify swarm-receipt.sealed.jsonl

# Focused deterministic tests.
python -m unittest discover -s tests -p 'test_receipt_integrity.py' -v
```

Branch CI runs the deterministic verifier, injected-transport inference self-test,
and local quota-router receipt producer, then seals and verifies the combined
JSONL stream. It does not make provider calls, pull models, spend money, or
claim that the injected-transport test is live inference.
