import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildRunManifestReport,
  buildTaskManifest,
  classifyDlqReasonCode,
  createSignedReceipt,
  verifyReceiptIntegrity,
} from './swarmCore.ts';
import {
  aggregateTaskTypeStats,
  assignTypedWorkloadToQueue,
  computeArtifactHash,
  parseRetryAfterMs,
  validateTypedArtifact,
} from './typedWorkCore.ts';

test('assignTypedWorkloadToQueue assigns exact 3 each to priority 12 and preserves completed/DLQ/total', () => {
  const runId = 'run-test-swap';
  const manifest = buildTaskManifest(runId, 100, '', { batchSize: 25 });
  const completedIds = new Set(['task-00001', 'task-00002', 'task-00003']);
  const dlqIds = new Set(['task-00004']);

  const { updatedManifest, priorityTaskIds, countsByType } = assignTypedWorkloadToQueue(
    runId,
    manifest,
    completedIds,
    dlqIds,
    12
  );

  assert.equal(updatedManifest.length, 100);
  assert.equal(priorityTaskIds.length, 12);

  // Completed and DLQ tasks remain untouched legacy_verdict
  for (const id of [...completedIds, ...dlqIds]) {
    const spec = updatedManifest.find((t) => t.taskId === id)!;
    assert.equal(spec.taskType, 'legacy_verdict');
    assert.equal(spec.priorityLane, false);
    assert.equal(spec.prompt, manifest.find((t) => t.taskId === id)!.prompt);
  }

  // Exact 3 each in the priority 12 lane
  const prioByType: Record<string, number> = {};
  for (const id of priorityTaskIds) {
    const spec = updatedManifest.find((t) => t.taskId === id)!;
    assert.equal(spec.priorityLane, true);
    prioByType[spec.taskType!] = (prioByType[spec.taskType!] ?? 0) + 1;
  }
  assert.equal(prioByType.code_review, 3);
  assert.equal(prioByType.test_generation, 3);
  assert.equal(prioByType.research_synthesis, 3);
  assert.equal(prioByType.tpms_lab_analysis, 3);

  // Remaining 96 queued tasks split evenly: 24 each
  assert.equal(countsByType.code_review, 24);
  assert.equal(countsByType.test_generation, 24);
  assert.equal(countsByType.research_synthesis, 24);
  assert.equal(countsByType.tpms_lab_analysis, 24);
});

