export type ProviderKind = 'gemini' | 'ollama' | 'llamacpp' | 'openai-compat';

export type AdmissionStatus = 'unverified' | 'probing' | 'admitted' | 'degraded' | 'offline';

export interface InferenceNodeState {
  id: string;
  name: string;
  provider: ProviderKind;
  endpoint: string;
  model: string;
  configuredWorkers: number;
  operationalSlots: number;
  admissionStatus: AdmissionStatus;
  lastProbeAt: string | null;
  probeLatencyMs: number | null;
  admissionNote: string;
  enabled: boolean;
  completedCount: number;
  failedCount: number;
}

export type TaskStatus = 'queued' | 'running' | 'completed' | 'dlq';

export type SwarmTaskType =
  | 'code_review'
  | 'test_generation'
  | 'research_synthesis'
  | 'tpms_lab_analysis'
  | 'legacy_verdict';

export interface ArtifactValidatorCheck {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface ArtifactValidationResult {
  passed: boolean;
  score: number;
  validatorVersion: string;
  checks: ArtifactValidatorCheck[];
  errors: string[];
}

export interface TypedTaskInput {
  taskType: Exclude<SwarmTaskType, 'legacy_verdict'>;
  title: string;
  targetRef: string;
  payload: Record<string, unknown>;
}

export interface TaskTypeStatsEntry {
  taskType: SwarmTaskType;
  label: string;
  total: number;
  queued: number;
  running: number;
  completed: number;
  dlq: number;
  validationPassed: number;
  validationFailed: number;
  validationPassRatePct: number;
  artifactBytesTotal: number;
  avgLatencyMs: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
  tasksPerSec: number;
}

export type DlqReasonCode =
  | 'RATE_LIMIT_429'
  | 'UPSTREAM_5XX'
  | 'TIMEOUT'
  | 'EMPTY_OUTPUT'
  | 'NETWORK_ERROR'
  | 'AUTH_OR_CONFIG'
  | 'VALIDATION_FAILED'
  | 'VALIDATION_ERROR'
  | 'UNKNOWN';

export interface TaskAttemptRecord {
  attempt: number;
  nodeId: string;
  model: string;
  startedAt: string;
  latencyMs: number;
  outcome: 'ok' | 'error';
  reasonCode: DlqReasonCode | null;
  errorMessage: string | null;
}

export interface SwarmTaskSpec {
  taskId: string;
  sequence: number;
  batchIndex?: number;
  batchId?: string;
  domain: string;
  prompt: string;
  inputHash: string;
  taskType?: SwarmTaskType;
  priorityLane?: boolean;
  typedInput?: TypedTaskInput;
}

export interface TaskReceipt {
  runId: string;
  taskId: string;
  sequence: number;
  batchId?: string;
  status: 'completed' | 'dlq';
  providerId: string;
  providerKind: ProviderKind;
  model: string;
  prompt: string;
  output: string;
  promptHash: string;
  outputHash: string;
  receiptHash: string;
  interactionId: string | null;
  latencyMs: number;
  attempts: number;
  errorMessage: string | null;
  reasonCode?: DlqReasonCode | null;
  attemptHistory?: TaskAttemptRecord[];
  completedAt: string;
  taskType?: SwarmTaskType;
  inputHash?: string;
  artifactHash?: string;
  artifactBytes?: number;
  validatorResult?: ArtifactValidationResult;
}

export interface BatchExecutionSummary {
  batchId: string;
  batchIndex: number;
  totalTasks: number;
  completed: number;
  dlq: number;
  running: number;
  queued: number;
  status: 'pending' | 'running' | 'partial' | 'completed';
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
  avgLatencyMs: number;
}

export interface DlqEntrySummary {
  taskId: string;
  sequence: number;
  batchId: string;
  domain: string;
  providerId: string;
  model: string;
  reasonCode: DlqReasonCode;
  errorMessage: string;
  attempts: number;
  attemptHistory: TaskAttemptRecord[];
  lastFailedAt: string;
  receiptHash: string;
}

export interface DlqSummaryReport {
  totalDlq: number;
  requeuedCount: number;
  byReasonCode: Record<string, number>;
  items: DlqEntrySummary[];
}

export interface RunManifestReport {
  schemaVersion: '1.0.0';
  generatedAt: string;
  runId: string;
  name: string;
  status: string;
  campaignId: string | null;
  modelId: string;
  modelsUsed: string[];
  settings: {
    totalTasks: number;
    batchSize: number;
    batchCount: number;
    requestedWorkers: number;
    effectiveConcurrency: number;
    admittedSlotsAtStart: number;
    maxRetries: number;
    baseBackoffMs: number;
    taskTimeoutMs: number;
  };
  counts: {
    total: number;
    completed: number;
    dlq: number;
    running: number;
    queued: number;
  };
  timestamps: {
    createdAt: string;
    startedAt: string | null;
    updatedAt: string;
    finishedAt: string | null;
    activeElapsedMs: number;
  };
  performance: TelemetrySummary;
  backpressure: {
    retriesExecuted: number;
    backoffWaitMsTotal: number;
    nodeCooldownHits: number;
    capacityGap: number;
  };
  batches: BatchExecutionSummary[];
  hashes: {
    manifestInputHash: string;
    walSha256: string;
    receiptChainRootSha256: string;
    verifiedReceipts: number;
    totalReceipts: number;
    allReceiptsValid: boolean;
  };
  dlqSummary: {
    totalDlq: number;
    requeuedCount: number;
    byReasonCode: Record<string, number>;
    taskIds: string[];
  };
  merkleRootSha256?: string;
  priorityLaneTaskIds?: string[];
  taskTypeStats?: TaskTypeStatsEntry[];
}

export interface WalRecoveryResult {
  completedByTaskId: Map<string, TaskReceipt>;
  dlqByTaskId: Map<string, TaskReceipt>;
  validLineCount: number;
  truncatedLinesDiscarded: number;
  duplicateLinesDeduplicated: number;
  requeuedFromDlqCount: number;
}

export interface TelemetrySummary {
  avgLatencyMs: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
  p99LatencyMs: number;
  tasksPerSec: number;
}

const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

const SHA256_INIT = new Uint32Array([
  0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
]);

function rotr(value: number, shift: number): number {
  return (value >>> shift) | (value << (32 - shift));
}

export function sha256Hex(input: string): string {
  const bytes = new TextEncoder().encode(input);
  const bitLen = bytes.length * 8;
  const paddedLen = Math.ceil((bytes.length + 9) / 64) * 64;
  const buffer = new Uint8Array(paddedLen);
  buffer.set(bytes);
  buffer[bytes.length] = 0x80;

  const view = new DataView(buffer.buffer);
  const highBits = Math.floor(bitLen / 0x100000000);
  const lowBits = bitLen >>> 0;
  view.setUint32(paddedLen - 8, highBits, false);
  view.setUint32(paddedLen - 4, lowBits, false);

  const hash = new Uint32Array(SHA256_INIT);
  const w = new Uint32Array(64);

  for (let offset = 0; offset < paddedLen; offset += 64) {
    for (let i = 0; i < 16; i++) {
      w[i] = view.getUint32(offset + i * 4, false);
    }
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }

    let [a, b, c, d, e, f, g, h] = hash;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (S0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }

    hash[0] = (hash[0] + a) >>> 0;
    hash[1] = (hash[1] + b) >>> 0;
    hash[2] = (hash[2] + c) >>> 0;
    hash[3] = (hash[3] + d) >>> 0;
    hash[4] = (hash[4] + e) >>> 0;
    hash[5] = (hash[5] + f) >>> 0;
    hash[6] = (hash[6] + g) >>> 0;
    hash[7] = (hash[7] + h) >>> 0;
  }

