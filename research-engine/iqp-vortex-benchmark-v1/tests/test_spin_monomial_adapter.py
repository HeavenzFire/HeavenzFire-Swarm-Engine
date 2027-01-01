import cmath
import importlib.util
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "spin_monomial_adapter", ROOT / "classical-attackers" / "spin-monomial-adapter.py"
)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
gen_spec = importlib.util.spec_from_file_location("iqp_vortex_generator", ROOT / "vortex-generator.py")
gen = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(gen)


def spin_phase(contract, z):
    n = contract["n"]
    signs = [1 - 2 * ((z >> (n - 1 - j)) & 1) for j in range(n)]
    one = sum(2 * math.pi * item["phase_k"] / 9 * signs[item["index"]]
              for item in contract["one_body_phase_k"])
    two = sum(2 * math.pi * item["phase_k"] / 9 *
              signs[item["edge"][0]] * signs[item["edge"][1]]
              for item in contract["two_body_phase_k"])
    return one + two


def monomial_phase(converted, z):
    n = converted["n"]
    total = 2 * math.pi * converted["global_phase_k"] / 9
    for term in converted["monomial_terms"]:
        product = 1
        for q in term["support"]:
            product *= (z >> (n - 1 - q)) & 1
        total += 2 * math.pi * term["phase_k"] / 9 * product
    return total


class SpinToMonomialAdapterTests(unittest.TestCase):
    def test_phase_equivalence_for_every_basis_state(self):
        for n in (4, 6, 12):
            contract = gen.build_contract(n)
            converted = adapter.spin_to_monomial_terms(contract)
            for z in range(1 << n):
                left = cmath.exp(1j * spin_phase(contract, z))
                right = cmath.exp(1j * monomial_phase(converted, z))
                self.assertAlmostEqual(abs(left - right), 0.0, delta=2e-12)

    def test_adapter_is_deterministic_and_sorted(self):
        contract = gen.build_contract(20)
        a = adapter.spin_to_monomial_terms(contract)
        b = adapter.spin_to_monomial_terms(contract)
        self.assertEqual(a, b)
        supports = [tuple(t["support"]) for t in a["monomial_terms"]]
        self.assertEqual(supports, sorted(supports, key=lambda x: (len(x), x)))
        self.assertEqual(len(supports), len(set(supports)))

    def test_global_phase_is_sum_of_spin_coefficients_mod_nine(self):
        contract = gen.build_contract(10)
        converted = adapter.spin_to_monomial_terms(contract)
        expected = (sum(x["phase_k"] for x in contract["one_body_phase_k"]) +
                    sum(x["phase_k"] for x in contract["two_body_phase_k"])) % 9
        self.assertEqual(converted["global_phase_k"], expected)

    def test_monomial_gate_angles_are_phase_residues(self):
        contract = gen.build_contract(8)
        converted = adapter.spin_to_monomial_terms(contract)
        gates = adapter.monomial_gates(contract)
        self.assertEqual(len(gates), len(converted["monomial_terms"]))
        for (support, angle), term in zip(gates, converted["monomial_terms"]):
            self.assertEqual(list(support), term["support"])
            self.assertAlmostEqual(angle, 2 * math.pi * term["phase_k"] / 9)

    def test_cubic_contracts_are_rejected(self):
        contract = gen.build_contract(4)
        contract["cubic_terms"] = []
        with self.assertRaises(ValueError):
            adapter.spin_to_monomial_terms(contract)


if __name__ == "__main__":
    unittest.main()
