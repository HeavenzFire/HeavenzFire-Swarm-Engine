import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from quota_ledger import (
    append_event, append_router_entries, append_swarm_receipt,
    load_checkpoint, verify_ledger, write_checkpoint,
)


class QuotaLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.ledger = self.root / "ledger" / "quota-ledger.jsonl"
        self.checkpoint = self.root / "ledger" / "quota-checkpoint.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_append_is_jsonl_and_hash_chained(self):
        first = append_event(self.ledger, {"event_type": "test", "task_id": "a"})
        second = append_event(self.ledger, {"event_type": "test", "task_id": "b"})
        verified = verify_ledger(self.ledger)
        self.assertEqual(len(verified["records"]), 2)
        self.assertEqual(second["prev_hash"], first["event_hash"])
        self.assertEqual(verified["head_hash"], second["event_hash"])
        self.assertEqual(len(self.ledger.read_text().splitlines()), 2)

    def test_router_decisions_and_swarm_receipts_share_one_chain(self):
        append_router_entries(self.ledger, [
            {"task_id": "t1", "decision": "dispatch", "lane": "swarm"},
            {"task_id": "t2", "decision": "defer", "lane": None},
        ])
        receipt = append_swarm_receipt(self.ledger, {
            "engine": "gemma", "model": "gemma3:1b", "shard": 0,
            "ok": True, "latency_s": 0.2, "output": "private output",
            "output_sha256": "a" * 64,
        })
        records = verify_ledger(self.ledger)["records"]
        self.assertEqual([r["event_type"] for r in records],
                         ["quota_decision", "quota_decision", "swarm_receipt"])
        self.assertNotIn("output", receipt)
        self.assertNotIn("output", records[-1])

    def test_checkpoint_resumes_from_existing_ledger_anchor(self):
        append_event(self.ledger, {"event_type": "decision", "task_id": "t1"})
        checkpoint = write_checkpoint(self.checkpoint, self.ledger, {
            "completed_task_ids": ["t1"], "pending_task_ids": ["t2"],
        })
        append_event(self.ledger, {"event_type": "receipt", "task_id": "t2"})
        resumed = load_checkpoint(self.checkpoint, self.ledger)
        self.assertEqual(resumed["ledger_head_hash"], checkpoint["ledger_head_hash"])
        self.assertEqual(resumed["state"]["pending_task_ids"], ["t2"])

    def test_checkpoint_rejects_unrelated_ledger(self):
        append_event(self.ledger, {"event_type": "decision", "task_id": "t1"})
        write_checkpoint(self.checkpoint, self.ledger, {"pending_task_ids": ["t2"]})
        other = self.root / "other.jsonl"
        append_event(other, {"event_type": "different"})
        with self.assertRaisesRegex(ValueError, "anchor"):
            load_checkpoint(self.checkpoint, other)

    def test_tampering_is_detected(self):
        append_event(self.ledger, {"event_type": "decision", "task_id": "t1"})
        data = json.loads(self.ledger.read_text())
        data["task_id"] = "changed"
        self.ledger.write_text(json.dumps(data) + "\n")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            verify_ledger(self.ledger)

    def test_truncated_or_blank_record_fails_closed(self):
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        self.ledger.write_text("{broken}\n")
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            verify_ledger(self.ledger)


if __name__ == "__main__":
    unittest.main()
