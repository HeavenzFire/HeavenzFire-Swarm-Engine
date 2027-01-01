import test from "node:test";
import assert from "node:assert/strict";
import { exactTreewidth, evaluateEliminationOrder, minFillOrder, reverseTimeOrder } from "./treewidth.mjs";

test("path graph has exact treewidth one", () => {
  const vertices = [0,1,2,3], edges = [[0,1],[1,2],[2,3]];
  assert.equal(exactTreewidth(vertices, edges).treewidth, 1);
  assert.equal(minFillOrder(vertices, edges).treewidthUpperBound, 1);
});

test("clique K4 has treewidth three", () => {
  const vertices = [0,1,2,3], edges = [];
  for (let i=0;i<4;i++) for(let j=i+1;j<4;j++) edges.push([i,j]);
  assert.equal(exactTreewidth(vertices, edges).treewidth, 3);
});

test("large exact request abstains and returns heuristic upper bound", () => {
  const vertices = Array.from({length:10},(_,i)=>i), edges = vertices.slice(1).map((v)=>[v-1,v]);
  const result = exactTreewidth(vertices, edges);
  assert.equal(result.exact, false);
  assert.equal(result.status, "abstain");
  assert.equal(result.upperBound, 1);
});

test("rejects incomplete orders; reverse-time is explicitly reversed", () => {
  assert.throws(() => evaluateEliminationOrder([0,1], [[0,1]], [0]), /complete permutation/);
  assert.deepEqual(reverseTimeOrder([0,1,2], [[0,1],[1,2]], [0,1,2]).order, [2,1,0]);
});
