import contextlib
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from inference_swarm import Engine, Swarm, ollama_transport, selftest_100


class InferenceSwarmTests(unittest.TestCase):
    def test_transport_rejects_non_loopback_before_network_access(self):
        for endpoint in ("https://api.openai.com", "http://8.8.8.8:11434"):
            with self.subTest(endpoint=endpoint):
                engine = Engine("external", "unused-model", 1, endpoint)
                with self.assertRaisesRegex(ValueError, "non-loopback endpoint refused"):
                    ollama_transport(engine, "must not be sent")

    def test_selftest_runs_100_deterministic_local_receipts(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = selftest_100()

        self.assertIsNone(result)
        line = next(
            line for line in output.getvalue().splitlines()
            if line.startswith("INFERENCE_SWARM_100_GATE ")
        )
        receipt = json.loads(line.split(" ", 1)[1])
        self.assertEqual(receipt["receipts"], 100)
        self.assertEqual(receipt["engines"], {"gemma": 34, "qwen": 33, "llama": 33})
        self.assertEqual(receipt["paid_usd"], 0)

    def test_parallel_shards_return_ordered_hashed_receipts_and_stats(self):
        swarm = Swarm(transport=lambda engine, prompt: f"{engine.name}:{prompt}")
        receipts = swarm.parallel_shards([f"seed-{i}" for i in range(6)], max_workers=3)

        self.assertEqual([item["shard"] for item in receipts], list(range(6)))
        self.assertTrue(all(item["ok"] for item in receipts))
        self.assertTrue(all(len(item["output_sha256"]) == 64 for item in receipts))
        self.assertEqual(
            {name: stats["ok"] for name, stats in swarm.stats.items()},
            {"gemma": 2, "qwen": 2, "llama": 2},
        )


if __name__ == "__main__":
    unittest.main()
