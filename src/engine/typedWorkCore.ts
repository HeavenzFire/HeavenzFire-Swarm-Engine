import {
  sha256Hex,
  type ArtifactValidationResult,
  type ArtifactValidatorCheck,
  type SwarmTaskSpec,
  type SwarmTaskType,
  type TaskReceipt,
  type TaskTypeStatsEntry,
  type TypedTaskInput,
} from './swarmCore.ts';

export type {
  ArtifactValidationResult,
  ArtifactValidatorCheck,
  SwarmTaskType,
  TaskTypeStatsEntry,
  TypedTaskInput,
};

export const TYPED_WORK_TYPES: Exclude<SwarmTaskType, 'legacy_verdict'>[] = [
  'code_review',
  'test_generation',
  'research_synthesis',
  'tpms_lab_analysis',
];

export const TASK_TYPE_LABELS: Record<SwarmTaskType, string> = {
  code_review: 'Code Review',
  test_generation: 'Test Generation',
  research_synthesis: 'Research Synthesis',
  tpms_lab_analysis: 'TPMS Lab Analysis',
  legacy_verdict: 'Legacy Verdict',
};

export interface TypedTaskArtifact {
  schemaVersion: '1.0.0';
  runId: string;
  taskId: string;
  sequence: number;
  batchId: string;
  taskType: SwarmTaskType;
  priorityLane: boolean;
  model: string;
  providerId: string;
  title: string;
  targetRef: string;
  input: TypedTaskInput | null;
  inputHash: string;
  outputText: string;
  artifactHash: string;
  artifactBytes: number;
  validatorResult: ArtifactValidationResult;
  attempts: number;
  latencyMs: number;
  completedAt: string;
  receiptHash: string;
}

// ---------------------------------------------------------------------------
// Real, verifiable workload targets anchored to THIS repository & lab physics
// ---------------------------------------------------------------------------

interface CodeReviewTarget {
  id: string;
  file: string;
  symbol: string;
  snippet: string;
  focus: string;
}

export const CODE_REVIEW_TARGETS: CodeReviewTarget[] = [
  {
    id: 'cr-wal-append',
    file: 'server/durableStore.ts',
    symbol: 'appendWalReceipt',
    focus: 'durability under crash, fd leak safety, write partiality, and concurrency',
    snippet: `export function appendWalReceipt(runId: string, receipt: TaskReceipt): void {
  ensureRunsRoot();
  const walPath = resolveInsideRunsDir(runId, 'wal.jsonl');
  const line = \`\${JSON.stringify(receipt)}\\n\`;
  const fd = fs.openSync(walPath, 'a');
  try {
    fs.writeSync(fd, line, null, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}`,
  },
  {
    id: 'cr-wal-recover',
    file: 'src/engine/swarmCore.ts',
    symbol: 'parseAndRecoverWal',
    focus: 'corrupted tail recovery, receipt tampering gaps, duplicate handling, memory pressure on 10k lines',
    snippet: `try {
  const parsed = JSON.parse(trimmed) as TaskReceipt;
  if (!parsed || typeof parsed.taskId !== 'string' || typeof parsed.receiptHash !== 'string') {
    truncatedLinesDiscarded++; continue;
  }
  validLineCount++;
  if (parsed.status === 'completed') {
    if (completedByTaskId.has(parsed.taskId)) duplicateLinesDeduplicated++;
    if (dlqByTaskId.has(parsed.taskId)) { requeuedFromDlqCount++; dlqByTaskId.delete(parsed.taskId); }
    completedByTaskId.set(parsed.taskId, parsed);
  }
} catch {
  truncatedLinesDiscarded++;
}`,
  },
  {
    id: 'cr-backoff',
    file: 'src/engine/swarmCore.ts',
    symbol: 'computeBackoffMs',
    focus: 'retry storm damping, jitter bounds, integer overflow on high attempts, determinism',
    snippet: `export function computeBackoffMs(
  attempt: number, baseDelayMs = 350, maxDelayMs = 15000,
  jitterRatio = 0.2, randomFn: () => number = Math.random
): number {
  const safeAttempt = Math.max(1, Math.floor(attempt));
  const exp = Math.min(maxDelayMs, baseDelayMs * Math.pow(2, safeAttempt - 1));
  const jitterSpan = exp * Math.max(0, Math.min(0.5, jitterRatio));
  const offset = (randomFn() * 2 - 1) * jitterSpan;
  return Math.max(50, Math.round(exp + offset));
}`,
  },
  {
    id: 'cr-mcp-runid',
    file: 'server/mcpBridge.ts',
    symbol: 'assertValidRunId',
    focus: 'input validation, path traversal prevention, error consistency, edge types',
    snippet: `const SAFE_RUN_ID_RE = /^[a-zA-Z0-9_-]{3,64}$/;
function assertValidRunId(runId: unknown): string | undefined {
  if (runId === undefined || runId === null || runId === '') return undefined;
  if (typeof runId !== 'string' || !SAFE_RUN_ID_RE.test(runId.trim())) {
    throw new Error('Invalid runId parameter.');
  }
  return runId.trim();
}`,
  },
  {
    id: 'cr-endpoint-val',
    file: 'server/nodeFederation.ts',
    symbol: 'validateInferenceEndpoint',
    focus: 'DNS rebinding, IPv6/decimal IP bypasses, metadata host blocking, redirect safety',
    snippet: `export function validateInferenceEndpoint(rawEndpoint: string, provider: ProviderKind): string {
  if (provider === 'gemini') return 'https://generativelanguage.googleapis.com';
  const parsed = new URL(rawEndpoint.trim());
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Endpoint URL must use http: or https: protocol.');
  }
  if (isMetadataHostBlocked(parsed.hostname)) throw new Error('Blocked metadata host.');
  return parsed.origin;
}`,
  },
  {
    id: 'cr-merkle-verify',
    file: 'src/engine/frontierCore.ts',
    symbol: 'verifyMerkleProof',
    focus: 'second-preimage ambiguity, odd-leaf duplication edge cases, malformed step validation',
    snippet: `export function verifyMerkleProof(proof: MerkleInclusionProof) {
  let acc = proof.leafHash.trim().toLowerCase();
  for (const step of proof.steps) {
    const sibling = step.hash.trim().toLowerCase();
    acc = step.direction === 'left'
      ? sha256Hex(\`\${sibling}:\${acc}\`)
      : sha256Hex(\`\${acc}:\${sibling}\`);
  }
  const expectedRoot = proof.root.trim().toLowerCase();
  return { valid: acc === expectedRoot, computedRoot: acc, expectedRoot };
}`,
  },
];

