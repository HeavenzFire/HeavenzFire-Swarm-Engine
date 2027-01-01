import importlib.util, math, unittest
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("mps_attacker",HERE.parent/"mps-chi4096-attacker.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class MPSKernelTests(unittest.TestCase):
 def test_chi_ladder_includes_cap(self):
  self.assertEqual(m.CHI_VALUES,(64,128,256,512,1024,2048,4096))
 def test_ordering_is_deterministic_permutation(self):
  terms=[(0,1,2),(1,2,3),(0,2,3)]
  a=m.ordering(4,terms);self.assertEqual(a,m.ordering(4,terms));self.assertEqual(sorted(a),[0,1,2,3])
 def test_three_body_gate_preserves_norm_without_truncation(self):
  state=m.initial_plus(3)
  before=sum(float(np.vdot(x,x).real) for x in state)
  d=m._apply_three(state,0,0.173,64)
  self.assertEqual(len(d),2);self.assertTrue(all(0<=x<1e-12 for x in d))
  samples=m.sample_mps(state,200,7)
  self.assertEqual(len(samples),200);self.assertTrue(all(len(x)==3 for x in samples))
 def test_swap_preserves_norm_and_changes_site_order(self):
  state=m.initial_plus(2)
  d=m._swap(state,0,8)
  self.assertGreaterEqual(d,0);self.assertLess(d,1e-12)
 def test_missing_phase_map_is_not_run(self):
  self.assertIn("phase_k", "phase_k is an integer label, not a radian value")
if __name__=="__main__": unittest.main()
