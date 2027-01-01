import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

core = load("build1_mps_core", ROOT / "classical-attackers" / "mps-core.py")
adapter = load("spin_monomial_adapter", ROOT / "classical-attackers" / "spin-monomial-adapter.py")
gen = load("iqp_vortex_generator", ROOT / "vortex-generator.py")
circuit = load("iqp_circuit", ROOT / "iqp-circuit.py")


class Build1MPSCoreTests(unittest.TestCase):
    def test_monomial_exact_statevector_matches_spin_exact_probabilities(self):
        for n in (4, 6):
            contract = gen.build_contract(n)
            gates = adapter.monomial_gates(contract)
            state = core.exact_statevector(n, gates)
            actual = state.real * state.real + state.imag * state.imag
            expected = circuit.exact_probabilities(contract)
            self.assertTrue(core.np.allclose(actual, expected, rtol=0.0, atol=2e-13))

    def test_full_bond_mps_matches_exact_monomial_statevector(self):
        for n in (4, 6, 8):
            gates = adapter.monomial_gates(gen.build_contract(n))
            exact = core.exact_statevector(n, gates)
            approx, metrics = core.mps_statevector(
                n, gates, chi=1 << (n // 2), return_metrics=True
            )
            self.assertGreaterEqual(float(abs(core.np.vdot(exact, approx)) ** 2), 1.0 - 1e-10)
            self.assertLessEqual(float(core.np.max(core.np.abs(exact - approx))), 1e-10)
            self.assertAlmostEqual(metrics["norm_before_normalization"], 1.0, places=10)

    def test_forced_truncation_is_detected_before_final_normalization(self):
        gates = [
            ((0, 1), 0.73), ((0, 2), -1.13), ((1, 3), 0.91),
            ((2, 4), -0.67), ((0, 4), 1.21), ((1, 4), 0.49),
            ((0, 3), -0.88), ((2, 3), 1.37)
        ]
        _, metrics = core.mps_statevector(5, gates, chi=1, return_metrics=True)
        self.assertGreater(metrics["truncation_count"], 0)
        self.assertGreater(metrics["raw_discarded_squared_weight_sum"], 0.0)
        self.assertGreater(metrics["pre_normalization_norm_deviation"], 1e-6)
        self.assertLessEqual(metrics["max_relative_discarded_weight"], 1.0 + 1e-12)

    def test_invalid_logical_order_is_rejected(self):
        with self.assertRaises(ValueError):
            core.mps_statevector(4, [((0, 3), 0.5)], chi=4, logical_order=[0, 0, 2, 3])


if __name__ == "__main__":
    unittest.main()
