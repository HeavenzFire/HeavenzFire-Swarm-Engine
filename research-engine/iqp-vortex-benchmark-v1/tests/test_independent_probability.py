import copy
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("iqp_independent_probability", ROOT / "independent-probability.py")
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)
gen_spec = importlib.util.spec_from_file_location("iqp_vortex_generator", ROOT / "vortex-generator.py")
gen = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(gen)
circuit_spec = importlib.util.spec_from_file_location("iqp_circuit", ROOT / "iqp-circuit.py")
circuit = importlib.util.module_from_spec(circuit_spec)
circuit_spec.loader.exec_module(circuit)


def make_sample_receipt(contract, samples, probabilities):
    import hashlib
    pbytes = oracle.np.asarray(probabilities, dtype="<f8").tobytes(order="C")
    sbytes = ("\n".join(samples) + "\n").encode("ascii")
    unsigned = {
        "schema": "heavenzfire.iqp-vortex-exact-sampler-receipt/1",
        "sampler_kind": "exact_statevector",
        "n": contract["n"],
        "bit_order": contract["bit_order"],
        "circuit_sha256": contract["circuit_sha256"],
        "sample_count": len(samples),
        "samples": samples,
        "samples_sha256": "sha256:" + hashlib.sha256(sbytes).hexdigest(),
        "probability_vector_sha256": "sha256:" + hashlib.sha256(pbytes).hexdigest(),
        "sampling_distribution_sha256": "sha256:" + hashlib.sha256(pbytes).hexdigest(),
        "resource_ledger": {
            "requested_samples": len(samples), "emitted_samples": len(samples),
            "retained_samples": len(samples), "rejected_samples": 0, "attempts": 1
        }
    }
    canonical = oracle.verifier.canonical(unsigned)
    return {**unsigned,
            "receipt_sha256": "sha256:" + hashlib.sha256(canonical).hexdigest(),
            "receipt_canonical_bytes": len(canonical)}