  let hex = '';
  for (let i = 0; i < 8; i++) {
    hex += hash[i].toString(16).padStart(8, '0');
  }
  return hex;
}

export interface ResearchCampaignPreset {
  id: string;
  label: string;
  description: string;
  domains: string[];
  vectors: string[];
}

export const RESEARCH_CAMPAIGNS: ResearchCampaignPreset[] = [
  {
    id: 'compute-arch',
    label: 'Compute & Inference Architecture',
    description: 'Explore memory-bandwidth walls, KV-cache compression, kernel fusion, and disaggregated serving.',
    domains: ['memory-hierarchy', 'kernel-fusion', 'quantization', 'interconnect', 'scheduling'],
    vectors: [
      'Propose one concrete bottleneck mitigation for HBM bandwidth saturation in autoregressive decoding',
      'Design a verifiable KV-cache paging and prefix-sharing strategy for multi-tenant serving',
      'Identify the highest-leverage operator fusion opportunity in attention + MLP epilogues',
      'Evaluate sub-4-bit weight/activation quantization error bounds and calibration fixes',
      'Propose a topology-aware all-reduce and pipeline-bubble schedule across heterogeneous accelerators',
    ],
  },
  {
    id: 'distributed-systems',
    label: 'Distributed Reliability & Consensus',
    description: 'Harden WAL durability, tail-latency hedging, backpressure control, and crash recovery.',
    domains: ['consensus', 'storage-wal', 'backpressure', 'tail-latency', 'fault-recovery'],
    vectors: [
      'Identify a subtle split-brain failure mode in quorum lease renewal and propose an invariant fix',
      'Design a bounded-memory write-ahead log compaction strategy safe under sudden power loss',
      'Propose adaptive token-bucket backpressure to eliminate cascading retry storms across worker pools',
      'Evaluate hedged request cancellation trade-offs to cut p99 tail latency without doubling load',
      'Specify a deterministic chaos test for idempotent dead-letter queue replay after partial writes',
    ],
  },
  {
    id: 'energy-materials',
    label: 'Clean Energy & Thermal Engineering',
    description: 'Screen solid-state electrolytes, dendrite suppression, immersion cooling, and grid stability.',
    domains: ['solid-electrolyte', 'anode-interface', 'thermal-fluid', 'power-electronics', 'grid-storage'],
    vectors: [
      'Propose a testable interface coating or pressure regime to suppress lithium dendrite nucleation',
      'Identify failure mechanisms in silicon-rich anode SEI growth and one chemical stabilization route',
      'Compare two-phase dielectric immersion cooling vs microchannel cold plates at >1 kW/cm2 flux',
      'Propose wide-bandgap SiC/GaN gate-drive switching improvements to cut inverter losses',
      'Design a synthetic inertia and fast-frequency response control loop for battery-backed microgrids',
    ],
  },
  {
    id: 'formal-safety',
    label: 'Formal Verification & AI Safety',
    description: 'Strengthen invariant synthesis, capability sandboxing, and verifiable execution proofs.',
    domains: ['invariant-proof', 'sandboxing', 'replay-audit', 'adversarial-eval', 'policy-bounds'],
    vectors: [
      'Propose an automated invariant check for detecting silent state corruption in autonomous pipelines',
      'Design a minimal capability-based sandbox boundary for untrusted code or tool execution',
      'Specify a cryptographic audit receipt structure enabling zero-trust third-party verification',
      'Identify a realistic prompt-injection or data-exfiltration vector and a structural defense',
      'Propose a calibrated rubric metric to separate genuine reasoning gains from surface memorization',
    ],
  },
];

