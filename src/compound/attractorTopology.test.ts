import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildTransitionCounts,
  fullTransitionEdges,
  normalizeEdges,
  recurrentComponents,
  recurrentEdges,
  retentionMetrics,
  simpleCycles,
  sparseTopKEdges,
  stronglyConnectedComponents,
} from './attractorTopology.ts';

test('SCCs use directed reachability and deterministic component ordering', () => {
  const edges = normalizeEdges([[0, 1], [1, 2], [2, 0], [2, 3], [4, 4]]);
  assert.deepEqual(stronglyConnectedComponents([0, 1, 2, 3, 4], edges), [[0, 1, 2], [3], [4]]);
  assert.deepEqual(recurrentComponents([0, 1, 2, 3, 4], edges), [[0, 1, 2], [4]]);
  assert.deepEqual([...recurrentEdges([0, 1, 2, 3, 4], edges)].sort(), ['0:1', '1:2', '2:0', '4:4']);
});

test('canonical simple cycles are exact, directed, unique, and bounded by length', () => {
  const edges = normalizeEdges([
    [0, 1], [1, 2], [2, 0],
    [2, 3], [3, 4], [4, 2],
    [1, 0],
  ]);
  assert.deepEqual([...simpleCycles(edges, 2, 3)].sort(), ['0>1', '0>1>2', '2>3>4']);
  assert.throws(() => simpleCycles(edges, 2, 3, 1), /Cycle cap 1 exceeded/);
});

test('retention uses recurrent-edge and exact directed-cycle intersections', () => {
  const baseline = [[0, 1], [1, 2], [2, 0], [2, 3], [3, 4], [4, 2]] as const;
  const recovered = [[0, 1], [1, 2], [2, 0]] as const;
  const result = retentionMetrics([0, 1, 2, 3, 4], baseline, recovered);
  assert.equal(result.baselineRecurrentEdgeCount, 6);
  assert.equal(result.recoveredRecurrentEdgeCount, 3);
  assert.equal(result.baselineCycleCount, 2);
  assert.equal(result.recoveredCycleCount, 1);
  assert.equal(result.attractorTopologyRetention, 0.5);
  assert.equal(result.cycleRetention, 0.5);
  assert.deepEqual(result.baselineCycleLengthHistogram, { '3': 2 });
});

test('empty recurrent-edge and cycle baselines report null, not fabricated zero', () => {
  const result = retentionMetrics([0, 1, 2], [[0, 1], [1, 2]], [[0, 1]]);
  assert.equal(result.attractorTopologyRetention, null);
  assert.equal(result.cycleRetention, null);
});

test('a singleton self-loop is recurrent but excluded from 2+ node simple-cycle metric', () => {
  const result = retentionMetrics([7], [[7, 7]], [[7, 7]]);
  assert.equal(result.baselineRecurrentEdgeCount, 1);
  assert.equal(result.attractorTopologyRetention, 1);
  assert.equal(result.baselineCycleCount, 0);
  assert.equal(result.cycleRetention, null);
});

test('transition counts, full count-floor, and sparse top-k tie-breaks are deterministic', () => {
  const counts = buildTransitionCounts([0, 1, 0, 2, 0, 1, 0, 3]);
  assert.equal(counts.get('0:1'), 2);
  assert.equal(counts.get('0:2'), 1);
  assert.deepEqual([...fullTransitionEdges(counts, 2)].sort(), ['0:1', '1:0']);
  const ties = new Map([['0:3', 5], ['0:2', 5], ['0:1', 7], ['1:4', 1]]);
  assert.deepEqual([...sparseTopKEdges(ties, 2)].sort(), ['0:1', '0:2', '1:4']);
});

test('invalid node IDs, k values, count floors, and cycle bounds fail explicitly', () => {
  assert.throws(() => normalizeEdges([[-1, 2]]), /nonnegative/);
  assert.throws(() => buildTransitionCounts([0, Number.NaN]), /nonnegative/);
  assert.throws(() => sparseTopKEdges(new Map(), 0), /k must be >= 1/);
  assert.throws(() => fullTransitionEdges(new Map(), 0), /minCount must be >= 1/);
  assert.throws(() => simpleCycles(new Set(), 3, 2), /Invalid cycle bounds/);
});
