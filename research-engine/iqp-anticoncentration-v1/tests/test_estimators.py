import json
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import estimators


class ExactEstimatorTests(unittest.TestCase):
    def test_uniform_exact_distribution_is_one(self):
        result = estimators.exact_anticoncentration([0.25] * 4)
        self.assertEqual(result.n_qubits, 2)
        self.assertAlmostEqual(result.value, 1.0, places=14)

    def test_known_distribution_exact_value(self):
        result = estimators.exact_anticoncentration([0.4, 0.3, 0.2, 0.1])
        self.assertAlmostEqual(result.value, 1.2, places=14)
        self.assertEqual(result.ci95_low, result.value)
        self.assertEqual(result.ci95_high, result.value)

    def test_rejects_non_power_of_two_length(self):
        with self.assertRaises(estimators.InputError):
            estimators.exact_anticoncentration([0.5, 0.25, 0.25])

    def test_rejects_non_normalized_distribution(self):
        with self.assertRaises(estimators.InputError):
            estimators.exact_anticoncentration([0.2, 0.2, 0.2, 0.2])

    def test_rejects_negative_or_nonfinite_probability(self):
        for values in ([0.5, 0.5, -0.0 - 0.1, 0.1], [float("nan"), 0.0]):
            with self.subTest(values=values), self.assertRaises(estimators.InputError):
                estimators.exact_anticoncentration(values)

    def test_n20_exact_uniform_calibration(self):
        result = estimators.exact_anticoncentration([1.0 / (1 << 20)] * (1 << 20))
        self.assertEqual(result.n_qubits, 20)
        self.assertAlmostEqual(result.value, 1.0, places=12)


class CollisionEstimatorTests(unittest.TestCase):
    def test_all_identical_samples_have_maximal_collision_statistic(self):
        result = estimators.collision_anticoncentration(2, ["00"] * 8, iid_attested=True)
        self.assertEqual(result.value, 4.0)
        self.assertEqual(result.sample_count, 8)
        self.assertIsNone(result.ci95_low)
        self.assertEqual(result.method, "iid_unordered_collision_pairs")

    def test_collision_estimator_uses_unordered_equal_pairs(self):
        # Four samples, two equal-output pairs: A2_hat = 4 * 2 / 6.
        result = estimators.collision_anticoncentration(2, ["00", "00", "01", "01"], iid_attested=True)
        self.assertAlmostEqual(result.value, 4.0 / 3.0, places=14)

    def test_collision_estimator_counts_multiplicity_not_unique_strings(self):
        result = estimators.collision_anticoncentration(2, ["00", "00", "00", "01"], iid_attested=True)
        # C(3,2)=3 collisions among C(4,2)=6 pairs.
        self.assertAlmostEqual(result.value, 2.0, places=14)

    def test_collision_estimator_rejects_invalid_samples(self):
        for samples in ([], ["0"], ["000"], ["0x", "00"], ["0", "1"]):
            with self.subTest(samples=samples), self.assertRaises(estimators.InputError):
                estimators.collision_anticoncentration(2, samples, iid_attested=True)

    def test_collision_estimator_requires_iid_attestation(self):
        with self.assertRaises(estimators.InputError):
            estimators.collision_anticoncentration(2, ["00", "01"])

    def test_collision_estimator_rejects_invalid_n(self):
        with self.assertRaises(estimators.InputError):
            estimators.collision_anticoncentration(0, ["", ""], iid_attested=True)