test('validators accept substantive artifacts and reject filler across all 4 types', () => {
  const filler = 'Verification verdict: shard task-00005 verified nominal. PASS.';

  // 1) code_review
  const goodCodeReview = `## Findings
1. **Severity: high** | File/Symbol: \`server/durableStore.ts::appendWalReceipt\` | Evidence: \`fs.writeSync(fd, line, null, 'utf8')\` may perform a partial write under load without looping over remaining bytes, leaving a truncated JSONL tail. Confidence: 0.92.
2. **Severity: medium** | File/Symbol: \`server/durableStore.ts::appendWalReceipt\` | Evidence: Synchronous \`fs.fsyncSync(fd)\` runs on the Node event loop for every receipt append, increasing p95 latency during burst completions. Confidence: 0.85.

## Patch Sketch
\`\`\`ts
const buf = Buffer.from(line, 'utf8');
let written = 0;
while (written < buf.length) {
  written += fs.writeSync(fd, buf, written, buf.length - written);
}
fs.fsyncSync(fd);
\`\`\`

## Risk Summary
Partial WAL writes corrupt tail receipts under disk pressure; looping until all bytes are flushed eliminates silent truncation.`;

  assert.equal(
    validateTypedArtifact('code_review', goodCodeReview, {
      taskType: 'code_review',
      title: 't',
      targetRef: 'server/durableStore.ts::appendWalReceipt',
      payload: { file: 'server/durableStore.ts', symbol: 'appendWalReceipt' },
    }).passed,
    true
  );
  assert.equal(validateTypedArtifact('code_review', filler).passed, false);

  // 2) test_generation
  const goodTestGen = `## Tests
\`\`\`ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyDlqReasonCode } from './src/engine/swarmCore.ts';

test('classifies 429 rate limit errors', () => {
  assert.equal(classifyDlqReasonCode('HTTP 429 RESOURCE_EXHAUSTED'), 'RATE_LIMIT_429');
});

test('classifies validation failures cleanly', () => {
  assert.equal(classifyDlqReasonCode('VALIDATION_FAILED: filler output'), 'VALIDATION_FAILED');
});

test('falls back to UNKNOWN on null message', () => {
  assert.equal(classifyDlqReasonCode(null), 'UNKNOWN');
});
\`\`\`

## Coverage Checklist
- \`classifies 429 rate limit errors\`: verifies quota exhaustion maps to retryable cooldown bucket.
- \`classifies validation failures cleanly\`: verifies anti-filler rejections stay isolated in DLQ.
- \`falls back to UNKNOWN on null message\`: prevents uncaught TypeError on empty errors.`;

  assert.equal(validateTypedArtifact('test_generation', goodTestGen).passed, true);
  assert.equal(validateTypedArtifact('test_generation', filler).passed, false);

  // 3) research_synthesis (accepts clean, rejects invented URLs)
  const goodResearch = `## Claims Table
| Claim | Basis | Uncertainty | Counterpoint |
| --- | --- | --- | --- |
| INT4 KV-cache cuts memory roughly 4x vs BF16 | Bit-width ratio (4 vs 16 bits) | [unverified] scale overhead ~8% | Per-channel quantization adds kernel latency |
| Sliding window eviction bounds memory at O(W) | Ring buffer design invariant | [unverified] recall degradation beyond window | Loses early system instructions unless pinned |
| Grouped-query attention reduces KV footprint | Architectural head sharing | Low uncertainty on 8x GQA | Slight perplexity drift without tuning |

## Quantitative Estimates
- At batch=32, ctx=32k tokens, BF16 KV cache ~32 GB; INT4 reduces this to ~8.6 GB (assuming 8% scale metadata overhead).
- Decoding throughput gain estimate: 1.8x to 2.6x tokens/s when fully HBM-bandwidth bound on 80 GB GPUs.

## Next Experiment
Run a controlled benchmark comparing INT4 KV vs sliding window (W=4096) over 200 long-context prompts; pass criteria: p95 latency <= 45 ms/token and needle recall >= 92%.`;

  assert.equal(validateTypedArtifact('research_synthesis', goodResearch).passed, true);
  assert.equal(validateTypedArtifact('research_synthesis', filler).passed, false);
  assert.equal(
    validateTypedArtifact('research_synthesis', `${goodResearch}\nSource: https://example.com/fake-paper`).passed,
    false
  );
  // Accepts LaTeX-wrapped numeric units (e.g., 5\text{ MPa}, 3\text{ mA/cm}^2)
  const latexResearch = goodResearch.replace('~32 GB', '$32\\text{ GB}$').replace('~8.6 GB', '$5\\text{ MPa}$ at $3\\text{ mA/cm}^2$').replace('1.8x to 2.6x tokens/s', 'faster').replace('45 ms/token', 'low').replace('92%', 'high');
  assert.equal(validateTypedArtifact('research_synthesis', latexResearch).passed, true);
  // Rejects numeric estimates with zero units
  const unitlessResearch = goodResearch
    .replace(/1\.8x to 2\.6x tokens\/s/g, 'faster')
    .replace(/~32 GB/g, 'around thirty-two')
    .replace(/~8\.6 GB/g, 'around nine')
    .replace(/32k/g, 'many')
    .replace(/8%/g, 'small')
    .replace(/4x/g, 'fourfold')
    .replace(/8x/g, 'eightfold')
    .replace(/80 GB/g, 'large')
    .replace(/45 ms\/token/g, 'low')
    .replace(/92%/g, 'high');
  assert.equal(validateTypedArtifact('research_synthesis', unitlessResearch).passed, false);

  // 4) tpms_lab_analysis
  const goodTpms = `## Inputs
- Sensor: TPMS-LF-01
- P_meas = 238.4 kPa (34.58 psi), P_prev = 241.0 kPa, dt = 48 h
- T_meas = 34.5 C (307.65 K), T_ref = 20.0 C (293.15 K)
- Battery = 3010 mV, RSSI = -64 dBm, SampleRate = 10 Hz

## Worked Formulas
- Temperature-compensated pressure: P_comp = P_meas * (T_ref + 273.15) / (T_meas + 273.15) = 238.4 * 293.15 / 307.65 = 227.16 kPa (32.95 psi)
- Leak rate: (P_prev - P_meas) / (dt / 24) = (241.0 - 238.4) / 2.0 = 1.30 kPa/day

## Results & Pass/Fail
- Alarm threshold P_comp in [210, 260] kPa: 227.16 kPa -> PASS
- Alarm threshold Leak <= 2.0 kPa/day: 1.30 kPa/day -> PASS
- Alarm threshold Battery >= 2700 mV: 3010 mV -> PASS
- Alarm threshold RSSI >= -85 dBm: -64 dBm -> PASS
- Overall Result: PASS

## Calibration Procedure
1. Soak sensor and reference manifold at 20.0 C for 30 minutes until thermal drift < 0.2 C.
2. Sweep reference pressure across 180 kPa, 220 kPa, and 260 kPa at 10 Hz and record offset residuals.
3. Verify battery voltage >= 2700 mV and RF link RSSI >= -85 dBm at 3 m before committing calibration constants.`;

  assert.equal(validateTypedArtifact('tpms_lab_analysis', goodTpms).passed, true);
  assert.equal(validateTypedArtifact('tpms_lab_analysis', filler).passed, false);
});

