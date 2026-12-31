import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildDlqSummary,
  buildRunManifestReport,
  buildTaskManifest,
  computeTelemetryMetrics,
  createSignedReceipt,
  verifyReceiptIntegrity,
  type TaskReceipt,
} from '../src/engine/swarmCore';
import { MCP_PROTOCOL_VERSION, MCP_TOOLS, SwarmMcpBridge } from './mcpBridge';
import type { RunSummarySnapshot, SwarmRunMeta } from './types';

function createMockBridge() {
  const runId = 'run-mcp-mock-1';
  const manifest = buildTaskManifest(runId, 4, '', { batchSize: 2 });
  const r1 = createSignedReceipt({
    runId,
    taskId: 'task-00001',
    sequence: 1,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: manifest[0].prompt,
    output: 'Shard 1 nominal.',
    interactionId: 'int-1',
    latencyMs: 250,
    attempts: 1,
    errorMessage: null,
  });
  const r2 = createSignedReceipt({
    runId,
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
    latencyMs: 500,
    attempts: 2,
    errorMessage: '429 RESOURCE_EXHAUSTED',
  });

  const completed = new Map<string, TaskReceipt>([[r1.taskId, r1]]);
  const dlq = new Map<string, TaskReceipt>([[r2.taskId, r2]]);
  let status: SwarmRunMeta['status'] = 'paused';
  let requeuedCount = 0;

  const meta: SwarmRunMeta = {
    runId,
    name: 'MCP Mock Run',
    totalTasks: 4,
    batchSize: 2,
    requestedWorkers: 12,
    maxRetries: 2,
    baseBackoffMs: 350,
    taskTimeoutMs: 20000,
    promptTemplate: '',
    status,
    createdAt: '2026-12-30T22:00:00.000Z',
    updatedAt: '2026-12-30T22:00:02.000Z',
    startedAt: '2026-12-30T22:00:00.000Z',
    finishedAt: null,
    activeElapsedMs: 2000,
    effectiveConcurrency: 12,
    admittedSlotsAtStart: 12,
    lastError: 'task-00002: 429 RESOURCE_EXHAUSTED',
  };

  const makeSnap = (): RunSummarySnapshot => ({
    meta: { ...meta, status, requeuedCount },
    modelId: 'gemini-3.5-flash-lite',
    counts: {
      total: 4,
      completed: completed.size,
      dlq: dlq.size,
      running: 0,
      queued: 4 - completed.size - dlq.size,
    },
    telemetry: computeTelemetryMetrics([250], completed.size, 2000),
    workers: [],
    batches: [
      {
        batchId: 'batch-0001',
        batchIndex: 1,
        totalTasks: 2,
        completed: completed.size,
        dlq: dlq.size,
        running: 0,
        queued: 0,
        status: 'completed',
        startedAt: '2026-12-30T22:00:00.000Z',
        finishedAt: '2026-12-30T22:00:01.000Z',
        durationMs: 1000,
        avgLatencyMs: 250,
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
    backpressure: {
      requestedWorkers: 12,
      effectiveConcurrency: 12,
      admittedSlots: 12,
      capacityGap: 0,
      retriesExecuted: 1,
      backoffWaitMsTotal: 350,
      nodeCooldownHits: 1,
      activeCooldowns: [],
      throttledByAdmission: false,
      rpmPacerWaitsTotal: 0,
      quotaFailoversTotal: 0,
      quotaNodes: [],
      quotaPark: null,
    },
    dlqSummary: buildDlqSummary(manifest, dlq, requeuedCount, 2),
    synthesis: null,
    system: {
      rssMb: 120,
      heapUsedMb: 40,
      heapTotalMb: 60,
      loadAvg1m: 0.2,
      cpuCount: 4,
      uptimeSec: 10,
    },
    throughputSeries: [],
    recentReceipts: [r1, r2],
    walStats: {
      validLineCount: 2,
      truncatedLinesDiscarded: 0,
      duplicateLinesDeduplicated: 0,
      requeuedFromDlqCount: requeuedCount,
    },
    taskTypeStats: [],
    merkleRootSha256: 'abc123',
    priorityLane: [],
  });

  const bridge = new SwarmMcpBridge({
    createAndStartRun: async (input) => {
      status = 'running';
      return {
        ...makeSnap(),
        meta: {
          ...meta,
          name: input.name ?? 'MCP Slice',
          totalTasks: input.totalTasks ?? 6,
          batchSize: input.batchSize ?? 3,
          status: 'running',
        },
      };
    },
    getSnapshot: () => makeSnap(),
    selectRun: () => makeSnap(),
    pauseActiveRun: async () => {
      status = 'paused';
      return makeSnap();
    },
    resumeRun: async () => {
      status = 'running';
      return makeSnap();
    },
    getManifestPage: () => ({
      runId,
      totalFiltered: 2,
      page: 1,
      pageSize: 10,
      items: [
        { spec: manifest[0], status: 'completed', receipt: r1 },
        { spec: manifest[1], status: 'dlq', receipt: r2 },
      ],
    }),
    getDlqSummary: () => buildDlqSummary(manifest, dlq, requeuedCount, 2),
    replayDlq: async (_id, taskIds) => {
      const target = taskIds?.[0] ?? 'task-00002';
      if (dlq.has(target)) {
        dlq.delete(target);
        completed.set(
          target,
          createSignedReceipt({
            runId,
            taskId: target,
            sequence: 2,
            batchId: 'batch-0001',
            status: 'completed',
            providerId: 'gemini-flash-lite-primary',
            providerKind: 'gemini',
            model: 'gemini-3.5-flash-lite',
            prompt: manifest[1].prompt,
            output: 'Replayed OK',
            interactionId: 'int-replay',
            latencyMs: 210,
            attempts: 1,
            errorMessage: null,
          })
        );
        requeuedCount += 1;
      }
      return makeSnap();
    },
    getRunManifest: () =>
      buildRunManifestReport({
        meta,
        manifest,
        completedByTaskId: completed,
        dlqByTaskId: dlq,
        batches: makeSnap().batches,
        telemetry: makeSnap().telemetry,
        rawWal: `${JSON.stringify(r1)}\n${JSON.stringify(r2)}\n`,
        requeuedCount,
        backpressure: {
          retriesExecuted: 1,
          backoffWaitMsTotal: 350,
          nodeCooldownHits: 1,
          capacityGap: 0,
        },
      }),
    verifyReceipt: verifyReceiptIntegrity,
  });

  return bridge;
}

test('MCP bridge handles initialize, tools/list, and measured self-test cleanly without secrets', async () => {
  const bridge = createMockBridge();

  const initResp = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 1,
    method: 'initialize',
  });
  assert.equal(initResp?.error, undefined);
  assert.equal(
    (initResp?.result as { protocolVersion: string }).protocolVersion,
    MCP_PROTOCOL_VERSION
  );

  const listResp = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 2,
    method: 'tools/list',
  });
  const tools = (listResp?.result as { tools: typeof MCP_TOOLS }).tools;
  assert.equal(tools.length, 11);
  assert.ok(tools.some((t) => t.name === 'swarm_launch_slice'));
  assert.ok(tools.some((t) => t.name === 'swarm_get_manifest'));
  assert.ok(tools.some((t) => t.name === 'swarm_get_artifact'));
  assert.ok(tools.some((t) => t.name === 'swarm_get_merkle_proof'));
  assert.ok(tools.some((t) => t.name === 'swarm_compare_runs'));

  const selfTest = await bridge.runMeasuredSelfTest();
  assert.equal(selfTest.allPassed, true);
  assert.equal(selfTest.steps.length, 6);
  assert.ok(!JSON.stringify(selfTest).includes('GEMINI_API_KEY'));
});

