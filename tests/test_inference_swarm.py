import sys
sys.path.insert(0, "tools")
from inference_swarm import Engine, Swarm, ollama_transport, selftest_100


def test_loopback_only_no_paid():
    for bad in ["https://api.openai.com", "http://8.8.8.8:11434"]:
        try:
            ollama_transport(Engine("x", "m", 1, bad), "test")
            assert False, "non-loopback endpoint must be rejected"
        except ValueError:
            pass


def test_100_shards():
    assert selftest_100() == 0


def test_routing_measured():
    swarm = Swarm(transport=lambda engine, prompt: "x" * len(engine.name))
    swarm.parallel_shards(["a"] * 3)
    receipts = swarm.receipts()
    assert set(receipts) == {"gemma", "qwen", "llama"}
    assert all(value["n"] == 1 for value in receipts.values())
