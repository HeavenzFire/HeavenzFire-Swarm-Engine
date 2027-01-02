import json, os, subprocess, sys, tempfile, time, unittest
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


    def test_cli_resume_does_not_redebit_or_duplicate_routed_tasks(self):
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        with tempfile.TemporaryDirectory() as temp:
            ledger = os.path.join(temp, "quota-ledger.jsonl")
            checkpoint = os.path.join(temp, "quota-checkpoint.json")
            command = [sys.executable, os.path.join(root, "tools", "quota_router.py"),
                       "--ledger-path", ledger, "--checkpoint-path", checkpoint]
            first = subprocess.run(command, cwd=root, text=True, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            before = open(ledger, encoding="utf-8").read().splitlines()
            self.assertEqual(len(before), 102)
            resumed = subprocess.run(command + ["--resume"], cwd=root,
                                      text=True, capture_output=True)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            after = open(ledger, encoding="utf-8").read().splitlines()
            self.assertEqual(after, before)
            self.assertIn('"ledger_entries_appended": 0', resumed.stdout)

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

if __name__ == "__main__":
    unittest.main()
