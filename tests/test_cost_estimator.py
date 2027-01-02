import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from cost_estimator import estimate, load_receipts


class CostEstimatorTests(unittest.TestCase):
    def test_groups_by_lane_and_kind_and_uses_receipt_costs(self):
        rows = [
            {"lane": "gemini", "kind": "code", "status": "INFERENCE_OK", "estimated_cost_usd": 0.1,
             "input_tokens": 100, "output_tokens": 20, "latency_ms": 50},
            {"provider": "gemini", "task_kind": "code", "ok": True, "cost_usd": 0.2},
            {"engine": "swarm", "kind": "bulk", "ok": True, "measured_cost_usd": 0.0},
            {"lane": "gemini", "kind": "code", "ok": False, "estimated_cost_usd": 9.0},
        ]
        report = estimate(rows, min_samples=2)
        gemini = next(g for g in report["groups"] if g["lane"] == "gemini")
        swarm = next(g for g in report["groups"] if g["lane"] == "swarm")
        self.assertEqual(gemini["receipt_count"], 3)
        self.assertEqual(gemini["successes"], 2)
        self.assertEqual(gemini["failures"], 1)
        self.assertEqual(gemini["mean_cost_usd"], 0.15)
        self.assertEqual(gemini["median_cost_usd"], 0.15)
        self.assertEqual(gemini["p90_cost_usd"], 0.2)
        self.assertEqual(gemini["mean_input_tokens"], 100.0)
        self.assertEqual(gemini["mean_latency_ms"], 50.0)
        self.assertEqual(swarm["estimate_status"], "abstain_insufficient_cost_samples")
        self.assertIsNone(swarm["mean_cost_usd"])

    def test_injected_transport_excluded_by_default(self):
        rows = [
            {"lane": "gemini", "kind": "review", "status": "INFERENCE_OK",
             "estimated_cost_usd": 0, "transport": "injected_test_transport"}
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "receipts.jsonl")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(json.dumps(rows[0]) + "\n")
            loaded, skipped = load_receipts([path])
            self.assertEqual(loaded, [])
            self.assertEqual(skipped, 1)
            loaded, skipped = load_receipts([path], include_test_transports=True)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(skipped, 0)

    def test_missing_cost_abstains_even_with_successful_receipts(self):
        rows = [{"lane": "gpt", "kind": "code", "ok": True} for _ in range(5)]
        group = estimate(rows)["groups"][0]
        self.assertEqual(group["cost_sample_count"], 0)
        self.assertEqual(group["estimate_status"], "abstain_insufficient_cost_samples")
        self.assertIsNone(group["median_cost_usd"])

    def test_invalid_cost_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            estimate([{"lane": "x", "kind": "y", "ok": True, "cost_usd": -1}])

    def test_invalid_min_samples_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive integer"):
            estimate([], min_samples=0)

    def test_jsonl_parse_error_has_file_and_line(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "bad.jsonl")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("{}\n{bad}\n")
            with self.assertRaisesRegex(ValueError, r"bad.jsonl:2"):
                load_receipts([path])


if __name__ == "__main__":
    unittest.main()
