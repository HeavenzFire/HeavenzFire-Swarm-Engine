import type {
  ArtifactValidationResult,
  BatchExecutionSummary,
  DlqEntrySummary,
  DlqReasonCode,
  DlqSummaryReport,
  InferenceNodeState,
  ProviderKind,
  RunManifestReport,
  SwarmTaskSpec,
  SwarmTaskType,
  TaskAttemptRecord,
  TaskReceipt,
  TaskTypeStatsEntry,
  TelemetrySummary,
} from '../engine/swarmCore';
import type { MerkleInclusionProof, MerkleTreeSummary, RunComparisonReport } from '../engine/frontierCore';
import type { TypedTaskArtifact } from '../engine/typedWorkCore';
import type { NodeQuotaStatusSnapshot } from '../engine/quotaCore';

export interface QuotaParkState {
  parkedAt: string;
  resumeAtIso: string | null;
  reason: string;
  affectedNodeIds: string[];
  queuedPreservedCount: number;
}

export type NavSection = 'overview' | 'quality' | 'nodes' | 'manifest' | 'durability' | 'mcp';

export type RunStatus = 'idle' | 'running' | 'paused' | 'completed' | 'failed';

export interface SwarmRunMeta {
  runId: string;
  name: string;
  totalTasks: number;
  batchSize: number;
  requestedWorkers: number;
  maxRetries: number;
  baseBackoffMs: number;
  taskTimeoutMs: number;
  promptTemplate: string;
  campaignId?: string;
  status: RunStatus;
  createdAt: string;
  updatedAt: string;
  startedAt: string | null;
  finishedAt: string | null;
  activeElapsedMs: number;
  effectiveConcurrency: number;
  admittedSlotsAtStart: number;
  lastError: string | null;
  retriesExecuted?: number;
  backoffWaitMsTotal?: number;
  nodeCooldownHits?: number;
  requeuedCount?: number;
  autoResumeOnBoot?: boolean;
  priorityLaneTaskIds?: string[];
  rpmPacerWaitsTotal?: number;
  quotaFailoversTotal?: number;
  quotaPark?: QuotaParkState | null;
}

export interface WorkerSlotSnapshot {
  workerIndex: number;
  state: 'idle' | 'executing' | 'backoff';
  nodeId: string | null;
  taskId: string | null;
  batchId: string | null;
  attempt: number;
  startedAt: string | null;
}

export interface SystemUtilizationSnapshot {
  rssMb: number;
  heapUsedMb: number;
  heapTotalMb: number;
  loadAvg1m: number;
  cpuCount: number;
  uptimeSec: number;
}

export interface ThroughputPoint {
  ts: string;
  completedTotal: number;
  tasksPerSec: number;
  p50Ms: number;
  p95Ms: number;
}

export interface SwarmSynthesisReport {
  generatedAt: string;
  model: string;
  receiptCountAnalyzed: number;
  executiveBrief: string;
  topBreakthroughs: Array<{
    title: string;
    detail: string;
    citedTaskIds: string[];
  }>;
  recurringBottlenecks: string[];
  recommendedExperiments: string[];
  citedTaskIds: string[];
}

export interface BackpressureSnapshot {
  requestedWorkers: number;
  effectiveConcurrency: number;
  admittedSlots: number;
  capacityGap: number;
  retriesExecuted: number;
  backoffWaitMsTotal: number;
  nodeCooldownHits: number;
  activeCooldowns: Array<{ nodeId: string; remainingMs: number }>;
  throttledByAdmission: boolean;
  rpmPacerWaitsTotal?: number;
  quotaFailoversTotal?: number;
  quotaNodes?: NodeQuotaStatusSnapshot[];
  quotaPark?: QuotaParkState | null;
}

export interface RunSummarySnapshot {
  meta: SwarmRunMeta;
  modelId: string;
  counts: {
    total: number;
    completed: number;
    dlq: number;
    running: number;
    queued: number;
  };
  telemetry: TelemetrySummary;
  workers: WorkerSlotSnapshot[];
  batches: BatchExecutionSummary[];
  backpressure: BackpressureSnapshot;
  dlqSummary: DlqSummaryReport;
  synthesis: SwarmSynthesisReport | null;
  system: SystemUtilizationSnapshot;
  throughputSeries: ThroughputPoint[];
  recentReceipts: TaskReceipt[];
  walStats: {
    validLineCount: number;
    truncatedLinesDiscarded: number;
    duplicateLinesDeduplicated: number;
    requeuedFromDlqCount: number;
  };
  taskTypeStats?: TaskTypeStatsEntry[];
  merkleRootSha256?: string;
  priorityLane?: Array<{
    taskId: string;
    batchId: string;
    taskType: SwarmTaskType;
    status: 'queued' | 'running' | 'completed' | 'dlq';
    validatorPassed: boolean | null;
    validatorScore: number | null;
    artifactBytes: number;
    latencyMs: number | null;
    receiptHash: string | null;
    model: string | null;
    reasonCode: DlqReasonCode | null;
  }>;
}

export interface DurabilityCheckResult {
  id: string;
  name: string;
  passed: boolean;
  durationMs: number;
  detail: string;
}

export interface DurabilitySuiteReport {
  ranAt: string;
  allPassed: boolean;
  totalDurationMs: number;
  checks: DurabilityCheckResult[];
}

export interface ManifestPageResponse {
  runId: string;
  totalFiltered: number;
  page: number;
  pageSize: number;
  items: Array<{
    spec: SwarmTaskSpec;
    status: 'queued' | 'running' | 'completed' | 'dlq';
    receipt: TaskReceipt | null;
  }>;
}

export interface ReceiptVerificationResult {
  valid: boolean;
  promptMatch: boolean;
  outputMatch: boolean;
  artifactMatch?: boolean;
  receiptMatch: boolean;
  expectedReceiptHash: string;
}

export interface VerifyAllReceiptsResult {
  runId: string;
  totalReceipts: number;
  verifiedReceipts: number;
  failedReceipts: number;
  invalidTaskIds: string[];
  allValid: boolean;
}

export interface McpToolDescriptor {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
}

export interface McpCallLogEntry {
  id: string;
  method: string;
  toolName: string | null;
  ok: boolean;
  durationMs: number;
  calledAt: string;
  summary: string;
}

export interface McpBridgeStatusSnapshot {
  serverName: string;
  serverVersion: string;
  protocolVersion: string;
  transports: Array<{
    kind: 'http-jsonrpc' | 'stdio';
    endpoint: string;
    active: boolean;
  }>;
  health: 'healthy' | 'degraded';
  geminiKeyBoundary: 'server-env-only';
  tools: McpToolDescriptor[];
  lastCall: McpCallLogEntry | null;
  recentCalls: McpCallLogEntry[];
}

export interface McpSelfTestStep {
  step: string;
  method: string;
  toolName: string | null;
  passed: boolean;
  durationMs: number;
  detail: string;
}

export interface McpSelfTestReport {
  ranAt: string;
  allPassed: boolean;
  totalDurationMs: number;
  steps: McpSelfTestStep[];
}

export type {
  ArtifactValidationResult,
  BatchExecutionSummary,
  DlqEntrySummary,
  DlqReasonCode,
  DlqSummaryReport,
  InferenceNodeState,
  MerkleInclusionProof,
  MerkleTreeSummary,
  ProviderKind,
  RunComparisonReport,
  RunManifestReport,
  SwarmTaskSpec,
  SwarmTaskType,
  TaskAttemptRecord,
  TaskReceipt,
  TaskTypeStatsEntry,
  TelemetrySummary,
  TypedTaskArtifact,
};
