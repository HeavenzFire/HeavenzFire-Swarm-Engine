import copy
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("iqp_exact_sampler", ROOT / "sampler.py")
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)
gen_spec = importlib.util.spec_from_file_location("iqp_vortex_generator", ROOT / "vortex-generator.py")
gen = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(gen)


class ExactN20SamplerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = gen.build_contract(20)

    def test_n20_exact_probability_vector_is_complete_and_normalized(self):
        probabilities = sampler.circuit.exact_probabilities(self.contract)
        self.assertEqual(probabilities.shape, (1 << 20,))
        self.assertTrue((probabilities >= 0.0).all())
        self.assertTrue(sampler.np.isfinite(probabilities).all())
        self.assertAlmostEqual(float(probabilities.sum()), 1.0, delta=5e-10)

    def test_seeded_sampling_is_deterministic_and_fixed_width(self):
        probabilities = sampler.np.array([0.1, 0.2, 0.3, 0.4], dtype=sampler.np.float64)
        first = sampler.draw_samples(probabilities, seed=20270101, sample_count=256, n=2)
        second = sampler.draw_samples(probabilities, seed=20270101, sample_count=256, n=2)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 256)
        self.assertTrue(all(len(value) == 2 and set(value) <= {"0", "1"} for value in first))

    def test_invalid_probability_normalization_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "normalization"):
            sampler.draw_samples([0.2, 0.2, 0.2, 0.2], seed=1, sample_count=4, n=2)

    def test_contract_mutation_is_rejected_before_sampling(self):
        changed = copy.deepcopy(self.contract)
        changed["one_body_phase_k"][0]["phase_k"] = (
            changed["one_body_phase_k"][0]["phase_k"] + 1
        ) % 9
        with self.assertRaisesRegex(ValueError, "independent regeneration mismatch"):
            sampler.sample_exact(changed, seed=1, sample_count=4)


if __name__ == "__main__":
    unittest.main()