const TASK_DOMAINS = [
  'classification',
  'extraction',
  'verification',
  'summarization',
  'triage',
] as const;

const SAMPLE_WORKLOAD_VECTORS = [
  'Classify incident severity and emit one concise action item for queue shard',
  'Extract key metric anomalies and return a compact status summary for batch unit',
  'Verify checkpoint invariant consistency and report pass/fail rationale for partition',
  'Summarize telemetry drift across distributed worker slot',
  'Triage dead-letter retry eligibility and recommend backoff strategy for task unit',
];

export function parseCustomTaskInputs(rawText: string): Array<{ domain: string; prompt: string }> {
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  const parsed: Array<{ domain: string; prompt: string }> = [];
  for (const line of lines) {
    if (line.startsWith('{') && line.endsWith('}')) {
      try {
        const obj = JSON.parse(line) as { domain?: string; prompt?: string };
        if (typeof obj.prompt === 'string' && obj.prompt.trim()) {
          parsed.push({
            domain: typeof obj.domain === 'string' && obj.domain.trim() ? obj.domain.trim() : 'custom-rd',
            prompt: obj.prompt.trim(),
          });
          continue;
        }
      } catch {
        // Fall through to plain-text line
      }
    }
    parsed.push({ domain: 'custom-rd', prompt: line });
  }
  return parsed;
}

export function buildTaskBatches(
  tasks: SwarmTaskSpec[],
  batchSize: number
): Array<{ batchIndex: number; batchId: string; tasks: SwarmTaskSpec[] }> {
  const safeBatchSize = Math.max(1, Math.min(1000, Math.floor(batchSize || 1)));
  const batches: Array<{ batchIndex: number; batchId: string; tasks: SwarmTaskSpec[] }> = [];
  for (let i = 0; i < tasks.length; i += safeBatchSize) {
    const batchIndex = Math.floor(i / safeBatchSize) + 1;
    const batchId = `batch-${String(batchIndex).padStart(4, '0')}`;
    const slice = tasks.slice(i, i + safeBatchSize).map((t) => ({
      ...t,
      batchIndex: t.batchIndex ?? batchIndex,
      batchId: t.batchId ?? batchId,
    }));
    batches.push({ batchIndex, batchId, tasks: slice });
  }
  return batches;
}

