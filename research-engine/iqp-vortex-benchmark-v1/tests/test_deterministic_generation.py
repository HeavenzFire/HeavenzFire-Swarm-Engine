import copy
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

gen = load("iqp_vortex_generator", "vortex-generator.py")
ver = load("iqp_independent_verifier", "independent-verifier.py")


class DeterministicQuadraticContractTests(unittest.TestCase):
    def test_frozen_sizes_and_vertex_labels(self):
        self.assertEqual(gen.SIZES, (4, 6, 8, 10, 12, 20, 30, 40, 50))
        for n in gen.SIZES:
            self.assertEqual(gen.build_contract(n)["vertex_labels"],
                             [gen.WORD[i % 8] for i in range(n)])

    def test_small_edge_classes(self):
        c4 = gen.build_contract(4)
        self.assertEqual(c4["edge_classes"]["material_cycle"],
                         [[0, 1], [0, 3], [1, 2], [2, 3]])
        self.assertEqual(c4["edge_classes"]["oscillation_pairs"], [])
        c8 = gen.build_contract(8)
        self.assertEqual(c8["edge_classes"]["oscillation_pairs"], [[6, 7]])
        self.assertEqual(c8["edges"], sorted(c8["edges"]))
        self.assertEqual(len(c8["edges"]), len({tuple(e) for e in c8["edges"]}))

    def test_phase_derivation_known_preimage(self):
        import hashlib
        preimage = (f"HF-IQPV1|SEED|{gen.SEED}|ONE|0").encode("utf-8")
        expected = int.from_bytes(hashlib.sha256(preimage).digest()[:8], "big") % 9
        self.assertEqual(gen.coefficient(gen.SEED, "ONE", 0), expected)
        edge_preimage = (f"HF-IQPV1|SEED|{gen.SEED}|TWO|0|1").encode("utf-8")
        edge_expected = int.from_bytes(hashlib.sha256(edge_preimage).digest()[:8], "big") % 9
        self.assertEqual(gen.coefficient(gen.SEED, "TWO", 0, 1), edge_expected)

    def test_same_seed_is_byte_identical(self):
        a, b = gen.build_contract(20), gen.build_contract(20)
        self.assertEqual(gen.jcs_bytes(a), gen.jcs_bytes(b))
        self.assertEqual(a["circuit_sha256"], b["circuit_sha256"])

    def test_jcs_ascii_key_order_is_canonical(self):
        a = {"z": 1, "a": {"y": 2, "b": 3}}
        b = {"a": {"b": 3, "y": 2}, "z": 1}
        self.assertEqual(gen.jcs_bytes(a), ver.canonical(b))

    def test_jcs_utf16_property_order(self):
        value = {"\ue000": 2, "\U00010000": 1}
        expected = '{"𐀀":1,"":2}'.encode("utf-8")
        self.assertEqual(gen.jcs_bytes(value), expected)
        self.assertEqual(ver.canonical(value), expected)

    def test_jcs_string_escaping(self):
        value = {"s": '\b\t\n\f\r"\\', "currency": "€"}
        expected = '{"currency":"€","s":"\\b\\t\\n\\f\\r\\"\\\\"}'.encode("utf-8")
        self.assertEqual(gen.jcs_bytes(value), expected)
        self.assertEqual(ver.canonical(value), expected)

    def test_jcs_rejects_unsafe_or_noncanonical_values(self):
        for canonicalizer in (gen.jcs_bytes, ver.canonical):
            with self.assertRaises(ValueError):
                canonicalizer({"n": 9007199254740992})
            with self.assertRaises(ValueError):
                canonicalizer({"s": "e\u0301"})
            with self.assertRaises(ValueError):
                canonicalizer({"s": "\ud800"})
            with self.assertRaises((TypeError, ValueError)):
                canonicalizer({"n": 1.0})

    def test_circuit_field_mutation_changes_identity(self):
        original = gen.build_contract(12)
        changed = copy.deepcopy(original)
        changed.pop("circuit_sha256")
        changed["vertex_labels"][0] = 8
        changed["circuit_sha256"] = gen.sha256(gen.jcs_bytes(changed))
        self.assertNotEqual(original["circuit_sha256"], changed["circuit_sha256"])

    def test_verifier_rejects_mutation_with_stale_hash(self):
        changed = gen.build_contract(12)
        changed["vertex_labels"][0] = 8
        with self.assertRaises(ValueError):
            ver.verify_contract(changed)

    def test_build2_cubic_fields_rejected(self):
        obj = gen.build_contract(8)
        obj["cubic_terms"] = []
        with self.assertRaises(ValueError):
            ver.verify_contract(obj)
        wrong_family = gen.build_contract(8)
        wrong_family["family"] = "iqp_cubic"
        with self.assertRaises(ValueError):
            ver.verify_contract(wrong_family)

    def test_independent_regeneration_all_frozen_sizes(self):
        bundle = gen.generate_bundle()
        rows, discrepancies = ver.verify_bundle(bundle)
        self.assertEqual([r["n"] for r in rows], list(gen.SIZES))
        self.assertEqual(discrepancies, [])
        for circuit in bundle["circuits"]:
            self.assertTrue(ver.verify_contract(circuit))

    def test_no_float_or_duplicate_edges(self):
        for n in gen.SIZES:
            circuit = gen.build_contract(n)
            self.assertEqual(len(circuit["edges"]), len({tuple(e) for e in circuit["edges"]}))
            self.assertTrue(all(0 <= p["phase_k"] <= 8 for p in circuit["one_body_phase_k"]))
            self.assertTrue(all(0 <= p["phase_k"] <= 8 for p in circuit["two_body_phase_k"]))
            with self.assertRaises(TypeError):
                gen.jcs_bytes({"phase": 1.0})


if __name__ == "__main__":
    unittest.main()
