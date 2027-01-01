import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { tmpdir } from "node:os";
import { createReceipt, hashBytes } from "../core/receipt.mjs";
import { exactTreewidth } from "../core/treewidth.mjs";
import { independentlyComputeTreewidth, independentlyVerifyReceipt } from "./independent.mjs";

const vertices = [0, 1, 2, 3, 4];
const edges = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0]];
const input = { vertices, edges, algorithm: "exact-treewidth-v1" };

function executeAndVerify(reportedTreewidth) {
  const engineResult = exactTreewidth(vertices, edges);
  const rawOutput = { ...engineResult, treewidth: reportedTreewidth };
  const independent = independentlyComputeTreewidth(vertices, edges);
  const discrepancy = reportedTreewidth === independent.treewidth
    ? null
    : {
        kind: "independent-numerical-disagreement",
        expected: independent.treewidth,
        observed: reportedTreewidth,
        source_result: engineResult,
        reported_result: rawOutput
      };
  const checks = [
    { name: "receipt-integrity", status: "pass" },
    { name: "independent-treewidth-recomputation", status: discrepancy ? "fail" : "pass",
      expected: independent.treewidth, observed: reportedTreewidth }
  ];
  const receipt = createReceipt({
    schema_version: "1.0.0",
    experiment_id: "proof-loop-c5-treewidth",
    timestamp_utc: "2027-01-01T00:00:00.000Z",
    git_repository: "HeavenzFire/HeavenzFire-Swarm-Engine",
    git_branch: process.env.GITHUB_REF_NAME || "feat/heavenzfire-research-engine-contract-20261231",
    git_head: process.env.GITHUB_SHA || "e94c686b4edad3750857967a523da034565a4361",
    engine_version: "0.1.0",
    verifier_version: "independent-reference-0.1.0",
    instance_hash: hashBytes(JSON.stringify(input)),
    input_hash: hashBytes(JSON.stringify(input)),
    seed: null,
    parameters: { graph: "C5", vertices: 5, edges: 5 },
    raw_output_hash: hashBytes(JSON.stringify(rawOutput)),
    raw_artifact_uri: "ci-artifact://research-engine-proof/discrepancy.json",
    wall_time_s: 0,
    machine: { runner: "github-actions", architecture: "x64", operating_system: "ubuntu" },
    units: { treewidth: "edges-in-largest-elimination-neighborhood" },
    claimed_vs_measured: "calculated",
    baseline: null,
    verification: {
      status: discrepancy ? "failed" : "verified",
      independent: true,
      verifier_implementation: "research-engine/verifier/independent.mjs",
      checks,
      discrepancy_artifact_uri: discrepancy ? "ci-artifact://research-engine-proof/discrepancy.json" : null
    },
    verdict: discrepancy ? "fail" : "pass"
  });
  return {
    receipt,
    rawOutput,
    receiptIntegrity: independentlyVerifyReceipt(receipt).valid,
    independentlyComputedTreewidth: independent.treewidth,
    reportedTreewidth,
    discrepancy
  };
}

test("end-to-end proof loop passes a correct result and rejects a self-consistent corrupted result", () => {
  const correct = executeAndVerify(2);
  assert.equal(correct.receiptIntegrity, true);
  assert.equal(correct.independentlyComputedTreewidth, 2);
  assert.equal(correct.receipt.verdict, "pass");
  assert.equal(correct.discrepancy, null);

  // Deliberate fault injection: the result and its receipt hash agree with each
  // other, but the independently implemented algorithm disproves the number.
  const corrupted = executeAndVerify(3);
  assert.equal(corrupted.receiptIntegrity, true, "corrupted claim remains internally hash-consistent");
  assert.equal(corrupted.independentlyComputedTreewidth, 2);
  assert.equal(corrupted.receipt.verdict, "fail");
  assert.equal(corrupted.discrepancy.expected, 2);
  assert.equal(corrupted.discrepancy.observed, 3);

  const artifactPath = resolve(
    process.env.HF_PROOF_ARTIFACT_DIR || resolve(tmpdir(), "heavenzfire-research-proof"),
    "discrepancy.json"
  );
  mkdirSync(dirname(artifactPath), { recursive: true });
  const artifact = {
    proof: "deliberate-numerical-fault-injection",
    fixture: { vertices, edges },
    correct_result: {
      independently_computed_treewidth: correct.independentlyComputedTreewidth,
      verdict: correct.receipt.verdict,
      receipt_hash: correct.receipt.receipt_hash,
      receipt: correct.receipt,
      raw_output: correct.rawOutput
    },
    corrupted_result: {
      reported_treewidth: corrupted.reportedTreewidth,
      independently_computed_treewidth: corrupted.independentlyComputedTreewidth,
      receipt_integrity_valid: corrupted.receiptIntegrity,
      verdict: corrupted.receipt.verdict,
      receipt_hash: corrupted.receipt.receipt_hash,
      receipt: corrupted.receipt,
      raw_output: corrupted.rawOutput,
      discrepancy: corrupted.discrepancy
    },
    acceptance: "REJECT_CORRUPTED_RESULT"
  };
  writeFileSync(artifactPath, JSON.stringify(artifact, null, 2) + "\n", { flag: "w" });
  const persisted = JSON.parse(readFileSync(artifactPath, "utf8"));
  assert.equal(persisted.acceptance, "REJECT_CORRUPTED_RESULT");
  assert.equal(persisted.corrupted_result.discrepancy.observed, 3);
  assert.equal(persisted.corrupted_result.discrepancy.expected, 2);
  assert.equal(independentlyVerifyReceipt(persisted.correct_result.receipt).valid, true);
  assert.equal(independentlyVerifyReceipt(persisted.corrupted_result.receipt).valid, true);
  assert.equal(hashBytes(JSON.stringify(persisted.corrupted_result.raw_output)), persisted.corrupted_result.receipt.raw_output_hash);
});
