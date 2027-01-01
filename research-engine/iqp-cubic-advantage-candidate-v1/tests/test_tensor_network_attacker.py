import itertools
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tensor_network_attacker as tn


class TensorNetworkAttackerTests(unittest.TestCase):
    def test_complete_primal_graph_k50_needs_slicing_under_32_gib(self):
        graph = {v: set(range(50)) - {v} for v in range(50)}
        plan = tn.make_plan(graph, 32 * 1024**3)
        self.assertEqual(plan["estimated_treewidth_after_slicing"], 30)
        self.assertEqual(len(plan["sliced_variables"]), 19)
        self.assertLessEqual(plan["estimated_peak_intermediate_bytes"], 32 * 1024**3)
        self.assertFalse(plan["runtime_measured"])

    def test_exact_binary_factor_contraction(self):
        factors = [
            tn.BinaryFactor((0, 1), (1, 2, 3, 4)),
            tn.BinaryFactor((1,), (5, 6)),
        ]
        self.assertEqual(tn.contract_binary_factors(factors, (0, 1)), 57 + 0j)

    def test_slicing_preserves_exact_contraction(self):
        factors = [
            tn.BinaryFactor((0, 1), (1, 2, 3, 4)),
            tn.BinaryFactor((1,), (5, 6)),
        ]
        self.assertEqual(tn.contract_binary_factors(factors, (0,), (1,)), 57 + 0j)

    def test_xeb_tvd_fidelity_and_anticoncentration_fixture(self):
        scores = tn.score_distribution([0.75, 0.25], [0, 0, 1, 0])
        self.assertAlmostEqual(scores["linear_xeb"], 0.25)
        self.assertAlmostEqual(scores["tvd_plugin_descriptive"], 0.0)
        self.assertAlmostEqual(scores["distribution_fidelity_squared_bhattacharyya"], 1.0)
        self.assertAlmostEqual(scores["anticoncentration_collision_moment_a2"], 1.25)
        self.assertFalse(scores["tvd_is_advantage_gate"])

    def test_score_rejects_non_normalized_oracle(self):
        with self.assertRaises(ValueError):
            tn.score_distribution([0.8, 0.3], [0])

    def test_contract_validator_accepts_k26_witness_and_hypergraph_density(self):
        triples = [list(t) for t in itertools.combinations(range(30), 3)]
        instance = {"schema": tn.SCHEMA, "n": 30, "triples": triples}
        result = tn.validate_instance(instance)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["cubic_density"], 1.0)
        self.assertTrue(result["k26_witness"])
        self.assertEqual(result["treewidth_lower_bound"], 25)
        self.assertEqual(result["treewidth_exact"], 29)

    def test_non_integer_n_fails_closed(self):
        result = tn.validate_instance({"schema": tn.SCHEMA, "n": "30", "triples": []})
        self.assertFalse(result["valid"])
        self.assertIn("n must be one of 30, 40, 50", result["errors"])

    def test_duplicate_cubic_terms_fail(self):
        instance = {"schema": tn.SCHEMA, "n": 30, "triples": [[0, 1, 2], [0, 1, 2]]}
        result = tn.validate_instance(instance)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate" in error for error in result["errors"]))

    def test_missing_k26_witness_abstains_via_invalid_input(self):
        triples = [list(t) for t in itertools.combinations(range(3), 3)]
        result = tn.validate_instance({"schema": tn.SCHEMA, "n": 30, "triples": triples})
        self.assertFalse(result["valid"])
        self.assertTrue(any("K26" in error for error in result["errors"]))

    def test_receipt_never_promotes_unrun_attacker(self):
        receipt = tn.not_run_receipt()
        self.assertEqual(receipt["verdict"], "ABSTAIN")
        self.assertEqual(receipt["execution_status"], "NOT RUN")
        self.assertEqual(receipt["mps_arm_status"], "NOT RUN")
        self.assertEqual(receipt["resource_ledger"]["attempts"], [])
        self.assertIs(receipt["resource_ledger"]["budget_transfer"], False)


if __name__ == "__main__":
    unittest.main()