export function buildTaskManifest(
  runId: string,
  totalTasks: number,
  promptTemplate?: string,
  options?: {
    campaignId?: string;
    customInputs?: Array<{ domain: string; prompt: string }>;
    batchSize?: number;
  }
): SwarmTaskSpec[] {
  const customInputs = options?.customInputs ?? [];
  const effectiveCount =
    customInputs.length > 0
      ? Math.max(1, Math.min(10000, customInputs.length))
      : Math.max(1, Math.min(10000, Math.floor(totalTasks)));

  const safeBatchSize = Math.max(1, Math.min(1000, Math.floor(options?.batchSize ?? effectiveCount)));
  const campaign = RESEARCH_CAMPAIGNS.find((c) => c.id === options?.campaignId);
  const template = (promptTemplate ?? '').trim();
  const tasks: SwarmTaskSpec[] = new Array(effectiveCount);

  for (let i = 0; i < effectiveCount; i++) {
    const seq = i + 1;
    const taskId = `task-${String(seq).padStart(5, '0')}`;
    const batchIndex = Math.floor(i / safeBatchSize) + 1;
    const batchId = `batch-${String(batchIndex).padStart(4, '0')}`;

    let domain: string;
    let prompt: string;

    if (customInputs.length > 0) {
      domain = customInputs[i].domain;
      prompt = customInputs[i].prompt;
    } else if (campaign) {
      domain = campaign.domains[i % campaign.domains.length];
      const vec = campaign.vectors[i % campaign.vectors.length];
      prompt = template
        ? template
            .replaceAll('{{taskId}}', taskId)
            .replaceAll('{{sequence}}', String(seq))
            .replaceAll('{{domain}}', domain)
            .replaceAll('{{vector}}', vec)
        : `[${taskId} | ${domain}] ${vec}. State mechanism, quantitative bottleneck, and one falsifiable experiment in <= 45 words.`;
    } else {
      domain = TASK_DOMAINS[i % TASK_DOMAINS.length];
      const baseVector = SAMPLE_WORKLOAD_VECTORS[i % SAMPLE_WORKLOAD_VECTORS.length];
      prompt = template
        ? template
            .replaceAll('{{taskId}}', taskId)
            .replaceAll('{{sequence}}', String(seq))
            .replaceAll('{{domain}}', domain)
        : `${baseVector} ${taskId} (seq ${seq}, domain=${domain}). Respond in <= 25 words.`;
    }

    const inputHash = sha256Hex(`${runId}|${taskId}|${prompt}`);
    tasks[i] = {
      taskId,
      sequence: seq,
      batchIndex,
      batchId,
      domain,
      prompt,
      inputHash,
    };
  }

  return tasks;
}

export function buildSynthesisPrompt(
  runName: string,
  completedReceipts: TaskReceipt[],
  maxSampleReceipts = 30
): string {
  const step = Math.max(1, Math.floor(completedReceipts.length / maxSampleReceipts));
  const sampled: TaskReceipt[] = [];
  for (let i = 0; i < completedReceipts.length && sampled.length < maxSampleReceipts; i += step) {
    sampled.push(completedReceipts[i]);
  }

  const evidenceBlock = sampled
    .map(
      (r) =>
        `- ${r.taskId} [${r.model}, sha=${r.receiptHash.slice(0, 8)}]: Prompt="${r.prompt.slice(0, 140)}" => Output="${r.output.slice(0, 300)}"`
    )
    .join('\n');

  return `You are a principal R&D engineer synthesizing verified outputs from the "${runName}" distributed inference swarm (${completedReceipts.length} total verified receipts; ${sampled.length} sampled below).
Ground every claim strictly in the task receipts below and cite specific task IDs (e.g. task-00001).

Verified Swarm Receipts:
${evidenceBlock}`;
}

export function classifyDlqReasonCode(errorMessage: string | null | undefined): DlqReasonCode {
  const msg = (errorMessage ?? '').trim();
  if (!msg) return 'UNKNOWN';
  if (/VALIDATION_FAILED|validation failed|failed automated validation|failed validation/i.test(msg)) return 'VALIDATION_FAILED';
  if (/429|RESOURCE_EXHAUSTED|rate limit|quota/i.test(msg)) return 'RATE_LIMIT_429';
  if (/timed out|timeout|AbortError|ETIMEDOUT/i.test(msg)) return 'TIMEOUT';
  if (/500|502|503|504|bad gateway|service unavailable|internal server/i.test(msg)) return 'UPSTREAM_5XX';
  if (/empty output|empty completion|empty response/i.test(msg)) return 'EMPTY_OUTPUT';
  if (/ECONNREFUSED|ENOTFOUND|ECONNRESET|fetch failed|network/i.test(msg)) return 'NETWORK_ERROR';
  if (/API_KEY|GEMINI_API_KEY|401|403|PERMISSION_DENIED|blocked/i.test(msg)) return 'AUTH_OR_CONFIG';
  if (/400|INVALID_ARGUMENT|invalid/i.test(msg)) return 'VALIDATION_ERROR';
  return 'UNKNOWN';
}