test('receipt SHA-256 binds typed metadata and preserves legacy receipt compatibility', () => {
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
    interactionId: 'int-1',
    latencyMs: 500,
    attempts: 1,
    errorMessage: null,
  });
  assert.equal(verifyReceiptIntegrity(legacyReceipt).valid, true);

  const validatorResult = {
    passed: true,
    score: 100,
    validatorVersion: '1.0.0',
    checks: [{ id: 'c1', label: 'check', passed: true, detail: 'ok' }],
    errors: [],
  };
  const outputText = 'Substantive verified artifact output body';
  const inputHash = 'abc123inputhash';
  const artifactHash = computeArtifactHash({
    taskType: 'code_review',
    inputHash,
    outputText,
    validatorResult,
  });

  const typedReceipt = createSignedReceipt({
    runId: 'run-typed',
    taskId: 'task-00010',
    sequence: 10,
    batchId: 'batch-0001',
    status: 'completed',
    providerId: 'gemini-flash-lite-primary',
    providerKind: 'gemini',
    model: 'gemini-3.5-flash-lite',
    prompt: 'Review prompt',
    output: outputText,
    interactionId: 'int-10',
    latencyMs: 2400,
    attempts: 1,
    errorMessage: null,
    taskType: 'code_review',
    inputHash,
    artifactHash,
    artifactBytes: Buffer.byteLength(outputText, 'utf8'),
    validatorResult,
  });

  const ok = verifyReceiptIntegrity(typedReceipt);
  assert.equal(ok.valid, true);
  assert.equal(ok.artifactMatch, true);

  // Tamper taskType -> invalid
  assert.equal(verifyReceiptIntegrity({ ...typedReceipt, taskType: 'tpms_lab_analysis' }).valid, false);
  // Tamper artifactHash -> invalid
  assert.equal(verifyReceiptIntegrity({ ...typedReceipt, artifactHash: 'deadbeef' }).valid, false);
  // Tamper validatorResult -> invalid
  assert.equal(
    verifyReceiptIntegrity({
      ...typedReceipt,
      validatorResult: { ...validatorResult, passed: false, score: 20 },
    }).valid,
    false
  );
  // Tamper model -> invalid
  assert.equal(verifyReceiptIntegrity({ ...typedReceipt, model: 'gemini-fake' }).valid, false);
});

