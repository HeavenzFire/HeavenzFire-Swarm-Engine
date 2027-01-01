import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "noise-hardware-budget-gate.py"
SPEC = importlib.util.spec_from_file_location("budget_gate", MODULE)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

def ledger():
    hardware = {"runner_class": "linux-x86_64-class-A", "cpu_model": "Generic x86_64",
                "cpu_threads": 8, "ram_bytes": 16 * gate.GIB, "accelerator_count": 0,
                "accelerator_model": None, "vram_bytes": 0, "equivalence_verified": True,
                "energy_joules": None, "energy_unavailable_reason": "No validated physical meter."}
    attempt = {"status": "complete", "wall_seconds": 120, "peak_host_ram_bytes": 2 * gate.GIB,
               "host_ram_limit_bytes": 32 * gate.GIB, "cpu_threads": 4, "accelerator_count": 0,
               "peak_accelerator_memory_bytes": 0, "accelerator_memory_limit_bytes": 0,
               "requested_samples": 10000, "emitted_samples": 10000,
               "retained_samples": 10000, "rejected_samples": 0}
    sampler = {"name": "sampler-a", "role": "sampler", "applicability": "required",
               "target_samples": 10000, "fixture_tvd_required": True, "hardware": hardware,
               "attempts": [attempt],
               "quality": {"xeb": {"point": 0.02, "ci95_lower": 0.015,
                                   "independent_oracle_verified": True},
                           "fixture_tvd": {"max": 0.03, "independent_reference_verified": True}}}
    attacker = {"name": "attacker-a", "role": "attacker", "applicability": "required",
                "target_samples": 10000, "fixture_tvd_required": True, "hardware": dict(hardware),
                "attempts": [dict(attempt, wall_seconds=180)],
                "quality": {"fixture_tvd": {"max": 0.04, "independent_reference_verified": True}}}
    return {"schema": gate.SCHEMA, "experiment_id": "test-001", "comparison_group": "same-runner",
            "budget_transfer": False, "arms": [sampler, attacker]}

class BudgetGateTests(unittest.TestCase):
    def test_missing_ledger_is_not_run(self):
        self.assertEqual(gate.evaluate(None)["verdict"], "NOT RUN")
    def test_complete_verified_ledger_passes(self):
        self.assertEqual(gate.evaluate(ledger())["verdict"], "PASS")
    def test_unverified_hardware_equivalence_abstains(self):
        data = ledger(); data["arms"][1]["hardware"]["equivalence_verified"] = False
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_wall_cap_exceeded_fails(self):
        data = ledger(); data["arms"][0]["attempts"][0]["wall_seconds"] = 3601
        self.assertEqual(gate.evaluate(data)["verdict"], "FAIL")
    def test_more_than_three_attempts_fails(self):
        data = ledger(); data["arms"][0]["attempts"] *= 4
        self.assertEqual(gate.evaluate(data)["verdict"], "FAIL")
    def test_xeb_below_threshold_fails(self):
        data = ledger(); data["arms"][0]["quality"]["xeb"]["ci95_lower"] = 0.009
        self.assertEqual(gate.evaluate(data)["verdict"], "FAIL")
    def test_missing_independent_oracle_abstains(self):
        data = ledger(); data["arms"][0]["quality"]["xeb"]["independent_oracle_verified"] = False
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_missing_energy_meter_reason_abstains(self):
        data = ledger(); data["arms"][0]["hardware"]["energy_unavailable_reason"] = ""
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_different_runner_classes_abstain(self):
        data = ledger(); data["arms"][1]["hardware"]["runner_class"] = "different-class"
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_fixture_tvd_above_threshold_fails(self):
        data = ledger(); data["arms"][1]["quality"]["fixture_tvd"]["max"] = 0.051
        self.assertEqual(gate.evaluate(data)["verdict"], "FAIL")
    def test_budget_transfer_not_explicitly_disabled_abstains(self):
        data = ledger(); data.pop("budget_transfer")
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_retained_samples_must_reconcile_exactly_to_target(self):
        data = ledger(); data["arms"][0]["attempts"][0]["retained_samples"] = 9999
        self.assertEqual(gate.evaluate(data)["verdict"], "ABSTAIN")
    def test_retained_samples_above_target_fail(self):
        data = ledger(); data["arms"][0]["attempts"][0]["retained_samples"] = 10001
        self.assertEqual(gate.evaluate(data)["verdict"], "FAIL")

if __name__ == "__main__":
    unittest.main()
