import json
import sys
import unittest
sys.path.insert(0, "tools")
import inference_swarm
from inference_swarm import Engine, Swarm, selftest_100, summarize

class InferenceSwarmTests(unittest.TestCase):
    def test_loopback_only_no_paid(self):
        for endpoint in ["https://api.openai.com", "http://8.8.8.8:11434"]:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    inference_swarm.ollama_transport(
                        Engine("x", "m", 1, endpoint), "test"
                    )

    def test_100_shards(self):
        self.assertEqual(selftest_100(), 0)

    def test_routing_receipts_and_stats(self):
        swarm = Swarm(transport=lambda engine, prompt: "x" * len(engine.name))
        receipts = swarm.parallel_shards(["a", "b", "c"])
        self.assertEqual(
            {receipt["engine"] for receipt in receipts},
            {"gemma", "qwen", "llama"},
        )
        self.assertTrue(all(r["ok"] and r["output_sha256"] for r in receipts))
        self.assertEqual(sum(s["ok"] for s in swarm.stats.values()), 3)

    def test_num_predict_is_carried_into_ollama_request(self):
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({
                    "response": "ok", "eval_count": 2,
                    "eval_duration": 100000000,
                    "prompt_eval_count": 3,
                    "prompt_eval_duration": 50000000,
                    "total_duration": 200000000,
                }).encode()

        def fake_urlopen(request, timeout):
            captured["body"] = json.loads(request.data)
            return FakeResponse()

        original = inference_swarm.urllib.request.urlopen
        inference_swarm.urllib.request.urlopen = fake_urlopen
        try:
            engine = Engine("gemma", "gemma3:1b", 1, num_predict=32)
            result = inference_swarm.ollama_transport(engine, "prompt")
            self.assertEqual(captured["body"]["options"]["num_predict"], 32)
            self.assertEqual(result["eval_count"], 2)
        finally:
            inference_swarm.urllib.request.urlopen = original

    def test_summary_uses_provider_token_timing(self):
        receipts = [
            {
                "ok": True, "chars": 10, "eval_count": 4,
                "eval_duration_ns": 1_000_000_000, "wall_latency_s": 2.0,
            },
            {
                "ok": False, "chars": 0, "eval_count": 0,
                "eval_duration_ns": 0, "wall_latency_s": 1.0,
            },
        ]
        summary = summarize(receipts, workers=2, num_predict=8)
        self.assertEqual(summary["ok"], 1)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["generation_tokens_per_s"], 4.0)

if __name__ == "__main__":
    unittest.main()
