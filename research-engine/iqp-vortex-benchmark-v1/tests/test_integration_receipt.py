import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "integration-receipt-validator.py"
SPEC = importlib.util.spec_from_file_location("integration_receipt_validator", MODULE)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)

class IntegrationReceiptTests(unittest.TestCase):
    def test_no_receipt_is_not_run(self):
        self.assertEqual(validator.evaluate(None)["verdict"], "NOT RUN")

    def test_wrong_schema_fails(self):
        self.assertEqual(validator.evaluate({"schema": "wrong"})["verdict"], "FAIL")

    def test_missing_build1_receipt_abstains(self):
        result = validator.evaluate({
            "schema": validator.SCHEMA,
            "frozen_spec": {"repository": "HeavenzFire/HeavenzFire-Swarm-Engine",
                            "commit": validator.SPEC_SHA, "family": "iqp_quadratic"},
            "arms": {}, "sampler": {}, "resource_ledger": {},
            "build2_mps_audit": {"status": "ABSTAIN"}
        })
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("Build1 generator" in x for x in result["blockers"]))

    def test_wrong_frozen_spec_fails(self):
        receipt = {"schema": validator.SCHEMA,
                   "frozen_spec": {"repository": "other/repo", "commit": validator.SPEC_SHA,
                                   "family": "iqp_quadratic"},
                   "build1_generator": {}, "sampler": {}, "arms": {},
                   "resource_ledger": {}, "build2_mps_audit": {}}
        self.assertEqual(validator.evaluate(receipt)["verdict"], "FAIL")

    def test_missing_sampler_requirements_abstains(self):
        receipt = {"schema": validator.SCHEMA,
                   "frozen_spec": {"repository": "HeavenzFire/HeavenzFire-Swarm-Engine",
                                   "commit": validator.SPEC_SHA, "family": "iqp_quadratic"},
                   "build1_generator": {}, "sampler": {"requirements_file": "requirements.txt"},
                   "arms": {}, "resource_ledger": {},
                   "build2_mps_audit": {"status": "ABSTAIN"}}
        result = validator.evaluate(receipt)
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("Sampler requirements" in x for x in result["blockers"]))

    def test_mps_attacker_missing_is_abstain(self):
        receipt = {"schema": validator.SCHEMA,
                   "frozen_spec": {"repository": "HeavenzFire/HeavenzFire-Swarm-Engine",
                                   "commit": validator.SPEC_SHA, "family": "iqp_quadratic"},
                   "build1_generator": {}, "sampler": {}, "arms": {"uniform": {}},
                   "resource_ledger": {},
                   "build2_mps_audit": {"status": "ABSTAIN"}}
        result = validator.evaluate(receipt)
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("mps_chi64" in x for x in result["blockers"]))

    def test_receipt_hash_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "r.json").write_text("{}", encoding="utf-8")
            ok = validator._file_evidence(Path(tmp), "r.json", "0"*64, "test", [], [])
            self.assertFalse(ok)

    def test_path_traversal_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            failures=[]
            ok=validator._file_evidence(Path(tmp), "../outside", "0"*64, "test", [], failures)
            self.assertFalse(ok)
            self.assertTrue(failures)

    def test_build2_abstain_is_not_promoted(self):
        receipt = {"schema": validator.SCHEMA,
                   "frozen_spec": {"repository": "HeavenzFire/HeavenzFire-Swarm-Engine",
                                   "commit": validator.SPEC_SHA, "family": "iqp_quadratic"},
                   "build1_generator": {}, "sampler": {}, "arms": {},
                   "resource_ledger": {},
                   "build2_mps_audit": {"status": "ABSTAIN", "raw_inputs_present": False}}
        result=validator.evaluate(receipt)
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("Build 2 MPS" in x for x in result["blockers"]))

if __name__ == "__main__":
    unittest.main()
