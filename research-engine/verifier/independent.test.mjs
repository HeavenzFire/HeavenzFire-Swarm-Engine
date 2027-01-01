import test from "node:test";
import assert from "node:assert/strict";
import { createReceipt, hashBytes } from "../core/receipt.mjs";
import { exactTreewidth } from "../core/treewidth.mjs";
import { validatePlanarEmbedding } from "../core/tait-graph.mjs";
import { independentlyVerifyReceipt, independentlyCheckEuler, independentlyComputeTreewidth } from "./independent.mjs";

function makeReceipt() {
  return createReceipt({
    schema_version: "1.0.0", experiment_id: "independent-check", timestamp_utc: "2026-12-31T00:00:00Z",
    git_repository: "HeavenzFire/HeavenzFire-Swarm-Engine", git_branch: "test",
    git_head: "b".repeat(40), engine_version: "0.1.0", verifier_version: "0.1.0",
    instance_hash: hashBytes("i"), input_hash: hashBytes("p"), seed: 1, parameters: {},
    raw_output_hash: hashBytes("o"), raw_artifact_uri: "artifact://test/o", wall_time_s: 0,
    machine: { runner: "test", architecture: "x64", operating_system: "linux" },
    units: {}, claimed_vs_measured: "calculated", baseline: null,
    verification: { status: "not_run", independent: false, checks: [] }, verdict: "abstain"
  });
}

test("independent receipt verifier catches mutation", () => {
  const receipt = makeReceipt();
  assert.equal(independentlyVerifyReceipt(receipt).valid, true);
  assert.equal(independentlyVerifyReceipt({ ...receipt, verdict: "pass" }).valid, false);
});

test("independent Euler calculation agrees on connected and disconnected fixtures", () => {
  const fixtures = [
    { vertices: [0,1,2], edges: [[0,1],[1,2],[2,0]], faces: 2 },
    { vertices: [0,1,2,3], edges: [[0,1],[2,3]], faces: 1 }
  ];
  for (const fixture of fixtures) {
    assert.equal(independentlyCheckEuler(fixture).valid, validatePlanarEmbedding(fixture).valid);
  }
});

test("independent exhaustive treewidth agrees on reference fixtures", () => {
  const fixtures = [
    { vertices: [0,1,2,3], edges: [[0,1],[1,2],[2,3]] },
    { vertices: [0,1,2,3], edges: [[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]] },
    { vertices: [0,1,2,3,4], edges: [[0,1],[1,2],[2,3],[3,4],[4,0]] }
  ];
  for (const fixture of fixtures) {
    const independent = independentlyComputeTreewidth(fixture.vertices, fixture.edges);
    const engine = exactTreewidth(fixture.vertices, fixture.edges);
    assert.equal(independent.treewidth, engine.treewidth);
  }
});
