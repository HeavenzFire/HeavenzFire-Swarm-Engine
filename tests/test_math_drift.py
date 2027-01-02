import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from math_drift import classify,drift_score,evaluate,verify_receipts
EXPECTED={"Psi":"0.7","chi":"0.2","Q":3,"L":"D-A","S":"-Tr(rho log rho)"}
class MathDriftTests(unittest.TestCase):
 def test_exact_math_signature_zero(self):self.assertEqual(drift_score(EXPECTED,"Ψ=0.7; χ=0.2; Q=3; L=D-A; S=-Tr(ρlogρ)")["drift"],0.0)
 def test_word_aliases_preserve_signature(self):self.assertEqual(drift_score(EXPECTED,"psi 0.7 chi 0.2 Q 3 L D minus A S minus trace (rho log rho)")["drift"],0.0)
 def test_changed_constant_increases_drift(self):
  good=drift_score(EXPECTED,"Ψ=0.7 χ=0.2 Q=3 L=D-A S=-Tr(ρlogρ)");bad=drift_score(EXPECTED,"Ψ=0.9 χ=0.2 Q=3 L=D-A S=-Tr(ρlogρ)")
  self.assertGreater(bad["drift"],good["drift"])
 def test_output_classes(self):
  self.assertEqual(classify("",EXPECTED),"blank");self.assertEqual(classify("I cannot assist with that.",EXPECTED),"refusal")
  self.assertEqual(classify(json.dumps({"invariants":EXPECTED}),EXPECTED),"structured");self.assertEqual(classify("Ψ=0.7",EXPECTED),"partial");self.assertEqual(classify("{}",EXPECTED),"partial")
 def test_paired_report_and_chain(self):
  rows=[{"task_id":"a","arm":"math","expected":EXPECTED,"output":json.dumps({"invariants":EXPECTED})},{"task_id":"a","arm":"words","expected":EXPECTED,"output":"I cannot assist."},{"task_id":"b","arm":"math","expected":EXPECTED,"output":""},{"task_id":"b","arm":"words","expected":EXPECTED,"output":"psi 0.7 chi 0.2 Q 3 L D-A S -Tr (rho log rho)"}]
  report,receipts=evaluate(rows);self.assertEqual(report["paired_tasks"],2);self.assertEqual(report["arms"]["math"]["structured_rate"],0.5);self.assertEqual(report["arms"]["math"]["blank_rate"],0.5);self.assertEqual(report["arms"]["words"]["refusal_rate"],0.5)
  self.assertEqual(len(receipts),4);self.assertTrue(verify_receipts(receipts));self.assertIsNotNone(report["paired_delta_math_minus_words"])
 def test_tamper_rejected(self):
  _,rows=evaluate([{"task_id":"a","arm":"math","expected":EXPECTED,"output":"Ψ=0.7"}]);rows[0]["classification"]="tampered";self.assertFalse(verify_receipts(rows))
 def test_duplicate_arm_rejected(self):
  row={"task_id":"a","arm":"math","expected":EXPECTED,"output":"Ψ=0.7"}
  with self.assertRaisesRegex(ValueError,"duplicate_task_arm"):evaluate([row,row])

 def test_48_paired_instances_and_96_receipts(self):
  rows=[]
  for i in range(48):
   rows.append({"task_id":f"instance-{i:02d}","arm":"math","expected":EXPECTED,"output":"Ψ=0.7; χ=0.2; Q=3; L=D-A; S=-Tr(ρlogρ)"})
   rows.append({"task_id":f"instance-{i:02d}","arm":"words","expected":EXPECTED,"output":"psi 0.7 chi 0.2 Q 3 L D minus A S minus trace (rho log rho)"})
  report,receipts=evaluate(rows)
  self.assertEqual(report["paired_tasks"],48)
  self.assertEqual(report["unpaired_tasks"],0)
  self.assertEqual(len(receipts),96)
  self.assertEqual(report["arms"]["math"]["mean_drift"],0.0)
  self.assertEqual(report["arms"]["words"]["mean_drift"],0.0)
  self.assertEqual(report["arms"]["math"]["blank_rate"],0.0)
  self.assertEqual(report["arms"]["words"]["blank_rate"],0.0)
  self.assertEqual(report["arms"]["math"]["refusal_rate"],0.0)
  self.assertEqual(report["arms"]["words"]["refusal_rate"],0.0)
  self.assertEqual(report["arms"]["math"]["structured_rate"],0.0)
  self.assertEqual(report["arms"]["words"]["structured_rate"],0.0)
  self.assertEqual(report["arms"]["math"]["partial_rate"],1.0)
  self.assertEqual(report["arms"]["words"]["partial_rate"],1.0)
  self.assertEqual(report["paired_delta_math_minus_words"],0.0)
  self.assertTrue(report["receipt_chain_valid"])
  self.assertTrue(verify_receipts(receipts))

 def test_q_must_be_integer(self):
  row={"task_id":"a","arm":"math","expected":{**EXPECTED,"Q":"3"},"output":"Ψ=0.7"}
  with self.assertRaisesRegex(ValueError,"Q_must_be_integer"):evaluate([row])
 def test_paired_contract_is_constant(self):
  altered={**EXPECTED,"chi":"0.9"}
  rows=[{"task_id":"a","arm":"math","expected":EXPECTED,"output":"Ψ=0.7"},
        {"task_id":"a","arm":"words","expected":altered,"output":"psi 0.7"}]
  with self.assertRaisesRegex(ValueError,"expected_contract_mismatch"):evaluate(rows)
if __name__=="__main__":unittest.main()
