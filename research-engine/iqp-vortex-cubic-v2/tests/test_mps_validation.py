import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from mps_validation import compare_to_exact, exact_statevector, mps_statevector
from benchmark_mps import make_circuit, make_terms


class GateByGateMPSTests(unittest.TestCase):
    def fixture_gates(self, n):
        gates = [((0, 1), 0.37), ((0, 1, 2), -0.61)]
        if n >= 4:
            gates.append(((1, 3), 0.23))
        if n >= 5:
            gates.append(((0, 2, 4), 0.41))
        if n >= 6:
            gates.append(((1, 4, 5), -0.29))
        if n >= 8:
            gates.append(((0, 4, 7), 0.19))
        return gates

    def test_full_bond_matches_exact_for_small_systems(self):
        for n in (3, 4, 5, 6, 8):
            with self.subTest(n=n):
                chi = 1 << (n // 2)
                metrics = compare_to_exact(n, self.fixture_gates(n), chi)
                self.assertGreaterEqual(metrics["state_fidelity"], 1.0 - 1e-10)
                self.assertLessEqual(metrics["max_abs_amplitude_error"], 1e-10)

    def test_reverse_order_matches_exact(self):
        n = 8
        metrics = compare_to_exact(
            n, self.fixture_gates(n), chi=1 << (n // 2),
            logical_order=list(reversed(range(n))),
        )
        self.assertGreaterEqual(metrics["state_fidelity"], 1.0 - 1e-10)
        self.assertLessEqual(metrics["max_abs_amplitude_error"], 1e-10)

    def test_swap_routing_is_exercised(self):
        gates = [((0, 3, 7), 0.43), ((1, 5), -0.27)]
        _, metrics = mps_statevector(8, gates, chi=16, return_metrics=True)
        self.assertGreater(metrics["swap_count"], 0)
        self.assertGreaterEqual(metrics["max_bond"], 1)

    def test_truncated_mps_is_finite_and_normalized(self):
        state = mps_statevector(8, self.fixture_gates(8), chi=2)
        self.assertTrue(np.all(np.isfinite(state)))
        self.assertAlmostEqual(float(np.linalg.norm(state)), 1.0, places=12)

    def test_scipy_svd_fallback_is_recorded(self):
        import mps_validation
        gates = [((0, 3, 7), 0.43), ((1, 5), -0.27)]
        with patch.object(mps_validation.np.linalg, "svd",
                          side_effect=np.linalg.LinAlgError("forced test fallback")):
            _, metrics = mps_statevector(8, gates, chi=8, return_metrics=True)
        self.assertGreater(metrics["svd_fallback_count"], 0)
        self.assertEqual(metrics["svd_backend"], "scipy_gesvd_fallback")

    def test_invalid_order_is_rejected(self):
        with self.assertRaises(ValueError):
            mps_statevector(3, self.fixture_gates(3), chi=4, logical_order=[0, 0, 2])

    def test_exact_statevector_is_normalized(self):
        state = exact_statevector(5, self.fixture_gates(5))
        self.assertAlmostEqual(float(np.linalg.norm(state)), 1.0, places=12)

    def test_randomized_full_bond_crosschecks(self):
        import itertools
        import random
        for n in range(3, 9):
            supports = list(itertools.combinations(range(n), 2))
            supports += list(itertools.combinations(range(n), 3))
            for seed in range(4):
                rng = random.Random(10000 * n + seed)
                chosen = rng.sample(supports, min(12, len(supports)))
                gates = [(support, rng.uniform(-3.0, 3.0)) for support in chosen]
                rng.shuffle(gates)
                with self.subTest(n=n, seed=seed):
                    metrics = compare_to_exact(n, gates, chi=1 << (n // 2))
                    self.assertGreaterEqual(metrics["state_fidelity"], 1.0 - 1e-10)
                    self.assertLessEqual(metrics["max_abs_amplitude_error"], 1e-10)
                    self.assertAlmostEqual(metrics["norm_before_normalization"], 1.0, places=10)

    def test_exact_and_mps_use_spin_product_phase(self):
        gates = [((0, 1), 2 * np.pi / 9)]
        exact = exact_statevector(2, gates)
        approx = mps_statevector(2, gates, chi=4)
        self.assertLessEqual(float(np.max(np.abs(exact - approx))), 1e-10)

    def test_circuit_generator_uses_discrete_spin_phase_contract(self):
        terms, contract, digest = make_circuit(8, 0.1, "contract-test")
        self.assertEqual(contract["family"], "iqp_cubic")
        self.assertEqual(contract["phase_encoding"], "theta=2*pi*phase_k/9; phase_k in {0,...,8}")
        self.assertEqual(len(digest), 64)
        self.assertEqual(len([t for t in terms if len(t[0]) == 1]), 8)
        self.assertTrue(all(
            np.isclose(theta / (2 * np.pi / 9), round(theta / (2 * np.pi / 9)))
            for _, theta in terms
        ))

    def test_circuit_generator_is_repeatable_and_seed_separated(self):
        a = make_circuit(8, 0.1, "seed-a")
        b = make_circuit(8, 0.1, "seed-a")
        c = make_circuit(8, 0.1, "seed-b")
        self.assertEqual(a[1], b[1])
        self.assertEqual(a[2], b[2])
        self.assertNotEqual(a[2], c[2])

    def test_benchmark_seed_streams_are_deterministic_and_distinct(self):
        first = make_terms(8, 1 / 3, "replication-a")
        repeated = make_terms(8, 1 / 3, "replication-a")
        independent = make_terms(8, 1 / 3, "replication-b")
        self.assertEqual(first, repeated)
        self.assertNotEqual(first, independent)

    def test_truncation_diagnostics_are_finite_and_bounded_per_step(self):
        _, metrics = mps_statevector(
            8, [((0, 3, 7), 0.43), ((1, 5), -0.27)], chi=2,
            return_metrics=True,
        )
        self.assertGreater(metrics["truncation_count"], 0)
        self.assertGreaterEqual(metrics["raw_discarded_squared_weight_sum"], 0.0)
        self.assertGreaterEqual(metrics["relative_discarded_weight_sum"], 0.0)
        self.assertGreaterEqual(metrics["max_relative_discarded_weight"], 0.0)
        self.assertLessEqual(metrics["max_relative_discarded_weight"], 1.0 + 1e-12)
        self.assertTrue(np.isfinite(metrics["norm_before_normalization"]))
        self.assertTrue(np.isfinite(metrics["pre_normalization_norm_deviation"]))


    def test_deliberately_lossy_fixture_exposes_pre_normalization_norm_drift(self):
        gates = [
            ((0, 1, 2), 1.137),
            ((0, 1, 3), -0.913),
            ((0, 2, 4), 0.771),
            ((1, 3, 5), -1.219),
        ]
        _, metrics = mps_statevector(6, gates, chi=1, return_metrics=True)
        self.assertGreater(metrics["truncation_count"], 0)
        self.assertGreater(metrics["raw_discarded_squared_weight_sum"], 1e-8)
        self.assertLess(metrics["norm_before_normalization"], 1.0 - 1e-8)
        self.assertGreater(metrics["pre_normalization_norm_deviation"], 1e-8)



if __name__ == "__main__":
    unittest.main()