test('MCP tools execute launch, status, pause, resume, receipts, DLQ inspect/replay, and manifest', async () => {
  const bridge = createMockBridge();

  const launch = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 10,
    method: 'tools/call',
    params: { name: 'swarm_launch_slice', arguments: { totalTasks: 6, batchSize: 3 } },
  });
  assert.equal((launch?.result as { isError: boolean }).isError, false);

  const paused = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 11,
    method: 'tools/call',
    params: { name: 'swarm_pause', arguments: {} },
  });
  assert.equal(
    (paused?.result as { structuredContent: { status: string } }).structuredContent.status,
    'paused'
  );

  const resumed = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 12,
    method: 'tools/call',
    params: { name: 'swarm_resume', arguments: {} },
  });
  assert.equal(
    (resumed?.result as { structuredContent: { status: string } }).structuredContent.status,
    'running'
  );

  const receipts = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 13,
    method: 'tools/call',
    params: { name: 'swarm_list_receipts', arguments: { page: 1, pageSize: 10 } },
  });
  const receiptItems = (
    receipts?.result as { structuredContent: { receipts: Array<{ sha256Verified: boolean }> } }
  ).structuredContent.receipts;
  assert.equal(receiptItems.length, 2);
  assert.equal(receiptItems[0].sha256Verified, true);

  const dlqBefore = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 14,
    method: 'tools/call',
    params: { name: 'swarm_inspect_dlq', arguments: {} },
  });
  assert.equal(
    (dlqBefore?.result as { structuredContent: { totalDlq: number } }).structuredContent.totalDlq,
    1
  );

  const dlqReplayed = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 15,
    method: 'tools/call',
    params: { name: 'swarm_replay_dlq', arguments: { taskIds: ['task-00002'] } },
  });
  assert.equal(
    (dlqReplayed?.result as { structuredContent: { dlqSummary: { totalDlq: number; requeuedCount: number } } })
      .structuredContent.dlqSummary.totalDlq,
    0
  );
  assert.equal(
    (dlqReplayed?.result as { structuredContent: { dlqSummary: { requeuedCount: number } } })
      .structuredContent.dlqSummary.requeuedCount,
    1
  );

  const invalidRun = await bridge.handleJsonRpc({
    jsonrpc: '2.0',
    id: 16,
    method: 'tools/call',
    params: { name: 'swarm_get_manifest', arguments: { runId: '../../etc/passwd' } },
  });
  assert.equal((invalidRun?.result as { isError: boolean }).isError, true);
});
