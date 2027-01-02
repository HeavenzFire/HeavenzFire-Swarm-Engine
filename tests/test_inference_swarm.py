import sys
import unittest

sys.path.insert(0, "tools")
from inference_swarm import Engine, Swarm, selftest_100


class InferenceSwarmSecurityTests(unittest.TestCase):
    def test_loopback_only_no_paid(self):
        for bad in ("https://api.openai.com", "http://8.8.8.8:11434"):
            with self.subTest(endpoint=bad):
                with self.assertRaises(ValueError):
                    Engine("x", "m", 1, bad)

    def test_100_shards(self):
        self.assertEqual(selftest_100(), 0)

    def test_routing_measured(self):
        swarm = Swarm(transport=lambda engine, prompt: "x" * len(engine.name))
        swarm.parallel_shards(["a"] * 3)
        receipts = swarm.receipts()
        self.assertEqual(set(receipts), {"gemma", "qwen", "llama"})
        self.assertTrue(all(value["n"] == 1 for value in receipts.values()))


if __name__ == "__main__":
    unittest.main()
