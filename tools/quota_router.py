"""Quota-resilient router prototype. Pure stdlib, no network, no bypass.
Claude seats coordinate only; swarm/GPT/Gemini/Perplexity carry heavy work.
Reserve floors are enforced before dispatch; exhausted lanes circuit-break
until reset and work reroutes or defers to the GitHub ledger. Spec:
docs/quota-resilient-pipeline.md
"""
import hashlib, json, time
from dataclasses import dataclass, field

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
        fraction = self.remaining_fraction
        return "red" if fraction < 0.20 else "amber" if fraction <= 0.40 else "green"

    def can_accept(self, task, now=None):
        if task.kind not in self.capabilities:
            return False
        state = self.state(now)
        if state == "exhausted":
            return False
        # Muse is coordination-only outside GREEN; all other lanes defer
        # routine work in AMBER/RED so quota is reserved for urgent tasks.
        if self.name == "claude" and task.kind not in CLAUDE_KINDS and state != "green":
            return False
        if state in ("amber", "red") and task.priority < 8:
            return False
        if task.est_cost <= self.usable:
            return True
        # Priority 8+ work may dip into the reserve, never beyond remaining quota.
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
    caps = lambda name: {kind for kind, order in ROUTES.items() if name in order}
    return {
        name: Lane(name, total, reserve_fraction=reserve, capabilities=caps(name))
        for name, total, reserve in [
            ("claude", 100, 0.20), ("swarm", 100000, 0.0), ("gpt", 1000, 0.10),
            ("gemini", 1000, 0.10), ("perplexity", 500, 0.10)
        ]
    }


class BatchScheduler:
    """Coalesce admitted work while shrinking batch size as quota tightens."""

    def __init__(self, max_batch=20, amber_batch=5):
        if max_batch < 1 or amber_batch < 1:
            raise ValueError("batch limits must be positive")
        self.max_batch = max_batch
        self.amber_batch = min(amber_batch, max_batch)

    def batch_limit(self, quota_state):
        return {
            "green": self.max_batch,
            "amber": self.amber_batch,
            "red": 1,
            "exhausted": 0,
        }.get(quota_state, 0)

    def build(self, assignments):
        """Build deterministic batches from (lane, task, quota_state) tuples."""
        groups = {}
        for lane_name, task, quota_state in assignments:
            limit = self.batch_limit(quota_state)
            if limit == 0:
                raise ValueError(f"cannot schedule work for {quota_state} lane {lane_name}")
            urgency = "urgent" if task.priority >= 8 else "routine"
            key = (lane_name, task.kind, quota_state, urgency)
            groups.setdefault(key, []).append(task)

        batches = []
        for (lane_name, kind, quota_state, urgency), tasks in sorted(groups.items()):
            limit = self.batch_limit(quota_state)
            tasks = sorted(tasks, key=lambda task: task.task_id)
            for offset in range(0, len(tasks), limit):
                chunk = tasks[offset:offset + limit]
                batches.append({
                    "batch_id": f"{lane_name}-{kind}-{quota_state}-{urgency}-{offset // limit}",
                    "lane": lane_name,
                    "kind": kind,
                    "quota_state": quota_state,
                    "priority_class": urgency,
                    "max_batch": limit,
                    "task_ids": [task.task_id for task in chunk],
                })
        return batches


class Router:
    def __init__(self, lanes=None, max_batch=20, scheduler=None):
        if max_batch < 1:
            raise ValueError("max_batch must be positive")
        self.lanes = lanes or default_lanes()
        self.max_batch = max_batch
        self.scheduler = scheduler or BatchScheduler(max_batch=max_batch)
        self.ledger = []

    def _log(self, task, lane_name, decision, before, after, reason, batch_id=None):
        entry = {
            "ts": round(time.time(), 3), "task_id": task.task_id, "kind": task.kind,
            "lane": lane_name, "decision": decision, "est_cost": task.est_cost,
            "quota_remaining_before": before, "quota_remaining_after": after,
            "batch_id": batch_id, "idempotency_key": task.idempotency_key,
            "reason": reason,
        }
        self.ledger.append(entry)
        return entry

    def route(self, tasks, now=None):
        """Assign tasks, debit quota, then coalesce according to admission-time state."""
        seen, assignments, deferred = {}, [], []
        for task in sorted(tasks, key=lambda item: (-item.priority, item.task_id)):
            if task.idempotency_key in seen:
                self._log(task, seen[task.idempotency_key], "dedupe", None, None,
                          "identical payload already dispatched")
                continue
            order = ROUTES.get(task.kind, ["swarm"])
            chosen = next((
                self.lanes[name] for name in order
                if name in self.lanes and self.lanes[name].can_accept(task, now)
            ), None)
            if chosen is None:
                deferred.append(task)
                states = ", ".join(
                    f"{name}={self.lanes[name].state(now)}"
                    for name in order if name in self.lanes
                )
                self._log(task, None, "defer", None, None,
                          f"no eligible lane; quota states: {states or 'no configured route'}")
                continue

            before = chosen.remaining
            quota_state = chosen.state(now)
            chosen.quota_used += task.est_cost
            seen[task.idempotency_key] = chosen.name
            assignments.append((chosen.name, task, quota_state))
            decision = "dispatch" if chosen.name == order[0] else "reroute"
            self._log(task, chosen.name, decision, before, chosen.remaining,
                      f"{quota_state} lane; {'primary' if decision == 'dispatch' else 'alternate'}")

        batches = self.scheduler.build(assignments)
        return batches, deferred

    def handoff(self, goal, branch, head_sha, done, next_steps, deferred, constraints):
        return {
            "goal": goal, "branch": branch, "head_sha": head_sha, "done": done,
            "next": next_steps,
            "deferred_task_ids": [task.task_id for task in deferred],
            "lanes": {
                name: {
                    "remaining_fraction": round(lane.remaining_fraction, 4),
                    "state": lane.state(), "reset_at": lane.reset_at,
                }
                for name, lane in self.lanes.items()
            },
            "ledger_tail": self.ledger[-20:], "constraints": constraints,
        }


if __name__ == "__main__":
    router = Router()
    tasks = [Task(f"t{i}", "bulk_inference", 1, 5, f"seed-{i}") for i in range(100)]
    tasks += [Task("plan", "coordinate", 2, 9, "plan"),
              Task("find", "research", 3, 6, "find")]
    batches, deferred = router.route(tasks)
    assert not deferred and sum(len(batch["task_ids"]) for batch in batches) == 102
    print("QUOTA_ROUTER_GATE", json.dumps({
        "batches": len(batches), "deferred": 0, "ledger_entries": len(router.ledger),
        "lanes": {name: lane.state() for name, lane in router.lanes.items()},
    }, sort_keys=True))