class SampleEstimatorTests(unittest.TestCase):
    def test_sample_estimator_is_deterministic_for_seed(self):
        values = [1.0 / 8] * 1000
        a = estimators.sampled_anticoncentration(3, values, seed=17)
        b = estimators.sampled_anticoncentration(3, values, seed=17)
        self.assertEqual(a.to_dict(), b.to_dict())
        self.assertAlmostEqual(a.value, 1.0, places=14)

    def test_scaling_sample_inputs_n30_n40_n50(self):
        for n in (30, 40, 50):
            # Uniform output oracle: each observed string has p(x)=2^-n.
            values = [1.0 / (1 << n)] * 2048
            with self.subTest(n=n):
                result = estimators.sampled_anticoncentration(n, values, seed=n)
                self.assertAlmostEqual(result.value, 1.0, places=12)
                self.assertLessEqual(result.ci95_low, 1.0)
                self.assertGreaterEqual(result.ci95_high, 1.0)

    def test_rejects_missing_or_invalid_sample_probabilities(self):
        with self.assertRaises(estimators.InputError):
            estimators.sampled_anticoncentration(30, [])
        with self.assertRaises(estimators.InputError):
            estimators.sampled_anticoncentration(30, [0.0, 0.1])
        with self.assertRaises(estimators.InputError):
            estimators.sampled_anticoncentration(30, [float("inf")])

    def test_rejects_invalid_bootstrap_count(self):
        with self.assertRaises(estimators.InputError):
            estimators.sampled_anticoncentration(4, [1/16], bootstrap_replicates=10)


