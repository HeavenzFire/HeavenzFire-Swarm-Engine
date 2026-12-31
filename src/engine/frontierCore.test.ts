import test from 'node:test';
import assert from 'node:assert/strict';
import { createSignedReceipt, sha256Hex } from './swarmCore.ts';
import {
  buildMerkleTreeFromReceipts,
  compareRunManifests,
  computeAimdConcurrency,
  computeLatencyHistogram,
  computeModelLeaderboard,
  generateMerkleProof,
  verifyMerkleProof,
} from './frontierCore.ts';
import type { RunManifestReport } from './swarmCore.ts';

function makeReceipt(seq: number, model = 'gemini-3.5-flash-lite', latencyMs = 1000, status: 'completed' | 'dlq' = 'completed') {
  return createSignedReceipt({
    runId: 'run-frontier-1',
    taskId: `task-${String(seq).padStart(5, '0')}`,
    sequence: seq,
    batchId: `batch-${String(Math.floor((seq - 1) / 4) + 1).padStart(4, '0')}`,
    status,
    providerId: model === 'gemini-3.5-flash-lite' ? 'gemini-flash-lite-primary' : 'gemini-hydrogen-pool',
    providerKind: 'gemini',
    model,
    prompt: `Prompt ${seq}`,
    output: status === 'completed' ? `Output ${seq}` : '',
    interactionId: null,
    latencyMs,
    attempts: 1,
    errorMessage: status === 'dlq' ? '429 RESOURCE_EXHAUSTED' : null,
  });
}

test('Merkle tree produces deterministic roots and validates/rejects inclusion proofs', () => {
  const receipts = [1, 2, 3, 4, 5].map((i) => makeReceipt(i));
  const treeA = buildMerkleTreeFromReceipts(receipts);
  const treeB = buildMerkleTreeFromReceipts([...receipts].reverse());
  assert.equal(treeA.root, treeB.root);
  assert.equal(treeA.leafCount, 5);
  assert.equal(treeA.depth, 3);

  for (const r of receipts) {
    const proof = generateMerkleProof(receipts, r.taskId);
    assert.ok(proof);
    assert.equal(proof.root, treeA.root);
    const verified = verifyMerkleProof(proof);
    assert.equal(verified.valid, true);
    assert.equal(verified.computedRoot, treeA.root);
  }

  const proof3 = generateMerkleProof(receipts, 'task-00003')!;
  const tamperedLeaf = { ...proof3, leafHash: sha256Hex('FORGED') };
  assert.equal(verifyMerkleProof(tamperedLeaf).valid, false);

  const tamperedStep = {
    ...proof3,
    steps: proof3.steps.map((s, idx) => (idx === 0 ? { ...s, hash: sha256Hex('BAD_SIBLING') } : s)),
  };
  assert.equal(verifyMerkleProof(tamperedStep).valid, false);
});

test('computeAimdConcurrency applies additive increase and multiplicative decrease correctly', () => {
  const inc = computeAimdConcurrency({
    currentLimit: 4,
    maxLimit: 12,
    recentSuccesses: 4,
    recentRateLimits: 0,
    recentAvgLatencyMs: 2500,
    targetLatencyMs: 8000,
  });
  assert.equal(inc.nextLimit, 5);
  assert.equal(inc.reason, 'additive-increase');

  const dec429 = computeAimdConcurrency({
    currentLimit: 10,
    maxLimit: 12,
    recentSuccesses: 2,
    recentRateLimits: 1,
    recentAvgLatencyMs: 2500,
  });
  assert.equal(dec429.nextLimit, 5);
  assert.equal(dec429.reason, 'multiplicative-decrease-429');

  const decLat = computeAimdConcurrency({
    currentLimit: 8,
    maxLimit: 12,
    recentSuccesses: 2,
    recentRateLimits: 0,
    recentAvgLatencyMs: 20000,
    targetLatencyMs: 8000,
  });
  assert.equal(decLat.nextLimit, 6);
  assert.equal(decLat.reason, 'multiplicative-decrease-latency');

  const clampMin = computeAimdConcurrency({
    currentLimit: 1,
    maxLimit: 12,
    recentSuccesses: 0,
    recentRateLimits: 3,
    recentAvgLatencyMs: 5000,
  });
  assert.equal(clampMin.nextLimit, 1);
});

