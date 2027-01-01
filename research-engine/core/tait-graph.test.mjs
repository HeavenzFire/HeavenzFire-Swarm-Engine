import test from "node:test";
import assert from "node:assert/strict";
import { validatePlanarEmbedding } from "./tait-graph.mjs";

test("triangle embedding includes outer face", () => {
  const result = validatePlanarEmbedding({ vertices: [0,1,2], edges: [[0,1],[1,2],[2,0]], faces: 2 });
  assert.equal(result.valid, true);
  assert.equal(result.components, 1);
  assert.equal(result.equivalentFaceCount, 2);
});

test("disconnected planar components use C in Euler relation", () => {
  const result = validatePlanarEmbedding({ vertices: [0,1,2,3], edges: [[0,1],[2,3]], faces: 1 });
  assert.equal(result.valid, true);
  assert.equal(result.components, 2);
});

test("rejects incorrect face count and unknown edge endpoints", () => {
  assert.equal(validatePlanarEmbedding({ vertices: [0,1,2], edges: [[0,1],[1,2],[2,0]], faces: 1 }).valid, false);
  assert.throws(() => validatePlanarEmbedding({ vertices: [0], edges: [[0,1]], faces: 1 }), /unknown vertex/);
});
