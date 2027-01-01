import unittest

from analyze_mps_results import EXPECTED_CHI, EXPECTED_DENSITIES, EXPECTED_N, EXPECTED_ORDERINGS, EXPECTED_SEEDS, build_summary


def fixture_report():
    rows = []
    for seed_index, seed in enumerate(EXPECTED_SEEDS):
        for n in EXPECTED_N:
            for density_index, density in enumerate(EXPECTED_DENSITIES):
                digest = f"{seed_index + 1:064x}" if n == 8 and density_index == 0 else (
                    f"{(seed_index + 1) * 1000 + n * 10 + density_index:064x}"
                )
                for ordering_index, ordering in enumerate(EXPECTED_ORDERINGS):
                    for chi in EXPECTED_CHI:
                        rows.append({
                            "seed": seed, "circuit_sha256": digest,
                            "n": n, "cubic_density": density,
                            "ordering": ordering, "chi": chi,
                            "mps_seconds": 0.1, "exact_seconds": 0.01,
                            "raw_discarded_squared_weight_sum": 0.0,
                            "relative_discarded_weight_sum": 0.0,
                            "max_relative_discarded_weight": 0.0,
                            "norm_before_normalization": 1.0,
                            "pre_normalization_norm_deviation": 0.0,
                            "state_fidelity": 1.0, "linear_xeb": 0.0,
                            "mps_probability_sum": 1.0,
                            "truncation_count": 1, "swap_count": 0,
                        })
    return {"seeds": list(EXPECTED_SEEDS), "results": rows}


class MPSArtifactAnalysisTests(unittest.TestCase):
    def test_valid_complete_grid_is_stratified_by_seed(self):
        summary = build_summary(fixture_report())
        self.assertEqual(summary["validation"], "PASS")
        self.assertEqual(summary["measurement_count"], 324)
        self.assertEqual(summary["unique_circuit_count"], 36)
        self.assertEqual(len(summary["per_seed_arm"]), 324)
        self.assertEqual(len(summary["across_seed_descriptive"]), 108)
        self.assertEqual(
            [summary["per_seed"][seed]["measurements"] for seed in EXPECTED_SEEDS],
            [108, 108, 108],
        )
        self.assertIn("not independent hardware", summary["interpretation"])

    def test_missing_grid_cell_is_rejected(self):
        report = fixture_report()
        report["results"].pop()
        with self.assertRaisesRegex(ValueError, "missing"):
            build_summary(report)

    def test_duplicate_grid_cell_is_rejected(self):
        report = fixture_report()
        report["results"][-1] = dict(report["results"][0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build_summary(report)

    def test_inconsistent_hash_across_arms_is_rejected(self):
        report = fixture_report()
        report["results"][0]["circuit_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "circuit hash changed"):
            build_summary(report)

    def test_nonfinite_metric_is_rejected(self):
        report = fixture_report()
        report["results"][0]["linear_xeb"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite"):
            build_summary(report)

    def test_bad_probability_normalization_is_rejected(self):
        report = fixture_report()
        report["results"][0]["mps_probability_sum"] = 0.5
        with self.assertRaisesRegex(ValueError, "not normalized"):
            build_summary(report)

    def test_missing_seed_namespace_is_rejected(self):
        report = fixture_report()
        report["seeds"] = list(EXPECTED_SEEDS[:2])
        with self.assertRaisesRegex(ValueError, "seed namespaces"):
            build_summary(report)


if __name__ == "__main__":
    unittest.main()
