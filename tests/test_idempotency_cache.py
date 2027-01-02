import hashlib
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from idempotency_cache import DedupeCache
from quota_router import Router, Task


class DedupeCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "cache.sqlite3")
        self.cache = DedupeCache(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def key(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def test_claim_survives_reopen(self):
        key = self.key("same-task")
        self.assertTrue(self.cache.claim(key, "task-a"))
        reopened = DedupeCache(self.path)
        self.assertTrue(reopened.contains(key))
        self.assertFalse(reopened.claim(key, "task-b"))
        self.assertEqual(reopened.get(key)["task_id"], "task-a")
        self.assertEqual(len(reopened), 1)

    def test_different_keys_are_independent(self):
        self.assertTrue(self.cache.claim(self.key("one"), "task-1"))
        self.assertTrue(self.cache.claim(self.key("two"), "task-2"))
        self.assertEqual(len(self.cache), 2)

    def test_concurrent_claim_has_exactly_one_winner(self):
        key = self.key("contended")
        barrier = threading.Barrier(8)
        results = []
        lock = threading.Lock()

        def contender(index):
            barrier.wait()
            won = self.cache.claim(key, f"task-{index}")
            with lock:
                results.append(won)

        threads = [threading.Thread(target=contender, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 7)

    def test_rejects_malformed_keys_and_task_ids(self):
        with self.assertRaises(ValueError):
            self.cache.claim("not-a-digest", "task-a")
        with self.assertRaises(ValueError):
            self.cache.claim(self.key("valid"), "../escape")

    def test_router_dedupes_across_restarts_without_second_quota_debit(self):
        task = Task("first", "bulk_inference", 7, 5, "same payload")
        first = Router(dedupe_cache=self.cache)
        batches, deferred = first.route([task])
        self.assertEqual(deferred, [])
        self.assertEqual(sum(len(batch["task_ids"]) for batch in batches), 1)
        self.assertEqual(first.lanes["swarm"].quota_used, 7)

        second = Router(dedupe_cache=DedupeCache(self.path))
        replay = Task("replay", "bulk_inference", 7, 5, "same payload")
        replay_batches, replay_deferred = second.route([replay])
        self.assertEqual(replay_batches, [])
        self.assertEqual(replay_deferred, [])
        self.assertEqual(second.lanes["swarm"].quota_used, 0)
        self.assertEqual(second.ledger[0]["decision"], "dedupe")


if __name__ == "__main__":
    unittest.main()
