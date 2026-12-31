import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {
  buildDlqSummary,
  buildRunManifestReport,
  buildSynthesisPrompt,
  buildTaskBatches,
  buildTaskManifest,
  classifyDlqReasonCode,
  computeAdmittedCapacity,
  computeBackoffMs,
  computeTelemetryMetrics,
  createSignedReceipt,
  parseAndRecoverWal,
  parseCustomTaskInputs,
  RESEARCH_CAMPAIGNS,
  sha256Hex,
  verifyReceiptIntegrity,
  type InferenceNodeState,
  type TaskReceipt,
} from './swarmCore.ts';

test('sha256Hex matches Node crypto SHA-256 across edge inputs', () => {
  const samples = [
    '',
    'abc',
    'HeavenzFire Durable 10,000-Task Swarm Engine',
    JSON.stringify({ taskId: 'task-00001', latencyMs: 412, unicode: '⚡' }),
  ];
  for (const s of samples) {
    const expected = crypto.createHash('sha256').update(s, 'utf8').digest('hex');
    assert.equal(sha256Hex(s), expected);
  }
});

test('batching assigns deterministic batch IDs and partitions 12 tasks into 3 batches of 4', () => {
  const manifest = buildTaskManifest('run-batch-1', 12, '', {
    campaignId: 'compute-arch',
    batchSize: 4,
  });
  assert.equal(manifest.length, 12);
  assert.equal(manifest[0].batchId, 'batch-0001');
  assert.equal(manifest[3].batchId, 'batch-0001');
  assert.equal(manifest[4].batchId, 'batch-0002');
  assert.equal(manifest[11].batchId, 'batch-0003');

  const batches = buildTaskBatches(manifest, 4);
  assert.equal(batches.length, 3);
  assert.equal(batches[0].tasks.length, 4);
  assert.equal(batches[2].batchId, 'batch-0003');
  assert.equal(batches[2].tasks[3].taskId, 'task-00012');
});

test('concurrency cap never exceeds admitted operational slots during execution', async () => {
  const nodes: InferenceNodeState[] = [
    {
      id: 'gemini-flash-lite-primary',
      name: 'Gemini 3.5 Flash-Lite Swarm Pool',
      provider: 'gemini',
      endpoint: 'https://generativelanguage.googleapis.com',
      model: 'gemini-3.5-flash-lite',
      configuredWorkers: 12,
      operationalSlots: 6,
      admissionStatus: 'admitted',
      lastProbeAt: '2026-12-30T22:00:00.000Z',
      probeLatencyMs: 210,
      admissionNote: 'Admitted 6 slots',
      enabled: true,
      completedCount: 0,
      failedCount: 0,
    },
    {
      id: 'ollama-lan-node',
      name: 'LAN Ollama Node',
      provider: 'ollama',
      endpoint: 'http://127.0.0.1:11434',
      model: 'llama3.2:3b',
      configuredWorkers: 4,
      operationalSlots: 4,
      admissionStatus: 'offline',
      lastProbeAt: '2026-12-30T22:00:00.000Z',
      probeLatencyMs: null,
      admissionNote: 'ECONNREFUSED',
      enabled: true,
      completedCount: 0,
      failedCount: 0,
    },
  ];

  const cap = computeAdmittedCapacity(nodes, 12);
  assert.equal(cap.configuredWorkersTotal, 16);
  assert.equal(cap.admittedNodesCount, 1);
  assert.equal(cap.operationalSlotsTotal, 6);
  assert.equal(cap.effectiveConcurrency, 6);
  assert.equal(cap.capacityGap, 6);

  // Bounded worker pool invariant check
  let inFlight = 0;
  let peakInFlight = 0;
  const items = Array.from({ length: 14 }, (_, i) => i);
  let cursor = 0;
  const worker = async () => {
    while (true) {
      const idx = cursor++;
      if (idx >= items.length) break;
      inFlight += 1;
      peakInFlight = Math.max(peakInFlight, inFlight);
      await new Promise((r) => setTimeout(r, 5));
      inFlight -= 1;
    }
  };
  await Promise.all(Array.from({ length: cap.effectiveConcurrency }, () => worker()));
  assert.ok(peakInFlight <= cap.effectiveConcurrency);
  assert.equal(peakInFlight, 6);
});

test('signed receipts verify cleanly, support legacy receipts, and detect tampering', () => {
  const receipt = createSignedReceipt({
    runId: 'run-verify-1',
    taskId: 'task-00001',
    sequence: 1,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: 'Classify task-00001',
    output: 'Severity: nominal. Action: retain shard.',
    interactionId: 'int_abc123',
    latencyMs: 325,
    attempts: 1,
    errorMessage: null,
    completedAt: '2026-12-30T22:00:00.000Z',
  });

  const ok = verifyReceiptIntegrity(receipt);
  assert.equal(ok.valid, true);
  assert.equal(ok.promptMatch, true);
  assert.equal(ok.outputMatch, true);
  assert.equal(ok.receiptMatch, true);

  const tampered = { ...receipt, output: 'TAMPERED OUTPUT' };
  const bad = verifyReceiptIntegrity(tampered);
  assert.equal(bad.valid, false);
  assert.equal(bad.outputMatch, false);
  assert.equal(bad.receiptMatch, false);

  // Legacy receipt without batchId / reasonCode must still verify
  const legacyReceipt = createSignedReceipt({
    runId: 'run-legacy',
    taskId: 'task-00001',
    sequence: 1,
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: 'Legacy prompt',
    output: 'Legacy output',
    interactionId: null,
    latencyMs: 500,
    attempts: 1,
    errorMessage: null,
  });
  assert.equal(legacyReceipt.batchId, undefined);
  assert.equal(verifyReceiptIntegrity(legacyReceipt).valid, true);
});