interface TestGenTarget {
  id: string;
  modulePath: string;
  fnName: string;
  signature: string;
  behavior: string;
}

export const TEST_GENERATION_TARGETS: TestGenTarget[] = [
  {
    id: 'tg-classify-dlq',
    modulePath: './src/engine/swarmCore',
    fnName: 'classifyDlqReasonCode',
    signature: 'classifyDlqReasonCode(errorMessage: string | null | undefined): DlqReasonCode',
    behavior:
      'Maps error messages to RATE_LIMIT_429, TIMEOUT, UPSTREAM_5XX, EMPTY_OUTPUT, NETWORK_ERROR, AUTH_OR_CONFIG, VALIDATION_FAILED, VALIDATION_ERROR, or UNKNOWN.',
  },
  {
    id: 'tg-verify-receipt',
    modulePath: './src/engine/swarmCore',
    fnName: 'verifyReceiptIntegrity',
    signature: 'verifyReceiptIntegrity(receipt: TaskReceipt): { valid, promptMatch, outputMatch, receiptMatch, expectedReceiptHash }',
    behavior:
      'Recomputes SHA-256 of prompt, output, and canonical receipt payload (including optional taskType/inputHash/artifactHash/validatorResult). Detects 1-byte tampering.',
  },
  {
    id: 'tg-batch-partition',
    modulePath: './src/engine/swarmCore',
    fnName: 'buildTaskBatches',
    signature: 'buildTaskBatches(tasks: SwarmTaskSpec[], batchSize: number): Array<{ batchIndex, batchId, tasks }>',
    behavior:
      'Partitions tasks into deterministic batches batch-0001..N, clamps batchSize to [1, 1000], and preserves task ordering.',
  },
  {
    id: 'tg-telemetry',
    modulePath: './src/engine/swarmCore',
    fnName: 'computeTelemetryMetrics',
    signature: 'computeTelemetryMetrics(latenciesMs: number[], completedCount: number, elapsedMs: number): TelemetrySummary',
    behavior:
      'Computes avg/p50/p95/p99 latency and tasksPerSec. Returns tasksPerSec=0 when elapsedMs <= 0 or completedCount <= 0.',
  },
  {
    id: 'tg-aimd',
    modulePath: './src/engine/frontierCore',
    fnName: 'computeAimdConcurrency',
    signature: 'computeAimdConcurrency({ currentLimit, minLimit, maxLimit, recentSuccesses, recentRateLimits, recentAvgLatencyMs, targetLatencyMs })',
    behavior:
      'Halves concurrency on rate-limit errors, multiplies by 0.75 on severe latency spikes, increments by +1 on clean fast windows, clamps within [minLimit, maxLimit].',
  },
  {
    id: 'tg-merkle-proof',
    modulePath: './src/engine/frontierCore',
    fnName: 'verifyMerkleProof',
    signature: 'verifyMerkleProof(proof: MerkleInclusionProof): { valid, computedRoot, expectedRoot }',
    behavior:
      'Reconstructs binary SHA-256 root from leafHash and left/right sibling path steps; rejects mutated leaf or sibling hashes.',
  },
];

