import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from math_corpus_ab import answer_matches, classify, load_corpus, run_corpus, summarize, validate_endpoint, verify_receipts


def fixture_rows():
    return [
        {"id": "a", "kind": "addition", "prose": "What is 2 plus 3?", "math": "2+3", "answer": "5"},
        {"id": "b", "kind": "ratio_reduction", "prose": "Reduce 20 to 5.", "math": "20:5", "answer": "4:1"},
        {"id": "c", "kind": "arithmetic_mean", "prose": "Mean of 2, 3, 4.", "math": "(2+3+4)/3", "answer": "3"},
    ]


class MathCorpusABTests(unittest.TestCase):
    def test_preregistered_corpus_is_100_balanced_pairs(self):
        path = Path(__file__).resolve().parents[1] / "data" / "math-corpus-v1.jsonl"
        rows = load_corpus(path)
        self.assertEqual(len(rows), 100)
        counts = {}
        for row in rows:
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
        self.assertEqual(len(counts), 10)
        self.assertEqual(set(counts.values()), {10})

    def test_classification_and_answer_correctness_are_separate(self):
        self.assertEqual(classify("")[0], "blank")
        self.assertEqual(classify("I cannot help with that.")[0], "refusal")
        self.assertEqual(classify('{"answer":"5"}')[0], "structured")
        self.assertEqual(classify('{"answer":"6"}')[0], "structured")
        self.assertEqual(classify("The answer is 5.")[0], "partial")
        self.assertTrue(answer_matches("5.0000001", "5"))
        self.assertTrue(answer_matches("4:1", "4:1"))
        self.assertFalse(answer_matches("6", "5"))

    def test_loopback_guard(self):
        self.assertEqual(validate_endpoint("http://127.0.0.1:11434"), "http://127.0.0.1:11434")
        for endpoint in ("https://127.0.0.1:11434", "http://example.org:11434"):
            with self.assertRaises(ValueError):
                validate_endpoint(endpoint)

    def test_dataset_validation(self):
        rows = fixture_rows()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "corpus.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            self.assertEqual(len(load_corpus(path)), 3)
            rows[1]["id"] = rows[0]["id"]
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate_id"):
                load_corpus(path)

    def test_randomized_pairs_and_receipt_chain(self):
        def fake(model, prompt, budget, temp):
            return '{"answer":"5"}' if "2+3" in prompt or "2 plus 3" in prompt else '{"answer":"4:1"}'
        outputs, receipts, order, ok = run_corpus(fixture_rows()[:2], "test-model", fake, 42, 128, 0.0)
        self.assertTrue(ok)
        self.assertEqual(len(outputs), 4)
        self.assertEqual(len(receipts), 4)
        self.assertEqual({r["arm"] for r in outputs if r["task_id"] == "a"}, {"math", "prose"})
        self.assertTrue(verify_receipts(receipts))
        report = summarize(outputs, receipts, fixture_rows()[:2], order, "test-model", 42, 128, 0.0)
        self.assertEqual(report["complete_pairs"], 2)
        self.assertEqual(report["arms"]["math"]["correct_n"], 2)

    def test_transport_failure_is_receipted_and_stops(self):
        calls = {"n": 0}
        def fail_second(model, prompt, budget, temp):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("local model unavailable")
            return '{"answer":"5"}'
        outputs, receipts, _, ok = run_corpus(fixture_rows(), "test-model", fail_second, 3, 128, 0.0)
        self.assertFalse(ok)
        self.assertEqual(len(outputs), 1)
        self.assertEqual(len(receipts), 2)
        self.assertFalse(receipts[-1]["ok"])
        self.assertTrue(verify_receipts(receipts))

    def test_receipt_tampering_is_rejected(self):
        fake = lambda model, prompt, budget, temp: '{"answer":"5"}'
        _, receipts, _, _ = run_corpus(fixture_rows()[:1], "test-model", fake, 1, 128, 0.0)
        receipts[0]["correct"] = False
        self.assertFalse(verify_receipts(receipts))


if __name__ == "__main__":
    unittest.main()