test('computeLatencyHistogram, computeModelLeaderboard, and compareRunManifests compute accurate deltas', () => {
  const hist = computeLatencyHistogram([1000, 1500, 2000, 4000, 6000, 8000], 4);
  assert.equal(hist.length, 4);
  assert.equal(hist.reduce((a, b) => a + b.count, 0), 6);

  const receipts = [
    makeReceipt(1, 'gemini-3.5-flash-lite', 1200, 'completed'),
    makeReceipt(2, 'gemini-3.5-flash-lite', 2400, 'completed'),
    makeReceipt(3, 'gemini-hydrogen-pool', 5000, 'completed'),
    makeReceipt(4, 'gemini-hydrogen-pool', 7000, 'dlq'),
  ];
  const lb = computeModelLeaderboard(receipts, {
    'task-00001': {
      taskId: 'task-00001',
      score: 92,
      verdict: 'PASS',
      criticModel: 'gemini-3.5-flash-lite',
      rationale: 'Concrete falsifiable experiment.',
      latencyMs: 600,
      auditedAt: '2026-12-30T23:00:00.000Z',
    },
  });
  assert.equal(lb.length, 2);
  assert.equal(lb[0].model, 'gemini-3.5-flash-lite');
  assert.equal(lb[0].successRatePct, 100);
  assert.equal(lb[0].avgQualityScore, 92);
  assert.equal(lb[1].successRatePct, 50);

  const base: RunManifestReport = {
    schemaVersion: '1.0.0',
    generatedAt: '2026-12-30T23:00:00.000Z',
    runId: 'run-base',
    name: 'Barrier Baseline',
    status: 'completed',
    campaignId: 'compute-arch',
    modelId: 'gemini-3.5-flash-lite',
    modelsUsed: ['gemini-3.5-flash-lite'],
    settings: {
      totalTasks: 12,
      batchSize: 4,
      batchCount: 3,
      requestedWorkers: 12,
      effectiveConcurrency: 12,
      admittedSlotsAtStart: 14,
      maxRetries: 2,
      baseBackoffMs: 350,
      taskTimeoutMs: 20000,
    },
    counts: { total: 12, completed: 12, dlq: 0, running: 0, queued: 0 },
    timestamps: {
      createdAt: '',
      startedAt: '',
      updatedAt: '',
      finishedAt: '',
      activeElapsedMs: 19200,
    },
    performance: {
      avgLatencyMs: 4272,
      p50LatencyMs: 3782,
      p95LatencyMs: 7066,
      p99LatencyMs: 7066,
      tasksPerSec: 0.62,
    },
    backpressure: { retriesExecuted: 0, backoffWaitMsTotal: 0, nodeCooldownHits: 0, capacityGap: 0 },
    batches: [],
    hashes: {
      manifestInputHash: '',
      walSha256: '',
      receiptChainRootSha256: '',
      verifiedReceipts: 12,
      totalReceipts: 12,
      allReceiptsValid: true,
    },
    dlqSummary: { totalDlq: 0, requeuedCount: 0, byReasonCode: {}, taskIds: [] },
  };
  const cand: RunManifestReport = {
    ...base,
    runId: 'run-pipe',
    name: 'Pipelined AIMD',
    timestamps: { ...base.timestamps, activeElapsedMs: 8000 },
    performance: {
      avgLatencyMs: 3100,
      p50LatencyMs: 2800,
      p95LatencyMs: 5200,
      p99LatencyMs: 5200,
      tasksPerSec: 1.5,
    },
  };

  const diff = compareRunManifests(base, cand);
  assert.equal(diff.deltas.winner, 'candidate');
  assert.equal(diff.deltas.throughputRatio, 2.42);
  assert.ok((diff.deltas.p50DeltaPct ?? 0) < 0);
  assert.equal(diff.deltas.dlqRateDeltaPts, 0);
});