interface ResearchTopic {
  id: string;
  domain: string;
  question: string;
  baselineContext: string;
}

export const RESEARCH_SYNTHESIS_TOPICS: ResearchTopic[] = [
  {
    id: 'rs-hbm-wall',
    domain: 'compute-arch',
    question: 'Compare KV-cache INT4 quantization vs sliding-window eviction for HBM-bound autoregressive decoding on 80 GB GPUs.',
    baselineContext: 'Batch=32, ctx=32k tokens, BF16 KV cache requires ~16-40 GB depending on GQA factor.',
  },
  {
    id: 'rs-wal-compaction',
    domain: 'distributed-systems',
    question: 'Evaluate crash-safe append-only JSONL WAL compaction strategies for 10,000-1,000,000 durable task receipts.',
    baselineContext: 'Single-node POSIX fsync + rename; target recovery time < 500 ms and zero silent data loss.',
  },
  {
    id: 'rs-hedging-tail',
    domain: 'distributed-systems',
    question: 'Assess speculative tail-latency request hedging under strict 15 RPM API rate-limit budgets.',
    baselineContext: 'p50 ~3.5 s, p95 ~8-31 s; hedging adds extra API tokens when triggered too early.',
  },
  {
    id: 'rs-solid-electrolyte',
    domain: 'energy-materials',
    question: 'Compare sulfide vs oxide solid-state electrolytes for suppressing lithium dendrite nucleation at high current density.',
    baselineContext: 'Target critical current density >= 3 mA/cm2 at 25 °C with stack pressure <= 5 MPa.',
  },
  {
    id: 'rs-immersion-cooling',
    domain: 'energy-materials',
    question: 'Compare two-phase dielectric immersion cooling vs direct-to-chip microchannel cold plates above 1 kW/cm2 heat flux.',
    baselineContext: 'AI rack power density 100-140 kW/rack; target junction temp <= 80 °C and PUE <= 1.12.',
  },
  {
    id: 'rs-formal-sandbox',
    domain: 'formal-safety',
    question: 'Analyze capability-based sandboxing vs seccomp-BPF syscall allowlists for isolating autonomous tool-calling agents.',
    baselineContext: 'Prevent credential exfiltration and filesystem escapes outside a confined task directory.',
  },
];

export interface TpmsLabInputData {
  sensorId: string;
  pMeasKpa: number;
  pPrevKpa: number;
  elapsedHours: number;
  tMeasC: number;
  tRefC: number;
  batteryMv: number;
  rssiDbm: number;
  sampleRateHz: number;
  minCompKpa: number;
  maxCompKpa: number;
  maxLeakKpaPerDay: number;
  minBatteryMv: number;
  minRssiDbm: number;
}

