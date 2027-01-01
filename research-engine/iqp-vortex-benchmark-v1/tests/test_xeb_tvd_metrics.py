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

    def _valid_manifest(self):
        sources = {}
        seed = 1
        for source in xeb.SOURCES:
            replicates = []
            for index in range(xeb.BATCHES):
                replicates.append({
                    "seed_u64": seed,
                    "receipt_file": f"{source}-{index}.receipt.json",
                    "receipt_sha256": "sha256:" + "a" * 64,
                    "sample_count": xeb.BATCH_SIZE,
                    "samples_file": f"{source}-{index}.samples.txt",
                    "samples_sha256": "sha256:" + "b" * 64
                })
                seed += 1
            sources[source] = {
                "algorithm": source,
                "version": "test/1",
                "aggregate_samples_file": f"{source}.samples.txt",
                "aggregate_samples_sha256": "sha256:" + "c" * 64,
                "replicates": replicates
            }
        sources["mps_attacker"]["bond_dimension"] = 64
        sources["mps_attacker"]["truncation"] = (
            "left-to-right sequential Schmidt SVD; retain top 64; renormalize after each cut"
        )
        return {
            "schema": "heavenzfire.iqp-xeb-tvd-integration-inputs/1",
            "protocol": "iqp-vortex-xeb-tvd-n20/1.0.0",
            "n": 20,
            "contract_circuit_sha256": "sha256:" + "d" * 64,
            "replicate_count": 20,
            "samples_per_replicate": 50000,
            "sources": sources
        }

    def test_integration_manifest_requires_all_60_unique_seeds(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            manifest = self._valid_manifest()
            path.write_text(json.dumps(manifest), encoding="utf-8")
            parsed, raw = xeb.read_run_manifest(path, "sha256:" + "d" * 64)
            self.assertEqual(len(parsed["sources"]["iqp_sampler"]["replicates"]), 20)
            self.assertTrue(raw)

    def test_integration_manifest_rejects_duplicate_seed(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            manifest = self._valid_manifest()
            manifest["sources"]["uniform_attacker"]["replicates"][0]["seed_u64"] = (
                manifest["sources"]["iqp_sampler"]["replicates"][0]["seed_u64"]
            )
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "globally unique"):
                xeb.read_run_manifest(path, "sha256:" + "d" * 64)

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


    def test_replicate_provenance_cross_checks_receipt_and_sample_bytes(self):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sample_raw = b"0\\n1\\n"
            (root / "replicate.samples.txt").write_bytes(sample_raw)
            receipt = {
                "schema": "heavenzfire.iqp-xeb-tvd-replicate-receipt/1",
                "source": "iqp_sampler", "algorithm": "test-algorithm",
                "version": "test/1", "seed_u64": 7, "sample_count": 2,
                "samples_file": "replicate.samples.txt",
                "samples_sha256": "sha256:" + hashlib.sha256(sample_raw).hexdigest()
            }
            receipt_raw = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode() + b"\\n"
            (root / "replicate.receipt.json").write_bytes(receipt_raw)
            source_manifest = {
                "algorithm": "test-algorithm", "version": "test/1",
                "replicates": [{
                    "seed_u64": 7, "receipt_file": "replicate.receipt.json",
                    "receipt_sha256": "sha256:" + hashlib.sha256(receipt_raw).hexdigest(),
                    "sample_count": 2, "samples_file": "replicate.samples.txt",
                    "samples_sha256": "sha256:" + hashlib.sha256(sample_raw).hexdigest()
                }]
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            with patch.multiple(xeb, BATCHES=1, BATCH_SIZE=2, DIMENSION=4):
                xeb.verify_replicate_provenance(manifest_path, "iqp_sampler",
                                                  source_manifest, sample_raw)

    def test_replicate_provenance_rejects_receipt_hash_mutation(self):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sample_raw = b"0\\n1\\n"
            (root / "replicate.samples.txt").write_bytes(sample_raw)
            receipt_raw = b"{}\\n"
            (root / "replicate.receipt.json").write_bytes(receipt_raw)
            source_manifest = {
                "algorithm": "test-algorithm", "version": "test/1",
                "replicates": [{
                    "seed_u64": 7, "receipt_file": "replicate.receipt.json",
                    "receipt_sha256": "sha256:" + "0" * 64,
                    "sample_count": 2, "samples_file": "replicate.samples.txt",
                    "samples_sha256": "sha256:" + hashlib.sha256(sample_raw).hexdigest()
                }]
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            with patch.multiple(xeb, BATCHES=1, BATCH_SIZE=2, DIMENSION=4):
                with self.assertRaisesRegex(ValueError, "receipt digest mismatch"):
                    xeb.verify_replicate_provenance(manifest_path, "iqp_sampler",
                                                      source_manifest, sample_raw)


if __name__ == "__main__":
    unittest.main()
