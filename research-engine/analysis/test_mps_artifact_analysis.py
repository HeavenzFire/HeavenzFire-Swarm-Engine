import copy
import unittest
from mps_artifact_analysis import SEEDS,N_VALUES,DENSITIES,ORDERINGS,CHI_VALUES,build_summary

def fixture():
    rows=[]
    for si,seed in enumerate(SEEDS):
      for n in N_VALUES:
       for di,density in enumerate(DENSITIES):
        digest=f"{si*1000+n*10+di+1:064x}"
        for ordering in ORDERINGS:
         for chi in CHI_VALUES:
          rows.append({"seed":seed,"circuit_sha256":digest,"n":n,"cubic_density":density,
            "ordering":ordering,"chi":chi,"mps_seconds":.1,"exact_seconds":.01,
            "raw_discarded_squared_weight_sum":0.,"relative_discarded_weight_sum":0.,
            "max_relative_discarded_weight":0.,"norm_before_normalization":1.,
            "pre_normalization_norm_deviation":0.,"state_fidelity":1.,"linear_xeb":0.,
            "max_scaled_ideal_probability":1.,"mps_probability_sum":1.,
            "truncation_count":1,"swap_count":0,"svd_decomposition_count":2,
            "svd_fallback_count":0,"svd_backend":"numpy"})
    groups=len(SEEDS)*len(N_VALUES)*len(DENSITIES)
    return {"complete":True,"seeds":list(SEEDS),"expected_circuit_groups":groups,
      "completed_circuit_groups":groups,"results":rows}

class AnalysisTests(unittest.TestCase):
    def test_complete_grid_and_seed_strata(self):
        s=build_summary(fixture())
        self.assertEqual((s["measurement_count"],s["unique_circuit_count"]),(324,36))
        self.assertEqual(len(s["per_seed_arm"]),324)
        self.assertEqual(len(s["across_seed_descriptive"]),108)
        self.assertEqual([s["per_seed"][x]["measurements"] for x in SEEDS],[108]*3)
    def test_partial_checkpoint_rejected(self):
        r=fixture(); r["complete"]=False
        with self.assertRaisesRegex(ValueError,"incomplete"): build_summary(r)
    def test_missing_cell_rejected(self):
        r=fixture(); r["results"].pop()
        with self.assertRaisesRegex(ValueError,"missing"): build_summary(r)
    def test_duplicate_cell_rejected(self):
        r=fixture(); r["results"][-1]=copy.deepcopy(r["results"][0])
        with self.assertRaisesRegex(ValueError,"duplicate"): build_summary(r)
    def test_nan_rejected(self):
        r=fixture(); r["results"][0]["linear_xeb"]=float("nan")
        with self.assertRaisesRegex(ValueError,"finite"): build_summary(r)
    def test_probability_sum_rejected(self):
        r=fixture(); r["results"][0]["mps_probability_sum"]=.5
        with self.assertRaisesRegex(ValueError,"normalized"): build_summary(r)
    def test_hash_consistency_rejected(self):
        r=fixture(); r["results"][0]["circuit_sha256"]="f"*64
        with self.assertRaisesRegex(ValueError,"hash differs"): build_summary(r)
    def test_svd_provenance_required(self):
        r=fixture(); del r["results"][0]["svd_backend"]
        with self.assertRaisesRegex(ValueError,"SVD backend"): build_summary(r)

if __name__=="__main__": unittest.main()
