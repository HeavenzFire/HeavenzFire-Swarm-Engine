import copy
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


class KnownSmallDistributionTests(unittest.TestCase):
    def test_zero_phase_iqp_is_identity_distribution(self):
        contract = copy.deepcopy(gen.build_contract(6))
        for item in contract["one_body_phase_k"]:
            item["phase_k"] = 0
        for item in contract["two_body_phase_k"]:
            item["phase_k"] = 0
        probabilities = circuit.exact_probabilities(contract)
        self.assertAlmostEqual(float(probabilities[0]), 1.0, delta=1e-14)
        self.assertLess(float(probabilities[1:].max()), 1e-14)

    def test_exact_reference_refuses_n30_before_allocation(self):
        contract = gen.build_contract(30)
        with self.assertRaises(circuit.ExactReferenceLimitError):
            circuit.exact_probabilities(contract)

    def test_malformed_coefficient_tables_are_rejected(self):
        contract = copy.deepcopy(gen.build_contract(4))
        contract["one_body_phase_k"][0]["phase_k"] = 9
        with self.assertRaises(ValueError):
            circuit.exact_probabilities(contract)

    def test_missing_two_body_term_is_rejected(self):
        contract = copy.deepcopy(gen.build_contract(4))
        contract["two_body_phase_k"].pop()
        with self.assertRaises(ValueError):
            circuit.exact_probabilities(contract)


if __name__ == "__main__":
    unittest.main()
