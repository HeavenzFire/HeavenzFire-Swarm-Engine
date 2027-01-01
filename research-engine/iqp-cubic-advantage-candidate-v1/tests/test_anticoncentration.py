import importlib.util,unittest
from pathlib import Path
p=Path(__file__).resolve().parent/"../anticoncentration.py"
s=importlib.util.spec_from_file_location("anti",p);anti=importlib.util.module_from_spec(s);s.loader.exec_module(anti)
class AnticoncentrationTests(unittest.TestCase):
 def test_uniform_exact_distribution_has_A2_one(self):
  self.assertAlmostEqual(anti.exact_collision_moment([.25]*4),1.0)
 def test_biased_exact_distribution(self):
  self.assertAlmostEqual(anti.exact_collision_moment([.5,.5]),1.0)
 def test_collision_requires_iid_attestation(self):
  with self.assertRaises(ValueError):anti.collision_estimate(["00","01"],2)
 def test_invalid_samples_rejected(self):
  with self.assertRaises(ValueError):anti.collision_estimate(["0x","01"],2,iid_attested=True)
 def test_collision_estimator_known_extreme(self):
  self.assertEqual(anti.collision_estimate(["00","00","00"],2,iid_attested=True),4.0)
 def test_normalization_required(self):
  with self.assertRaises(ValueError):anti.exact_collision_moment([.2,.2])
if __name__=="__main__":unittest.main()
