import copy, importlib.util, pathlib, unittest
P=pathlib.Path(__file__).resolve().parent.parent / "independent_hard_contract_verifier.py"
spec=importlib.util.spec_from_file_location("independent_hard_contract_verifier",P)
v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)

def base():
    c={"schema":v.SCHEMA,"version":"iqp-vortex-cubic-v2","family":"iqp_cubic","n":6,
       "edges":[[0,1],[1,2],[2,3],[3,4],[4,5],[0,5]],
       "cubic_terms":[[0,1,2],[1,2,3],[2,3,4],[3,4,5],[0,2,4]],
       "nested_cubic_terms":[],"delta":0.15,
       "a_metric":{"status":"measured","definition_id":"a-v1","value":0.498,"raw_observations":[0.498]},
       "anticoncentration":{"status":"measured","definition_id":"ac-v1","value":2.0,"raw_observations":[2.0]},
       "chi_gate":{"status":"measured","value":4096,"raw_observations":[4096]},
       "resource_ledger":{"attempts":[{"attempt_id":"a1","status":"completed","wall_time_s":1,
           "peak_memory_bytes":1024,"retained_samples":100,"raw_output_sha256":"ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb","raw_output_utf8":"a"}]},
       "treewidth_certificate":{"connected_sets":[[0,1],[1,2]],"weights":[1,1]}}
    c["contract_sha256"]=v.contract_digest(c)
    return c

class IndependentHardContractTests(unittest.TestCase):
    def test_missing_treewidth_certificate_abstains(self):
        c=base(); c.pop("treewidth_certificate"); c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(v.verify(c)["verdict"],"ABSTAIN")
    def test_mutation_invalidates_hash(self):
        c=base(); c["delta"]=0.16
        r=v.verify(c); self.assertEqual(next(x for x in r["checks"] if x["name"]=="contract_hash")["status"],"FAIL")
    def test_cubic_density_below_floor_fails(self):
        c=base(); c["cubic_terms"]=c["cubic_terms"][:1]; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="cubic_density")["status"],"FAIL")
    def test_nested_cubic_terms_forbidden(self):
        c=base(); c["nested_cubic_terms"]=[{"outer":[0,1,2],"inner":[1,2]}]; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="nested_cubic_forbidden")["status"],"FAIL")
    def test_missing_nested_audit_abstains(self):
        c=base(); c.pop("nested_cubic_terms"); c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="nested_cubic_forbidden")["status"],"ABSTAIN")
    def test_treewidth_certificate_requires_valid_brute_force_bound(self):
        c=base(); c["treewidth_certificate"]={"connected_sets":[[0,1],[1,2]],"weights":[1,1]}; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="treewidth_lower_bound")["status"],"FAIL")
    def test_anticoncentration_requires_measured_definition_and_raw_data(self):
        c=base(); c["anticoncentration"]["status"]="claimed"; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="anticoncentration")["status"],"ABSTAIN")
    def test_ledger_caps_and_hashes(self):
        c=base(); c["resource_ledger"]["attempts"][0]["wall_time_s"]=3601; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="resource_ledger")["status"],"FAIL")
    def test_build1_family_rejected(self):
        c=base(); c["family"]="iqp_quadratic"; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="schema_family")["status"],"FAIL")
    def test_claimed_measured_scalars_still_abstain_without_frozen_estimators(self):\n        c=base(); c["contract_sha256"]=v.contract_digest(c)\n        statuses={x["name"]:x["status"] for x in v.verify(c)["checks"]}\n        self.assertEqual(statuses["a_metric"],"ABSTAIN")\n        self.assertEqual(statuses["anticoncentration"],"ABSTAIN")\n        self.assertEqual(statuses["chi4096"],"ABSTAIN")\n    def test_unmeasured_a_metric_abstains(self):
        c=base(); c["a_metric"]["status"]="inferred"; c["contract_sha256"]=v.contract_digest(c)
        self.assertEqual(next(x for x in v.verify(c)["checks"] if x["name"]=="a_metric")["status"],"ABSTAIN")

if __name__=="__main__": unittest.main()