export const TPMS_LAB_SCENARIOS: TpmsLabInputData[] = [
  {
    sensorId: 'TPMS-LF-01',
    pMeasKpa: 238.4,
    pPrevKpa: 241.0,
    elapsedHours: 48,
    tMeasC: 34.5,
    tRefC: 20.0,
    batteryMv: 3010,
    rssiDbm: -64,
    sampleRateHz: 10,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
  {
    sensorId: 'TPMS-RF-02',
    pMeasKpa: 196.2,
    pPrevKpa: 224.8,
    elapsedHours: 72,
    tMeasC: 18.0,
    tRefC: 20.0,
    batteryMv: 2890,
    rssiDbm: -71,
    sampleRateHz: 20,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
  {
    sensorId: 'TPMS-LR-03',
    pMeasKpa: 229.0,
    pPrevKpa: 230.2,
    elapsedHours: 36,
    tMeasC: 12.0,
    tRefC: 20.0,
    batteryMv: 2610,
    rssiDbm: -78,
    sampleRateHz: 5,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
  {
    sensorId: 'TPMS-RR-04',
    pMeasKpa: 268.5,
    pPrevKpa: 269.0,
    elapsedHours: 24,
    tMeasC: 46.0,
    tRefC: 20.0,
    batteryMv: 3120,
    rssiDbm: -59,
    sampleRateHz: 15,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
  {
    sensorId: 'TPMS-SP-05',
    pMeasKpa: 224.5,
    pPrevKpa: 225.1,
    elapsedHours: 96,
    tMeasC: -4.0,
    tRefC: 20.0,
    batteryMv: 2820,
    rssiDbm: -88,
    sampleRateHz: 10,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
  {
    sensorId: 'TPMS-TR-06',
    pMeasKpa: 248.0,
    pPrevKpa: 256.4,
    elapsedHours: 48,
    tMeasC: 29.0,
    tRefC: 20.0,
    batteryMv: 2960,
    rssiDbm: -68,
    sampleRateHz: 25,
    minCompKpa: 210,
    maxCompKpa: 260,
    maxLeakKpaPerDay: 2.0,
    minBatteryMv: 2700,
    minRssiDbm: -85,
  },
];

// ---------------------------------------------------------------------------
// Typed Prompt + Input Builders
// ---------------------------------------------------------------------------

export function buildTypedTaskSpec(
  runId: string,
  taskId: string,
  sequence: number,
  taskType: Exclude<SwarmTaskType, 'legacy_verdict'>,
  batchIndex: number,
  batchId: string,
  priorityLane: boolean
): Pick<SwarmTaskSpec, 'domain' | 'prompt' | 'inputHash' | 'taskType' | 'priorityLane' | 'typedInput'> {
  let domain: string = taskType;
  let prompt = '';
  let typedInput: TypedTaskInput;

  if (taskType === 'code_review') {
    const t = CODE_REVIEW_TARGETS[(sequence - 1) % CODE_REVIEW_TARGETS.length];
    domain = 'code_review';
    typedInput = {
      taskType,
      title: `Code Review: ${t.file}::${t.symbol}`,
      targetRef: `${t.file}::${t.symbol}`,
      payload: { file: t.file, symbol: t.symbol, focus: t.focus, snippet: t.snippet },
    };
    prompt = [
      `TASK TYPE: code_review (${taskId})`,
      `Target: ${t.file} :: ${t.symbol}`,
      `Focus: ${t.focus}`,
      '```ts',
      t.snippet,
      '```',
      'Respond in structured Markdown with ALL of these exact sections:',
      '## Findings (at least 2 concrete findings, each stating Severity [critical|high|medium|low|info], File/Symbol, Evidence from snippet, and Confidence [0.0-1.0])',
      '## Patch Sketch (concise TypeScript fix code block)',
      '## Risk Summary (1-2 factual sentences). No fluff.',
    ].join('\n');
  } else if (taskType === 'test_generation') {
    const t = TEST_GENERATION_TARGETS[(sequence - 1) % TEST_GENERATION_TARGETS.length];
    domain = 'test_generation';
    typedInput = {
      taskType,
      title: `Test Generation: ${t.modulePath}::${t.fnName}`,
      targetRef: `${t.modulePath}::${t.fnName}`,
      payload: { modulePath: t.modulePath, fnName: t.fnName, signature: t.signature, behavior: t.behavior },
    };
    prompt = [
      `TASK TYPE: test_generation (${taskId})`,
      `Module: ${t.modulePath} | Function: ${t.fnName}`,
      `Signature: ${t.signature}`,
      `Contract: ${t.behavior}`,
      'Respond in structured Markdown with ALL of these exact sections:',
      '## Tests (a fenced ```ts code block using node:test and node:assert/strict with >= 3 assertions and explicit expected values covering happy path + edge/error case)',
      '## Coverage Checklist (bullet list mapping each test name to the behavior/risk verified). No fluff.',
    ].join('\n');
  } else if (taskType === 'research_synthesis') {
    const t = RESEARCH_SYNTHESIS_TOPICS[(sequence - 1) % RESEARCH_SYNTHESIS_TOPICS.length];
    domain = t.domain;
    typedInput = {
      taskType,
      title: `Research Synthesis: ${t.id}`,
      targetRef: `${t.domain}:${t.id}`,
      payload: { question: t.question, baselineContext: t.baselineContext },
    };
    prompt = [
      `TASK TYPE: research_synthesis (${taskId})`,
      `Question: ${t.question}`,
      `Context: ${t.baselineContext}`,
      'CRITICAL: Do NOT invent citations, paper titles, DOIs, or URLs. Do NOT include http:// or https:// links. Flag uncertain claims as [unverified].',
      'Respond in structured Markdown with ALL of these exact sections:',
      '## Claims Table (Markdown table with columns: Claim | Basis | Uncertainty | Counterpoint — at least 3 rows)',
      '## Quantitative Estimates (at least 2 numeric estimates with explicit units and stated assumptions)',
      '## Next Experiment (concrete protocol with measurable pass/fail criteria). No fluff.',
    ].join('\n');
  } else {
    const s = TPMS_LAB_SCENARIOS[(sequence - 1) % TPMS_LAB_SCENARIOS.length];
    const pMeasPsi = Number((s.pMeasKpa * 0.1450377).toFixed(2));
    domain = 'tpms_lab_analysis';
    typedInput = {
      taskType,
      title: `TPMS Lab Analysis: ${s.sensorId}`,
      targetRef: s.sensorId,
      payload: { ...s, pMeasPsi },
    };
    prompt = [
      `TASK TYPE: tpms_lab_analysis (${taskId})`,
      `Sensor: ${s.sensorId}`,
      `Inputs: P_meas=${s.pMeasKpa} kPa (${pMeasPsi} psi), P_prev=${s.pPrevKpa} kPa over dt=${s.elapsedHours} h, T_meas=${s.tMeasC} C, T_ref=${s.tRefC} C, Battery=${s.batteryMv} mV, RSSI=${s.rssiDbm} dBm, SampleRate=${s.sampleRateHz} Hz`,
      `Thresholds: P_comp in [${s.minCompKpa}, ${s.maxCompKpa}] kPa, Leak <= ${s.maxLeakKpaPerDay} kPa/day, Battery >= ${s.minBatteryMv} mV, RSSI >= ${s.minRssiDbm} dBm`,
      'Respond in structured Markdown with ALL of these exact sections:',
      '## Inputs (restate sensor values with units)',
      '## Worked Formulas (temperature-compensated pressure P_comp = P_meas * (T_ref + 273.15) / (T_meas + 273.15) and leak rate = (P_prev - P_meas) / (dt / 24) in kPa/day)',
      '## Results & Pass/Fail (numeric P_comp in kPa & psi, leak rate in kPa/day, check each alarm threshold with PASS or FAIL, and overall PASS/FAIL)',
      '## Calibration Procedure (concise 3-step bench/field procedure). No fluff.',
    ].join('\n');
  }

  const inputHash = sha256Hex(
    JSON.stringify({
      runId,
      taskId,
      sequence,
      batchIndex,
      batchId,
      taskType,
      typedInput,
      prompt,
    })
  );

  return {
    domain,
    prompt,
    inputHash,
    taskType,
    priorityLane,
    typedInput,
  };
}

/**
 * Deterministically assigns typed work ONLY to remaining queued tasks.
 * Preserves totalTasks, taskId, sequence, batchIndex, batchId, and leaves
 * every completed/DLQ task 100% untouched.
 *
 * First `priorityCount` (default 12) queued slots get exact even mix (3 each)
 * marked `priorityLane: true`. All remaining queued tasks get even deterministic
 * round-robin distribution across all 4 types.
 */
export function assignTypedWorkloadToQueue(
  runId: string,
  manifest: SwarmTaskSpec[],
  completedIds: Set<string>,
  dlqIds: Set<string>,
  priorityCount = 12
): {
  updatedManifest: SwarmTaskSpec[];
  priorityTaskIds: string[];
  countsByType: Record<Exclude<SwarmTaskType, 'legacy_verdict'>, number>;
} {
  const priorityTaskIds: string[] = [];
  const countsByType: Record<Exclude<SwarmTaskType, 'legacy_verdict'>, number> = {
    code_review: 0,
    test_generation: 0,
    research_synthesis: 0,
    tpms_lab_analysis: 0,
  };

  let queuedCursor = 0;
  const updatedManifest = manifest.map((spec) => {
    if (completedIds.has(spec.taskId) || dlqIds.has(spec.taskId)) {
      return {
        ...spec,
        taskType: spec.taskType ?? 'legacy_verdict',
        priorityLane: spec.priorityLane ?? false,
      };
    }

    const taskType = TYPED_WORK_TYPES[queuedCursor % TYPED_WORK_TYPES.length];
    const isPriority = queuedCursor < priorityCount;
    queuedCursor += 1;

    const batchIndex = spec.batchIndex ?? Math.floor((spec.sequence - 1) / 1000) + 1;
    const batchId = spec.batchId ?? `batch-${String(batchIndex).padStart(4, '0')}`;
    const typed = buildTypedTaskSpec(runId, spec.taskId, spec.sequence, taskType, batchIndex, batchId, isPriority);

    if (isPriority) {
      priorityTaskIds.push(spec.taskId);
    }
    countsByType[taskType] += 1;

    return {
      ...spec,
      batchIndex,
      batchId,
      domain: typed.domain,
      prompt: typed.prompt,
      inputHash: typed.inputHash,
      taskType: typed.taskType,
      priorityLane: typed.priorityLane,
      typedInput: typed.typedInput,
    };
  });

  return { updatedManifest, priorityTaskIds, countsByType };
}

// ---------------------------------------------------------------------------
// Strict Per-Type Artifact Validators (reject filler, enforce structure)
// ---------------------------------------------------------------------------

export function validateTypedArtifact(
  taskType: SwarmTaskType,
  output: string,
  typedInput?: TypedTaskInput | null
): ArtifactValidationResult {
  const text = (output ?? '').trim();
  const checks: ArtifactValidatorCheck[] = [];
  const wordCount = text ? text.split(/\s+/).length : 0;

  if (taskType === 'legacy_verdict') {
    const passed = text.length > 0;
    return {
      passed,
      score: passed ? 100 : 0,
      validatorVersion: '1.0.0',
      checks: [
        {
          id: 'legacy-nonempty',
          label: 'Non-empty legacy output',
          passed,
          detail: `${text.length} chars`,
        },
      ],
      errors: passed ? [] : ['Output is empty.'],
    };
  }

  const pushCheck = (id: string, label: string, passed: boolean, detail: string) => {
    checks.push({ id, label, passed, detail });
  };

  // Universal anti-filler check
  const fillerRe = /^(verification verdict|shard\s+task-\d+\s+verified|task-\d+\s+verified|ok|nominal|pass)\b/i;
  const isShortFiller = text.length < 220 || wordCount < 35 || (wordCount < 28 && fillerRe.test(text));
  pushCheck(
    'substantive-length',
    'Substantive non-filler length (>=220 chars, >=35 words)',
    !isShortFiller,
    `${text.length} chars, ${wordCount} words`
  );

  if (taskType === 'code_review') {
    const hasFindings = /findings|severity/i.test(text);
    const hasSeverityTag = /\b(critical|high|medium|low|info)\b/i.test(text);
    const hasEvidenceAndFix =
      /evidence/i.test(text) && /(patch|fix|code|```)/i.test(text);
    const hasConfidence = /confidence/i.test(text) && /\b(0?\.\d+|1\.0|high|medium|low|\d{1,3}%)\b/i.test(text);
    const targetSymbol = typeof typedInput?.payload?.symbol === 'string' ? typedInput.payload.symbol : '';
    const targetFile = typeof typedInput?.payload?.file === 'string' ? typedInput.payload.file : '';
    const mentionsTarget =
      !targetSymbol ||
      text.includes(targetSymbol) ||
      (targetFile ? text.includes(targetFile.split('/').pop() ?? targetFile) : false);

    pushCheck('cr-findings', 'Findings & severity levels present', hasFindings && hasSeverityTag, hasSeverityTag ? 'Severity tag found' : 'Missing severity tag (critical/high/medium/low/info)');
    pushCheck('cr-symbol', 'References concrete target file or symbol', mentionsTarget, targetSymbol ? `Expected ${targetSymbol}` : 'No target ref');
    pushCheck('cr-evidence-patch', 'Evidence + fix/patch sketch included', hasEvidenceAndFix, hasEvidenceAndFix ? 'Evidence and patch/fix found' : 'Missing evidence or patch sketch');
    pushCheck('cr-confidence', 'Confidence rating present', hasConfidence, hasConfidence ? 'Confidence found' : 'Missing confidence score');
  } else if (taskType === 'test_generation') {
    const codeBlockMatch = text.match(/```(?:ts|typescript|js|javascript|mjs)?\s*\n([\s\S]*?)```/i);
    const codeBody = codeBlockMatch?.[1] ?? '';
    const hasCodeBlock = codeBody.length >= 60;
    const hasTestRunner = /\b(test|it)\s*\(/.test(codeBody);
    const assertionCount = (codeBody.match(/\bassert(\.\w+)?\s*\(/g) ?? []).length;
    const hasCoverage = /coverage|checklist|behavior|risk/i.test(text);

    pushCheck('tg-codeblock', 'Runnable fenced test code block', hasCodeBlock && hasTestRunner, hasTestRunner ? `${codeBody.length} chars with test()` : 'Missing fenced code block with test()/it()');
    pushCheck('tg-assertions', 'At least 2 assertions with expected values', assertionCount >= 2, `${assertionCount} assert call(s) found`);
    pushCheck('tg-checklist', 'Coverage checklist mapping tests to behavior/risk', hasCoverage, hasCoverage ? 'Coverage section found' : 'Missing coverage checklist');
  } else if (taskType === 'research_synthesis') {
    const tableLines = text.split(/\r?\n/).filter((l) => l.trim().startsWith('|') && l.trim().endsWith('|')).length;
    const hasClaimsCols = /claim/i.test(text) && /basis/i.test(text) && /uncertainty/i.test(text) && /counterpoint/i.test(text);
    const normalizedQuantText = text
      .replace(/\\(?:text|mathrm|operatorname)\s*\{\s*([^}]*)\s*\}/gi, ' $1 ')
      .replace(/\^\{?\s*2\s*\}?/g, '2')
      .replace(/\$+/g, ' ');
    const hasQuantUnits =
      /\b\d+(?:\.\d+)?\s*(?:ms|s|us|ns|gb|mb|kb|tb|w|kw|mw|ma\/cm2|mpa|kpa|pa|psi|%|°c|c|k|hz|khz|mhz|ghz|x|rpm|req\/s|tok\/s|tokens\/s|b\/s|mb\/s|gb\/s)\b/i.test(
        normalizedQuantText
      );
    const hasExperiment = /experiment/i.test(text) && /(criteria|threshold|measure|pass|fail|metric)/i.test(text);
    const hasUnverifiedFlag = /unverified/i.test(text);
    const hasInventedUrl = /https?:\/\/|doi:\s*10\./i.test(text);

    pushCheck('rs-table', 'Claims table (claim, basis, uncertainty, counterpoint)', tableLines >= 4 && hasClaimsCols, `${tableLines} table lines`);
    pushCheck('rs-quant', 'Quantitative estimates with explicit units', hasQuantUnits, hasQuantUnits ? 'Numeric unit estimate found' : 'Missing numeric estimates with units');
    pushCheck('rs-experiment', 'Next experiment with measurable criteria', hasExperiment, hasExperiment ? 'Experiment criteria found' : 'Missing measurable experiment criteria');
    pushCheck('rs-unverified', 'Uncertainty flagged [unverified]', hasUnverifiedFlag, hasUnverifiedFlag ? 'Unverified flag found' : 'Missing [unverified] flag');
    pushCheck('rs-no-urls', 'Zero invented URLs or DOIs', !hasInventedUrl, hasInventedUrl ? 'Detected forbidden URL/DOI citation' : 'Clean (no external URLs/DOIs)');
  } else if (taskType === 'tpms_lab_analysis') {
    const hasUnits =
      /\bkpa\b/i.test(text) &&
      /\bpsi\b/i.test(text) &&
      (/\bmv\b/i.test(text)) &&
      (/\bdbm\b/i.test(text)) &&
      (/\bhz\b/i.test(text));
    const hasTempFormula = /273\.15/.test(text) || /p_comp|temperature[- ]compensated/i.test(text);
    const hasLeakRate = /kpa\/day/i.test(text) || /leak\s*rate/i.test(text);
    const hasPassFail = /\b(PASS|FAIL)\b/.test(text);
    const hasThreshold = /threshold|alarm/i.test(text);
    const hasCalibration = /calibration/i.test(text);

    pushCheck('tpms-units', 'Sensor units present (kPa, psi, mV, dBm, Hz)', hasUnits, hasUnits ? 'All core units present' : 'Missing one or more required sensor units');
    pushCheck('tpms-formula', 'Worked temperature-compensated pressure formula', hasTempFormula, hasTempFormula ? 'Compensation formula found' : 'Missing 273.15 / P_comp formula');
    pushCheck('tpms-leak', 'Leak rate calculation (kPa/day)', hasLeakRate, hasLeakRate ? 'Leak rate kPa/day found' : 'Missing leak rate kPa/day');
    pushCheck('tpms-verdict', 'Alarm thresholds & explicit PASS/FAIL', hasPassFail && hasThreshold, hasPassFail && hasThreshold ? 'Threshold PASS/FAIL found' : 'Missing threshold or PASS/FAIL verdict');
    pushCheck('tpms-cal', 'Calibration procedure included', hasCalibration, hasCalibration ? 'Calibration section found' : 'Missing calibration procedure');
  }

  const errors = checks.filter((c) => !c.passed).map((c) => `${c.label}: ${c.detail}`);
  const passedCount = checks.filter((c) => c.passed).length;
  const score = checks.length === 0 ? 0 : Math.round((passedCount / checks.length) * 100);

  return {
    passed: errors.length === 0,
    score,
    validatorVersion: '1.0.0',
    checks,
    errors,
  };
}

export function buildCorrectivePrompt(
  taskType: SwarmTaskType,
  originalPrompt: string,
  validationErrors: string[]
): string {
  return [
    originalPrompt,
    '',
    'CORRECTION REQUIRED — Previous output failed automated validation:',
    ...validationErrors.map((e) => `- ${e}`),
    `Task type is "${taskType}". Return ONLY the complete, substantive structured Markdown artifact satisfying every check above.`,
  ].join('\n');
}

export function computeArtifactHash(payload: {
  taskType: SwarmTaskType;
  inputHash: string;
  outputText: string;
  validatorResult: ArtifactValidationResult;
}): string {
  return sha256Hex(
    JSON.stringify({
      taskType: payload.taskType,
      inputHash: payload.inputHash,
      outputText: payload.outputText,
      validatorPassed: payload.validatorResult.passed,
      validatorScore: payload.validatorResult.score,
      validatorVersion: payload.validatorResult.validatorVersion,
    })
  );
}

/**
 * Extracts Retry-After wait time from Gemini 429 messages such as:
 * "Please retry in 9s" or "retry in 12.5s". Bounded cleanly to [1000, 45000] ms.
 */
export function parseRetryAfterMs(errorMessage: string | null | undefined): number | null {
  const msg = (errorMessage ?? '').trim();
  const match = msg.match(/retry in\s+(\d+(?:\.\d+)?)\s*s/i);
  if (!match) return null;
  const sec = Number(match[1]);
  if (!Number.isFinite(sec) || sec <= 0) return null;
  return Math.max(1000, Math.min(45000, Math.ceil((sec + 0.75) * 1000)));
}

export function formatArtifactMarkdown(artifact: TypedTaskArtifact): string {
  const checksText = artifact.validatorResult.checks
    .map((c) => `- [${c.passed ? 'PASS' : 'FAIL'}] ${c.label} (${c.detail})`)
    .join('\n');

  return [
    `# ${artifact.title}`,
    '',
    `- **Run ID**: \`${artifact.runId}\``,
    `- **Task ID**: \`${artifact.taskId}\` (\`${artifact.batchId}\`)`,
    `- **Task Type**: \`${artifact.taskType}\`${artifact.priorityLane ? ' (Priority Lane)' : ''}`,
    `- **Model**: \`${artifact.model}\``,
    `- **Latency**: ${artifact.latencyMs} ms · **Attempts**: ${artifact.attempts}`,
    `- **Receipt SHA-256**: \`${artifact.receiptHash}\``,
    `- **Artifact SHA-256**: \`${artifact.artifactHash}\` (${artifact.artifactBytes} bytes)`,
    `- **Validator**: ${artifact.validatorResult.passed ? 'PASS' : 'FAIL'} (${artifact.validatorResult.score}/100, v${artifact.validatorResult.validatorVersion})`,
    '',
    '## Artifact Output',
    '',
    artifact.outputText,
    '',
    '## Validator Checks',
    '',
    checksText,
    '',
  ].join('\n');
}

export function aggregateTaskTypeStats(params: {
  manifest: SwarmTaskSpec[];
  completedByTaskId: Map<string, TaskReceipt>;
  dlqByTaskId: Map<string, TaskReceipt>;
  runningTaskIds: Set<string>;
  activeElapsedMs: number;
}): TaskTypeStatsEntry[] {
  const allTypes: SwarmTaskType[] = [
    'code_review',
    'test_generation',
    'research_synthesis',
    'tpms_lab_analysis',
    'legacy_verdict',
  ];

  const buckets = new Map<
    SwarmTaskType,
    {
      total: number;
      queued: number;
      running: number;
      completed: number;
      dlq: number;
      validationPassed: number;
      validationFailed: number;
      artifactBytesTotal: number;
      latencies: number[];
    }
  >();

  for (const t of allTypes) {
    buckets.set(t, {
      total: 0,
      queued: 0,
      running: 0,
      completed: 0,
      dlq: 0,
      validationPassed: 0,
      validationFailed: 0,
      artifactBytesTotal: 0,
      latencies: [],
    });
  }

  for (const spec of params.manifest) {
    const comp = params.completedByTaskId.get(spec.taskId);
    const dlq = params.dlqByTaskId.get(spec.taskId);
    const t: SwarmTaskType = comp?.taskType ?? dlq?.taskType ?? spec.taskType ?? 'legacy_verdict';
    const b = buckets.get(t)!;
    b.total += 1;

    if (comp) {
      b.completed += 1;
      b.latencies.push(comp.latencyMs);
      if (comp.artifactBytes) {
        b.artifactBytesTotal += comp.artifactBytes;
      } else {
        b.artifactBytesTotal += new TextEncoder().encode(comp.output ?? '').length;
      }
      if (comp.validatorResult?.passed === false) {
        b.validationFailed += 1;
      } else if (comp.validatorResult?.passed === true || t === 'legacy_verdict') {
        b.validationPassed += 1;
      }
    } else if (dlq) {
      b.dlq += 1;
      if (dlq.reasonCode === 'VALIDATION_FAILED' || dlq.validatorResult?.passed === false) {
        b.validationFailed += 1;
      }
    } else if (params.runningTaskIds.has(spec.taskId)) {
      b.running += 1;
    } else {
      b.queued += 1;
    }
  }

  return allTypes
    .map((t) => {
      const b = buckets.get(t)!;
      const sorted = [...b.latencies].sort((a, bVal) => a - bVal);
      const pct = (p: number) =>
        sorted.length === 0
          ? 0
          : Math.round(sorted[Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1))]);
      const avgLatencyMs =
        sorted.length === 0 ? 0 : Math.round(sorted.reduce((a, v) => a + v, 0) / sorted.length);
      const valTotal = b.validationPassed + b.validationFailed;
      const validationPassRatePct =
        valTotal === 0 ? 0 : Number(((b.validationPassed / valTotal) * 100).toFixed(1));
      const tasksPerSec =
        params.activeElapsedMs > 0 && b.completed > 0
          ? Number((b.completed / Math.max(0.001, params.activeElapsedMs / 1000)).toFixed(3))
          : 0;

      return {
        taskType: t,
        label: TASK_TYPE_LABELS[t],
        total: b.total,
        queued: b.queued,
        running: b.running,
        completed: b.completed,
        dlq: b.dlq,
        validationPassed: b.validationPassed,
        validationFailed: b.validationFailed,
        validationPassRatePct,
        artifactBytesTotal: b.artifactBytesTotal,
        avgLatencyMs,
        p50LatencyMs: pct(0.5),
        p95LatencyMs: pct(0.95),
        tasksPerSec,
      };
    })
    .filter((entry) => entry.total > 0);
}
