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
    return {
        "schema": "heavenzfire.iqp-vortex-exact-sampler-receipt/1",
        "circuit_sha256": contract["circuit_sha256"],
        "sample_count": len(samples),
        "samples": samples,
        "samples_sha256": "sha256:" + hashlib.sha256(sbytes).hexdigest(),
        "probability_vector_sha256": "sha256:" + hashlib.sha256(pbytes).hexdigest(),
        "receipt_sha256": "sha256:test-receipt"
    }


class IndependentProbabilityAndXEBTests(unittest.TestCase):
    def test_independent_oracle_matches_evaluator_on_small_sizes(self):
        for n in (4, 6):
            contract = gen.build_contract(n)
            first = oracle.independent_probabilities(contract)
            second = circuit.exact_probabilities(contract)
            self.assertTrue(oracle.np.allclose(first, second, rtol=0.0, atol=2e-13))
            self.assertAlmostEqual(float(first.sum()), 1.0, delta=2e-13)

    def test_zero_phase_xeb_receipt_passes(self):
        contract = copy.deepcopy(gen.build_contract(4))
        for row in contract["one_body_phase_k"]:
            row["phase_k"] = 0
        for row in contract["two_body_phase_k"]:
            row["phase_k"] = 0
        contract.pop("circuit_sha256")
        contract["circuit_sha256"] = gen.sha256(gen.jcs_bytes(contract))
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        sampler_receipt = make_sample_receipt(contract, samples, probabilities)
        result = oracle.score_receipt(contract, sampler_receipt, bootstrap_resamples=100)
        self.assertEqual(result["verdict"], "PASS")
        self.assertGreater(float.fromhex(result["linear_xeb_ci95_lower_hex"]), 0.01)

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
        with self.assertRaisesRegex(ValueError, "probability oracle hash mismatch"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)

    def test_tampered_samples_hash_fails(self):
        contract = gen.build_contract(4)
        probabilities = oracle.independent_probabilities(contract)
        samples = ["0000"] * oracle.REQUIRED_SAMPLES
        receipt = make_sample_receipt(contract, samples, probabilities)
        receipt["samples_sha256"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "sample hash mismatch"):
            oracle.score_receipt(contract, receipt, bootstrap_resamples=10)


if __name__ == "__main__":
    unittest.main()
