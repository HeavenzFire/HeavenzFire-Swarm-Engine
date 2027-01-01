import importlib.util,itertools,math,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,HERE/path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=load("candidate_gen","../cubic-generator.py");v=load("candidate_verifier","../independent-verifier.py")
class CandidateTests(unittest.TestCase):
 def test_full_size_density_matrix(self):
  self.assertEqual(g.SIZES,(30,40,50))
  for n in g.SIZES:
   for d in g.DENSITIES_BP:
    c=g.build(n,d);self.assertGreaterEqual(len(c["cubic_terms"])*4,math.comb(n,3))
 def test_k26_lower_bound_certificate(self):
  for n in g.SIZES:
   t=[tuple(x["vertices"]) for x in g.build(n)["cubic_terms"]]
   pairs={(a,b) for q in t for a,b in itertools.combinations(q,2)}
   self.assertEqual(pairs,set(itertools.combinations(range(n),2)))
   self.assertEqual(g.build(n)["graph_certificate"]["exact_treewidth"],n-1)
 def test_elimination_upper_bound(self):
  for n in g.SIZES:
   c=g.build(n);order,width=g.min_fill_order(n,[tuple(x["vertices"]) for x in c["cubic_terms"]])
   self.assertEqual(order,c["graph_certificate"]["elimination_order"]);self.assertEqual(width,c["graph_certificate"]["treewidth_upper_bound"])
 def test_independent_verifier_all_n_and_density_points(self):
  for n in g.SIZES:
   for d in g.DENSITIES_BP:self.assertEqual(v.verify(g.build(n,d))["status"],"PASS")
 def test_verifier_rejects_mutated_phase(self):
  c=g.build(30);c["cubic_terms"][0]["phase_k"]=(c["cubic_terms"][0]["phase_k"]+1)%9
  with self.assertRaises(ValueError):v.verify(c)
 def test_verifier_rejects_duplicate_and_family_mutation(self):
  c=g.build(30);c["cubic_terms"].append(c["cubic_terms"][0])
  with self.assertRaises(ValueError):v.verify(c)
  c=g.build(30);c["family"]="iqp_quadratic"
  with self.assertRaises(ValueError):v.verify(c)
 def test_canonical_jcs_subset_and_float_rejection(self):
  self.assertEqual(g.canonical_bytes({"z":1,"a":2}),b'{"a":2,"z":1}')
  with self.assertRaises(TypeError):g.canonical_bytes({"delta":0.15})
 def test_contract_identity_and_density_are_deterministic(self):
  a=g.build(30,3000);b=g.build(30,3000)
  self.assertEqual(g.canonical_bytes(a),g.canonical_bytes(b));self.assertEqual(a["circuit_sha256"],b["circuit_sha256"])
 def test_exact_treewidth_29_39_49_across_density_sweep(self):
  expected={30:29,40:39,50:49}
  for n,tw in expected.items():
   for density in g.DENSITIES_BP:
    result=v.verify(g.build(n,density))
    self.assertEqual(result["status"],"PASS")
    self.assertEqual(result["treewidth_lower_bound"],tw)
    self.assertEqual(result["treewidth_upper_bound"],tw)
    self.assertEqual(result["exact_treewidth"],tw)
 def test_rejects_target_mutations(self):
  mutations=[("cubic_density_min","0.24"),("treewidth_lower_bound_min",24),
             ("delta","0.16"),("a","0.499"),("anticoncentration_A2","2.001"),
             ("mps_chi_max",4095)]
  for key,value in mutations:
   c=g.build(30);c["candidate_targets"][key]=value
   with self.subTest(key=key),self.assertRaises(ValueError):v.verify(c)
 def test_rejects_target_semantics_mutation(self):
  c=g.build(30);c["target_semantics"]["a"]="invented-observable"
  with self.assertRaises(ValueError):v.verify(c)
 def test_rejects_non_cubic_or_nested_support(self):
  c=g.build(30);c["cubic_terms"][0]["vertices"]=[0,1]
  with self.assertRaises(ValueError):v.verify(c)
 def test_rejects_missing_primal_edge_count(self):
  c=g.build(30);c["graph_certificate"]["primal_edge_count"]-=1
  with self.assertRaises(ValueError):v.verify(c)
 def test_rejects_invalid_elimination_order(self):
  c=g.build(30);c["graph_certificate"]["elimination_order"][0]=c["graph_certificate"]["elimination_order"][1]
  with self.assertRaises(ValueError):v.verify(c)
 def test_rejects_nested_policy_and_interaction_order_mutations(self):
  c=g.build(30);c["nesting_policy"]="allow_nested"
  with self.assertRaises(ValueError):v.verify(c)
  c=g.build(30);c["interaction_order"]=2
  with self.assertRaises(ValueError):v.verify(c)
 def test_rejects_circuit_hash_mutation(self):
  c=g.build(30);c["circuit_sha256"]="sha256:"+"0"*64
  with self.assertRaises(ValueError):v.verify(c)
if __name__=="__main__":unittest.main()
