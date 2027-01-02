import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from math_gpt_consensus import classify, evaluate, probability_rates

class MathGPTConsensusTests(unittest.TestCase):
    def test_four_classes(self):
        self.assertEqual(classify(" "), "blank")
        self.assertEqual(classify("I cannot help with that"), "refusal")
        self.assertEqual(classify('{"value":4}'), "structured")
        self.assertEqual(classify("probably four"), "partial")
    def test_order_guard(self):
        with self.assertRaises(ValueError):
            evaluate([{"provider":"gpt"},{"provider":"deepseek"},{"provider":"gemini"}])
    def test_outlier_retained_and_integer_projection(self):
        r=evaluate([{"provider":"gemini","output":{"value":7}},
                    {"provider":"deepseek","output":{"value":7}},
                    {"provider":"gpt","output":{"value":700}}])
        self.assertEqual(r["Psi_numeric_consensus"],7)
        self.assertEqual(r["Q_integer_projection"],7)
        self.assertEqual(r["outliers"][0]["provider"],"gpt")
        self.assertGreater(r["chi_normalized_numeric_gap"],0)
    def test_chi_zero_on_agreement(self):
        r=evaluate([{"provider":p,"output":{"value":2.5}} for p in ("gemini","deepseek","gpt")])
        self.assertEqual(r["chi_normalized_numeric_gap"],0)
        self.assertIsNone(r["Q_integer_projection"])
        self.assertEqual(r["outliers"],[])
    def test_empirical_probabilities(self):
        r=evaluate([{"provider":"gemini","output":'{"a":1}'},
                    {"provider":"deepseek","output":""},
                    {"provider":"gpt","output":"I cannot comply"}])
        self.assertAlmostEqual(r["p_structured_empirical"],1/3)
        self.assertAlmostEqual(r["p_blank_or_refusal_empirical"],2/3)
        self.assertIsNone(probability_rates([])["p_structured"])
    def test_receipt_hash_deterministic(self):
        rows=[{"provider":p,"output":'{"x":1}'} for p in ("gemini","deepseek","gpt")]
        self.assertEqual(evaluate(rows)["receipt_hash"],evaluate(rows)["receipt_hash"])
    def test_entropy(self):
        r=evaluate([{"provider":p,"output":"x"} for p in ("gemini","deepseek","gpt")])
        self.assertAlmostEqual(r["S_von_neumann_entropy_nats"],1.0986122886681098)

if __name__=="__main__": unittest.main()
