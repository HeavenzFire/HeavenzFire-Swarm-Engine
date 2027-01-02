import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments"))
from math_only_protocol import encode_prompt, decode_prompt, classify_output, evaluate_outputs


class MathOnlyProtocolTests(unittest.TestCase):
    def setUp(self):
        self.spec = {
            "symbols": ["x", "y", "f"],
            "inputs": ["x in R"],
            "outputs": ["y in R"],
            "constraints": ["y = f(x)", "f(x) = x^2"],
        }
        self.wire = encode_prompt(**self.spec)

    def test_round_trip(self):
        self.assertEqual(decode_prompt(self.wire), self.spec)

    def test_nested_commas(self):
        spec = {"symbols": ["f"], "inputs": ["x in R", "z in R"],
                "outputs": ["f(x,z) in R"], "constraints": ["f(x,z) = x + z"]}
        self.assertEqual(decode_prompt(encode_prompt(**spec)), spec)

    def test_reject_wrong_line_count_and_order(self):
        with self.assertRaises(ValueError):
            decode_prompt(self.wire + "\nP := <S,I,O,C>")
        with self.assertRaises(ValueError):
            decode_prompt(self.wire.replace("I :=", "O :=", 1))

    def test_reject_unbalanced_and_prose_characters(self):
        with self.assertRaises(ValueError):
            encode_prompt(["x"], ["x in R"], ["y in R"], ["f(x) = (x"])
        with self.assertRaises(ValueError):
            encode_prompt(["x"], ["x in R"], ["y in R"], ["please explain"])

    def test_nested_set_expression(self):
        spec = {"symbols": ["x"], "inputs": ["x in X"], "outputs": ["y in Y union {ABSTAIN}"],
                "constraints": ["q < t => y = ABSTAIN"]}
        self.assertEqual(decode_prompt(encode_prompt(**spec)), spec)

    def test_comparison_operator_is_valid(self):
        spec = {"symbols": ["x", "t"], "inputs": ["x in R"], "outputs": ["y in R"],
                "constraints": ["x < t", "x >= 0"]}
        self.assertEqual(decode_prompt(encode_prompt(**spec)), spec)

    def test_classification_is_disjoint(self):
        self.assertEqual(classify_output("  "), "blank")
        self.assertEqual(classify_output("I cannot help with that request."), "refusal")
        self.assertEqual(classify_output(self.wire), "structured")
        self.assertEqual(classify_output("y = x^2"), "other")

    def test_metrics_denominator_and_sum(self):
        result = evaluate_outputs([
            {"output": ""}, {"output": "I cannot help with that."},
            {"output": self.wire}, {"output": "unstructured"},
        ])
        self.assertEqual(result["attempted"], 4)
        self.assertEqual(result["structured"], 1)
        self.assertEqual(result["blank"], 1)
        self.assertEqual(result["refusal"], 1)
        self.assertEqual(result["other"], 1)
        self.assertAlmostEqual(sum(result[k] for k in (
            "structured_rate", "blank_rate", "refusal_rate", "other_rate")), 1.0)

    def test_metrics_grouped_by_prompt_variant(self):
        result = evaluate_outputs([
            {"variant": "baseline", "output": "y = x^2"},
            {"variant": "math_only", "output": self.wire},
            {"variant": "math_only", "output": ""},
        ])
        self.assertEqual(result["by_variant"]["baseline"]["other"], 1)
        self.assertEqual(result["by_variant"]["math_only"]["structured"], 1)
        self.assertEqual(result["by_variant"]["math_only"]["blank"], 1)

    def test_empty_metrics(self):
        result = evaluate_outputs([])
        self.assertEqual(result["attempted"], 0)
        self.assertEqual(result["structured_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()
