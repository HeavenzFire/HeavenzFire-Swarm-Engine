import importlib.util
import unittest
from pathlib import Path

import numpy as np

MODULE_PATH = Path(__file__).resolve().parents[1] / "compare_n20_artifacts.py"
SPEC = importlib.util.spec_from_file_location("compare_n20_artifacts", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class ComparativeArtifactTests(unittest.TestCase):
    def test_sampler_indices_are_extracted_from_receipt(self):
        docs = [("sampler.json", {
            "probability_vector_sha256": MODULE.PROBABILITY_SHA256,
            "sample_indices": [0, 1] * 512,
        })]
        indices, metadata = MODULE.extract_sampler_indices(docs)
        self.assertEqual(len(indices), 1024)
        self.assertEqual(indices[:4], [0, 1, 0, 1])
        self.assertEqual(metadata["reported_probability_sha256"], MODULE.PROBABILITY_SHA256)

    def test_ambiguous_sampler_stream_is_rejected(self):
        docs = [("sampler.json", {
            "sample_indices": [0] * 1024,
            "draw_indices": [1] * 1024,
        })]
        with self.assertRaisesRegex(ValueError, "resolve uniquely"):
            MODULE.extract_sampler_indices(docs)

    def test_invalid_index_range_is_rejected(self):
        docs = [("sampler.json", {"sample_indices": [1 << 20] * 1024})]
        with self.assertRaisesRegex(ValueError, "resolve uniquely"):
            MODULE.extract_sampler_indices(docs)

    def test_xeb_and_empirical_tvd_are_recomputed(self):
        ideal = np.asarray([0.25, 0.25, 0.25, 0.25], dtype=np.float64)
        scored = MODULE.score([0, 0, 1, 1], ideal)
        self.assertAlmostEqual(scored["linear_xeb"], 0.0)
        self.assertAlmostEqual(scored["tvd_empirical_vs_ideal"], 0.0)
        self.assertEqual(scored["sample_count"], 4)

    def test_pairwise_tvd_detects_disjoint_support(self):
        left = np.asarray([4, 0, 0, 0], dtype=np.int64)
        right = np.asarray([0, 0, 0, 4], dtype=np.int64)
        self.assertAlmostEqual(MODULE.pairwise_tvd(left, 4, right, 4), 1.0)


if __name__ == "__main__":
    unittest.main()
