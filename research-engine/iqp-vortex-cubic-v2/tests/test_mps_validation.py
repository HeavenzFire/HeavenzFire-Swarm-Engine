import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from mps_validation import compare_to_exact, exact_statevector, mps_statevector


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

    def test_invalid_order_is_rejected(self):
        with self.assertRaises(ValueError):
            mps_statevector(3, self.fixture_gates(3), chi=4, logical_order=[0, 0, 2])

    def test_exact_statevector_is_normalized(self):
        state = exact_statevector(5, self.fixture_gates(5))
        self.assertAlmostEqual(float(np.linalg.norm(state)), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()
