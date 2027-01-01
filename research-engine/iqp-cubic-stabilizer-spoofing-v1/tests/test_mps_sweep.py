import importlib.util, itertools, unittest, json, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("mps_sweep",HERE.parent/"mps-sweep.py")
mps=importlib.util.module_from_spec(spec);spec.loader.exec_module(mps)

class MPSSweepTests(unittest.TestCase):
    def circuit(self,n,terms):
        return {"n":n,"circuit_sha256":"sha256:"+"a"*64,"cubic_terms":terms}

    def test_three_body_gate_matches_exact_iqp_state(self):
        for n in (3,4,5,7):
            terms=[{"vertices":[0,1,2],"phase_k":2}]
            if n>=4:terms.append({"vertices":[0,n-2,n-1],"phase_k":5})
            c=self.circuit(n,terms);reference=mps.exact_state(c);engine=mps.MPS(n,32)
            for term in terms:engine.cubic(*term["vertices"],term["phase_k"])
            engine.final_hadamards()
            self.assertGreater(engine.fidelity(reference),1-1e-10)

    def test_canonical_bond_update_preserves_exact_state(self):
        c=self.circuit(7,[{"vertices":[0,3,6],"phase_k":5},{"vertices":[1,4,5],"phase_k":2}])
        reference=mps.exact_state(c);engine=mps.MPS(7,64)
        for term in c["cubic_terms"]:engine.cubic(*term["vertices"],term["phase_k"])
        engine.final_hadamards()
        self.assertGreater(engine.fidelity(reference),1-1e-10)
        self.assertTrue(all(__import__("numpy").isfinite(t).all() for t in engine.a))

    def test_preflight_uses_conservative_cubic_svd_bound(self):
        gates=100
        flops,_=mps.preflight(30,gates,16)
        self.assertEqual(flops,gates*20*(2*16)**3)
        self.assertGreater(flops,gates*(4/3)*(2*16)**3)

    def test_nonlocal_gate_routing_matches_exact_reference(self):
        c=self.circuit(8,[{"vertices":[0,3,7],"phase_k":4}])
        reference=mps.exact_state(c);engine=mps.MPS(8,32);engine.cubic(0,3,7,4);engine.final_hadamards()
        self.assertGreater(engine.fidelity(reference),1-1e-10)

    def test_low_chi_truncation_is_recorded(self):
        terms=[{"vertices":list(t),"phase_k":(sum(t)%8)+1}
            for t in itertools.islice(itertools.combinations(range(8),3),30)]
        engine=mps.MPS(8,2)
        for term in terms:engine.cubic(*term["vertices"],term["phase_k"])
        self.assertTrue(engine.discarded)
        self.assertGreater(sum(engine.discarded),0.0)

    def test_sampling_is_deterministic_and_valid(self):
        first=mps.MPS(5,16);first.cubic(0,2,4,3);first.final_hadamards()
        samples_a=first.sample(100,b"fixed-seed")
        second=mps.MPS(5,16);second.cubic(0,2,4,3);second.final_hadamards()
        samples_b=second.sample(100,b"fixed-seed")
        self.assertEqual(samples_a,samples_b)
        self.assertTrue(all(len(x)==5 and not(set(x)-{"0","1"}) for x in samples_a))

    def test_dense_reference_refuses_n_above_12(self):
        with self.assertRaisesRegex(ValueError,"limited to n<=12"):
            mps.exact_state(self.circuit(13,[]))

    def test_mps_verifier_reports_missing_receipt_as_structured_failure(self):
        verifier=HERE.parent/"mps-independent-verifier.py"
        with tempfile.TemporaryDirectory() as d:
            result=subprocess.run([sys.executable,str(verifier),"--receipt",str(Path(d)/"missing.json"),
                "--contracts",str(Path(d)/"missing-contracts.json"),"--samples",d],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stderr)["error_type"],"FileNotFoundError")

    def test_mps_verifier_reports_malformed_json_as_structured_failure(self):
        verifier=HERE.parent/"mps-independent-verifier.py"
        with tempfile.TemporaryDirectory() as d:
            receipt=Path(d)/"bad.json";receipt.write_text("{bad",encoding="utf-8")
            contracts=Path(d)/"contracts.json";contracts.write_text("{}",encoding="utf-8")
            result=subprocess.run([sys.executable,str(verifier),"--receipt",str(receipt),
                "--contracts",str(contracts),"--samples",d],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stderr)["error_type"],"JSONDecodeError")

    def test_preflight_rejects_chi_4096_without_allocating(self):
        flops,memory=mps.preflight(30,81600,4096)
        self.assertGreater(flops,mps.FLOP_PREFLIGHT_CAP)
        self.assertGreater(memory,0)

if __name__=="__main__":unittest.main()
