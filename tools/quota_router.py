"""Quota-resilient router prototype. Pure stdlib, no network, no bypass.
Reserve floors are enforced before dispatch; exhausted lanes circuit-break
until reset and work reroutes or defers to the append-only GitHub ledger.
"""
import argparse
import hashlib
import json
import time
from dataclasses import dataclass, field

from quota_ledger import append_router_entries, load_checkpoint, write_checkpoint

ROUTES = {
    "coordinate": ["claude", "gpt", "swarm"],
    "code": ["gpt", "claude", "swarm"],
    "long_context": ["gemini", "gpt", "swarm"],
    "research": ["perplexity", "gemini", "gpt"],
    "bulk_inference": ["swarm", "gpt", "gemini"],
    "review": ["claude", "gpt", "gemini"],
}
CLAUDE_KINDS = {"coordinate", "review"}


@dataclass
class Lane:
    name: str
    quota_total: float
    quota_used: float = 0.0
    reserve_fraction: float = 0.10
    capabilities: set = field(default_factory=set)
    reset_at: float = None
    cooldown_until: float = 0.0

    @property
    def remaining(self):
        return max(0.0, self.quota_total - self.quota_used)

    @property
    def remaining_fraction(self):
        return self.remaining / self.quota_total if self.quota_total else 0.0

    @property
    def usable(self):
        return max(0.0, self.remaining - self.reserve_fraction * self.quota_total)

    def state(self, now=None):
        now = time.time() if now is None else now
        if self.remaining <= 0 or now < self.cooldown_until:
            return "exhausted"
        f = self.remaining_fraction
        return "red" if f < 0.20 else "amber" if f <= 0.40 else "green"

    def can_accept(self, task, now=None):
        if task.kind not in self.capabilities:
            return False
        st = self.state(now)
        if st == "exhausted":
            return False
        if self.name == "claude" and task.kind not in CLAUDE_KINDS and st != "green":
            return False
        if task.est_cost <= self.usable:
            return True
        return task.priority >= 8 and task.est_cost <= self.remaining

    def mark_exhausted(self, reset_at):
        self.cooldown_until = reset_at
        self.reset_at = reset_at


@dataclass
class Task:
    task_id: str
    kind: str
    est_cost: float = 1.0
    priority: int = 5
    payload: str = ""

    @property
    def payload_sha256(self):
        return hashlib.sha256(self.payload.encode()).hexdigest()

    @property
    def idempotency_key(self):
        return hashlib.sha256(f"{self.kind}:{self.payload_sha256}".encode()).hexdigest()


def default_lanes():
    caps = lambda name: {k for k, v in ROUTES.items() if name in v}
    return {n: Lane(n, total, reserve_fraction=reserve, capabilities=caps(n))
            for n, total, reserve in [
                ("claude", 100, 0.20), ("swarm", 100000, 0.0), ("gpt", 1000, 0.10),
                ("gemini", 1000, 0.10), ("perplexity", 500, 0.10)]}


