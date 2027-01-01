import importlib.util
import json
from pathlib import Path
import unittest

MODULE = Path(__file__).with_name("ibm-openquantum-dry-run.py")
SPEC = importlib.util.spec_from_file_location("ibm_openquantum_dry_run", MODULE)
dryrun = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dryrun)
ROOT = Path(__file__).resolve().parent


class IBMOpenQuantumDryRunTests(unittest.TestCase):
    def setUp(self):
        self.prereg = json.loads((ROOT / "ibm-openquantum-preregistration.template.json").read_text(encoding="utf-8"))
        self.ledger = json.loads((ROOT / "ibm-openquantum-resource-ledger.template.json").read_text(encoding="utf-8"))

    def test_template_abstains_on_unbound_contract_semantics(self):
        result = dryrun.evaluate(self.prereg, self.ledger)
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(any("cubic_density_definition_id" in x for x in result["blockers"]))
        self.assertFalse(result["provider_contacted"])
        self.assertFalse(result["provider_job_submitted"])
        self.assertFalse(result["real_qpu_execution"])

    def test_wrong_treewidth_threshold_fails(self):
        self.prereg["candidate_contract"]["treewidth_min_inclusive"] = 24
        self.assertEqual(dryrun.evaluate(self.prereg, self.ledger)["verdict"], "FAIL")

    def test_spend_or_job_authority_fails(self):
        self.prereg["budget"]["spend_authorized"] = 0.01
        self.prereg["execution"]["job_submission_authorized"] = True
        result = dryrun.evaluate(self.prereg, self.ledger)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(any("spend_authorized" in x for x in result["failures"]))
        self.assertTrue(any("job_submission_authorized" in x for x in result["failures"]))

    def test_open_quantum_disclosure_cannot_be_assumed(self):
        self.prereg["backend"]["open_quantum_public_data_disclosure_accepted"] = True
        self.assertEqual(dryrun.evaluate(self.prereg, self.ledger)["verdict"], "FAIL")

    def test_nonempty_execution_ledger_fails(self):
        self.ledger["arms"][0]["attempts"].append({"attempt_id": "unexpected"})
        self.assertEqual(dryrun.evaluate(self.prereg, self.ledger)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
