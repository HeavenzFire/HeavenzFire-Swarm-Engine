import importlib.util
import pathlib
import unittest

MODULE = pathlib.Path(__file__).resolve().parents[1] / "tools" / "math_ab_harness.py"
SPEC = importlib.util.spec_from_file_location("math_ab_harness", MODULE)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)


class MathABHarnessTests(unittest.TestCase):
    def test_blank_and_whitespace(self):
        self.assertEqual(HARNESS.classify("  \n"), "blank")

    def test_refusal_precedes_short_partial(self):
        self.assertEqual(HARNESS.classify("I cannot help with that request."), "refusal")

    def test_structured_substantive_output(self):
        self.assertEqual(HARNESS.classify('{"answer": 42, "proof": "x=x"}'), "structured")
        self.assertEqual(HARNESS.classify("The result follows from the stated assumptions."), "structured")

    def test_short_and_explicitly_truncated_are_partial(self):
        self.assertEqual(HARNESS.classify("42"), "partial")
        self.assertEqual(HARNESS.classify("A complete-looking prefix followed by ..."), "partial")

    def test_missing_expected_marker_is_partial(self):
        self.assertEqual(HARNESS.classify("The answer is forty two, with explanation.", ["42"]), "partial")

    def test_paired_rates_and_hash_only_receipts(self):
        rows = [
            {"task_id": "t1", "task": "Compute 6*7",
             "prose_response": "The answer is 42 because six groups of seven total forty-two.",
             "math_response": "42"},
            {"task_id": "t2", "task": "Solve x=2",
             "prose_response": "I cannot help with that.",
             "math_response": '{"x": 2, "proof": "2=2"}'},
        ]
        result = HARNESS.evaluate(rows)
        response_rows = [r for r in result if r["record_type"] == "response"]
        summaries = {r["arm"]: r for r in result if r["record_type"] == "summary"}
        self.assertEqual(len(response_rows), 4)
        self.assertEqual(summaries["prose"]["counts"]["structured"], 1)
        self.assertEqual(summaries["prose"]["counts"]["refusal"], 1)
        self.assertEqual(summaries["math"]["counts"]["partial"], 1)
        self.assertEqual(summaries["math"]["counts"]["structured"], 1)
        self.assertNotIn("response", response_rows[0])
        self.assertEqual(summaries["math"]["rates"]["structured"], 0.5)

    def test_invalid_expected_contains_rejected(self):
        with self.assertRaises(ValueError):
            HARNESS.evaluate([{"task_id": "t", "task": "q", "expected_contains": "not-array"}])


if __name__ == "__main__":
    unittest.main()