export function computeCanonicalReceiptHash(receipt: Omit<TaskReceipt, 'receiptHash'>): string {
  const payload: Record<string, unknown> = {
    runId: receipt.runId,
    taskId: receipt.taskId,
    sequence: receipt.sequence,
    status: receipt.status,
    providerId: receipt.providerId,
    providerKind: receipt.providerKind,
    model: receipt.model,
    promptHash: receipt.promptHash,
    outputHash: receipt.outputHash,
    interactionId: receipt.interactionId,
    latencyMs: receipt.latencyMs,
    attempts: receipt.attempts,
    errorMessage: receipt.errorMessage,
    completedAt: receipt.completedAt,
  };
  if (receipt.batchId !== undefined) {
    payload.batchId = receipt.batchId;
  }
  if (receipt.reasonCode !== undefined) {
    payload.reasonCode = receipt.reasonCode;
  }
  // Optional typed artifact fields bound ONLY when present for 100% legacy receipt parity
  if (receipt.taskType !== undefined) {
    payload.taskType = receipt.taskType;
  }
  if (receipt.inputHash !== undefined) {
    payload.inputHash = receipt.inputHash;
  }
  if (receipt.artifactHash !== undefined) {
    payload.artifactHash = receipt.artifactHash;
  }
  if (receipt.validatorResult !== undefined) {
    payload.validatorResult = {
      passed: receipt.validatorResult.passed,
      score: receipt.validatorResult.score,
      validatorVersion: receipt.validatorResult.validatorVersion,
    };
  }
  return sha256Hex(JSON.stringify(payload));
}

export function createSignedReceipt(params: {
  runId: string;
  taskId: string;
  sequence: number;
  batchId?: string;
  status: 'completed' | 'dlq';
  providerId: string;
  providerKind: ProviderKind;
  model: string;
  prompt: string;
  output: string;
  interactionId: string | null;
  latencyMs: number;
  attempts: number;
  errorMessage: string | null;
  reasonCode?: DlqReasonCode | null;
  attemptHistory?: TaskAttemptRecord[];
  completedAt?: string;
  taskType?: SwarmTaskType;
  inputHash?: string;
  artifactHash?: string;
  artifactBytes?: number;
  validatorResult?: ArtifactValidationResult;
}): TaskReceipt {
  const promptHash = sha256Hex(params.prompt);
  const outputHash = sha256Hex(params.output);
  const completedAt = params.completedAt ?? new Date().toISOString();
  const resolvedReasonCode =
    params.reasonCode !== undefined
      ? params.reasonCode
      : params.status === 'dlq'
        ? classifyDlqReasonCode(params.errorMessage)
        : undefined;

  const unsigned: Omit<TaskReceipt, 'receiptHash'> = {
    runId: params.runId,
    taskId: params.taskId,
    sequence: params.sequence,
    ...(params.batchId !== undefined ? { batchId: params.batchId } : {}),
    status: params.status,
    providerId: params.providerId,
    providerKind: params.providerKind,
    model: params.model,
    prompt: params.prompt,
    output: params.output,
    promptHash,
    outputHash,
    interactionId: params.interactionId,
    latencyMs: params.latencyMs,
    attempts: params.attempts,
    errorMessage: params.errorMessage,
    ...(resolvedReasonCode !== undefined ? { reasonCode: resolvedReasonCode } : {}),
    ...(params.attemptHistory !== undefined ? { attemptHistory: params.attemptHistory } : {}),
    ...(params.taskType !== undefined ? { taskType: params.taskType } : {}),
    ...(params.inputHash !== undefined ? { inputHash: params.inputHash } : {}),
    ...(params.artifactHash !== undefined ? { artifactHash: params.artifactHash } : {}),
    ...(params.artifactBytes !== undefined ? { artifactBytes: params.artifactBytes } : {}),
    ...(params.validatorResult !== undefined ? { validatorResult: params.validatorResult } : {}),
    completedAt,
  };

  return {
    ...unsigned,
    receiptHash: computeCanonicalReceiptHash(unsigned),
  };
}

