import importlib.util
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("attack_n20", ROOT / "attack_n20.py")
attack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attack)
gen_spec = importlib.util.spec_from_file_location("vortex_generator", ROOT / "vortex-generator.py")
generator = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(generator)


class N20AttackTests(unittest.TestCase):
    def test_contract_is_frozen_quadratic_n20(self):
        contract = generator.build_contract(20)
        self.assertEqual(contract["family"], "iqp_quadratic")
        self.assertEqual(contract["n"], 20)
        self.assertNotIn("cubic_terms", contract)

    def test_independent_exact_probability_normalizes(self):
        probabilities = attack.exact_ideal_probabilities(generator.build_contract(20))
        self.assertEqual(probabilities.shape, (1 << 20,))
        self.assertTrue(np.all(np.isfinite(probabilities)))
        self.assertTrue(np.all(probabilities >= 0))
        self.assertAlmostEqual(float(probabilities.sum()), 1.0, places=9)

    def test_direct_iqp_mps_matches_exact_n4_reference(self):
        contract = generator.build_contract(4)
        exact = attack.exact_statevector(contract)
        cores, ledger = attack.simulate_iqp_mps(contract, chi=16)
        approximate = attack.reconstruct_mps(cores)
        norm = float(np.vdot(approximate, approximate).real)
        fidelity = float(abs(np.vdot(exact, approximate)) ** 2 / norm)
        self.assertGreater(fidelity, 1.0 - 1e-10)
        self.assertTrue(all(row["discarded_squared_singular_weight"] >= 0
                            for row in ledger))
        exact_prob = np.abs(exact) ** 2
        samples = attack.sample_mps(cores, 20_000, seed=29)
        indices = np.fromiter((int(s, 2) for s in samples), dtype=np.int64)
        counts = np.bincount(indices, minlength=1 << 4)
        empirical_tvd = float(0.5 * np.abs(counts / len(samples) - exact_prob).sum())
        self.assertLessEqual(empirical_tvd, 0.03)

    def test_tt_svd_product_state_reconstructs_and_samples(self):
        state = np.ones(1 << 20, dtype=np.complex128) / np.sqrt(1 << 20)
        cores, discarded = attack.tt_svd(state, chi=4)
        rebuilt = attack.reconstruct_mps(cores)
        self.assertLess(float(np.max(np.abs(rebuilt - state))), 1e-11)
        self.assertEqual(len(discarded), 19)
        samples = attack.sample_mps(cores, 128, seed=7)
        self.assertEqual(len(samples), 128)
        self.assertTrue(all(len(x) == 20 and set(x) <= {"0", "1"} for x in samples))

    def test_complex_mps_sampling_preserves_probabilities(self):
        local = np.array([np.sqrt(0.7), 1j * np.sqrt(0.3)], dtype=np.complex128)
        state = np.array([1.0 + 0.0j])
        for _ in range(20):
            state = np.kron(state, local)
        cores, _ = attack.tt_svd(state, chi=4)
        rebuilt = attack.reconstruct_mps(cores)
        self.assertLess(float(np.max(np.abs(rebuilt - state))), 1e-10)
        samples = attack.sample_mps(cores, 4000, seed=23)
        observed = sum(s.count("1") for s in samples) / (len(samples) * 20)
        self.assertAlmostEqual(observed, 0.3, delta=0.015)

    def test_uniform_attacker_is_reproducible(self):
        a = attack.sample_uniform(256, seed=19)
        b = attack.sample_uniform(256, seed=19)
        self.assertEqual(a, b)
        self.assertTrue(all(len(x) == 20 and set(x) <= {"0", "1"} for x in a))

    def test_xeb_and_tvd_scoring_interfaces(self):
        ideal = np.full(1 << 20, 1.0 / (1 << 20), dtype=np.float64)
        samples = ["0" * 20, "0" * 19 + "1"] * 64
        result = attack.score_samples(samples, ideal)
        self.assertEqual(result["sample_count"], 128)
        self.assertAlmostEqual(result["linear_xeb"], 0.0, places=12)
        self.assertGreaterEqual(result["tvd_empirical_vs_ideal"], 0.0)
        self.assertLessEqual(result["tvd_empirical_vs_ideal"], 1.0)


if __name__ == "__main__":
    unittest.main()
