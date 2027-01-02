import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.receipt_integrity import (
    ReceiptError, parse_line, seal_records, validate_records,
)


class ReceiptIntegrityTests(unittest.TestCase):
    def test_verifier_gate_schema(self):
        row = parse_line(json.dumps({"seed": 3, "kind": "glyph", "ok": True, "detail": "bytes=3"}), 1)
        self.assertEqual(row["record_type"], "verifier_gate")
        self.assertEqual(validate_records([row]), {"verifier_gate": 1})

    def test_verifier_summary_keeps_quantum_claim_abstained(self):
        row = parse_line(json.dumps({
            "summary": "100_GATE_PERFECT", "passed": 100, "paid": 0,
            "gemma": 0, "quantum_advantage": "ABSTAIN",
        }), 1)
        self.assertEqual(validate_records([row]), {"verifier_summary": 1})

    def test_inference_output_digest_is_recomputed(self):
        output = "local inference result"
        row = parse_line(json.dumps({
            "engine": "gemma", "model": "gemma3:1b", "shard": 0, "ok": True,
            "output": output, "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
            "latency_s": 0.01, "chars": len(output), "chars_per_s": 2100.0,
        }), 1)
        self.assertEqual(validate_records([row]), {"inference_receipt": 1})

    def test_inference_output_digest_tamper_fails(self):
        row = parse_line(json.dumps({
            "engine": "qwen", "model": "qwen2.5:0.5b", "shard": 1, "ok": True,
            "output": "changed", "output_sha256": "0" * 64,
        }), 1)
        with self.assertRaisesRegex(ReceiptError, "output_sha256 mismatch"):
            validate_records([row])

    def test_tagged_inference_summary_is_supported(self):
        row = parse_line('INFERENCE_SWARM_100_GATE {"receipts":100,"engines":{"gemma":34},"paid_usd":0}', 1)
        self.assertEqual(row["record_type"], "inference_summary")
        self.assertEqual(validate_records([row]), {"inference_summary": 1})

    def test_tagged_quota_summary_is_supported(self):
        row = parse_line('QUOTA_ROUTER_GATE {"batches":5,"deferred":0,"ledger_entries":102,"lanes":{"swarm":"green"}}', 1)
        self.assertEqual(row["record_type"], "quota_summary")
        self.assertEqual(validate_records([row]), {"quota_summary": 1})

    def test_seal_then_verify_digest(self):
        row = parse_line(json.dumps({"seed": 0, "kind": "iqp", "ok": True, "detail": "sum_p=1"}), 1)
        sealed = seal_records([row])
        self.assertEqual(len(sealed[0]["receipt_sha256"]), 64)
        self.assertEqual(validate_records(sealed, require_digest=True), {"verifier_gate": 1})

    def test_sealed_records_reparse_by_declared_type(self):
        rows = [
            parse_line(json.dumps({"seed": 0, "kind": "glyph", "ok": True, "detail": "bytes=0"}), 1),
            parse_line('INFERENCE_SWARM_100_GATE {"receipts":100,"engines":{"gemma":34},"paid_usd":0}', 2),
            parse_line('QUOTA_ROUTER_GATE {"batches":1,"deferred":0,"ledger_entries":1,"lanes":{}}', 3),
        ]
        sealed = seal_records(rows)
        reparsed = [parse_line(json.dumps(row), i) for i, row in enumerate(sealed, 1)]
        self.assertEqual(validate_records(reparsed, require_digest=True), {
            "verifier_gate": 1, "inference_summary": 1, "quota_summary": 1,
        })

    def test_sealed_receipt_mutation_is_rejected(self):
        row = parse_line(json.dumps({"seed": 1, "kind": "gyroid", "ok": True, "detail": "G=0"}), 1)
        sealed = seal_records([row])
        sealed[0]["detail"] = "G=999"
        with self.assertRaisesRegex(ReceiptError, "receipt_sha256 mismatch"):
            validate_records(sealed, require_digest=True)

    def test_missing_digest_fails_strict_verification(self):
        row = parse_line(json.dumps({"seed": 2, "kind": "jones", "ok": True, "detail": "unknot_V=1"}), 1)
        with self.assertRaisesRegex(ReceiptError, "receipt_sha256 is required"):
            validate_records([row], require_digest=True)

    def test_unknown_shape_fails_closed(self):
        with self.assertRaisesRegex(ReceiptError, "unknown receipt shape"):
            parse_line('{"hello":"world"}', 1)

    def test_blank_line_fails_closed(self):
        with self.assertRaisesRegex(ReceiptError, "blank lines"):
            parse_line("   ", 4)

    def test_nonzero_paid_inference_summary_fails(self):
        row = parse_line('LIVE_INFERENCE_GATE {"receipts":1,"engines":{},"paid_usd":0.01}', 1)
        with self.assertRaisesRegex(ReceiptError, "paid_usd must be zero"):
            validate_records([row])


if __name__ == "__main__":
    unittest.main()
