import sys
import tempfile
from pathlib import Path
sys.path.insert(0, "tools")
from inference_swarm import Engine, Swarm, _live, ollama_transport, selftest_100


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


def test_live_inference_resume_skips_successful_receipts():
    with tempfile.TemporaryDirectory() as temp:
        ledger = str(Path(temp) / "quota-ledger.jsonl")
        checkpoint = str(Path(temp) / "quota-checkpoint.json")
        fake = lambda engine, prompt: f"{engine.name}:{prompt}"
        first = _live("gemma", 3, 2, None, ledger, checkpoint, False, fake)
        assert first["ok"] == 3
        before = Path(ledger).read_text(encoding="utf-8").splitlines()
        second = _live("gemma", 3, 2, None, ledger, checkpoint, True, fake)
        after = Path(ledger).read_text(encoding="utf-8").splitlines()
        assert second["ok"] == 3 and second["resumed"] is True
        assert second["pending_shards"] == []
        assert after == before
