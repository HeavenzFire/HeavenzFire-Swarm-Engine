import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("iqp_circuit", ROOT / "iqp-circuit.py")
circuit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(circuit)
gen_spec = importlib.util.spec_from_file_location("iqp_vortex_generator", ROOT / "vortex-generator.py")
gen = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(gen)


class ProbabilityNormalizationTests(unittest.TestCase):
    def test_exact_probabilities_normalize_without_posthoc_rescaling(self):
        for n in (4, 6, 8, 10):
            probabilities = circuit.exact_probabilities(gen.build_contract(n))
            self.assertAlmostEqual(float(probabilities.sum()), 1.0, delta=2e-13)
            self.assertGreaterEqual(float(probabilities.min()), 0.0)
            self.assertLessEqual(float(probabilities.max()), 1.0)


if __name__ == "__main__":
    unittest.main()