def rehash_receipt(receipt):
    import hashlib
    unsigned = {k: v for k, v in receipt.items()
                if k not in {"receipt_sha256", "receipt_canonical_bytes"}}
    canonical = oracle.verifier.canonical(unsigned)
    receipt["receipt_sha256"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
    receipt["receipt_canonical_bytes"] = len(canonical)
    return receipt


class IndependentProbabilityAndXEBTests(unittest.TestCase):
    def test_independent_oracle_matches_evaluator_on_small_sizes(self):
        for n in (4, 6):
            contract = gen.build_contract(n)
            first = oracle.independent_probabilities(contract)
            second = circuit.exact_probabilities(contract)
            self.assertTrue(oracle.np.allclose(first, second, rtol=0.0, atol=2e-13))
            self.assertAlmostEqual(float(first.sum()), 1.0, delta=2e-13)

    def test_exact_sampled_frozen_contract_xeb_receipt_passes(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        rng = oracle.np.random.Generator(oracle.np.random.PCG64(20270101))
        indices = rng.choice(1 << 4, size=oracle.REQUIRED_SAMPLES, replace=True, p=probabilities)
        samples = [format(int(index), "04b") for index in indices]
        sampler_receipt = make_sample_receipt(contract, samples, probabilities)
        result = oracle.score_receipt(contract, sampler_receipt, bootstrap_resamples=100)
        self.assertEqual(result["verdict"], "PASS")
        point = float.fromhex(result["linear_xeb_point_hex"])
        lower = float.fromhex(result["linear_xeb_ci95_lower_hex"])
        upper = float.fromhex(result["linear_xeb_ci95_upper_hex"])
        self.assertGreater(lower, 0.01)
        self.assertLess(lower, point)
        self.assertGreater(upper, point)
        self.assertLess(abs(lower), 1000.0)
        self.assertLess(abs(upper), 1000.0)
        unsigned = {k: v for k, v in result.items()
                    if k not in {"receipt_sha256", "receipt_canonical_bytes"}}
        canonical = oracle.verifier.canonical(unsigned)
        import hashlib
        self.assertEqual(result["receipt_sha256"],
                         "sha256:" + hashlib.sha256(canonical).hexdigest())

    def test_insufficient_sample_count_abstains(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * 9999
        receipt = make_sample_receipt(contract, samples, probabilities)
        result = oracle.score_receipt(contract, receipt, bootstrap_resamples=50)
        self.assertEqual(result["verdict"], "ABSTAIN")

    def test_tampered_probability_vector_hash_fails(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        receipt = make_sample_receipt(contract, samples, probabilities)
        receipt["probability_vector_sha256"] = "sha256:" + "0" * 64
        receipt["sampling_distribution_sha256"] = "sha256:" + "0" * 64
        rehash_receipt(receipt)
        with self.assertRaisesRegex(ValueError, "exact sampler probability hash differs from independent oracle"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)

    def test_tampered_samples_hash_fails(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        receipt = make_sample_receipt(contract, samples, probabilities)
        receipt["samples_sha256"] = "sha256:" + "0" * 64
        rehash_receipt(receipt)
        with self.assertRaisesRegex(ValueError, "sample hash mismatch"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)


    def test_tampered_sampler_receipt_hash_fails(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        receipt = make_sample_receipt(contract, samples, probabilities)
        receipt["sample_count"] += 1
        with self.assertRaisesRegex(ValueError, "canonical hash mismatch|sample list/count mismatch"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)

    def test_resource_ledger_must_reconcile(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        receipt = make_sample_receipt(contract, samples, probabilities)
        receipt["resource_ledger"]["retained_samples"] -= 1
        rehash_receipt(receipt)
        with self.assertRaisesRegex(ValueError, "resource-ledger counts"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)

    def test_oracle_source_does_not_import_sampler_or_evaluator(self):
        import ast
        tree = ast.parse((ROOT / "independent-probability.py").read_text(encoding="utf-8"))
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        self.assertFalse(any("sampler" in name or "iqp_circuit" in name for name in imported))

    def test_approximate_distribution_is_scored_not_compared_to_ideal_hash(self):
        contract = gen.build_contract(4)
        ideal = oracle.independent_probabilities(contract)
        uniform = oracle.np.full(1 << 4, 1.0 / (1 << 4), dtype=oracle.np.float64)
        rng = oracle.np.random.Generator(oracle.np.random.PCG64(7))
        indices = rng.choice(1 << 4, size=oracle.REQUIRED_SAMPLES, p=uniform)
        samples = [format(int(index), "04b") for index in indices]
        receipt = make_sample_receipt(contract, samples, uniform)
        receipt["sampler_kind"] = "mps_approximation"
        receipt["schema"] = "heavenzfire.iqp-vortex-mps-sampler-receipt/1"
        import hashlib
        distribution_hash = "sha256:" + hashlib.sha256(uniform.astype("<f8").tobytes()).hexdigest()
        receipt["probability_vector_sha256"] = distribution_hash
        receipt["sampling_distribution_sha256"] = distribution_hash
        rehash_receipt(receipt)
        result = oracle.score_receipt(contract, receipt, bootstrap_resamples=100)
        self.assertEqual(result["sampler_kind"], "mps_approximation")
        self.assertEqual(result["independent_probability_vector_sha256"],
                         "sha256:" + hashlib.sha256(ideal.astype("<f8").tobytes()).hexdigest())
        self.assertNotEqual(result["sampling_distribution_sha256"],
                            result["independent_probability_vector_sha256"])
        self.assertNotEqual(result["verdict"], "PASS")

    def test_uniform_baseline_is_scored_against_ideal_distribution(self):
        contract = gen.build_contract(4)
        uniform = oracle.np.full(1 << 4, 1.0 / (1 << 4), dtype=oracle.np.float64)
        rng = oracle.np.random.Generator(oracle.np.random.PCG64(20270101))
        indices = rng.choice(1 << 4, size=oracle.REQUIRED_SAMPLES, p=uniform)
        samples = [format(int(index), "04b") for index in indices]
        receipt = make_sample_receipt(contract, samples, uniform)
        receipt["sampler_kind"] = "uniform_baseline"
        receipt["schema"] = "heavenzfire.iqp-vortex-uniform-sampler-receipt/1"
        import hashlib
        distribution_hash = "sha256:" + hashlib.sha256(uniform.astype("<f8").tobytes()).hexdigest()
        receipt["probability_vector_sha256"] = distribution_hash
        receipt["sampling_distribution_sha256"] = distribution_hash
        rehash_receipt(receipt)
        result = oracle.score_receipt(contract, receipt, bootstrap_resamples=100)
        self.assertEqual(result["sampler_kind"], "uniform_baseline")
        self.assertEqual(result["sampling_distribution_hash_status"],
                         "sampler_receipt_only_not_independently_reconstructed")
        self.assertNotEqual(result["verdict"], "PASS")

if __name__ == "__main__":
    unittest.main()