export function verifyReceiptIntegrity(receipt: TaskReceipt): {
  valid: boolean;
  promptMatch: boolean;
  outputMatch: boolean;
  artifactMatch: boolean;
  receiptMatch: boolean;
  expectedReceiptHash: string;
} {
  const actualPromptHash = sha256Hex(receipt.prompt);
  const actualOutputHash = sha256Hex(receipt.output);
  const promptMatch = actualPromptHash === receipt.promptHash;
  const outputMatch = actualOutputHash === receipt.outputHash;

  let artifactMatch = true;
  if (
    receipt.artifactHash !== undefined &&
    receipt.taskType !== undefined &&
    receipt.inputHash !== undefined &&
    receipt.validatorResult !== undefined
  ) {
    const recomputedArtifactHash = sha256Hex(
      JSON.stringify({
        taskType: receipt.taskType,
        inputHash: receipt.inputHash,
        outputText: receipt.output,
        validatorPassed: receipt.validatorResult.passed,
        validatorScore: receipt.validatorResult.score,
        validatorVersion: receipt.validatorResult.validatorVersion,
      })
    );
    artifactMatch = recomputedArtifactHash === receipt.artifactHash;
  }

  const expectedReceiptHash = computeCanonicalReceiptHash({
    runId: receipt.runId,
    taskId: receipt.taskId,
    sequence: receipt.sequence,
    ...(receipt.batchId !== undefined ? { batchId: receipt.batchId } : {}),
    status: receipt.status,
    providerId: receipt.providerId,
    providerKind: receipt.providerKind,
    model: receipt.model,
    prompt: receipt.prompt,
    output: receipt.output,
    promptHash: actualPromptHash,
    outputHash: actualOutputHash,
    interactionId: receipt.interactionId,
    latencyMs: receipt.latencyMs,
    attempts: receipt.attempts,
    errorMessage: receipt.errorMessage,
    ...(receipt.reasonCode !== undefined ? { reasonCode: receipt.reasonCode } : {}),
    ...(receipt.taskType !== undefined ? { taskType: receipt.taskType } : {}),
    ...(receipt.inputHash !== undefined ? { inputHash: receipt.inputHash } : {}),
    ...(receipt.artifactHash !== undefined ? { artifactHash: receipt.artifactHash } : {}),
    ...(receipt.validatorResult !== undefined ? { validatorResult: receipt.validatorResult } : {}),
    completedAt: receipt.completedAt,
  });
  const receiptMatch = expectedReceiptHash === receipt.receiptHash;
  return {
    valid: promptMatch && outputMatch && artifactMatch && receiptMatch,
    promptMatch,
    outputMatch,
    artifactMatch,
    receiptMatch,
    expectedReceiptHash,
  };
}

export function parseAndRecoverWal(rawJsonl: string): WalRecoveryResult {
  const completedByTaskId = new Map<string, TaskReceipt>();
  const dlqByTaskId = new Map<string, TaskReceipt>();
  let validLineCount = 0;
  let truncatedLinesDiscarded = 0;
  let duplicateLinesDeduplicated = 0;
  let requeuedFromDlqCount = 0;

  if (!rawJsonl.trim()) {
    return {
      completedByTaskId,
      dlqByTaskId,
      validLineCount,
      truncatedLinesDiscarded,
      duplicateLinesDeduplicated,
      requeuedFromDlqCount,
    };
  }

  const lines = rawJsonl.split(/\r?\n/);
  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      continue;
    }
    try {
      const parsed = JSON.parse(trimmed) as TaskReceipt;
      if (!parsed || typeof parsed.taskId !== 'string' || typeof parsed.receiptHash !== 'string') {
        truncatedLinesDiscarded++;
        continue;
      }
      validLineCount++;
      if (parsed.status === 'completed') {
        if (completedByTaskId.has(parsed.taskId)) {
          duplicateLinesDeduplicated++;
        }
        if (dlqByTaskId.has(parsed.taskId)) {
          requeuedFromDlqCount++;
          dlqByTaskId.delete(parsed.taskId);
        }
        completedByTaskId.set(parsed.taskId, parsed);
      } else if (parsed.status === 'dlq') {
        if (completedByTaskId.has(parsed.taskId)) {
          duplicateLinesDeduplicated++;
        } else {
          if (dlqByTaskId.has(parsed.taskId)) {
            duplicateLinesDeduplicated++;
          }
          dlqByTaskId.set(parsed.taskId, parsed);
        }
      }
    } catch {
      truncatedLinesDiscarded++;
    }
  }

  return {
    completedByTaskId,
    dlqByTaskId,
    validLineCount,
    truncatedLinesDiscarded,
    duplicateLinesDeduplicated,
    requeuedFromDlqCount,
  };
}

