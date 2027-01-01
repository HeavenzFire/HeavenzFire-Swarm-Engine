from __future__ import annotations

import copy
import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sampler_exact import (exact_probabilities, sample_exact, select_n20_contract,\n                           verify_contract_identity)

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
