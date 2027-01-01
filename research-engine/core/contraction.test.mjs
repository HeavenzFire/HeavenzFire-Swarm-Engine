import test from "node:test";
import assert from "node:assert/strict";
import { compareContractionOrders } from "./contraction.mjs";

test("reverse-time and min-fill use the same supplied graph", () => {
  const result = compareContractionOrders({
    vertices: [0,1,2,3,4],
    edges: [[0,1],[1,2],[2,3],[3,4],[4,0]],
    temporalOrder: [0,1,2,3,4]
  });
  assert.equal(result.sameInstance, true);
  assert.equal(result.reverseTime.order.join(","), "4,3,2,1,0");
  assert.ok(result.minFill.mergedWidth >= 0);
  assert.ok(result.reverseTime.modeledCost > 0);
  assert.match(result.units, /not measured runtime/);
});
