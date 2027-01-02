import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from quota_dashboard import build_summary, read_jsonl, render_markdown


class QuotaDashboardTests(unittest.TestCase):
    def test_aggregates_router_decisions_and_engine_receipts(self):
        ledger = [
            {"lane": "swarm", "decision": "dispatch", "est_cost": 2},
            {"lane": "gpt", "decision": "reroute", "est_cost": 3},
            {"lane": None, "decision": "defer", "est_cost": 0},
        ]
        receipts = [
            {"engine": "gemma", "ok": True, "latency_s": 2, "chars": 20, "paid_usd": 0},
            {"engine": "gemma", "ok": False, "latency_s": 1, "chars": 0},
            {"model": "qwen2.5:0.5b", "ok": True, "latency_s": 4, "chars": 40},
        ]
        result = build_summary(ledger, receipts)
        self.assertEqual(result["ledger"]["entries"], 3)
        self.assertEqual(result["ledger"]["decisions"], {"defer": 1, "dispatch": 1, "reroute": 1})
        self.assertEqual(result["ledger"]["lanes"]["swarm"]["est_cost"], 2)
        self.assertEqual(result["receipts"]["count"], 3)
        self.assertEqual(result["receipts"]["ok"], 2)
        self.assertEqual(result["receipts"]["failed"], 1)
        self.assertEqual(result["receipts"]["engines"]["gemma"]["chars_per_s"], 10)
        self.assertIn("does not prove", render_markdown(result))

    def test_empty_inputs_are_explicit_empty_not_success(self):
        result = build_summary([], [])
        self.assertEqual(result["ledger"]["entries"], 0)
        self.assertEqual(result["receipts"]["count"], 0)
        self.assertEqual(result["receipts"]["ok"], 0)
        self.assertEqual(result["receipts"]["paid_usd"], 0)

    def test_jsonl_rejects_malformed_line_with_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.jsonl"
            path.write_text('{"ok":true}\nnot-json\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"broken.jsonl:2"):
                read_jsonl([path], "receipt")

    def test_jsonl_rejects_non_object_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "array.jsonl"
            path.write_text('[1,2]\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must be an object"):
                read_jsonl([path], "ledger")

    def test_rejects_negative_or_non_numeric_metrics(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            build_summary([], [{"engine": "x", "latency_s": -1}])
        with self.assertRaisesRegex(ValueError, "must be a finite number"):
            build_summary([{"est_cost": "unknown"}], [])

    def test_markdown_contains_both_sections_and_lane_rows(self):
        report = render_markdown(build_summary(
            [{"lane": "swarm", "decision": "dispatch", "est_cost": 1}], []))
        self.assertIn("## Routing ledger", report)
        self.assertIn("## Inference receipts", report)
        self.assertIn("| swarm |", report)


if __name__ == "__main__":
    unittest.main()