export function buildDlqSummary(
  manifest: SwarmTaskSpec[],
  dlqByTaskId: Map<string, TaskReceipt>,
  requeuedCount = 0,
  batchSize?: number
): DlqSummaryReport {
  const byReasonCode: Record<string, number> = {};
  const items: DlqEntrySummary[] = [];
  const specMap = new Map(manifest.map((m) => [m.taskId, m]));
  const safeBatchSize = Math.max(1, Math.floor(batchSize ?? (manifest.length || 1)));

  for (const receipt of Array.from(dlqByTaskId.values()).sort((a, b) => a.sequence - b.sequence)) {
    const spec = specMap.get(receipt.taskId);
    const reasonCode = receipt.reasonCode ?? classifyDlqReasonCode(receipt.errorMessage);
    byReasonCode[reasonCode] = (byReasonCode[reasonCode] ?? 0) + 1;
    const derivedBatchIdx = spec?.batchIndex ?? Math.floor((receipt.sequence - 1) / safeBatchSize) + 1;
    const batchId =
      receipt.batchId ?? spec?.batchId ?? `batch-${String(derivedBatchIdx).padStart(4, '0')}`;

    items.push({
      taskId: receipt.taskId,
      sequence: receipt.sequence,
      batchId,
      domain: spec?.domain ?? 'unknown',
      providerId: receipt.providerId,
      model: receipt.model,
      reasonCode,
      errorMessage: receipt.errorMessage ?? 'Execution failed',
      attempts: receipt.attempts,
      attemptHistory: receipt.attemptHistory ?? [
        {
          attempt: receipt.attempts,
          nodeId: receipt.providerId,
          model: receipt.model,
          startedAt: receipt.completedAt,
          latencyMs: receipt.latencyMs,
          outcome: 'error',
          reasonCode,
          errorMessage: receipt.errorMessage,
        },
      ],
      lastFailedAt: receipt.completedAt,
      receiptHash: receipt.receiptHash,
    });
  }

  return {
    totalDlq: items.length,
    requeuedCount,
    byReasonCode,
    items,
  };
}