class Router:
    def __init__(self, lanes=None, max_batch=20, ledger_path=None, checkpoint_path=None):
        self.lanes = lanes or default_lanes()
        self.max_batch = max_batch
        self.ledger = []
        self.ledger_path = ledger_path
        self.checkpoint_path = checkpoint_path

    def _log(self, task, lane_name, decision, before, after, reason, batch_id=None):
        entry = {"ts": round(time.time(), 3), "task_id": task.task_id, "kind": task.kind,
                 "lane": lane_name, "decision": decision, "est_cost": task.est_cost,
                 "quota_remaining_before": before, "quota_remaining_after": after,
                 "batch_id": batch_id, "idempotency_key": task.idempotency_key,
                 "reason": reason}
        self.ledger.append(entry)
        return entry

    def route(self, tasks, now=None):
        """Assign tasks to lanes; returns (batches, deferred). Debits quota."""
        seen, assigned, deferred = {}, [], []
        for task in sorted(tasks, key=lambda t: -t.priority):
            if task.idempotency_key in seen:
                self._log(task, seen[task.idempotency_key], "dedupe", None, None,
                          "identical payload already dispatched")
                continue
            order = ROUTES.get(task.kind, ["swarm"])
            chosen = next((self.lanes[n] for n in order
                           if n in self.lanes and self.lanes[n].can_accept(task, now)), None)
            if chosen is None:
                deferred.append(task)
                self._log(task, None, "defer", None, None,
                          "no lane above reserve / all exhausted; wait for reset")
                continue
            before = chosen.remaining
            chosen.quota_used += task.est_cost
            seen[task.idempotency_key] = chosen.name
            assigned.append((chosen.name, task))
            self._log(task, chosen.name,
                      "dispatch" if chosen.name == order[0] else "reroute",
                      before, chosen.remaining,
                      "primary lane" if chosen.name == order[0] else "alternate lane")
        batches = []
        for lane_name in sorted({n for n, _ in assigned}):
            for kind in sorted({t.kind for n, t in assigned if n == lane_name}):
                group = [t for n, t in assigned if n == lane_name and t.kind == kind]
                for i in range(0, len(group), self.max_batch):
                    chunk = group[i:i + self.max_batch]
                    batches.append({"batch_id": f"{lane_name}-{kind}-{i // self.max_batch}",
                                    "lane": lane_name, "kind": kind,
                                    "task_ids": [t.task_id for t in chunk]})
        if self.ledger_path:
            append_router_entries(self.ledger_path, self.ledger)
        if self.checkpoint_path:
            if not self.ledger_path:
                raise ValueError("checkpoint_path requires ledger_path")
            write_checkpoint(self.checkpoint_path, self.ledger_path, {
                "routed_task_ids": [t.task_id for _, t in assigned],
                "deferred_task_ids": [t.task_id for t in deferred],
                "idempotency_keys": sorted(set(
                    getattr(self, "_resume_idempotency_keys", []) + list(seen)
                )),
                "lane_quota_used": {name: lane.quota_used for name, lane in self.lanes.items()},
            })
        return batches, deferred


    def handoff(self, goal, branch, head_sha, done, next_steps, deferred, constraints):
        """Build a portable resume packet from current quota and ledger state."""
        return {
            "goal": goal, "branch": branch, "head_sha": head_sha,
            "done": done, "next": next_steps,
            "deferred_task_ids": [task.task_id for task in deferred],
            "lanes": {
                name: {"remaining_fraction": round(lane.remaining_fraction, 4),
                       "state": lane.state(), "reset_at": lane.reset_at}
                for name, lane in self.lanes.items()
            },
            "ledger_tail": self.ledger[-20:],
            "constraints": constraints,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger-path", default="ledger/quota-ledger.jsonl")
    parser.add_argument("--checkpoint-path", default="ledger/quota-checkpoint.json")
    parser.add_argument("--resume", action="store_true",
                        help="verify and load the latest checkpoint before routing")
    args = parser.parse_args()
    resume_state = {}
    if args.resume:
        checkpoint = load_checkpoint(args.checkpoint_path, args.ledger_path)
        resume_state = checkpoint["state"]
        print("QUOTA_RESUME", json.dumps({
            "ledger_head_hash": checkpoint["ledger_head_hash"],
            "ledger_records": checkpoint["ledger_records"],
            "state": resume_state,
        }, sort_keys=True))
    router = Router(ledger_path=args.ledger_path, checkpoint_path=args.checkpoint_path)
    for name, used in resume_state.get("lane_quota_used", {}).items():
        if name in router.lanes:
            router.lanes[name].quota_used = float(used)
    router._resume_idempotency_keys = resume_state.get("idempotency_keys", [])
    tasks = [Task(f"t{i}", "bulk_inference", 1, 5, f"seed-{i}") for i in range(100)]
    tasks += [Task("plan", "coordinate", 2, 9, "plan"),
              Task("find", "research", 3, 6, "find")]
    completed_keys = set(router._resume_idempotency_keys)
    tasks = [task for task in tasks if task.idempotency_key not in completed_keys]
    batches, deferred = router.route(tasks)
    assert not deferred and sum(len(b["task_ids"]) for b in batches) == len(tasks)
    verified_count = len(router.ledger)
    print("QUOTA_ROUTER_GATE", json.dumps({
        "batches": len(batches), "deferred": len(deferred),
        "ledger_entries_appended": verified_count,
        "lanes": {n: lane.state() for n, lane in router.lanes.items()},
        "ledger_path": args.ledger_path, "checkpoint_path": args.checkpoint_path,
    }, sort_keys=True))
