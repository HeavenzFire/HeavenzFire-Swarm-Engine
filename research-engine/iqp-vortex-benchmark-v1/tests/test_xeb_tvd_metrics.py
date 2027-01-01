import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("iqp_xeb_tvd", ROOT / "xeb-tvd-evaluator.py")
xeb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(xeb)


class XebTvdMetricTests(unittest.TestCase):
    def test_mean_ci_zero_variance(self):
        result = xeb.mean_ci([2.0] * xeb.BATCHES)
        self.assertEqual(result["mean"], 2.0)
        self.assertEqual(result["ci95"], [2.0, 2.0])

    def test_linear_xeb_uniform_distribution_is_zero(self):
        with patch.multiple(xeb, DIMENSION=4, BATCHES=4, BATCH_SIZE=2):
            probabilities = (0.25, 0.25, 0.25, 0.25)
            samples = [0, 1] * 4
            result = xeb.evaluate_source(samples, probabilities)
            self.assertEqual(result["linear_xeb"]["mean"], 0.0)

    def test_tvd_plugin_known_overlap(self):
        with patch.multiple(xeb, DIMENSION=4, BATCHES=4, BATCH_SIZE=2):
            probabilities = (0.25, 0.25, 0.25, 0.25)
            samples = [0, 1] * 4
            result = xeb.evaluate_source(samples, probabilities)
            self.assertAlmostEqual(result["empirical_tvd_plugin"]["mean"], 0.5)

    def test_linear_xeb_concentrated_distribution(self):
        with patch.multiple(xeb, DIMENSION=4, BATCHES=4, BATCH_SIZE=2):
            probabilities = (1.0, 0.0, 0.0, 0.0)
            samples = [0] * 8
            result = xeb.evaluate_source(samples, probabilities)
            self.assertEqual(result["linear_xeb"]["mean"], 3.0)
            self.assertEqual(result["empirical_tvd_plugin"]["mean"], 0.0)

    def test_mean_ci_requires_exact_batch_count(self):
        with self.assertRaises(ValueError):
            xeb.mean_ci([1.0, 2.0])

    def test_probability_vector_rejects_wrong_length(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "p.bin"
            path.write_bytes(b"1234")
            with patch.object(xeb, "DIMENSION", 4):
                with self.assertRaises(ValueError):
                    xeb.read_probabilities(path)

    def test_probability_vector_rejects_non_normalized(self):
        import struct
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "p.bin"
            path.write_bytes(struct.pack("<4d", 0.5, 0.5, 0.5, 0.5))
            with patch.object(xeb, "DIMENSION", 4):
                with self.assertRaises(ValueError):
                    xeb.read_probabilities(path)

    def test_probability_vector_accepts_normalized(self):
        import struct
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "p.bin"
            path.write_bytes(struct.pack("<4d", 0.25, 0.25, 0.25, 0.25))
            with patch.object(xeb, "DIMENSION", 4):
                values, raw = xeb.read_probabilities(path)
            self.assertEqual(values, (0.25, 0.25, 0.25, 0.25))
            self.assertEqual(len(raw), 32)

    def test_contract_reader_verifies_n20_identity(self):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "contract.json"
            circuit = {"family": "iqp_quadratic", "n": 20}
            canonical = json.dumps(circuit, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":"), allow_nan=False).encode("utf-8")
            circuit["circuit_sha256"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
            bundle = {"schema": "heavenzfire.iqp-vortex-build1-bundle/1",
                      "circuits": [circuit]}
            path.write_text(json.dumps(bundle), encoding="utf-8")
            result = xeb.read_contract(path)
            self.assertEqual(result["circuit_sha256"], circuit["circuit_sha256"])
            self.assertTrue(result["sha256"].startswith("sha256:"))

    def test_contract_reader_rejects_mutated_identity(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "contract.json"
            bundle = {"schema": "heavenzfire.iqp-vortex-build1-bundle/1",
                      "circuits": [{"family": "iqp_quadratic", "n": 20,
                                    "circuit_sha256": "sha256:" + "0" * 64}]}
            path.write_text(json.dumps(bundle), encoding="utf-8")
            with self.assertRaises(ValueError):
                xeb.read_contract(path)

    def test_sample_reader_rejects_out_of_range(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.txt"
            path.write_text("0\n4\n", encoding="utf-8")
            with patch.multiple(xeb, DIMENSION=4, SAMPLE_COUNT=2):
                with self.assertRaises(ValueError):
                    xeb.read_samples(path)

    def test_sample_reader_rejects_noncanonical_integer(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.txt"
            path.write_text("00\n1\n", encoding="utf-8")
            with patch.multiple(xeb, DIMENSION=4, SAMPLE_COUNT=2):
                with self.assertRaises(ValueError):
                    xeb.read_samples(path)

    def test_sample_reader_requires_exact_count(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.txt"
            path.write_text("0\n1\n", encoding="utf-8")
            with patch.multiple(xeb, DIMENSION=4, SAMPLE_COUNT=3):
                with self.assertRaises(ValueError):
                    xeb.read_samples(path)

    def test_sample_reader_accepts_valid_stream(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.txt"
            path.write_text("0\n1\n3\n", encoding="utf-8")
            with patch.multiple(xeb, DIMENSION=4, SAMPLE_COUNT=3):
                self.assertEqual(xeb.read_samples(path), [0, 1, 3])


if __name__ == "__main__":
    unittest.main()
