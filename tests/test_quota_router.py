import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from quota_router import Router, Task, default_lanes

class QuotaRouterTests(unittest.TestCase):
    def test_bulk_goes_to_swarm_not_claude(self):
        r = Router()
        batches, deferred = r.route([Task(f"t{i}", "bulk_inference", 1, 5, f"s{i}")
                                     for i in range(100)])
        self.assertEqual(deferred, [])
        self.assertTrue(all(b["lane"] == "swarm" for b in batches))
        self.assertEqual(sum(len(b["task_ids"]) for b in batches), 100)
        self.assertTrue(all(len(b["task_ids"]) <= 20 for b in batches))  # batched
        self.assertEqual(r.lanes["claude"].quota_used, 0)  # coordination reserve intact

    def test_claude_reserve_reroutes_heavy_work(self):
        lanes = default_lanes()
        lanes["claude"].quota_used = 85  # 15% left: RED, below 20% reserve
        self.assertEqual(lanes["claude"].state(), "red")
        r = Router(lanes)
        batches, deferred = r.route([Task("c1", "code", 5, 5, "refactor")])
        self.assertEqual(deferred, [])
        self.assertEqual(batches[0]["lane"], "gpt")
        self.assertEqual(lanes["claude"].quota_used, 85)

    def test_urgent_coordination_may_dip_into_reserve(self):
        lanes = default_lanes(); lanes["claude"].quota_used = 85
        r = Router(lanes)
        batches, _ = r.route([Task("p1", "coordinate", 5, 9, "replan")])
        self.assertEqual(batches[0]["lane"], "claude")

    def test_exhausted_lane_reroutes_then_defers(self):
        lanes = default_lanes()
        lanes["perplexity"].mark_exhausted(time.time() + 3600)  # 429 cooldown
        r = Router(lanes)
        batches, _ = r.route([Task("r1", "research", 3, 6, "find")])
        self.assertEqual(batches[0]["lane"], "gemini")  # alternate lane
        self.assertEqual(r.ledger[-1]["decision"], "reroute")
        for n in ("gemini", "gpt"):
            lanes[n].mark_exhausted(time.time() + 3600)
        batches, deferred = r.route([Task("r2", "research", 3, 6, "find2")])
        self.assertEqual([t.task_id for t in deferred], ["r2"])  # waits, no bypass
        self.assertEqual(r.ledger[-1]["decision"], "defer")

    def test_dedupe_and_ledger(self):
        r = Router()
        batches, _ = r.route([Task("a", "bulk_inference", 1, 5, "same"),
                              Task("b", "bulk_inference", 1, 5, "same")])
        self.assertEqual(sum(len(b["task_ids"]) for b in batches), 1)
        self.assertEqual([e["decision"] for e in r.ledger], ["dispatch", "dedupe"])
        self.assertTrue(all(e["idempotency_key"] for e in r.ledger))

    def test_threshold_states_and_handoff(self):
        lanes = default_lanes()
        lanes["gpt"].quota_used = 650  # 35% left
        self.assertEqual(lanes["gpt"].state(), "amber")
        r = Router(lanes)
        packet = r.handoff("goal", "feat/x", "abc123", ["spec"], ["wire lanes"],
                           [Task("d1", "research")], ["no merge", "no bypass"])
        self.assertEqual(packet["lanes"]["gpt"]["state"], "amber")
        self.assertEqual(packet["deferred_task_ids"], ["d1"])
        self.assertEqual(packet["constraints"], ["no merge", "no bypass"])

    def test_amber_defers_routine_work_when_no_green_alternate_exists(self):
        lanes = default_lanes()
        for name in ("swarm", "gpt", "gemini"):
            lanes[name].quota_used = lanes[name].quota_total * 0.70
        self.assertTrue(all(lanes[name].state() == "amber" for name in ("swarm", "gpt", "gemini")))
        router = Router(lanes)
        batches, deferred = router.route([Task("routine", "bulk_inference", 1, 5, "routine")])
        self.assertEqual(batches, [])
        self.assertEqual([task.task_id for task in deferred], ["routine"])
        self.assertEqual(router.ledger[-1]["decision"], "defer")
        self.assertIn("amber", router.ledger[-1]["reason"])

    def test_amber_urgent_work_coalesces_in_batches_of_five(self):
        lanes = default_lanes()
        lanes["swarm"].quota_used = 70000
        router = Router(lanes)
        tasks = [Task(f"urgent-{i}", "bulk_inference", 1, 8, f"payload-{i}") for i in range(6)]
        batches, deferred = router.route(tasks)
        self.assertEqual(deferred, [])
        self.assertEqual([len(batch["task_ids"]) for batch in batches], [5, 1])
        self.assertTrue(all(batch["quota_state"] == "amber" for batch in batches))
        self.assertTrue(all(batch["max_batch"] == 5 for batch in batches))

    def test_red_urgent_work_is_singleton_and_routine_work_defers(self):
        lanes = default_lanes()
        lanes["swarm"].quota_used = 85000
        lanes["gpt"].quota_used = 850
        lanes["gemini"].quota_used = 850
        router = Router(lanes)
        tasks = [
            Task("urgent-a", "bulk_inference", 1, 8, "urgent-a"),
            Task("urgent-b", "bulk_inference", 1, 9, "urgent-b"),
            Task("routine", "bulk_inference", 1, 5, "routine-red"),
        ]
        batches, deferred = router.route(tasks)
        self.assertEqual([len(batch["task_ids"]) for batch in batches], [1, 1])
        self.assertTrue(all(batch["quota_state"] == "red" for batch in batches))
        self.assertEqual([task.task_id for task in deferred], ["routine"])

    def test_scheduler_rejects_nonpositive_batch_limits(self):
        from quota_router import BatchScheduler
        with self.assertRaises(ValueError):
            BatchScheduler(max_batch=0)
        with self.assertRaises(ValueError):
            Router(max_batch=0)

    def test_scheduler_coalesces_by_lane_kind_and_quota_state(self):
        from quota_router import BatchScheduler
        scheduler = BatchScheduler(max_batch=4, amber_batch=2)
        tasks = [Task(f"g{i}", "code", payload=f"g{i}") for i in range(5)]
        tasks += [Task(f"a{i}", "code", priority=8, payload=f"a{i}") for i in range(3)]
        assignments = [("gpt", task, "green") for task in tasks[:5]]
        assignments += [("gpt", task, "amber") for task in tasks[5:]]
        batches = scheduler.build(assignments)
        self.assertEqual([len(batch["task_ids"]) for batch in batches], [2, 1, 4, 1])
        self.assertEqual([batch["quota_state"] for batch in batches], ["amber", "amber", "green", "green"])
        self.assertEqual({batch["max_batch"] for batch in batches if batch["quota_state"] == "green"}, {4})
        self.assertEqual({batch["max_batch"] for batch in batches if batch["quota_state"] == "amber"}, {2})


if __name__ == "__main__":
    unittest.main()
