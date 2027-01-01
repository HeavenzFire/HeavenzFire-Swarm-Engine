import ast
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "iqp_independent_verifier_under_test", ROOT / "independent-verifier.py"
)
ver = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ver)


class IndependentVerifierOnlyTests(unittest.TestCase):
    def test_verifier_source_has_no_generator_import(self):
        source = (ROOT / "independent-verifier.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        self.assertFalse(any("vortex_generator" in name or "vortex-generator" in name
                             for name in imported))

    def test_utf16_property_ordering_known_vector(self):
        value = {"\ue000": 2, "\U00010000": 1}
        expected = '{"𐀀":1,"":2}'.encode("utf-8")
        self.assertEqual(ver.canonical(value), expected)

    def test_jcs_string_escaping_known_vector(self):
        value = {"s": '\b\t\n\f\r"\\', "currency": "€"}
        expected = '{"currency":"€","s":"\\b\\t\\n\\f\\r\\"\\\\"}'.encode("utf-8")
        self.assertEqual(ver.canonical(value), expected)

    def test_rejects_non_nfc_and_surrogates(self):
        with self.assertRaises(ValueError):
            ver.canonical({"s": "e\u0301"})
        with self.assertRaises(ValueError):
            ver.canonical({"s": "\ud800"})

    def test_safe_integer_boundary_and_float_rejection(self):
        self.assertEqual(ver.canonical({"n": 9007199254740991}),
                         b'{"n":9007199254740991}')
        with self.assertRaises(ValueError):
            ver.canonical({"n": 9007199254740992})
        with self.assertRaises(ValueError):
            ver.canonical({"n": 1.0})

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            ver.strict_json_loads('{"n":1,"n":2}')

    def test_non_json_numbers_and_floats_rejected(self):
        for raw in ('{"n":NaN}', '{"n":Infinity}', '{"n":1.5}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                ver.strict_json_loads(raw)

    def test_utf8_bom_rejected(self):
        with self.assertRaises(ValueError):
            ver.strict_json_loads(b'\xef\xbb\xbf{"n":1}')

    def test_independent_regeneration_is_deterministic(self):
        first = ver.regenerate(4)
        second = ver.regenerate(4)
        self.assertEqual(ver.canonical(first), ver.canonical(second))
        self.assertTrue(ver.verify_contract(first))

    def test_rejects_malformed_bundle_items_without_crashing(self):
        bundle = {
            "schema": "heavenzfire.iqp-vortex-build1-bundle/1",
            "circuits": [None] + [ver.regenerate(n) for n in ver.SIZES[1:]]
        }
        rows, discrepancies = ver.verify_bundle(bundle)
        self.assertEqual(len(rows), 8)
        self.assertTrue(any("circuit must be an object" in x["reason"]
                            for x in discrepancies))


if __name__ == "__main__":
    unittest.main()
