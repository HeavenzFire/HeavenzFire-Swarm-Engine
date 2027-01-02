import json
import unittest
from unittest.mock import patch

from tools.lane_health import evaluate_probe, healthy_lane_names, probe_configured_lanes, probe_ollama


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class LaneHealthTests(unittest.TestCase):
    def test_explicit_fresh_success_is_healthy(self):
        result = evaluate_probe("gemma", {"ok": True, "checked_at": 95}, now=100)
        self.assertTrue(result["healthy"])

    def test_missing_or_false_ok_fails_closed(self):
        for response in (None, {}, {"ok": False, "checked_at": 100},
                         {"ok": 1, "checked_at": 100}):
            self.assertFalse(evaluate_probe("gpt", response, now=100)["healthy"])

    def test_missing_invalid_future_and_stale_timestamps_fail(self):
        cases = ({"ok": True}, {"ok": True, "checked_at": "100"},
                 {"ok": True, "checked_at": 101}, {"ok": True, "checked_at": 60})
        for response in cases:
            self.assertFalse(evaluate_probe("lane", response, now=100)["healthy"])

    def test_non_loopback_is_refused_without_network(self):
        opener = unittest.mock.Mock()
        result = probe_ollama("remote", "https://example.com", opener=opener)
        self.assertFalse(result["healthy"])
        opener.assert_not_called()

    def test_valid_ollama_inventory_and_model(self):
        opener = lambda *_args, **_kwargs: FakeResponse(
            {"models": [{"name": "gemma3:1b"}]})
        result = probe_ollama("gemma", "http://127.0.0.1:11434",
                              expected_model="gemma3:1b", opener=opener,
                              clock=iter([10.0, 10.025]).__next__)
        self.assertTrue(result["healthy"])
        self.assertEqual(result["models"], ["gemma3:1b"])

    def test_empty_or_missing_model_fails_closed(self):
        for payload, expected in (({"models": []}, None),
                                   ({"models": [{"name": "qwen:small"}]}, "gemma:small"),
                                   ({}, None)):
            opener = lambda *_args, p=payload, **_kwargs: FakeResponse(p)
            result = probe_ollama("lane", "http://localhost:11434",
                                  expected_model=expected, opener=opener)
            self.assertFalse(result["healthy"])

    def test_timeout_and_invalid_json_fail_closed(self):
        def timeout(*_args, **_kwargs):
            raise TimeoutError()
        self.assertFalse(probe_ollama("lane", "http://127.0.0.1:11434",
                                      opener=timeout)["healthy"])

        class BadResponse(FakeResponse):
            def read(self):
                return b"not-json"
        self.assertFalse(probe_ollama(
            "lane", "http://127.0.0.1:11434",
            opener=lambda *_args, **_kwargs: BadResponse({}))["healthy"])

    def test_missing_config_and_unknown_lanes_are_not_healthy(self):
        results = probe_configured_lanes({"missing": {}, "bad": {"endpoint": 4}})
        self.assertEqual(healthy_lane_names(results), set())

    def test_only_explicit_boolean_health_is_accepted(self):
        self.assertEqual(healthy_lane_names({
            "a": {"healthy": True}, "b": {"healthy": 1},
            "c": {"healthy": False}, "d": None,
        }), {"a"})


if __name__ == "__main__":
    unittest.main()
