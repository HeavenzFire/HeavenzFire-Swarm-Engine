"""Unexecuted unit tests for the Cycle6 preregistration validator."""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "cycle6_validator", ROOT / "validate_cycle6_xeb_tvd_preregistration.py"
)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)
DOCUMENT = json.loads((ROOT / "cycle6-xeb-tvd-preregistration.json").read_text())


class Cycle6PreregistrationTests(unittest.TestCase):
    def test_frozen_document_is_structurally_valid_but_abstains(self):
        self.assertEqual(validator.validate(DOCUMENT), [])
        self.assertEqual(DOCUMENT["verdict"], "ABSTAIN")
        self.assertEqual(DOCUMENT["execution"]["status"], "NOT_RUN")

    def test_rejects_invented_threshold(self):
        altered = copy.deepcopy(DOCUMENT)
        altered["protocol"]["thresholds"] = {"xeb": 0.1}
        self.assertTrue(any("thresholds" in error
                            for error in validator.validate(altered)))

    def test_rejects_incomplete_oracle_tolerance_or_dimension(self):
        altered = copy.deepcopy(DOCUMENT)
        altered["protocol"]["oracle"]["tolerance"] = 1e-8
        self.assertTrue(validator.validate(altered))

    def test_rejects_arm_status_upgrade(self):
        altered = copy.deepcopy(DOCUMENT)
        altered["arms"]["MPS"] = "PASS"
        self.assertTrue(validator.validate(altered))

    def test_rejects_expanded_spoof_scope(self):
        altered = copy.deepcopy(DOCUMENT)
        altered["spoofing"]["other_spoofing_tests_authorized"] = True
        self.assertTrue(validator.validate(altered))

    def test_rejects_experiment_pass_without_evidence(self):
        altered = copy.deepcopy(DOCUMENT)
        altered["verdict"] = "PASS"
        self.assertTrue(validator.validate(altered))


if __name__ == "__main__":
    unittest.main()
