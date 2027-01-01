import importlib.util, unittest
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("mps_attacker",HERE.parent.parent/"mps-chi4096-attacker.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class MPSKernelTests(unittest.TestCase):
 def test_chi_ladder_includes_cap(self):
  self.assertEqual(m.CHI_VALUES,(64,128,256,512,1024,2048,4096))
 def test_ordering_is_deterministic_permutation(self):
  terms=[(0,1,2),(1,2,3),(0,2,3)]
  a=m.ordering(4,terms);self.assertEqual(a,m.ordering(4,terms));self.assertEqual(sorted(a),[0,1,2,3])
 def test_three_body_gate_and_sampling(self):
  state=m.initial_plus(3)
  d=m._apply_three(state,0,0.173,64)
  self.assertEqual(len(d),2);self.assertTrue(all(0<=x<1e-12 for x in d))
  samples=m.sample_mps(state,200,7)
  self.assertEqual(len(samples),200);self.assertTrue(all(len(x)==3 for x in samples))
 def test_swap_preserves_product_state(self):
  state=m.initial_plus(2)
  d=m._swap(state,0,8)
  self.assertGreaterEqual(d,0);self.assertLess(d,1e-12)
  self.assertEqual(len(m.sample_mps(state,20,3)),20)
 def test_real_mps_circuit_execution_with_explicit_fixture_angles(self):
  terms=[{"vertices":[0,1,2],"phase_k":1},{"vertices":[1,2,3],"phase_k":2}]
  result=m.run_circuit(4,terms,{"1":0.2,"2":0.4},64,32,11)
  self.assertEqual(result["sample_count"],32)
  self.assertEqual(len(result["ordering"]),4)
  self.assertGreaterEqual(result["discarded_weight_sum"],0)
 def test_all_chi_values_execute_on_synthetic_fixture(self):
  terms=[{"vertices":[0,1,2],"phase_k":1}]
  for chi in m.CHI_VALUES:
   result=m.run_circuit(3,terms,{"1":0.17},chi,8,chi)
   self.assertEqual(result["chi"],chi)
   self.assertEqual(result["sample_count"],8)
if __name__=="__main__": unittest.main()