test('DLQ reason codes, attempt history, WAL tail recovery, and replay reconciliation work end-to-end', () => {
  assert.equal(classifyDlqReasonCode('429 RESOURCE_EXHAUSTED'), 'RATE_LIMIT_429');
  assert.equal(classifyDlqReasonCode('Gemini request timed out after 20000ms'), 'TIMEOUT');
  assert.equal(classifyDlqReasonCode('connect ECONNREFUSED 127.0.0.1:11434'), 'NETWORK_ERROR');

  const manifest = buildTaskManifest('run-wal-1', 3, '', { batchSize: 2 });
  const r1 = createSignedReceipt({
    runId: 'run-wal-1',
    taskId: 'task-00001',
    sequence: 1,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: manifest[0].prompt,
    output: 'o1',
    interactionId: 'i1',
    latencyMs: 120,
    attempts: 1,
    errorMessage: null,
  });

  const r2Dlq = createSignedReceipt({
    runId: 'run-wal-1',
    taskId: 'task-00002',
    sequence: 2,
    batchId: 'batch-0001',
    status: 'dlq',
    providerId: 'gemini-helium-primary',
    providerKind: 'gemini',
    model: 'gemini-helium',
    prompt: manifest[1].prompt,
    output: '',
    interactionId: null,
    latencyMs: 400,
    attempts: 2,
    errorMessage: '429 RESOURCE_EXHAUSTED',
    attemptHistory: [
      {
        attempt: 1,
        nodeId: 'gemini-helium-primary',
        model: 'gemini-helium',
        startedAt: '2026-12-30T22:00:00.000Z',
        latencyMs: 200,
        outcome: 'error',
        reasonCode: 'RATE_LIMIT_429',
        errorMessage: '429 RESOURCE_EXHAUSTED',
      },
      {
        attempt: 2,
        nodeId: 'gemini-helium-primary',
        model: 'gemini-helium',
        startedAt: '2026-12-30T22:00:01.000Z',
        latencyMs: 200,
        outcome: 'error',
        reasonCode: 'RATE_LIMIT_429',
        errorMessage: '429 RESOURCE_EXHAUSTED',
      },
    ],
  });

  const r2Replayed = createSignedReceipt({
    runId: 'run-wal-1',
    taskId: 'task-00002',
    sequence: 2,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: manifest[1].prompt,
    output: 'recovered output',
    interactionId: 'i2',
    latencyMs: 150,
    attempts: 1,
    errorMessage: null,
  });

  const beforeReplay = parseAndRecoverWal(`${JSON.stringify(r1)}\n${JSON.stringify(r2Dlq)}\n{"bad":true`);
  assert.equal(beforeReplay.completedByTaskId.size, 1);
  assert.equal(beforeReplay.dlqByTaskId.size, 1);
  assert.equal(beforeReplay.truncatedLinesDiscarded, 1);

  const dlqBeforeSummary = buildDlqSummary(manifest, beforeReplay.dlqByTaskId, 0, 2);
  assert.equal(dlqBeforeSummary.totalDlq, 1);
  assert.equal(dlqBeforeSummary.byReasonCode.RATE_LIMIT_429, 1);
  assert.equal(dlqBeforeSummary.items[0].attemptHistory.length, 2);

  const afterReplay = parseAndRecoverWal(
    `${JSON.stringify(r1)}\n${JSON.stringify(r1)}\n${JSON.stringify(r2Dlq)}\n${JSON.stringify(r2Replayed)}`
  );
  assert.equal(afterReplay.completedByTaskId.size, 2);
  assert.equal(afterReplay.dlqByTaskId.size, 0);
  assert.equal(afterReplay.requeuedFromDlqCount, 1);
  assert.equal(afterReplay.duplicateLinesDeduplicated, 1);
});

