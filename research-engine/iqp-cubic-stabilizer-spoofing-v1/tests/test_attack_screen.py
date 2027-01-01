import importlib.util, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
screen=load("attack_screen",HERE/"attack-screen.py")
verify=load("attack_verifier",HERE/"independent-verifier.py")
candidate=load("candidate_gen",HERE.parent/"iqp-cubic-advantage-candidate-v1"/"cubic-generator.py")

class AttackerScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle={"schema":candidate.SCHEMA,"version":"iqp-cubic-advantage-candidate-v1",
            "circuits":[candidate.build(n,d) for n in (30,40,50) for d in (2500,3000,3500)]}
        cls.receipt=screen.build_receipt(cls.bundle,"test-head","test-run")

    def test_required_matrix_and_hard_contract_are_preserved(self):
        self.assertEqual(len(self.receipt["circuits"]),9)
        self.assertEqual(self.receipt["hard_contract"]["treewidth_min"],25)
        self.assertEqual(self.receipt["hard_contract"]["cubic_density_min"],"0.25")
        self.assertTrue(self.receipt["hard_contract"]["nested_cubic_forbidden"])
        self.assertEqual(self.receipt["hard_contract"]["delta"],"0.15")
        self.assertEqual(self.receipt["hard_contract"]["a"],"0.498")
        self.assertEqual(self.receipt["hard_contract"]["anticoncentration_A2"],"2.000")
        self.assertEqual(self.receipt["hard_contract"]["mps_chi_max"],4096)

    def test_stabilizer_predicate_rejects_nonzero_phase(self):
        c=candidate.build(30,2500)
        pred=screen.stabilizer_predicate(c)
        self.assertEqual(pred["status"],"NOT_APPLICABLE")
        self.assertFalse(pred["predicate_proven"])
        self.assertGreater(pred["non_clifford_phase_count"],0)

    def test_zero_phase_circuit_is_only_applicable_not_executed(self):
        c=candidate.build(30,2500)
        c["cubic_terms"]=[dict(term,phase_k=0) for term in c["cubic_terms"]]
        pred=screen.stabilizer_predicate(c)
        self.assertEqual(pred["status"],"APPLICABLE")
        row=screen.build_receipt({"circuits":[c]})["circuits"][0]
        self.assertEqual(row["arms"]["stabilizer"]["status"],"NOT RUN")

    def test_all_unimplemented_attackers_remain_not_run(self):
        for row in self.receipt["circuits"]:
            self.assertEqual(row["arms"]["low_rank_mps"]["status"],"NOT RUN")
            self.assertEqual(row["arms"]["low_rank_mps"]["chi_max"],4096)
            self.assertEqual(row["arms"]["pauli_path"]["status"],"NOT RUN")
            self.assertEqual(row["arms"]["spoofing"]["status"],"NOT RUN")
            self.assertEqual(row["resource_ledger"]["status"],"NOT RUN")
            self.assertEqual(row["scores"]["xeb"]["status"],"UNAVAILABLE")
            self.assertEqual(row["scores"]["tvd"]["status"],"UNAVAILABLE")

    def test_verifier_accepts_abstaining_receipt(self):
        self.assertEqual(verify.verify_contracts(self.bundle),9)
        self.assertEqual(verify.verify_receipt(self.receipt,self.bundle)["benchmark_verdict"],"ABSTAIN")

    def test_verifier_rejects_verdict_promotion(self):
        bad=json.loads(json.dumps(self.receipt));bad["benchmark_verdict"]="PASS"
        with self.assertRaisesRegex(ValueError,"promotion forbidden"):verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_forged_xeb_and_resource_attempt(self):
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["scores"]["xeb"]={"status":"PASS","value":0.5,"reason":None}
        with self.assertRaisesRegex(ValueError,"XEB promoted"):verify.verify_receipt(bad,self.bundle)
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["resource_ledger"]["attempts"]=[{"status":"complete"}]
        with self.assertRaisesRegex(ValueError,"resource ledger falsely"):verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_missing_arm_and_mutated_chi(self):
        bad=json.loads(json.dumps(self.receipt));del bad["circuits"][0]["arms"]["pauli_path"]
        with self.assertRaisesRegex(ValueError,"attacker matrix incomplete"):verify.verify_receipt(bad,self.bundle)
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["arms"]["low_rank_mps"]["chi_max"]=8192
        with self.assertRaisesRegex(ValueError,"MPS execution/chi cap"):verify.verify_receipt(bad,self.bundle)

    def test_verifier_recomputes_stabilizer_predicate_from_candidate(self):
        bad=json.loads(json.dumps(self.receipt))
        bad["circuits"][0]["arms"]["stabilizer"]["applicability"]["status"]="APPLICABLE"
        with self.assertRaisesRegex(ValueError,"predicate mismatch against candidate"):
            verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_integer_zero_for_boolean_predicate(self):
        bad=json.loads(json.dumps(self.receipt))
        bad["circuits"][0]["arms"]["stabilizer"]["applicability"]["predicate_proven"]=0
        with self.assertRaisesRegex(ValueError,"field types invalid"):
            verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_receipt_circuit_hash_mismatch(self):
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["circuit_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"circuit hash does not match"):
            verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_receipt_treewidth_or_density_mismatch(self):
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["treewidth_lower_bound"]+=1
        with self.assertRaisesRegex(ValueError,"treewidth receipt does not match"):
            verify.verify_receipt(bad,self.bundle)
        bad=json.loads(json.dumps(self.receipt));bad["circuits"][0]["cubic_density_numerator"]+=1
        with self.assertRaisesRegex(ValueError,"density receipt does not match"):
            verify.verify_receipt(bad,self.bundle)

    def test_verifier_rejects_receipt_digest_spoof(self):
        bad=json.loads(json.dumps(self.receipt));bad["hard_contract"]["delta"]="0.14"
        with self.assertRaisesRegex(ValueError,"hard contract mutated"):verify.verify_receipt(bad,self.bundle)

    def test_xeb_tvd_require_independent_oracle_attestation(self):
        p=[0.5,0.5];samples=["0","1"]
        with self.assertRaisesRegex(ValueError,"attestation"):screen.linear_xeb(samples,p)
        with self.assertRaisesRegex(ValueError,"attestation"):screen.tvd(samples,p)
        self.assertAlmostEqual(screen.linear_xeb(samples,p,oracle_independently_attested=True),0.0)
        self.assertAlmostEqual(screen.tvd(samples,p,oracle_independently_attested=True),0.0)

if __name__=="__main__":unittest.main()
