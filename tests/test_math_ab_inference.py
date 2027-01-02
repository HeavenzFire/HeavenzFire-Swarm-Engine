import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from math_ab_inference import load_tasks, run_experiment, validate_endpoint, verify_receipts

EXPECTED = {"Psi": "0.7", "chi": "0.2", "Q": 3, "L": "D-A", "S": "-Tr(rho log rho)"}


class MathABInferenceTests(unittest.TestCase):
    def tasks(self):
        return [
            {"task_id": f"task-{i}", "expected": EXPECTED,
             "math_prompt": f"Return JSON invariants for task {i}: Ψ=0.7, χ=0.2, Q=3, L=D-A, S=-Tr(ρlogρ).",
             "words_prompt": f"Return JSON invariants for task {i}: psi is 0.7, chi is 0.2, Q is 3, L is D minus A, S is negative trace of rho log rho."}
            for i in range(12)
        ]

    def test_loopback_only(self):
        self.assertEqual(validate_endpoint("http://127.0.0.1:11434"), "http://127.0.0.1:11434")
        for endpoint in ("https://127.0.0.1:11434", "http://example.com:11434", "http://user:pass@localhost:11434"):
            with self.assertRaises(ValueError):
                validate_endpoint(endpoint)

    def test_seed_reproduces_randomized_pair_order(self):
        transport = lambda model, prompt, budget, temperature: '{"invariants":{}}'
        _, receipts_a, order_a, ok_a = run_experiment(self.tasks(), "test-model", transport, 7, 128, 0.0)
        _, receipts_b, order_b, ok_b = run_experiment(self.tasks(), "test-model", transport, 7, 128, 0.0)
        self.assertTrue(ok_a and ok_b)
        self.assertEqual(order_a, order_b)
        self.assertEqual(len(receipts_a), 24)
        self.assertEqual([r["arm"] for r in receipts_a], [r["arm"] for r in receipts_b])
        self.assertTrue(verify_receipts(receipts_a))

    def test_each_task_has_both_arms_and_shared_contract(self):
        transport = lambda model, prompt, budget, temperature: prompt
        evaluations, receipts, order, ok = run_experiment(self.tasks(), "test-model", transport, 19, 128, 0.0)
        self.assertTrue(ok)
        self.assertEqual(len(evaluations), 24)
        by_task = {}
        for row in evaluations:
            by_task.setdefault(row["task_id"], []).append(row)
        self.assertEqual(len(by_task), 12)
        for pair in by_task.values():
            self.assertEqual({row["arm"] for row in pair}, {"math", "words"})
            self.assertEqual(pair[0]["expected"], pair[1]["expected"])
        self.assertEqual(len(receipts), 24)
        self.assertTrue(verify_receipts(receipts))

    def test_receipt_tampering_is_rejected(self):
        transport = lambda model, prompt, budget, temperature: "response"
        _, receipts, _, _ = run_experiment(self.tasks()[:1], "test-model", transport, 1, 128, 0.0)
        receipts[0]["output_sha256"] = "0" * 64
        self.assertFalse(verify_receipts(receipts))

    def test_transport_failure_fails_closed_and_is_receipted(self):
        calls = {"n": 0}
        def transport(model, prompt, budget, temperature):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("offline")
            return "ok"
        evaluations, receipts, _, ok = run_experiment(self.tasks()[:2], "test-model", transport, 2, 128, 0.0)
        self.assertFalse(ok)
        self.assertEqual(len(evaluations), 1)
        self.assertEqual(len(receipts), 2)
        self.assertFalse(receipts[-1]["ok"])
        self.assertTrue(verify_receipts(receipts))

    def test_invalid_dataset_contract_rejected(self):
        bad = self.tasks()
        bad[0]["expected"] = {**EXPECTED, "Q": "3"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tasks.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in bad), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Q_must_be_integer"):
                load_tasks(path)


if __name__ == "__main__":
    unittest.main()
