import io
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, "tools")
import ollama_model_matrix as matrix


class FakeResponse:
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body
    def __iter__(self):
        return iter(self.body.splitlines(keepends=True))


class ModelMatrixTests(unittest.TestCase):
    def test_matrix_has_three_small_explicit_tags_and_bounded_tuning(self):
        rows = matrix.plan()
        self.assertEqual([r["tag"] for r in rows],
                         ["gemma3:1b", "qwen2.5:0.5b", "llama3.2:1b"])
        for row in rows:
            self.assertEqual(row["num_ctx"], 2048)
            self.assertEqual(row["num_predict"], 64)
            self.assertEqual(row["workers"], 1)
            self.assertEqual(row["temperature"], 0.0)

    def test_rejects_non_loopback_and_https_hosts(self):
        for host in ("https://127.0.0.1:11434", "http://8.8.8.8:11434",
                     "http://ollama.example:11434"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                matrix.local_base(host)

    def test_cache_hit_skips_pull_and_records_digest(self):
        tags = {"models": [{"name": "gemma3:1b", "digest": "abc", "size": 123}]}
        with patch.object(matrix, "installed_models", return_value={
            "gemma3:1b": tags["models"][0],
            "qwen2.5:0.5b": tags["models"][0],
            "llama3.2:1b": tags["models"][0],
        }), patch.object(matrix, "pull_model") as pull:
            rows = matrix.measure("http://127.0.0.1:11434")
        pull.assert_not_called()
        self.assertTrue(all(row["cache_hit"] for row in rows))
        self.assertTrue(all(row["pull_seconds"] == 0.0 for row in rows))
        self.assertTrue(all(row["digest_after"] == "abc" for row in rows))

    def test_missing_model_pull_records_elapsed_and_status(self):
        sequence = [
            {},
            {"gemma3:1b": {"name": "gemma3:1b", "digest": "new", "size": 456}},
            {"gemma3:1b": {"name": "gemma3:1b", "digest": "new", "size": 456},
             "qwen2.5:0.5b": {"name": "qwen2.5:0.5b", "digest": "q", "size": 22},
             "llama3.2:1b": {"name": "llama3.2:1b", "digest": "l", "size": 33}},
        ]
        with patch.object(matrix, "installed_models", side_effect=sequence), \
             patch.object(matrix, "pull_model", return_value={
                 "pull_seconds": 1.25, "pull_statuses": ["pulling manifest", "success"]}):
            rows = matrix.measure("http://127.0.0.1:11434")
        self.assertEqual(rows[0]["status"], "pulled")
        self.assertEqual(rows[0]["pull_seconds"], 1.25)
        self.assertEqual(rows[0]["digest_after"], "new")

    def test_plan_is_offline_and_zero_cost(self):
        payload = matrix.plan()
        self.assertEqual(len(payload), 3)
        self.assertEqual(sum(row["num_predict"] for row in payload), 192)


if __name__ == "__main__":
    unittest.main()