class DefinitionAndReceiptTests(unittest.TestCase):
    def test_a_metric_is_not_fabricated(self):
        with self.assertRaises(estimators.DefinitionUnavailable):
            estimators.estimate_a_1_10([0.5, 0.5])

    def test_missing_receipt_is_not_run(self):
        self.assertEqual(estimators.evaluate_receipt(None)["verdict"], "NOT RUN")

    def test_incomplete_receipt_abstains(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30,
            "graph": {},
            "metrics": {},
            "mps_chi4096": {}
        })
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertGreaterEqual(len(result["blockers"]), 6)

    def test_wrong_schema_fails(self):
        self.assertEqual(estimators.evaluate_receipt({"schema": "wrong"})["verdict"], "FAIL")

    def test_measured_targets_do_not_pass_without_provenance(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30,
            "graph": {"treewidth_lower_bound": 25, "cubic_density": 0.25, "nested_cubic": False},
            "metrics": {
                "anticoncentration": {"measured": True, "value": 2.0},
                "a_1_10": {"measured": True, "value": 0.498},
                "a_1_10_definition_sha256": "a" * 64
            },
            "mps_chi4096": {"measured": True, "chi": 4096, "receipt_sha256": "b" * 64}
        })
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("verifier identity" in x.lower() for x in result["blockers"]))

    def test_anticoncentration_target_has_no_invented_tolerance(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30,
            "graph": {"treewidth_lower_bound": 25, "cubic_density": 0.25, "nested_cubic": False},
            "metrics": {
                "anticoncentration": {"measured": True, "value": 3.5, "sample_count": 10000},
                "iid_provenance_sha256": "c" * 64
            },
            "mps_screening": {}
        })
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertEqual(result["failures"], [])
        self.assertTrue(any("acceptance interval" in x for x in result["blockers"]))
        self.assertTrue(any("a_{1/10}" in x for x in result["blockers"]))
        self.assertTrue(any("delta=0.15" in x for x in result["blockers"]))

    def test_receipt_rejects_nonfinite_metrics_and_malformed_hashes(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30,
            "graph": {"treewidth_lower_bound": 25, "cubic_density": float("nan"), "nested_cubic": False},
            "metrics": {
                "anticoncentration": {"measured": True, "value": float("nan"), "sample_count": 100},
                "iid_provenance_sha256": "not-a-hash"
            },
            "mps_screening": {
                "measured": True, "chi_max": 4096, "receipt_sha256": "bad",
                "budget_equivalence_verified": True, "complete_sweep": True,
                "target_quality_definition_sha256": "bad", "reached_target_quality": False
            },
            "independent_verifier_sha256": "bad"
        })
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("density" in x for x in result["blockers"]))
        self.assertTrue(any("numeric result" in x for x in result["blockers"]))
        self.assertTrue(any("IID sample-provenance" in x for x in result["blockers"]))
        self.assertTrue(any("screening ceiling" in x for x in result["blockers"]))
        self.assertTrue(any("target-quality definition" in x for x in result["blockers"]))
        self.assertTrue(any("verifier identity" in x for x in result["blockers"]))

    def test_mps_at_or_below_chi4096_reaching_target_quality_fails_screen(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30,
            "graph": {"treewidth_lower_bound": 25, "cubic_density": 0.25, "nested_cubic": False},
            "metrics": {},
            "mps_screening": {
                "measured": True, "chi_max": 4096, "receipt_sha256": "d" * 64,
                "budget_equivalence_verified": True, "complete_sweep": True,
                "target_quality_definition_sha256": "e" * 64,
                "reached_target_quality": True
            }
        })
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(any("MPS reached" in x for x in result["failures"]))

    def test_definition_audit_receipt_keeps_a_delta_and_a2_gates_separate(self):
        receipt = json.loads((ROOT / "definition-audit-receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["overall_verdict"], "ABSTAIN")
        self.assertEqual(receipt["gates"]["a_1_10"]["verdict"], "ABSTAIN")
        self.assertEqual(receipt["gates"]["delta"]["verdict"], "ABSTAIN")
        self.assertEqual(receipt["gates"]["anticoncentration_A2"]["measurement_status"], "NOT RUN")
        self.assertEqual(receipt["gates"]["anticoncentration_A2"]["target_acceptance_verdict"], "ABSTAIN")
        self.assertTrue(receipt["gates"]["anticoncentration_A2"]["separate_from_a_and_delta"])

    def test_verdict_exposes_separate_gate_statuses_when_no_measurement_exists(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30, "graph": {}, "metrics": {}, "mps_screening": {}
        })
        self.assertEqual(result["gate_verdicts"]["a_1_10"], "ABSTAIN")
        self.assertEqual(result["gate_verdicts"]["delta"], "ABSTAIN")
        self.assertEqual(result["gate_verdicts"]["anticoncentration_A2_measurement"], "NOT RUN")
        self.assertEqual(result["gate_verdicts"]["anticoncentration_A2_target_acceptance"], "ABSTAIN")

    def test_a2_record_does_not_promote_a_or_delta_or_target_acceptance(self):
        result = estimators.evaluate_receipt({
            "schema": "heavenzfire.iqp.anticoncentration-receipt.v1",
            "n": 30, "graph": {},
            "metrics": {
                "anticoncentration": {"measured": True, "value": 2.0, "sample_count": 1000},
                "iid_provenance_sha256": "a" * 64
            },
            "mps_screening": {}
        })
        self.assertEqual(result["gate_verdicts"]["anticoncentration_A2_measurement"], "RECORDED_UNVERIFIED")
        self.assertEqual(result["gate_verdicts"]["anticoncentration_A2_target_acceptance"], "ABSTAIN")
        self.assertEqual(result["gate_verdicts"]["a_1_10"], "ABSTAIN")
        self.assertEqual(result["gate_verdicts"]["delta"], "ABSTAIN")

    def test_candidate_contract_uses_unordered_pair_count_not_pairs_of_pairs(self):
        candidate = (ROOT.parent / "iqp-cubic-advantage-candidate-v1" / "CONTRACT.md").read_text(encoding="utf-8")
        self.assertIn("K = sum_x C(N_x,2)", candidate)
        self.assertIn("A2_hat = 2^n * 2K / (N(N-1))", candidate)
        self.assertNotIn("C(N_collisions,2)", candidate)

    def test_contract_explicitly_marks_unknown_formula(self):
        contract = json.loads((ROOT / "contract.json").read_text(encoding="utf-8"))
        self.assertIsNone(contract["a_1_10_definition"])
        self.assertEqual(contract["a_1_10_status"], "BLOCKED_DEFINITION_REQUIRED")
        self.assertIsNone(contract["delta_definition"])
        self.assertEqual(contract["delta_status"], "BLOCKED_DEFINITION_REQUIRED")
        self.assertEqual(contract["gate_separation"]["a_1_10"], "ABSTAIN_DEFINITION_REQUIRED")
        self.assertEqual(contract["gate_separation"]["delta"], "ABSTAIN_DEFINITION_REQUIRED")
        self.assertEqual(contract["gate_separation"]["anticoncentration_A2_measurement"], "NOT_RUN")
        self.assertEqual(contract["primary_sizes"], [30, 40, 50])


if __name__ == "__main__":
    unittest.main()