export function buildRunManifestReport(params: {
  meta: {
    runId: string;
    name: string;
    status: string;
    campaignId?: string;
    totalTasks: number;
    batchSize?: number;
    requestedWorkers: number;
    effectiveConcurrency: number;
    admittedSlotsAtStart: number;
    maxRetries: number;
    baseBackoffMs: number;
    taskTimeoutMs: number;
    createdAt: string;
    startedAt: string | null;
    updatedAt: string;
    finishedAt: string | null;
    activeElapsedMs: number;
  };
  manifest: SwarmTaskSpec[];
  completedByTaskId: Map<string, TaskReceipt>;
  dlqByTaskId: Map<string, TaskReceipt>;
  runningTaskIds?: Set<string>;
  batches: BatchExecutionSummary[];
  telemetry: TelemetrySummary;
  rawWal: string;
  requeuedCount: number;
  backpressure: {
    retriesExecuted: number;
    backoffWaitMsTotal: number;
    nodeCooldownHits: number;
    capacityGap: number;
  };
  merkleRootSha256?: string;
  priorityLaneTaskIds?: string[];
  taskTypeStats?: TaskTypeStatsEntry[];
}): RunManifestReport {
  const { meta, manifest, completedByTaskId, dlqByTaskId } = params;
  const runningCount = params.runningTaskIds?.size ?? 0;
  const completedCount = completedByTaskId.size;
  const dlqCount = dlqByTaskId.size;
  const queuedCount = Math.max(0, manifest.length - completedCount - dlqCount - runningCount);

  const allReceipts = [
    ...Array.from(completedByTaskId.values()),
    ...Array.from(dlqByTaskId.values()),
  ].sort((a, b) => a.sequence - b.sequence);

  const modelsUsed = Array.from(new Set(allReceipts.map((r) => r.model).filter(Boolean)));
  const modelCounts = new Map<string, number>();
  for (const r of allReceipts) {
    modelCounts.set(r.model, (modelCounts.get(r.model) ?? 0) + 1);
  }
  const primaryModel =
    Array.from(modelCounts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'unassigned';

  let verifiedReceipts = 0;
  for (const r of allReceipts) {
    if (verifyReceiptIntegrity(r).valid) {
      verifiedReceipts++;
    }
  }

  const manifestInputHash = sha256Hex(manifest.map((m) => m.inputHash).join('|'));
  const walSha256 = sha256Hex(params.rawWal);
  const receiptChainRootSha256 = sha256Hex(allReceipts.map((r) => r.receiptHash).join('|'));
  const batchSize = Math.max(1, Math.min(1000, Math.floor(meta.batchSize ?? (manifest.length || 1))));
  const dlqSummary = buildDlqSummary(manifest, dlqByTaskId, params.requeuedCount, batchSize);

  return {
    schemaVersion: '1.0.0',
    generatedAt: new Date().toISOString(),
    runId: meta.runId,
    name: meta.name,
    status: meta.status,
    campaignId: meta.campaignId ?? null,
    modelId: primaryModel,
    modelsUsed,
    settings: {
      totalTasks: meta.totalTasks,
      batchSize,
      batchCount: params.batches.length,
      requestedWorkers: meta.requestedWorkers,
      effectiveConcurrency: meta.effectiveConcurrency,
      admittedSlotsAtStart: meta.admittedSlotsAtStart,
      maxRetries: meta.maxRetries,
      baseBackoffMs: meta.baseBackoffMs,
      taskTimeoutMs: meta.taskTimeoutMs,
    },
    counts: {
      total: manifest.length,
      completed: completedCount,
      dlq: dlqCount,
      running: runningCount,
      queued: queuedCount,
    },
    timestamps: {
      createdAt: meta.createdAt,
      startedAt: meta.startedAt,
      updatedAt: meta.updatedAt,
      finishedAt: meta.finishedAt,
      activeElapsedMs: meta.activeElapsedMs,
    },
    performance: params.telemetry,
    backpressure: params.backpressure,
    batches: params.batches,
    hashes: {
      manifestInputHash,
      walSha256,
      receiptChainRootSha256,
      verifiedReceipts,
      totalReceipts: allReceipts.length,
      allReceiptsValid: verifiedReceipts === allReceipts.length,
    },
    dlqSummary: {
      totalDlq: dlqSummary.totalDlq,
      requeuedCount: dlqSummary.requeuedCount,
      byReasonCode: dlqSummary.byReasonCode,
      taskIds: dlqSummary.items.map((item) => item.taskId),
    },
    ...(params.merkleRootSha256 !== undefined ? { merkleRootSha256: params.merkleRootSha256 } : {}),
    ...(params.priorityLaneTaskIds !== undefined ? { priorityLaneTaskIds: params.priorityLaneTaskIds } : {}),
    ...(params.taskTypeStats !== undefined ? { taskTypeStats: params.taskTypeStats } : {}),
  };
}

export function computeBackoffMs(
  attempt: number,
  baseDelayMs = 350,
  maxDelayMs = 15000,
  jitterRatio = 0.2,
  randomFn: () => number = Math.random
): number {
  const safeAttempt = Math.max(1, Math.floor(attempt));
  const exp = Math.min(maxDelayMs, baseDelayMs * Math.pow(2, safeAttempt - 1));
  const jitterSpan = exp * Math.max(0, Math.min(0.5, jitterRatio));
  const offset = (randomFn() * 2 - 1) * jitterSpan;
  return Math.max(50, Math.round(exp + offset));
}

export function computeAdmittedCapacity(
  nodes: InferenceNodeState[],
  requestedWorkers: number
): {
  configuredWorkersTotal: number;
  admittedNodesCount: number;
  operationalSlotsTotal: number;
  effectiveConcurrency: number;
  capacityGap: number;
} {
  let configuredWorkersTotal = 0;
  let admittedNodesCount = 0;
  let operationalSlotsTotal = 0;

  for (const node of nodes) {
    if (!node.enabled) {
      continue;
    }
    configuredWorkersTotal += Math.max(0, node.configuredWorkers);
    if (node.admissionStatus === 'admitted' || node.admissionStatus === 'degraded') {
      admittedNodesCount += 1;
      operationalSlotsTotal += Math.max(0, node.operationalSlots);
    }
  }

  const safeRequested = Math.max(1, Math.floor(requestedWorkers));
  const effectiveConcurrency = Math.min(safeRequested, operationalSlotsTotal);
  const capacityGap = Math.max(0, safeRequested - operationalSlotsTotal);

  return {
    configuredWorkersTotal,
    admittedNodesCount,
    operationalSlotsTotal,
    effectiveConcurrency,
    capacityGap,
  };
}

export function computeTelemetryMetrics(
  latenciesMs: number[],
  completedCount: number,
  elapsedMs: number
): TelemetrySummary {
  const tasksPerSec =
    elapsedMs > 0 && completedCount > 0
      ? Number((completedCount / Math.max(0.001, elapsedMs / 1000)).toFixed(2))
      : 0;

  if (latenciesMs.length === 0) {
    return {
      avgLatencyMs: 0,
      p50LatencyMs: 0,
      p95LatencyMs: 0,
      p99LatencyMs: 0,
      tasksPerSec,
    };
  }

  const sorted = [...latenciesMs].sort((a, b) => a - b);
  const sum = sorted.reduce((acc, v) => acc + v, 0);
  const percentile = (p: number) => {
    const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
    return Math.round(sorted[idx]);
  };

  return {
    avgLatencyMs: Math.round(sum / sorted.length),
    p50LatencyMs: percentile(0.5),
    p95LatencyMs: percentile(0.95),
    p99LatencyMs: percentile(0.99),
    tasksPerSec,
  };
}
