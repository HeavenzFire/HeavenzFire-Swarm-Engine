import json
import tempfile
import unittest
from pathlib import Path
from experiments.math_corpus import load_corpus, measure, whitespace_tokens

class MathCorpusTests(unittest.TestCase):
    def test_exactly_100_unique_pairs(self):
        rows = load_corpus()
        self.assertEqual(len(rows), 100)
        self.assertEqual(len({r["id"] for r in rows}), 100)
        self.assertTrue(all(r["prose"] and r["math"] for r in rows))

    def test_all_ten_task_families_have_ten_pairs(self):
        rows = load_corpus()
        counts = {}
        for row in rows:
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
        self.assertEqual(len(counts), 10)
        self.assertEqual(set(counts.values()), {10})

    def test_whitespace_tokenizer_is_explicit_and_deterministic(self):
        self.assertEqual(whitespace_tokens("a + b"), 3)
        self.assertEqual(whitespace_tokens("a+b"), 1)
        self.assertEqual(whitespace_tokens("  a\tb  "), 2)

    def test_receipts_cover_every_pair_and_reconcile(self):
        rows = load_corpus()
        receipts, summary = measure(rows)
        self.assertEqual(len(receipts), 100)
        self.assertEqual(summary["prose_tokens"], sum(r["prose_tokens"] for r in receipts))
        self.assertEqual(summary["math_tokens"], sum(r["math_tokens"] for r in receipts))
        self.assertEqual(summary["delta_math_minus_prose"],
                         summary["math_tokens"] - summary["prose_tokens"])
        self.assertTrue(all(r["status"] == "measured_not_model_inference" for r in receipts))
        self.assertEqual(summary["paid_usd"], 0)
        self.assertFalse(summary["model_inference"])

    def test_rejects_wrong_count_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.jsonl"
            p.write_text(json.dumps({"id":"x","kind":"k","prose":"p","math":"m","answer":"0"}) + "\n")
            with self.assertRaises(ValueError):
                load_corpus(p)

if __name__ == "__main__":
    unittest.main()