test('aggregateTaskTypeStats and manifest report track per-type metrics accurately', () => {
  const manifest = buildTaskManifest('run-agg', 8, '', { batchSize: 4 });
  const { updatedManifest, priorityTaskIds } = assignTypedWorkloadToQueue(
    'run-agg',
    manifest,
    new Set(),
    new Set(),
    4
  );

  const crTask = updatedManifest.find((t) => t.taskType === 'code_review')!;
  const tpmsTask = updatedManifest.find((t) => t.taskType === 'tpms_lab_analysis')!;
  const completed = new Map([
    [
      crTask.taskId,
      createSignedReceipt({
        runId: 'run-agg',
        taskId: crTask.taskId,
        sequence: crTask.sequence,
        batchId: crTask.batchId,
        status: 'completed',
        providerId: 'gemini-flash-lite-primary',
        providerKind: 'gemini',
        model: 'gemini-3.5-flash-lite',
        prompt: crTask.prompt,
        output: 'Good code review output',
        interactionId: 'int-cr',
        latencyMs: 3200,
        attempts: 1,
        errorMessage: null,
        taskType: 'code_review',
        inputHash: crTask.inputHash,
        artifactBytes: 256,
        validatorResult: { passed: true, score: 100, validatorVersion: '1.0.0', checks: [], errors: [] },
      }),
    ],
  ]);
  const dlq = new Map([
    [
      tpmsTask.taskId,
      createSignedReceipt({
        runId: 'run-agg',
        taskId: tpmsTask.taskId,
        sequence: tpmsTask.sequence,
        batchId: tpmsTask.batchId,
        status: 'dlq',
        providerId: 'gemini-flash-lite-primary',
        providerKind: 'gemini',
        model: 'gemini-3.5-flash-lite',
        prompt: tpmsTask.prompt,
        output: 'too short',
        interactionId: null,
        latencyMs: 1400,
        attempts: 3,
        errorMessage: 'VALIDATION_FAILED: missing units',
        reasonCode: 'VALIDATION_FAILED',
        taskType: 'tpms_lab_analysis',
        validatorResult: { passed: false, score: 20, validatorVersion: '1.0.0', checks: [], errors: ['missing units'] },
      }),
    ],
  ]);

  const stats = aggregateTaskTypeStats({
    manifest: updatedManifest,
    completedByTaskId: completed,
    dlqByTaskId: dlq,
    runningTaskIds: new Set(),
    activeElapsedMs: 10000,
  });

  const crStat = stats.find((s) => s.taskType === 'code_review')!;
  assert.equal(crStat.completed, 1);
  assert.equal(crStat.queued, 1);
  assert.equal(crStat.validationPassRatePct, 100);
  assert.equal(crStat.artifactBytesTotal, 256);

  const tpmsStat = stats.find((s) => s.taskType === 'tpms_lab_analysis')!;
  assert.equal(tpmsStat.dlq, 1);
  assert.equal(tpmsStat.validationFailed, 1);
  assert.equal(tpmsStat.validationPassRatePct, 0);

  const report = buildRunManifestReport({
    meta: {
      runId: 'run-agg',
      name: 'Agg Test',
      status: 'running',
      totalTasks: 8,
      batchSize: 4,
      requestedWorkers: 4,
      effectiveConcurrency: 4,
      admittedSlotsAtStart: 4,
      maxRetries: 2,
      baseBackoffMs: 350,
      taskTimeoutMs: 20000,
      createdAt: new Date().toISOString(),
      startedAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      finishedAt: null,
      activeElapsedMs: 10000,
    },
    manifest: updatedManifest,
    completedByTaskId: completed,
    dlqByTaskId: dlq,
    batches: [],
    telemetry: { avgLatencyMs: 3200, p50LatencyMs: 3200, p95LatencyMs: 3200, p99LatencyMs: 3200, tasksPerSec: 0.1 },
    rawWal: '',
    requeuedCount: 0,
    backpressure: { retriesExecuted: 0, backoffWaitMsTotal: 0, nodeCooldownHits: 0, capacityGap: 0 },
    priorityLaneTaskIds: priorityTaskIds,
    taskTypeStats: stats,
  });

  assert.equal(report.priorityLaneTaskIds?.length, 4);
  assert.equal(report.taskTypeStats?.length, 4);
  assert.equal(classifyDlqReasonCode('VALIDATION_FAILED: filler rejected'), 'VALIDATION_FAILED');
  assert.equal(parseRetryAfterMs('Rate limit exceeded. Please retry in 9s.'), 9750);
  assert.equal(parseRetryAfterMs('no retry hint'), null);
});
