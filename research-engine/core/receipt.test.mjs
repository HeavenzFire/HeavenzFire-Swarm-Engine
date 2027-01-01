import test from "node:test";
import assert from "node:assert/strict";
import { createReceipt, hashBytes, verifyReceipt, verifyReceiptChain } from "./receipt.mjs";

const payload = (experiment_id) => ({
  schema_version: "1.0.0", experiment_id, timestamp_utc: "2026-12-31T00:00:00Z",
  git_repository: "HeavenzFire/HeavenzFire-Swarm-Engine", git_branch: "test/receipts",
  git_head: "a".repeat(40), engine_version: "0.1.0", verifier_version: "0.1.0",
  instance_hash: hashBytes("instance"), input_hash: hashBytes("input"), seed: 7,
  parameters: {}, raw_output_hash: hashBytes("output"), raw_artifact_uri: "artifact://test/output.json",
  wall_time_s: 0.01, machine: { runner: "node-test", architecture: "x64", operating_system: "linux" },
  units: {}, claimed_vs_measured: "measured", baseline: null,
  verification: { status: "not_run", independent: false, checks: [] }, verdict: "abstain"
});

test("receipt hash verifies and canonical key order is stable", () => {
  const a = createReceipt(payload("a"));
  const b = createReceipt({ ...payload("a"), parameters: {} });
  assert.equal(a.receipt_hash, b.receipt_hash);
  assert.equal(verifyReceipt(a).valid, true);
});

test("chain detects tampering and broken predecessor", () => {
  const first = createReceipt(payload("a"));
  const second = createReceipt(payload("b"), first.receipt_hash);
  assert.equal(verifyReceiptChain([first, second]).valid, true);
  const tampered = { ...second, verdict: "pass" };
  assert.equal(verifyReceiptChain([first, tampered]).valid, false);
});

test("rejects non-finite and unsupported values", () => {
  assert.throws(() => createReceipt({ ...payload("x"), parameters: { x: NaN } }), /finite/);
  assert.throws(() => createReceipt({ ...payload("x"), parameters: { x: undefined } }), /Undefined/);
});