test('buildRunManifestReport computes verifiable WAL hashes, counts, latency percentiles, and DLQ summary', () => {
  const manifest = buildTaskManifest('run-manifest-1', 4, '', { batchSize: 2 });
  const r1 = createSignedReceipt({
    runId: 'run-manifest-1',
    taskId: 'task-00001',
    sequence: 1,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: manifest[0].prompt,
    output: 'out 1',
    interactionId: 'int-1',
    latencyMs: 210,
    attempts: 1,
    errorMessage: null,
  });
  const r2 = createSignedReceipt({
    runId: 'run-manifest-1',
    taskId: 'task-00002',
    sequence: 2,
    batchId: 'batch-0001',
    status: 'dlq',
    providerId: 'gemini-helium-primary',
    providerKind: 'gemini',
    model: 'gemini-helium',
    prompt: manifest[1].prompt,
    output: '',
    interactionId: null,
    latencyMs: 900,
    attempts: 2,
    errorMessage: 'Gemini request timed out',
  });

  const completed = new Map<string, TaskReceipt>([[r1.taskId, r1]]);
  const dlq = new Map<string, TaskReceipt>([[r2.taskId, r2]]);
  const rawWal = `${JSON.stringify(r1)}\n${JSON.stringify(r2)}\n`;

  const report = buildRunManifestReport({
    meta: {
      runId: 'run-manifest-1',
      name: 'Manifest Audit Test',
      status: 'paused',
      totalTasks: 4,
      batchSize: 2,
      requestedWorkers: 12,
      effectiveConcurrency: 12,
      admittedSlotsAtStart: 12,
      maxRetries: 1,
      baseBackoffMs: 350,
      taskTimeoutMs: 20000,
      createdAt: '2026-12-30T22:00:00.000Z',
      startedAt: '2026-12-30T22:00:00.000Z',
      updatedAt: '2026-12-30T22:00:02.000Z',
      finishedAt: null,
      activeElapsedMs: 2000,
    },
    manifest,
    completedByTaskId: completed,
    dlqByTaskId: dlq,
    batches: [
      {
        batchId: 'batch-0001',
        batchIndex: 1,
        totalTasks: 2,
        completed: 1,
        dlq: 1,
        running: 0,
        queued: 0,
        status: 'completed',
        startedAt: '2026-12-30T22:00:00.000Z',
        finishedAt: '2026-12-30T22:00:01.000Z',
        durationMs: 1000,
        avgLatencyMs: 210,
      },
      {
        batchId: 'batch-0002',
        batchIndex: 2,
        totalTasks: 2,
        completed: 0,
        dlq: 0,
        running: 0,
        queued: 2,
        status: 'pending',
        startedAt: null,
        finishedAt: null,
        durationMs: null,
        avgLatencyMs: 0,
      },
    ],
    telemetry: computeTelemetryMetrics([210], 1, 2000),
    rawWal,
    requeuedCount: 0,
    backpressure: {
      retriesExecuted: 1,
      backoffWaitMsTotal: 350,
      nodeCooldownHits: 1,
      capacityGap: 0,
    },
  });

  assert.equal(report.runId, 'run-manifest-1');
  assert.equal(report.settings.batchSize, 2);
  assert.equal(report.settings.batchCount, 2);
  assert.equal(report.counts.completed, 1);
  assert.equal(report.counts.dlq, 1);
  assert.equal(report.counts.queued, 2);
  assert.equal(report.hashes.walSha256, sha256Hex(rawWal));
  assert.equal(report.hashes.verifiedReceipts, 2);
  assert.equal(report.hashes.allReceiptsValid, true);
  assert.equal(report.dlqSummary.byReasonCode.TIMEOUT, 1);
  assert.deepEqual(report.dlqSummary.taskIds, ['task-00002']);
});

test('R&D campaign presets, custom prompt parser, and synthesis prompt builder work accurately', () => {
  assert.ok(RESEARCH_CAMPAIGNS.length >= 4);
  const custom = parseCustomTaskInputs(
    'Propose a KV-cache quantization bound\n{"domain":"consensus","prompt":"Harden WAL compaction"}\n'
  );
  assert.equal(custom.length, 2);
  assert.equal(custom[0].domain, 'custom-rd');
  assert.equal(custom[1].domain, 'consensus');

  const manifest = buildTaskManifest('run-rd', 2, '', { customInputs: custom, batchSize: 1 });
  assert.equal(manifest[0].batchId, 'batch-0001');
  assert.equal(manifest[1].batchId, 'batch-0002');

  const receipt = createSignedReceipt({
    runId: 'run-rd',
    taskId: 'task-00001',
    sequence: 1,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: manifest[0].prompt,
    output: 'INT4 group-wise activation scaling cuts HBM traffic by 2.4x.',
    interactionId: null,
    latencyMs: 310,
    attempts: 1,
    errorMessage: null,
  });
  const synPrompt = buildSynthesisPrompt('R&D Run', [receipt]);
  assert.match(synPrompt, /task-00001/);
  assert.match(synPrompt, /INT4 group-wise/);
});

test('computeBackoffMs and computeTelemetryMetrics produce bounded accurate stats', () => {
  const b1 = computeBackoffMs(1, 400, 10000, 0, () => 0.5);
  const b3 = computeBackoffMs(3, 400, 10000, 0, () => 0.5);
  assert.equal(b1, 400);
  assert.equal(b3, 1600);

  const metrics = computeTelemetryMetrics([100, 200, 300, 400, 500, 1000], 6, 2000);
  assert.equal(metrics.p50LatencyMs, 300);
  assert.equal(metrics.p95LatencyMs, 1000);
  assert.equal(metrics.tasksPerSec, 3);

  const zeroElapsed = computeTelemetryMetrics([150], 191, 0);
  assert.equal(zeroElapsed.tasksPerSec, 0);
});
