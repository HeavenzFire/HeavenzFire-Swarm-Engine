import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from quota_router import Router, Task, default_lanes
from provider_clients import (
    ProviderClient, ProviderError, ProviderRateLimited, clients_from_env,
    dispatch_with_router,
)


class ProviderClientTests(unittest.TestCase):
    def fake(self, provider, url, headers, body, timeout):
        self.calls.append((provider, url, headers, body))
        if provider == "gemini":
            return "gemini response"
        return "provider response"

    def setUp(self):
        self.calls = []

    def test_missing_keys_disable_all_providers(self):
        self.assertEqual(clients_from_env({}, self.fake), {})

    def test_configured_keys_create_only_matching_clients(self):
        clients = clients_from_env({"OPENAI_API_KEY": "gpt-test",
                                     "GEMINI_API_KEY": "gem-test"}, self.fake)
        self.assertEqual(set(clients), {"gpt", "gemini"})
        self.assertEqual(clients["gpt"].model, "gpt-4.1-mini")

    def test_gpt_request_uses_bearer_key_and_chat_payload(self):
        client = clients_from_env({"OPENAI_API_KEY": "secret"}, self.fake)["gpt"]
        self.assertEqual(client.complete("hello"), "provider response")
        provider, url, headers, body = self.calls[0]
        self.assertEqual(provider, "gpt")
        self.assertEqual(headers["Authorization"], "Bearer secret")
        self.assertEqual(body["messages"][0]["content"], "hello")
        self.assertTrue(url.startswith("https://api.openai.com/"))

    def test_gemini_uses_key_header_not_url_query(self):
        client = clients_from_env({"GEMINI_API_KEY": "secret"}, self.fake)["gemini"]
        self.assertEqual(client.complete("hello"), "gemini response")
        _, url, headers, _ = self.calls[0]
        self.assertIn("x-goog-api-key", headers)
        self.assertNotIn("secret", url)
        self.assertNotIn("key=", url)

    def test_perplexity_uses_official_api_endpoint(self):
        client = clients_from_env({"PERPLEXITY_API_KEY": "secret"}, self.fake)["perplexity"]
        client.complete("research")
        self.assertEqual(self.calls[0][1], "https://api.perplexity.ai/chat/completions")

    def test_empty_prompt_fails_before_transport(self):
        client = clients_from_env({"OPENAI_API_KEY": "secret"}, self.fake)["gpt"]
        with self.assertRaises(ValueError):
            client.complete(" ")
        self.assertEqual(self.calls, [])

    def test_429_circuit_breaks_and_reroutes_without_spending_failed_lane(self):
        lanes = default_lanes()
        router = Router(lanes)
        class Limited:
            model = "test"
            def complete(self, prompt):
                raise ProviderRateLimited(90)
        clients = {"perplexity": Limited(),
                   "gemini": ProviderClient("gemini", "k", "test", self.fake)}
        result = dispatch_with_router(router, Task("r1", "research", 3, 6, "x"),
                                      "research", clients, now=1000)
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(lanes["perplexity"].cooldown_until, 1090)
        self.assertEqual(lanes["perplexity"].quota_used, 0)
        self.assertEqual(lanes["gemini"].quota_used, 3)
        self.assertEqual(router.ledger[0]["decision"], "circuit_break")

    def test_missing_key_defers_without_network_or_quota_spend(self):
        router = Router()
        result = dispatch_with_router(router, Task("c1", "code", 5, 5, "x"),
                                      "code", {}, now=1000)
        self.assertFalse(result["ok"])
        self.assertEqual(router.lanes["gpt"].quota_used, 0)
        self.assertEqual(router.ledger[-1]["decision"], "defer")

    def test_429_all_alternates_defer(self):
        router = Router()
        class Limited:
            model = "test"
            def complete(self, prompt):
                raise ProviderRateLimited(30)
        clients = {"perplexity": Limited(), "gemini": Limited(), "gpt": Limited()}
        result = dispatch_with_router(router, Task("r2", "research", 2, 5, "y"),
                                      "research", clients, now=500)
        self.assertFalse(result["ok"])
        self.assertTrue(all(router.lanes[n].cooldown_until == 530
                            for n in clients))
        self.assertTrue(all(router.lanes[n].quota_used == 0 for n in clients))


if __name__ == "__main__":
    unittest.main()
