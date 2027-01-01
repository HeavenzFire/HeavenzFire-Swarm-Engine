from __future__ import annotations

import copy
import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sampler_exact import (exact_probabilities, sample_exact, select_n20_contract,
                           verify_contract_identity)

GENERATOR_SPEC = importlib.util.spec_from_file_location(
    "frozen_vortex_generator", ROOT / "vortex-generator.py"
)
generator = importlib.util.module_from_spec(GENERATOR_SPEC)
assert GENERATOR_SPEC is not None and GENERATOR_SPEC.loader is not None
GENERATOR_SPEC.loader.exec_module(generator)


class ExactSamplerN20Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = generator.build_contract(20)

    def test_complete_exact_distribution_normalizes_without_repair(self):
        probabilities, normalization = exact_probabilities(self.contract)
        self.assertEqual(probabilities.shape, (1 << 20,))
        self.assertTrue(np.isfinite(probabilities).all())
        self.assertTrue((probabilities >= 0.0).all())
        self.assertAlmostEqual(normalization, 1.0, delta=5e-10)

    def test_seeded_sampling_is_deterministic_and_receipt_stable(self):
        first = sample_exact(self.contract, seed=20270101, sample_count=128)
        second = sample_exact(self.contract, seed=20270101, sample_count=128)
        self.assertEqual(first, second)
        self.assertEqual(first["sample_count"], 128)
        self.assertEqual(len(first["samples"]), 128)
        self.assertTrue(all(0 <= value < (1 << 20) for value in first["samples"]))
        self.assertTrue(first["probability_vector_sha256"].startswith("sha256:"))
        self.assertTrue(first["receipt_sha256"].startswith("sha256:"))

    def test_generator_bundle_selects_unique_n20_contract(self):
        bundle = generator.generate_bundle()
        selected = select_n20_contract(bundle)
        self.assertEqual(selected["n"], 20)
        verify_contract_identity(selected)

    def test_quadratic_phase_uses_ising_spins_not_bit_products(self):
        # Three-qubit asymmetric fixture: linear and two distinct quadratic
        # coefficients ensure z_j*z_k cannot accidentally mimic s_j*s_k.
        n = 3
        one_body = [1, 2, 4]
        edges = [(0, 1), (1, 2)]
        two_body = [3, 5]
        contract = {
            "family": "iqp_quadratic",
            "bit_order": "qubit_0_most_significant; exactly_n_bits",
            "n": n,
            "one_body_phase_k": [
                {"index": j, "phase_k": value}
                for j, value in enumerate(one_body)
            ],
            "two_body_phase_k": [
                {"edge": list(edge), "phase_k": value}
                for edge, value in zip(edges, two_body)
            ],
            "edges": [list(edge) for edge in edges],
        }

        def direct_distribution(quadratic_uses_spins):
            angle_unit = 2.0 * np.pi / 9.0
            amplitudes = np.zeros(1 << n, dtype=np.complex128)
            for x in range(1 << n):
                total = 0.0j
                for z in range(1 << n):
                    bits = [
                        (z >> (n - 1 - j)) & 1
                        for j in range(n)
                    ]
                    spins = [1 - 2 * bit for bit in bits]
                    phase_k = sum(
                        one_body[j] * spins[j] for j in range(n)
                    )
                    for (left, right), coefficient in zip(edges, two_body):
                        factors = (
                            spins[left] * spins[right]
                            if quadratic_uses_spins
                            else bits[left] * bits[right]
                        )
                        phase_k += coefficient * factors
                    parity = (x & z).bit_count() & 1
                    total += (-1 if parity else 1) * np.exp(
                        1j * angle_unit * phase_k
                    )
                amplitudes[x] = total / (1 << n)
            return amplitudes.real ** 2 + amplitudes.imag ** 2

        reference = importlib.util.spec_from_file_location(
            "iqp_phase_audit_reference", ROOT / "iqp-circuit.py"
        )
        self.assertIsNotNone(reference)
        evaluator = importlib.util.module_from_spec(reference)
        assert reference is not None and reference.loader is not None
        reference.loader.exec_module(evaluator)

        actual = evaluator.exact_probabilities(contract)
        frozen_spin_result = direct_distribution(quadratic_uses_spins=True)
        incorrect_bit_product_result = direct_distribution(
            quadratic_uses_spins=False
        )
        np.testing.assert_allclose(
            actual, frozen_spin_result, rtol=0.0, atol=1e-14
        )
        self.assertGreater(
            float(np.max(np.abs(actual - incorrect_bit_product_result))),
            1e-3,
        )

    def test_stale_hash_mutation_is_rejected(self):
        changed = copy.deepcopy(self.contract)
        changed["one_body_phase_k"][0]["phase_k"] = (
            changed["one_body_phase_k"][0]["phase_k"] + 1
        ) % 9
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            verify_contract_identity(changed)

    def test_non_n20_and_cubic_contracts_are_rejected(self):
        wrong_size = copy.deepcopy(self.contract)
        wrong_size["n"] = 10
        with self.assertRaisesRegex(ValueError, "resource-capped to n=20"):
            verify_contract_identity(wrong_size)
        cubic = copy.deepcopy(self.contract)
        cubic["cubic_terms"] = []
        with self.assertRaisesRegex(ValueError, "cubic/Build-2"):
            verify_contract_identity(cubic)


if __name__ == "__main__":
    unittest.main()
