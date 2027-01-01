import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("noise-device-compiler.py")
SPEC = importlib.util.spec_from_file_location("noise_device_compiler", MODULE)
compiler = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compiler)

def candidate():
    return {"n": 30, "treewidth_lower_bound": 25,
            "treewidth_certificate": {"verified_independently": True},
            "cubic_density": 0.25, "nested_cubic": False, "delta": 0.15,
            "a": 0.498, "anticoncentration": 2.0, "mps_chi_threshold": 4096,
            "logical_qubit_map": {str(i): f"q{i}" for i in range(30)},
            "edges": [["0", "2"], ["1", "2"]]}

def device():
    return {"calibration_timestamp_utc": "2027-01-01T00:00:00Z",
            "calibration_snapshot_sha256": "a" * 64,
            "qubits": [f"q{i}" for i in range(30)],
            "coupling_edges": [[f"q{i}", f"q{i+1}"] for i in range(29)],
            "gate_error": {"one_qubit": 0.001, "two_qubit": 0.01, "readout": 0.02}}

class NoiseDeviceCompilerTests(unittest.TestCase):
    def test_contract_accepts_exact_hard_gates(self):
        self.assertEqual(compiler.validate_contract(candidate()), [])
    def test_treewidth_and_density_fail_closed(self):
        c = candidate(); c["treewidth_lower_bound"] = 24; c["cubic_density"] = 0.249
        failures = compiler.validate_contract(c)
        self.assertTrue(any("treewidth" in x for x in failures))
        self.assertTrue(any("density" in x for x in failures))
    def test_missing_contract_field_returns_failure_not_exception(self):
        c = candidate(); del c["cubic_density"]
        self.assertTrue(any("cubic_density" in x for x in compiler.validate_contract(c)))
    def test_nested_cubic_is_rejected(self):
        c = candidate(); c["nested_cubic"] = True
        self.assertTrue(any("nested cubic" in x for x in compiler.validate_contract(c)))
    def test_fixed_parameters_cannot_drift(self):
        c = candidate(); c["a"] = 0.499
        self.assertTrue(any("a must equal" in x for x in compiler.validate_contract(c)))
    def test_deterministic_routing_and_gate_accounting(self):
        result = compiler.compile_and_score(candidate(), device(), 1.0)
        self.assertEqual(result["routing_swaps_estimate"], 1)
        self.assertEqual(result["two_qubit_gates_estimate_including_swaps"], 5)
        self.assertEqual(result["two_qubit_depth_upper_bound"], 5)
        self.assertTrue(result["estimator_only"])
    def test_noise_multiplier_zero_is_ideal_estimator(self):
        result = compiler.compile_and_score(candidate(), device(), 0.0)
        self.assertEqual(result["first_order_error_budget"], 0.0)
        self.assertEqual(result["predicted_xeb_attenuation"], 1.0)
    def test_missing_calibration_abstains(self):
        d = device(); d["calibration_snapshot_sha256"] = None
        self.assertEqual(compiler.evaluate(candidate(), d)["verdict"], "ABSTAIN")
    def test_no_xeb_claim_without_raw_samples(self):
        result = compiler.evaluate(candidate(), device())
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertEqual(result["receipt_status"], "NOT RUN")
        self.assertTrue(any("raw device samples" in x for x in result["blockers"]))
    def test_canonical_hash_is_key_order_independent(self):
        self.assertEqual(compiler.sha256_json({"b": 2, "a": 1}),
                         compiler.sha256_json({"a": 1, "b": 2}))

if __name__ == "__main__":
    unittest.main()
