import cmath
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


def direct_probabilities(contract):
    """Independent O(4^n) direct definition; deliberately does not use FWHT code."""
    n = contract["n"]
    size = 1 << n
    one = {item["index"]: item["phase_k"] for item in contract["one_body_phase_k"]}
    two = {(item["edge"][0], item["edge"][1]): item["phase_k"]
           for item in contract["two_body_phase_k"]}
    result = []
    for x in range(size):
        amplitude = 0j
        for z in range(size):
            signs = [1 if ((z >> (n - 1 - j)) & 1) == 0 else -1 for j in range(n)]
            f = sum((2 * 3.141592653589793 * one[j] / 9) * signs[j] for j in range(n))
            f += sum((2 * 3.141592653589793 * value / 9) * signs[j] * signs[k]
                     for (j, k), value in two.items())
            parity = (x & z).bit_count() & 1
            amplitude += (-1 if parity else 1) * cmath.exp(1j * f)
        result.append((amplitude.real ** 2 + amplitude.imag ** 2) / (size * size))
    return result


class ExactCircuitEquivalenceTests(unittest.TestCase):
    def test_fwht_matches_independent_direct_definition(self):
        for n in (4, 6):
            contract = gen.build_contract(n)
            actual = circuit.exact_probabilities(contract)
            expected = direct_probabilities(contract)
            for left, right in zip(actual, expected):
                self.assertAlmostEqual(float(left), right, delta=2e-13)


if __name__ == "__main__":
    unittest.main()
