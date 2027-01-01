import hashlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

attacker = load("build1_mps_attacker", ROOT / "classical-attackers" / "mps-attacker.py")
gen = load("iqp_vortex_generator", ROOT / "vortex-generator.py")


class Build1MPSSamplerTests(unittest.TestCase):
    def test_mps_receipt_is_reproducible_and_hash_sealed(self):
        contract = gen.build_contract(4)
        first = attacker.run_mps_arm(contract, 64, "natural", 20270101, 128)
        second = attacker.run_mps_arm(contract, 64, "natural", 20270101, 128)
        self.assertEqual(first["samples"], second["samples"])
        self.assertEqual(first["samples_sha256"], second["samples_sha256"])
        self.assertEqual(first["probability_vector_sha256"], second["probability_vector_sha256"])
        unsigned = {k: v for k, v in first.items()
                    if k not in {"receipt_sha256", "receipt_canonical_bytes"}}
        canonical = attacker.verifier.canonical(unsigned)
        self.assertEqual(first["receipt_sha256"], attacker.sha256(canonical))
        self.assertEqual(first["receipt_canonical_bytes"], len(canonical))

    def test_mps_samples_have_exact_width_and_resource_counts(self):
        receipt = attacker.run_mps_arm(gen.build_contract(6), 64, "reverse", 17, 256)
        self.assertEqual(len(receipt["samples"]), 256)
        self.assertTrue(all(len(sample) == 6 and set(sample) <= {"0", "1"}
                            for sample in receipt["samples"]))
        ledger = receipt["resource_ledger"]
        self.assertEqual(ledger["requested_samples"], ledger["emitted_samples"])
        self.assertEqual(ledger["retained_samples"], 256)
        self.assertEqual(ledger["rejected_samples"], 0)

    def test_span_local_order_is_a_permutation_and_not_worse_than_natural(self):
        contract = gen.build_contract(8)
        gates = attacker.adapter.monomial_gates(contract)
        natural = attacker.select_order(8, gates, "natural")
        optimized = attacker.select_order(8, gates, "span_local_opt")
        self.assertEqual(sorted(optimized), list(range(8)))
        self.assertLessEqual(attacker.span_cost(optimized, gates),
                             attacker.span_cost(natural, gates))

    def test_dense_mps_sampler_refuses_n30(self):
        with self.assertRaisesRegex(ValueError, "capped at n<=20"):
            attacker.run_mps_arm(gen.build_contract(30), 64, "natural", 1, 10)


if __name__ == "__main__":
    unittest.main()
