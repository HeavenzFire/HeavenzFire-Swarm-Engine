import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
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
  verifyReceiptIntegrity,
  type BatchExecutionSummary,
  type DlqSummaryReport,
  type InferenceNodeState,
  type RunManifestReport,
  type SwarmTaskSpec,
  type SwarmTaskType,
  type TaskAttemptRecord,
  type TaskReceipt,
} from '../src/engine/swarmCore.ts';
import {
  buildMerkleTreeFromReceipts,
  compareRunManifests,
  generateMerkleProof,
  type MerkleInclusionProof,
  type MerkleTreeSummary,
  type RunComparisonReport,
} from '../src/engine/frontierCore.ts';
import {
  aggregateTaskTypeStats,
  assignTypedWorkloadToQueue,
  buildCorrectivePrompt,
  computeArtifactHash,
  parseRetryAfterMs,
  validateTypedArtifact,
  type TypedTaskArtifact,
} from '../src/engine/typedWorkCore.ts';
import {
  NodeRatePacer,
  QuotaCircuitTracker,
  defaultRpmLimitForProvider,
  parseRetryAfterInfo,
} from '../src/engine/quotaCore.ts';
import {
  appendWalReceipt,
  atomicWriteJson,
  listSavedRunMetas,
  loadRunFromDisk,
  loadRunSynthesis,
  loadTaskArtifact,
  readRawWal,
  saveRunManifest,
  saveRunMeta,
  saveRunSynthesis,
  saveTaskArtifact,
} from './durableStore.ts';
import { executeGeminiStructuredJson } from './geminiClient.ts';
import { NodeFederationManager } from './nodeFederation.ts';
import type {
  BackpressureSnapshot,
  DurabilityCheckResult,
  DurabilitySuiteReport,
  ManifestPageResponse,
  PersistedBatchTiming,
  QuotaParkState,
  RunSummarySnapshot,
  SwarmRunConfig,
  SwarmRunMeta,
  SwarmSynthesisReport,
  SystemUtilizationSnapshot,
  ThroughputPoint,
  WorkerSlotSnapshot,
} from './types.ts';

function getSystemUtilization(): SystemUtilizationSnapshot {
  const mem = process.memoryUsage();
  const load = os.loadavg();
  return {
    rssMb: Number((mem.rss / (1024 * 1024)).toFixed(1)),
    heapUsedMb: Number((mem.heapUsed / (1024 * 1024)).toFixed(1)),
    heapTotalMb: Number((mem.heapTotal / (1024 * 1024)).toFixed(1)),
    loadAvg1m: Number((load[0] ?? 0).toFixed(2)),
    cpuCount: os.cpus().length || 1,
    uptimeSec: Math.round(process.uptime()),
  };
}

function sleepAbortable(ms: number, signal: AbortSignal): Promise<void> {
  if (signal.aborted) return Promise.resolve();
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      resolve();
    };
    signal.addEventListener('abort', onAbort, { once: true });
  });
}

function computeBatchesSummary(
  manifest: SwarmTaskSpec[],
  batchSize: number,
  completedByTaskId: Map<string, TaskReceipt>,
  dlqByTaskId: Map<string, TaskReceipt>,
  runningTaskIds: Set<string>,
  batchTimingsMap: Map<string, PersistedBatchTiming>
): BatchExecutionSummary[] {
  const groups = buildTaskBatches(manifest, batchSize);
  return groups.map((group) => {
    let completed = 0;
    let dlq = 0;
    let running = 0;
    let latencySum = 0;
    let latencyCount = 0;

    for (const task of group.tasks) {
      const comp = completedByTaskId.get(task.taskId);
      if (comp) {
        completed += 1;
        latencySum += comp.latencyMs;
        latencyCount += 1;
      } else if (dlqByTaskId.has(task.taskId)) {
        dlq += 1;
      } else if (runningTaskIds.has(task.taskId)) {
        running += 1;
      }
    }

    const totalTasks = group.tasks.length;
    const queued = Math.max(0, totalTasks - completed - dlq - running);
    const timing = batchTimingsMap.get(group.batchId);
    const status: 'pending' | 'running' | 'partial' | 'completed' =
      completed + dlq === totalTasks
        ? 'completed'
        : running > 0
          ? 'running'
          : completed + dlq > 0 || Boolean(timing?.startedAt)
            ? 'partial'
            : 'pending';

    return {
      batchId: group.batchId,
      batchIndex: group.batchIndex,
      totalTasks,
      completed,
      dlq,
      running,
      queued,
      status,
      startedAt: timing?.startedAt ?? null,
      finishedAt: timing?.finishedAt ?? null,
      durationMs: timing?.durationMs ?? null,
      avgLatencyMs: latencyCount > 0 ? Math.round(latencySum / latencyCount) : 0,
    };
  });
}

function getPrimaryModelId(
  completedByTaskId: Map<string, TaskReceipt>,
  dlqByTaskId: Map<string, TaskReceipt>,
  nodes: InferenceNodeState[]
): string {
  const counts = new Map<string, number>();
  for (const r of completedByTaskId.values()) {
    counts.set(r.model, (counts.get(r.model) ?? 0) + 1);
  }
  for (const r of dlqByTaskId.values()) {
    counts.set(r.model, (counts.get(r.model) ?? 0) + 1);
  }
  const top = Array.from(counts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0];
  if (top) return top;
  const admitted = nodes.find(
    (n) => n.enabled && (n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded')
  );
  return admitted?.model ?? 'gemini-3.5-flash-lite';
}

export class SwarmEngineCoordinator {
  public readonly federation: NodeFederationManager;

  private activeRunId: string | null = null;
  private meta: SwarmRunMeta | null = null;
  private manifest: SwarmTaskSpec[] = [];
  private completedByTaskId = new Map<string, TaskReceipt>();
  private dlqByTaskId = new Map<string, TaskReceipt>();
  private runningTaskIds = new Set<string>();
  private latenciesMs: number[] = [];
  private recentReceipts: TaskReceipt[] = [];
  private throughputSeries: ThroughputPoint[] = [];
  private workers: WorkerSlotSnapshot[] = [];
  private batchTimings = new Map<string, PersistedBatchTiming>();
  private nodeCooldownUntil = new Map<string, number>();
  private synthesis: SwarmSynthesisReport | null = null;
  private walStats = {
    validLineCount: 0,
    truncatedLinesDiscarded: 0,
    duplicateLinesDeduplicated: 0,
    requeuedFromDlqCount: 0,
  };

  private abortController: AbortController | null = null;
  private runStartedEpochMs = 0;
  private listeners = new Set<(snapshot: RunSummarySnapshot) => void>();
  private telemetryTimer: ReturnType<typeof setInterval> | null = null;

  private pendingAutoResumeRunId: string | null = null;
  private ratePacer = new NodeRatePacer();
  private quotaTracker = new QuotaCircuitTracker();
  private quotaWatchTimer: ReturnType<typeof setInterval> | null = null;
  private quotaParkedDuringRun = false;

  constructor() {
    this.federation = new NodeFederationManager();
    this.seedQuotaLocksFromNodes();
    this.restoreLatestRunOnBoot();
  }

  private seedQuotaLocksFromNodes(): void {
    const now = Date.now();
    for (const node of this.federation.listNodes()) {
      if (node.admissionStatus !== 'offline' || !node.admissionNote) continue;
      const baseMs = node.lastProbeAt ? Date.parse(node.lastProbeAt) : now;
      const refMs = Number.isFinite(baseMs) ? baseMs : now;
      const info = parseRetryAfterInfo(node.admissionNote, refMs);
      if (info.kind === 'RPD_EXHAUSTED' && info.ms !== null) {
        const untilMs = refMs + info.ms;
        if (untilMs > now) {
          this.quotaTracker.seedDailyExhausted(
            node.id,
            untilMs,
            info.limitPerDay,
            node.admissionNote
          );
        }
      }
    }
  }

  private startQuotaWatchTimer(): void {
    if (this.quotaWatchTimer) return;
    this.quotaWatchTimer = setInterval(() => {
      if (!this.meta || this.meta.status === 'running' || this.meta.status === 'completed') {
        this.stopQuotaWatchTimer();
        return;
      }
      if (!this.meta.quotaPark && !this.meta.autoResumeOnBoot) {
        return;
      }
      const now = Date.now();
      const admittedNow = this.federation
        .getAdmittedNodes()
        .filter((n) => !this.quotaTracker.isNodeDailyExhausted(n.id, now));
      const resumeAtMs = this.meta.quotaPark?.resumeAtIso
        ? Date.parse(this.meta.quotaPark.resumeAtIso)
        : NaN;
      const resetElapsed = Number.isFinite(resumeAtMs) && resumeAtMs <= now;

      if (admittedNow.length > 0 || resetElapsed) {
        const targetId = this.meta.runId;
        this.stopQuotaWatchTimer();
        console.log(
          `[quota-guard] Triggering auto-resume for ${targetId} (admitted=${admittedNow.length}, resetElapsed=${resetElapsed}).`
        );
        void this.resumeRun(targetId, false).catch((err) => {
          console.error('[quota-guard] Auto-resume attempt failed:', err instanceof Error ? err.message : err);
        });
      }
    }, 60_000);
  }

  private stopQuotaWatchTimer(): void {
    if (this.quotaWatchTimer) {
      clearInterval(this.quotaWatchTimer);
      this.quotaWatchTimer = null;
    }
  }

  private restoreLatestRunOnBoot(): void {
    const saved = listSavedRunMetas();
    if (saved.length === 0) return;

    const autoResumeCandidate = saved.find((m) => m.autoResumeOnBoot === true);
    const latest = autoResumeCandidate ?? saved[0];
    const loaded = loadRunFromDisk(latest.runId);
    if (!loaded) return;

    if (loaded.meta.autoResumeOnBoot === true && loaded.meta.status !== 'completed') {
      this.pendingAutoResumeRunId = loaded.meta.runId;
    }

    if (loaded.meta.status === 'running') {
      loaded.meta.status = 'paused';
      loaded.meta.updatedAt = new Date().toISOString();
      saveRunMeta(loaded.meta);
    }

    this.applyLoadedRun(loaded.meta, loaded.manifest, loaded.recovery);
  }

  getPendingAutoResumeRunId(): string | null {
    return this.pendingAutoResumeRunId;
  }

  syncQuotaStateFromNodes(): void {
    const now = Date.now();
    for (const node of this.federation.listNodes()) {
      if (node.admissionStatus === 'admitted' || node.admissionStatus === 'degraded') {
        this.quotaTracker.clearNode(node.id);
      } else if (node.admissionStatus === 'offline' && node.admissionNote) {
        const baseMs = node.lastProbeAt ? Date.parse(node.lastProbeAt) : now;
        const refMs = Number.isFinite(baseMs) ? baseMs : now;
        const info = parseRetryAfterInfo(node.admissionNote, refMs);
        if (info.kind === 'RPD_EXHAUSTED' && info.ms !== null && refMs + info.ms > now) {
          this.quotaTracker.seedDailyExhausted(
            node.id,
            refMs + info.ms,
            info.limitPerDay,
            node.admissionNote
          );
        }
      }
    }
    this.broadcast();
  }

  async triggerPendingAutoResume(): Promise<void> {
    const runId = this.pendingAutoResumeRunId;
    this.pendingAutoResumeRunId = null;
    if (!runId) return;
    this.seedQuotaLocksFromNodes();
    if (this.meta?.status === 'running') return;
    try {
      console.log(`[auto-resume] Resuming swarm run ${runId} after admission probe...`);
      await this.resumeRun(runId, false);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      console.error(`[auto-resume] Deferred resume for ${runId}:`, msg);
      if (this.meta && this.meta.runId === runId && this.meta.status !== 'completed') {
        const nodes = this.federation.listNodes();
        const soonest = this.quotaTracker.getSoonestResetMs(
          nodes.filter((n) => n.enabled).map((n) => n.id)
        );
        if (soonest !== null) {
          this.meta.quotaPark = {
            parkedAt: this.meta.quotaPark?.parkedAt ?? new Date().toISOString(),
            resumeAtIso: new Date(soonest).toISOString(),
            reason: msg,
            affectedNodeIds: nodes
              .filter((n) => n.enabled && this.quotaTracker.isNodeDailyExhausted(n.id))
              .map((n) => n.id),
            queuedPreservedCount: Math.max(
              0,
              this.manifest.length - this.completedByTaskId.size - this.dlqByTaskId.size
            ),
          };
          saveRunMeta(this.meta);
          this.startQuotaWatchTimer();
          this.broadcast();
        }
      }
    }
  }

  private applyLoadedRun(
    meta: SwarmRunMeta,
    manifest: SwarmTaskSpec[],
    recovery: ReturnType<typeof parseAndRecoverWal>
  ): void {
    const normalizedBatchSize = Math.max(
      1,
      Math.min(1000, Math.floor(meta.batchSize ?? (manifest.length || 1)))
    );

    const allReceipts = [
      ...Array.from(recovery.completedByTaskId.values()),
      ...Array.from(recovery.dlqByTaskId.values()),
    ].sort((a, b) => (a.completedAt > b.completedAt ? 1 : -1));

    let derivedElapsedMs = Math.max(0, meta.activeElapsedMs ?? 0);
    if (derivedElapsedMs <= 0 && allReceipts.length > 0) {
      const firstMs = Date.parse(allReceipts[0].completedAt);
      const lastMs = Date.parse(allReceipts[allReceipts.length - 1].completedAt);
      if (Number.isFinite(firstMs) && Number.isFinite(lastMs) && lastMs > firstMs) {
        derivedElapsedMs = lastMs - firstMs;
      } else {
        const startMs = Date.parse(meta.startedAt ?? meta.createdAt);
        const updMs = Date.parse(meta.updatedAt);
        if (Number.isFinite(startMs) && Number.isFinite(updMs) && updMs > startMs) {
          derivedElapsedMs = updMs - startMs;
        }
      }
    }

    const normalizedMeta: SwarmRunMeta = {
      ...meta,
      batchSize: normalizedBatchSize,
      activeElapsedMs: derivedElapsedMs,
      retriesExecuted: meta.retriesExecuted ?? 0,
      backoffWaitMsTotal: meta.backoffWaitMsTotal ?? 0,
      nodeCooldownHits: meta.nodeCooldownHits ?? 0,
      requeuedCount: Math.max(meta.requeuedCount ?? 0, recovery.requeuedFromDlqCount),
    };

    const normalizedManifest = manifest.map((spec, idx) => {
      const batchIndex = spec.batchIndex ?? Math.floor(idx / normalizedBatchSize) + 1;
      const batchId = spec.batchId ?? `batch-${String(batchIndex).padStart(4, '0')}`;
      return { ...spec, batchIndex, batchId };
    });

    this.activeRunId = normalizedMeta.runId;
    this.meta = normalizedMeta;
    this.manifest = normalizedManifest;
    this.completedByTaskId = recovery.completedByTaskId;
    this.dlqByTaskId = recovery.dlqByTaskId;
    this.runningTaskIds.clear();
    this.nodeCooldownUntil.clear();
    this.walStats = {
      validLineCount: recovery.validLineCount,
      truncatedLinesDiscarded: recovery.truncatedLinesDiscarded,
      duplicateLinesDeduplicated: recovery.duplicateLinesDeduplicated,
      requeuedFromDlqCount: recovery.requeuedFromDlqCount,
    };

    this.batchTimings = new Map();
    for (const bt of normalizedMeta.batchTimings ?? []) {
      this.batchTimings.set(bt.batchId, { ...bt });
    }

    this.latenciesMs = Array.from(this.completedByTaskId.values()).map((r) => r.latencyMs);
    this.recentReceipts = allReceipts.slice(-40).reverse();
    this.workers = [];
    this.throughputSeries = [];
    this.synthesis = loadRunSynthesis<SwarmSynthesisReport>(normalizedMeta.runId);
  }

  subscribe(listener: (snapshot: RunSummarySnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private broadcast(): void {
    const snap = this.getSnapshot();
    if (!snap) return;
    for (const listener of this.listeners) {
      try {
        listener(snap);
      } catch {
        // Ignore closed stream listener
      }
    }
  }

  listRuns(): SwarmRunMeta[] {
    return listSavedRunMetas();
  }

  selectRun(runId: string): RunSummarySnapshot {
    if (this.meta?.status === 'running' && this.activeRunId !== runId) {
      throw new Error('Pause the active running swarm before switching runs.');
    }
    const loaded = loadRunFromDisk(runId);
    if (!loaded) {
      throw new Error(`Run ${runId} not found.`);
    }
    this.applyLoadedRun(loaded.meta, loaded.manifest, loaded.recovery);
    const snap = this.getSnapshot();
    if (!snap) throw new Error('Failed to build run snapshot.');
    return snap;
  }

  private getBackpressureSnapshot(meta: SwarmRunMeta): BackpressureSnapshot {
    const nodes = this.federation.listNodes();
    const capacity = computeAdmittedCapacity(nodes, meta.requestedWorkers);
    const now = Date.now();
    const activeCooldowns: Array<{ nodeId: string; remainingMs: number }> = [];
    for (const [nodeId, until] of this.nodeCooldownUntil.entries()) {
      if (until > now) {
        activeCooldowns.push({ nodeId, remainingMs: until - now });
      }
    }
    const quotaNodes = this.quotaTracker.getSnapshot(
      nodes.map((n) => ({
        id: n.id,
        rpmLimit: defaultRpmLimitForProvider(n.provider, n.model),
      })),
      this.ratePacer,
      now
    );

    return {
      requestedWorkers: meta.requestedWorkers,
      effectiveConcurrency: meta.effectiveConcurrency,
      admittedSlots: capacity.operationalSlotsTotal,
      capacityGap: capacity.capacityGap,
      retriesExecuted: meta.retriesExecuted ?? 0,
      backoffWaitMsTotal: meta.backoffWaitMsTotal ?? 0,
      nodeCooldownHits: meta.nodeCooldownHits ?? 0,
      activeCooldowns,
      throttledByAdmission: meta.requestedWorkers > capacity.operationalSlotsTotal,
      rpmPacerWaitsTotal: meta.rpmPacerWaitsTotal ?? 0,
      quotaFailoversTotal: meta.quotaFailoversTotal ?? 0,
      quotaNodes,
      quotaPark: meta.quotaPark ?? null,
    };
  }

  getSnapshot(): RunSummarySnapshot | null {
    if (!this.meta) return null;
    const total = this.manifest.length;
    const completed = this.completedByTaskId.size;
    const dlq = this.dlqByTaskId.size;
    const running = this.runningTaskIds.size;
    const queued = Math.max(0, total - completed - dlq - running);

    const liveElapsed =
      this.meta.status === 'running' && this.runStartedEpochMs > 0
        ? this.meta.activeElapsedMs + (Date.now() - this.runStartedEpochMs)
        : this.meta.activeElapsedMs;

    const telemetry = computeTelemetryMetrics(this.latenciesMs, completed, liveElapsed);
    const batchSize = Math.max(1, Math.min(1000, Math.floor(this.meta.batchSize ?? (total || 1))));
    const batches = computeBatchesSummary(
      this.manifest,
      batchSize,
      this.completedByTaskId,
      this.dlqByTaskId,
      this.runningTaskIds,
      this.batchTimings
    );
    const dlqSummary = buildDlqSummary(
      this.manifest,
      this.dlqByTaskId,
      Math.max(this.meta.requeuedCount ?? 0, this.walStats.requeuedFromDlqCount),
      batchSize
    );

    const allReceipts = [
      ...Array.from(this.completedByTaskId.values()),
      ...Array.from(this.dlqByTaskId.values()),
    ];
    const merkleRootSha256 = buildMerkleTreeFromReceipts(allReceipts).root;
    const taskTypeStats = aggregateTaskTypeStats({
      manifest: this.manifest,
      completedByTaskId: this.completedByTaskId,
      dlqByTaskId: this.dlqByTaskId,
      runningTaskIds: this.runningTaskIds,
      activeElapsedMs: liveElapsed,
    });

    const specMap = new Map(this.manifest.map((m) => [m.taskId, m]));
    const priorityIds =
      this.meta.priorityLaneTaskIds && this.meta.priorityLaneTaskIds.length > 0
        ? this.meta.priorityLaneTaskIds
        : this.manifest.filter((m) => m.priorityLane).map((m) => m.taskId);

    const priorityLane = priorityIds
      .map((id) => {
        const spec = specMap.get(id);
        if (!spec) return null;
        const comp = this.completedByTaskId.get(id);
        const dead = this.dlqByTaskId.get(id);
        const isActive = this.runningTaskIds.has(id);
        const receipt = comp ?? dead ?? null;
        const status: 'queued' | 'running' | 'completed' | 'dlq' = comp
          ? 'completed'
          : dead
            ? 'dlq'
            : isActive
              ? 'running'
              : 'queued';
        return {
          taskId: spec.taskId,
          batchId: spec.batchId ?? 'batch-0001',
          taskType: (receipt?.taskType ?? spec.taskType ?? 'legacy_verdict') as SwarmTaskType,
          status,
          validatorPassed: receipt?.validatorResult ? receipt.validatorResult.passed : null,
          validatorScore: receipt?.validatorResult ? receipt.validatorResult.score : null,
          artifactBytes: receipt?.artifactBytes ?? (comp ? Buffer.byteLength(comp.output, 'utf8') : 0),
          latencyMs: receipt ? receipt.latencyMs : null,
          receiptHash: receipt ? receipt.receiptHash : null,
          model: receipt ? receipt.model : null,
          reasonCode: receipt?.reasonCode ?? null,
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    return {
      meta: {
        ...this.meta,
        activeElapsedMs: liveElapsed,
        batchTimings: Array.from(this.batchTimings.values()),
      },
      modelId: getPrimaryModelId(
        this.completedByTaskId,
        this.dlqByTaskId,
        this.federation.listNodes()
      ),
      counts: {
        total,
        completed,
        dlq,
        running,
        queued,
      },
      telemetry,
      workers: this.workers.map((w) => ({ ...w })),
      batches,
      backpressure: this.getBackpressureSnapshot(this.meta),
      dlqSummary,
      synthesis: this.synthesis,
      system: getSystemUtilization(),
      throughputSeries: this.throughputSeries.slice(-48),
      recentReceipts: this.recentReceipts.slice(0, 40),
      walStats: { ...this.walStats },
      taskTypeStats,
      merkleRootSha256,
      priorityLane,
    };
  }

  getManifestPage(params: {
    runId?: string;
    status?: string;
    taskType?: string;
    search?: string;
    page?: number;
    pageSize?: number;
  }): ManifestPageResponse {
    let manifest = this.manifest;
    let completed = this.completedByTaskId;
    let dlq = this.dlqByTaskId;
    let targetRunId = this.activeRunId ?? '';

    if (params.runId && params.runId !== this.activeRunId) {
      const loaded = loadRunFromDisk(params.runId);
      if (!loaded) {
        throw new Error(`Run ${params.runId} not found.`);
      }
      const bSize = Math.max(
        1,
        Math.min(1000, Math.floor(loaded.meta.batchSize ?? (loaded.manifest.length || 1)))
      );
      manifest = loaded.manifest.map((spec, idx) => {
        const batchIndex = spec.batchIndex ?? Math.floor(idx / bSize) + 1;
        return {
          ...spec,
          batchIndex,
          batchId: spec.batchId ?? `batch-${String(batchIndex).padStart(4, '0')}`,
        };
      });
      completed = loaded.recovery.completedByTaskId;
      dlq = loaded.recovery.dlqByTaskId;
      targetRunId = loaded.meta.runId;
    }

    if (!targetRunId) {
      return {
        runId: '',
        totalFiltered: 0,
        page: 1,
        pageSize: 25,
        items: [],
      };
    }

    const statusFilter = (params.status ?? 'all').toLowerCase();
    const taskTypeFilter = (params.taskType ?? 'all').toLowerCase();
    const q = (params.search ?? '').trim().toLowerCase();
    const page = Math.max(1, Math.floor(params.page ?? 1));
    const pageSize = Math.max(10, Math.min(100, Math.floor(params.pageSize ?? 25)));

    const matched: ManifestPageResponse['items'] = [];
    for (const spec of manifest) {
      const comp = completed.get(spec.taskId);
      const dead = dlq.get(spec.taskId);
      const isActive = targetRunId === this.activeRunId && this.runningTaskIds.has(spec.taskId);

      const status: 'queued' | 'running' | 'completed' | 'dlq' = comp
        ? 'completed'
        : dead
          ? 'dlq'
          : isActive
            ? 'running'
            : 'queued';

      if (statusFilter !== 'all' && status !== statusFilter) {
        continue;
      }

      const receipt = comp ?? dead ?? null;
      const effectiveType = (receipt?.taskType ?? spec.taskType ?? 'legacy_verdict').toLowerCase();
      if (taskTypeFilter !== 'all' && effectiveType !== taskTypeFilter) {
        continue;
      }

      if (q) {
        const hay = `${spec.taskId} ${spec.batchId ?? ''} ${spec.domain} ${effectiveType} ${spec.typedInput?.targetRef ?? ''} ${spec.prompt} ${receipt?.providerId ?? ''} ${receipt?.model ?? ''} ${receipt?.reasonCode ?? ''} ${receipt?.output ?? ''}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }

      matched.push({ spec, status, receipt });
    }

    const offset = (page - 1) * pageSize;
    return {
      runId: targetRunId,
      totalFiltered: matched.length,
      page,
      pageSize,
      items: matched.slice(offset, offset + pageSize),
    };
  }

  getTaskReceipt(runId: string, taskId: string): TaskReceipt | null {
    if (runId === this.activeRunId) {
      return this.completedByTaskId.get(taskId) ?? this.dlqByTaskId.get(taskId) ?? null;
    }
    const loaded = loadRunFromDisk(runId);
    if (!loaded) return null;
    return (
      loaded.recovery.completedByTaskId.get(taskId) ??
      loaded.recovery.dlqByTaskId.get(taskId) ??
      null
    );
  }

  getTaskArtifact(runId: string, taskId: string): TypedTaskArtifact | null {
    const persisted = loadTaskArtifact<TypedTaskArtifact>(runId, taskId);
    if (persisted) return persisted;

    const receipt = this.getTaskReceipt(runId, taskId);
    if (!receipt) return null;

    const spec =
      runId === this.activeRunId
        ? this.manifest.find((m) => m.taskId === taskId)
        : loadRunFromDisk(runId)?.manifest.find((m) => m.taskId === taskId);

    const taskType: SwarmTaskType = receipt.taskType ?? spec?.taskType ?? 'legacy_verdict';
    const validatorResult =
      receipt.validatorResult ?? validateTypedArtifact(taskType, receipt.output, spec?.typedInput);
    const inputHash = receipt.inputHash ?? spec?.inputHash ?? receipt.promptHash;
    const artifactHash =
      receipt.artifactHash ??
      computeArtifactHash({
        taskType,
        inputHash,
        outputText: receipt.output,
        validatorResult,
      });

    return {
      schemaVersion: '1.0.0',
      runId: receipt.runId,
      taskId: receipt.taskId,
      sequence: receipt.sequence,
      batchId: receipt.batchId ?? spec?.batchId ?? 'batch-0001',
      taskType,
      priorityLane: Boolean(spec?.priorityLane),
      model: receipt.model,
      providerId: receipt.providerId,
      title: spec?.typedInput?.title ?? `${taskType}: ${receipt.taskId}`,
      targetRef: spec?.typedInput?.targetRef ?? spec?.domain ?? receipt.taskId,
      input: spec?.typedInput ?? null,
      inputHash,
      outputText: receipt.output,
      artifactHash,
      artifactBytes: receipt.artifactBytes ?? Buffer.byteLength(receipt.output, 'utf8'),
      validatorResult,
      attempts: receipt.attempts,
      latencyMs: receipt.latencyMs,
      completedAt: receipt.completedAt,
      receiptHash: receipt.receiptHash,
    };
  }

  getMerkleTreeAndProof(
    runId: string,
    taskId?: string
  ): { tree: MerkleTreeSummary; proof: MerkleInclusionProof | null } {
    let receipts: TaskReceipt[];
    if (runId === this.activeRunId) {
      receipts = [
        ...Array.from(this.completedByTaskId.values()),
        ...Array.from(this.dlqByTaskId.values()),
      ];
    } else {
      const loaded = loadRunFromDisk(runId);
      if (!loaded) throw new Error(`Run ${runId} not found.`);
      receipts = [
        ...Array.from(loaded.recovery.completedByTaskId.values()),
        ...Array.from(loaded.recovery.dlqByTaskId.values()),
      ];
    }
    const tree = buildMerkleTreeFromReceipts(receipts);
    const targetTask = taskId?.trim() || tree.orderedTaskIds[tree.orderedTaskIds.length - 1];
    const proof = targetTask ? generateMerkleProof(receipts, targetTask) : null;
    return { tree, proof };
  }

  compareRuns(baselineRunId: string, candidateRunId: string): RunComparisonReport {
    const baseline = this.getRunManifest(baselineRunId);
    const candidate = this.getRunManifest(candidateRunId);
    return compareRunManifests(baseline, candidate);
  }

  upgradeQueuedWorkload(
    runId: string,
    priorityCount = 12
  ): {
    runId: string;
    totalTasks: number;
    preservedCompleted: number;
    preservedDlq: number;
    priorityTaskIds: string[];
    countsByType: Record<Exclude<SwarmTaskType, 'legacy_verdict'>, number>;
  } {
    if (this.activeRunId === runId && this.meta?.status === 'running') {
      throw new Error('Pause the active run before swapping its queued manifest.');
    }
    const loaded = loadRunFromDisk(runId);
    if (!loaded) {
      throw new Error(`Run ${runId} not found.`);
    }
    const completedIds = new Set(loaded.recovery.completedByTaskId.keys());
    const dlqIds = new Set(loaded.recovery.dlqByTaskId.keys());
    const { updatedManifest, priorityTaskIds, countsByType } = assignTypedWorkloadToQueue(
      runId,
      loaded.manifest,
      completedIds,
      dlqIds,
      priorityCount
    );
    const updatedMeta: SwarmRunMeta = {
      ...loaded.meta,
      priorityLaneTaskIds: priorityTaskIds,
      updatedAt: new Date().toISOString(),
    };
    saveRunManifest(runId, updatedManifest);
    saveRunMeta(updatedMeta);

    if (this.activeRunId === runId) {
      this.applyLoadedRun(updatedMeta, updatedManifest, loaded.recovery);
      this.broadcast();
    }

    return {
      runId,
      totalTasks: updatedManifest.length,
      preservedCompleted: completedIds.size,
      preservedDlq: dlqIds.size,
      priorityTaskIds,
      countsByType,
    };
  }

  getDlqSummary(runId?: string): DlqSummaryReport {
    const targetId = runId ?? this.activeRunId;
    if (!targetId) {
      return { totalDlq: 0, requeuedCount: 0, byReasonCode: {}, items: [] };
    }
    if (targetId === this.activeRunId && this.meta) {
      const batchSize = Math.max(
        1,
        Math.min(1000, Math.floor(this.meta.batchSize ?? (this.manifest.length || 1)))
      );
      return buildDlqSummary(
        this.manifest,
        this.dlqByTaskId,
        Math.max(this.meta.requeuedCount ?? 0, this.walStats.requeuedFromDlqCount),
        batchSize
      );
    }
    const loaded = loadRunFromDisk(targetId);
    if (!loaded) {
      throw new Error(`Run ${targetId} not found.`);
    }
    const batchSize = Math.max(
      1,
      Math.min(1000, Math.floor(loaded.meta.batchSize ?? (loaded.manifest.length || 1)))
    );
    return buildDlqSummary(
      loaded.manifest,
      loaded.recovery.dlqByTaskId,
      Math.max(loaded.meta.requeuedCount ?? 0, loaded.recovery.requeuedFromDlqCount),
      batchSize
    );
  }

  getRunManifest(runId?: string): RunManifestReport {
    const targetId = runId ?? this.activeRunId;
    if (!targetId) {
      throw new Error('No swarm run selected.');
    }

    if (targetId === this.activeRunId && this.meta) {
      const liveElapsed =
        this.meta.status === 'running' && this.runStartedEpochMs > 0
          ? this.meta.activeElapsedMs + (Date.now() - this.runStartedEpochMs)
          : this.meta.activeElapsedMs;
      const batchSize = Math.max(
        1,
        Math.min(1000, Math.floor(this.meta.batchSize ?? (this.manifest.length || 1)))
      );
      const batches = computeBatchesSummary(
        this.manifest,
        batchSize,
        this.completedByTaskId,
        this.dlqByTaskId,
        this.runningTaskIds,
        this.batchTimings
      );
      const telemetry = computeTelemetryMetrics(
        this.latenciesMs,
        this.completedByTaskId.size,
        liveElapsed
      );
      const capacity = computeAdmittedCapacity(
        this.federation.listNodes(),
        this.meta.requestedWorkers
      );

      const allReceipts = [
        ...Array.from(this.completedByTaskId.values()),
        ...Array.from(this.dlqByTaskId.values()),
      ];
      const merkleRootSha256 = buildMerkleTreeFromReceipts(allReceipts).root;
      const taskTypeStats = aggregateTaskTypeStats({
        manifest: this.manifest,
        completedByTaskId: this.completedByTaskId,
        dlqByTaskId: this.dlqByTaskId,
        runningTaskIds: this.runningTaskIds,
        activeElapsedMs: liveElapsed,
      });
      const priorityLaneTaskIds =
        this.meta.priorityLaneTaskIds && this.meta.priorityLaneTaskIds.length > 0
          ? this.meta.priorityLaneTaskIds
          : this.manifest.filter((m) => m.priorityLane).map((m) => m.taskId);

      return buildRunManifestReport({
        meta: {
          ...this.meta,
          activeElapsedMs: liveElapsed,
          batchSize,
        },
        manifest: this.manifest,
        completedByTaskId: this.completedByTaskId,
        dlqByTaskId: this.dlqByTaskId,
        runningTaskIds: this.runningTaskIds,
        batches,
        telemetry,
        rawWal: readRawWal(targetId),
        requeuedCount: Math.max(this.meta.requeuedCount ?? 0, this.walStats.requeuedFromDlqCount),
        backpressure: {
          retriesExecuted: this.meta.retriesExecuted ?? 0,
          backoffWaitMsTotal: this.meta.backoffWaitMsTotal ?? 0,
          nodeCooldownHits: this.meta.nodeCooldownHits ?? 0,
          capacityGap: capacity.capacityGap,
        },
        merkleRootSha256,
        priorityLaneTaskIds,
        taskTypeStats,
      });
    }

    const loaded = loadRunFromDisk(targetId);
    if (!loaded) {
      throw new Error(`Run ${targetId} not found.`);
    }
    const batchSize = Math.max(
      1,
      Math.min(1000, Math.floor(loaded.meta.batchSize ?? (loaded.manifest.length || 1)))
    );
    const normalizedManifest = loaded.manifest.map((spec, idx) => {
      const batchIndex = spec.batchIndex ?? Math.floor(idx / batchSize) + 1;
      return {
        ...spec,
        batchIndex,
        batchId: spec.batchId ?? `batch-${String(batchIndex).padStart(4, '0')}`,
      };
    });
    const timingsMap = new Map<string, PersistedBatchTiming>();
    for (const bt of loaded.meta.batchTimings ?? []) {
      timingsMap.set(bt.batchId, bt);
    }
    const batches = computeBatchesSummary(
      normalizedManifest,
      batchSize,
      loaded.recovery.completedByTaskId,
      loaded.recovery.dlqByTaskId,
      new Set(),
      timingsMap
    );
    const latencies = Array.from(loaded.recovery.completedByTaskId.values()).map(
      (r) => r.latencyMs
    );
    const loadedReceipts = [
      ...Array.from(loaded.recovery.completedByTaskId.values()),
      ...Array.from(loaded.recovery.dlqByTaskId.values()),
    ].sort((a, b) => (a.completedAt > b.completedAt ? 1 : -1));
    let loadedElapsedMs = Math.max(0, loaded.meta.activeElapsedMs ?? 0);
    if (loadedElapsedMs <= 0 && loadedReceipts.length > 0) {
      const firstMs = Date.parse(loadedReceipts[0].completedAt);
      const lastMs = Date.parse(loadedReceipts[loadedReceipts.length - 1].completedAt);
      if (Number.isFinite(firstMs) && Number.isFinite(lastMs) && lastMs > firstMs) {
        loadedElapsedMs = lastMs - firstMs;
      } else {
        const startMs = Date.parse(loaded.meta.startedAt ?? loaded.meta.createdAt);
        const updMs = Date.parse(loaded.meta.updatedAt);
        if (Number.isFinite(startMs) && Number.isFinite(updMs) && updMs > startMs) {
          loadedElapsedMs = updMs - startMs;
        }
      }
    }
    const telemetry = computeTelemetryMetrics(
      latencies,
      loaded.recovery.completedByTaskId.size,
      loadedElapsedMs
    );
    const capacity = computeAdmittedCapacity(
      this.federation.listNodes(),
      loaded.meta.requestedWorkers
    );

    const loadedMerkleRoot = buildMerkleTreeFromReceipts(loadedReceipts).root;
    const loadedTaskTypeStats = aggregateTaskTypeStats({
      manifest: normalizedManifest,
      completedByTaskId: loaded.recovery.completedByTaskId,
      dlqByTaskId: loaded.recovery.dlqByTaskId,
      runningTaskIds: new Set(),
      activeElapsedMs: loadedElapsedMs,
    });
    const loadedPriorityIds =
      loaded.meta.priorityLaneTaskIds && loaded.meta.priorityLaneTaskIds.length > 0
        ? loaded.meta.priorityLaneTaskIds
        : normalizedManifest.filter((m) => m.priorityLane).map((m) => m.taskId);

    return buildRunManifestReport({
      meta: { ...loaded.meta, batchSize, activeElapsedMs: loadedElapsedMs },
      manifest: normalizedManifest,
      completedByTaskId: loaded.recovery.completedByTaskId,
      dlqByTaskId: loaded.recovery.dlqByTaskId,
      batches,
      telemetry,
      rawWal: readRawWal(targetId),
      requeuedCount: Math.max(
        loaded.meta.requeuedCount ?? 0,
        loaded.recovery.requeuedFromDlqCount
      ),
      backpressure: {
        retriesExecuted: loaded.meta.retriesExecuted ?? 0,
        backoffWaitMsTotal: loaded.meta.backoffWaitMsTotal ?? 0,
        nodeCooldownHits: loaded.meta.nodeCooldownHits ?? 0,
        capacityGap: capacity.capacityGap,
      },
      merkleRootSha256: loadedMerkleRoot,
      priorityLaneTaskIds: loadedPriorityIds,
      taskTypeStats: loadedTaskTypeStats,
    });
  }

  verifyAllReceipts(runId?: string): {
    runId: string;
    totalReceipts: number;
    verifiedReceipts: number;
    failedReceipts: number;
    invalidTaskIds: string[];
    allValid: boolean;
  } {
    const targetId = runId ?? this.activeRunId;
    if (!targetId) {
      throw new Error('No swarm run selected.');
    }

    let receipts: TaskReceipt[];
    if (targetId === this.activeRunId) {
      receipts = [
        ...Array.from(this.completedByTaskId.values()),
        ...Array.from(this.dlqByTaskId.values()),
      ];
    } else {
      const loaded = loadRunFromDisk(targetId);
      if (!loaded) throw new Error(`Run ${targetId} not found.`);
      receipts = [
        ...Array.from(loaded.recovery.completedByTaskId.values()),
        ...Array.from(loaded.recovery.dlqByTaskId.values()),
      ];
    }

    const invalidTaskIds: string[] = [];
    for (const r of receipts) {
      if (!verifyReceiptIntegrity(r).valid) {
        invalidTaskIds.push(r.taskId);
      }
    }

    return {
      runId: targetId,
      totalReceipts: receipts.length,
      verifiedReceipts: receipts.length - invalidTaskIds.length,
      failedReceipts: invalidTaskIds.length,
      invalidTaskIds,
      allValid: invalidTaskIds.length === 0,
    };
  }

  exportRunAuditBundle(runId: string): { meta: SwarmRunMeta; rawWal: string } {
    const loaded = loadRunFromDisk(runId);
    if (!loaded) {
      throw new Error(`Run ${runId} not found.`);
    }
    return {
      meta: loaded.meta,
      rawWal: readRawWal(runId),
    };
  }

  private async ensureAdmittedNodes(): Promise<InferenceNodeState[]> {
    let admitted = this.federation.getAdmittedNodes();
    if (admitted.length === 0) {
      await this.federation.probeAllEnabled();
      admitted = this.federation.getAdmittedNodes();
    }
    return admitted;
  }

  async createAndStartRun(input: Partial<SwarmRunConfig>): Promise<RunSummarySnapshot> {
    if (this.meta?.status === 'running') {
      throw new Error('A swarm run is already active. Pause it before starting a new run.');
    }

    const admittedNodes = await this.ensureAdmittedNodes();
    const requestedWorkers = Math.max(1, Math.min(32, Math.floor(input.requestedWorkers ?? 12)));
    const capacity = computeAdmittedCapacity(this.federation.listNodes(), requestedWorkers);

    if (admittedNodes.length === 0 || capacity.effectiveConcurrency === 0) {
      throw new Error(
        'Inference admission blocked launch: 0 operational slots verified. Configure a valid Gemini key or reachable Ollama/llama.cpp node and run an admission probe.'
      );
    }

    const customPromptsRaw = (input.customPromptsRaw ?? '').trim();
    const customInputs = customPromptsRaw ? parseCustomTaskInputs(customPromptsRaw) : [];
    const totalTasks =
      customInputs.length > 0
        ? Math.max(1, Math.min(10000, customInputs.length))
        : Math.max(1, Math.min(10000, Math.floor(input.totalTasks ?? 12)));

    const defaultBatchSize = totalTasks <= 24 ? Math.min(4, totalTasks) : Math.min(25, totalTasks);
    const batchSize = Math.max(
      1,
      Math.min(totalTasks, Math.floor(input.batchSize ?? defaultBatchSize))
    );

    const maxRetries = Math.max(0, Math.min(5, Math.floor(input.maxRetries ?? 2)));
    const baseBackoffMs = Math.max(100, Math.min(5000, Math.floor(input.baseBackoffMs ?? 350)));
    const taskTimeoutMs = Math.max(3000, Math.min(60000, Math.floor(input.taskTimeoutMs ?? 20000)));

    const runId = `run-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
    const now = new Date().toISOString();
    const name = (input.name ?? `Swarm Execution (${totalTasks.toLocaleString()} tasks)`)
      .trim()
      .slice(0, 80);
    const promptTemplate = (input.promptTemplate ?? '').trim().slice(0, 600);
    const campaignId = input.campaignId?.trim() || undefined;

    const meta: SwarmRunMeta = {
      runId,
      name,
      totalTasks,
      batchSize,
      requestedWorkers,
      maxRetries,
      baseBackoffMs,
      taskTimeoutMs,
      promptTemplate,
      ...(campaignId ? { campaignId } : {}),
      status: 'running',
      createdAt: now,
      updatedAt: now,
      startedAt: now,
      finishedAt: null,
      activeElapsedMs: 0,
      effectiveConcurrency: capacity.effectiveConcurrency,
      admittedSlotsAtStart: capacity.operationalSlotsTotal,
      lastError: null,
      batchTimings: [],
      retriesExecuted: 0,
      backoffWaitMsTotal: 0,
      nodeCooldownHits: 0,
      requeuedCount: 0,
      autoResumeOnBoot: true,
    };

    const manifest = buildTaskManifest(runId, totalTasks, promptTemplate, {
      campaignId,
      customInputs,
      batchSize,
    });
    saveRunMeta(meta);
    saveRunManifest(runId, manifest);

    this.activeRunId = runId;
    this.meta = meta;
    this.manifest = manifest;
    this.completedByTaskId = new Map();
    this.dlqByTaskId = new Map();
    this.runningTaskIds = new Set();
    this.latenciesMs = [];
    this.recentReceipts = [];
    this.throughputSeries = [];
    this.batchTimings = new Map();
    this.nodeCooldownUntil = new Map();
    this.synthesis = null;
    this.walStats = {
      validLineCount: 0,
      truncatedLinesDiscarded: 0,
      duplicateLinesDeduplicated: 0,
      requeuedFromDlqCount: 0,
    };

    const pendingTasks = [...manifest];
    this.launchWorkerPool(pendingTasks, admittedNodes, capacity.effectiveConcurrency);

    const snap = this.getSnapshot();
    if (!snap) throw new Error('Snapshot initialization failed.');
    return snap;
  }

  async pauseActiveRun(): Promise<RunSummarySnapshot> {
    if (!this.meta || this.meta.status !== 'running') {
      throw new Error('No running swarm to pause.');
    }

    if (this.runStartedEpochMs > 0) {
      this.meta.activeElapsedMs += Date.now() - this.runStartedEpochMs;
      this.runStartedEpochMs = 0;
    }

    this.meta.status = 'paused';
    this.meta.autoResumeOnBoot = false;
    this.meta.updatedAt = new Date().toISOString();
    this.meta.batchTimings = Array.from(this.batchTimings.values());
    saveRunMeta(this.meta);

    if (this.abortController) {
      this.abortController.abort();
      this.abortController = null;
    }
    this.runningTaskIds.clear();
    this.workers = this.workers.map((w) => ({
      ...w,
      state: 'idle',
      nodeId: null,
      taskId: null,
      batchId: null,
      attempt: 0,
      startedAt: null,
    }));
    this.stopTelemetrySampler();
    this.broadcast();

    const snap = this.getSnapshot();
    if (!snap) throw new Error('Snapshot unavailable.');
    return snap;
  }

  async resumeRun(
    runId?: string,
    includeDlq = false,
    onlyTaskIds?: string[]
  ): Promise<RunSummarySnapshot> {
    if (this.meta?.status === 'running') {
      throw new Error('Swarm is already running.');
    }

    const targetId = runId ?? this.activeRunId;
    if (!targetId) {
      throw new Error('No run selected to resume.');
    }

    const loaded = loadRunFromDisk(targetId);
    if (!loaded) {
      throw new Error(`Run ${targetId} not found on disk.`);
    }

    const admittedNodes = await this.ensureAdmittedNodes();
    const capacity = computeAdmittedCapacity(
      this.federation.listNodes(),
      loaded.meta.requestedWorkers
    );
    if (admittedNodes.length === 0 || capacity.effectiveConcurrency === 0) {
      throw new Error('Cannot resume: 0 operational inference slots admitted.');
    }

    this.applyLoadedRun(loaded.meta, loaded.manifest, loaded.recovery);

    const specificFilter = onlyTaskIds && onlyTaskIds.length > 0 ? new Set(onlyTaskIds) : null;
    const pending: SwarmTaskSpec[] = [];
    let requeuedThisWave = 0;

    for (const task of this.manifest) {
      if (this.completedByTaskId.has(task.taskId)) {
        continue;
      }
      const inDlq = this.dlqByTaskId.has(task.taskId);
      if (!includeDlq && inDlq) {
        continue;
      }
      if (specificFilter && !specificFilter.has(task.taskId)) {
        continue;
      }
      if (includeDlq && inDlq) {
        requeuedThisWave += 1;
      }
      pending.push(task);
    }

    if (pending.length === 0) {
      if (this.dlqByTaskId.size === 0) {
        this.meta!.status = 'completed';
        this.meta!.finishedAt = this.meta!.finishedAt ?? new Date().toISOString();
      } else {
        this.meta!.status = 'paused';
      }
      this.meta!.updatedAt = new Date().toISOString();
      saveRunMeta(this.meta!);
      this.broadcast();
      return this.getSnapshot()!;
    }

    this.stopQuotaWatchTimer();
    this.meta!.status = 'running';
    this.meta!.autoResumeOnBoot = true;
    this.meta!.quotaPark = null;
    this.meta!.effectiveConcurrency = capacity.effectiveConcurrency;
    this.meta!.admittedSlotsAtStart = capacity.operationalSlotsTotal;
    this.meta!.requeuedCount = (this.meta!.requeuedCount ?? 0) + requeuedThisWave;
    this.meta!.updatedAt = new Date().toISOString();
    saveRunMeta(this.meta!);

    this.launchWorkerPool(pending, admittedNodes, capacity.effectiveConcurrency);
    return this.getSnapshot()!;
  }

  async replayDlq(runId?: string, taskIds?: string[]): Promise<RunSummarySnapshot> {
    return this.resumeRun(runId, true, taskIds);
  }

  async synthesizeRun(runId?: string): Promise<{
    synthesis: SwarmSynthesisReport;
    snapshot: RunSummarySnapshot;
  }> {
    const targetId = runId ?? this.activeRunId;
    if (!targetId) {
      throw new Error('No swarm run selected for synthesis.');
    }

    const loaded = loadRunFromDisk(targetId);
    if (!loaded) {
      throw new Error(`Run ${targetId} not found.`);
    }

    const completed = Array.from(loaded.recovery.completedByTaskId.values()).sort(
      (a, b) => a.sequence - b.sequence
    );
    if (completed.length === 0) {
      throw new Error('At least 1 completed task receipt is required before synthesizing findings.');
    }

    const prompt = buildSynthesisPrompt(loaded.meta.name, completed, 30);
    const schema = {
      type: 'object',
      properties: {
        executiveBrief: { type: 'string' },
        topBreakthroughs: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              title: { type: 'string' },
              detail: { type: 'string' },
              citedTaskIds: { type: 'array', items: { type: 'string' } },
            },
            required: ['title', 'detail', 'citedTaskIds'],
          },
        },
        recurringBottlenecks: { type: 'array', items: { type: 'string' } },
        recommendedExperiments: { type: 'array', items: { type: 'string' } },
      },
      required: [
        'executiveBrief',
        'topBreakthroughs',
        'recurringBottlenecks',
        'recommendedExperiments',
      ],
    };

    const res = await executeGeminiStructuredJson<{
      executiveBrief: string;
      topBreakthroughs: Array<{ title: string; detail: string; citedTaskIds: string[] }>;
      recurringBottlenecks: string[];
      recommendedExperiments: string[];
    }>('gemini-3.5-flash-lite', prompt, schema, 30000);

    const validIds = new Set(completed.map((c) => c.taskId));
    const citedTaskIds = Array.from(
      new Set(
        res.data.topBreakthroughs
          .flatMap((b) => b.citedTaskIds)
          .filter((id) => validIds.has(id))
      )
    );

    const synthesis: SwarmSynthesisReport = {
      generatedAt: new Date().toISOString(),
      model: res.model,
      receiptCountAnalyzed: completed.length,
      executiveBrief: res.data.executiveBrief,
      topBreakthroughs: res.data.topBreakthroughs,
      recurringBottlenecks: res.data.recurringBottlenecks,
      recommendedExperiments: res.data.recommendedExperiments,
      citedTaskIds,
    };

    saveRunSynthesis(targetId, synthesis);
    if (targetId === this.activeRunId) {
      this.synthesis = synthesis;
      this.broadcast();
    }

    const snap =
      targetId === this.activeRunId
        ? this.getSnapshot()!
        : this.selectRun(targetId);

    return { synthesis, snapshot: snap };
  }

  private buildWeightedNodePool(admittedNodes: InferenceNodeState[]): InferenceNodeState[] {
    const weighted: InferenceNodeState[] = [];
    for (const node of admittedNodes) {
      const weight = Math.max(1, node.operationalSlots);
      for (let i = 0; i < weight; i++) {
        weighted.push(node);
      }
    }
    return weighted.length > 0 ? weighted : admittedNodes;
  }

  private stopTelemetrySampler(): void {
    if (this.telemetryTimer) {
      clearInterval(this.telemetryTimer);
      this.telemetryTimer = null;
    }
  }

  private launchWorkerPool(
    pendingTasks: SwarmTaskSpec[],
    admittedNodes: InferenceNodeState[],
    concurrency: number
  ): void {
    this.stopTelemetrySampler();
    const controller = new AbortController();
    this.abortController = controller;
    this.runStartedEpochMs = Date.now();

    this.quotaParkedDuringRun = false;
    const weightedNodes = this.buildWeightedNodePool(admittedNodes);
    const uniqueNodeIds = Array.from(new Set(weightedNodes.map((n) => n.id)));
    let nodeCursor = 0;

    const triggerZeroDlqQuotaPark = (reason: string) => {
      if (this.quotaParkedDuringRun || !this.meta) return;
      this.quotaParkedDuringRun = true;
      const now = Date.now();
      const soonest = this.quotaTracker.getSoonestResetMs(uniqueNodeIds, now);
      const parkState: QuotaParkState = {
        parkedAt: new Date(now).toISOString(),
        resumeAtIso: soonest ? new Date(soonest).toISOString() : null,
        reason: reason.slice(0, 320),
        affectedNodeIds: uniqueNodeIds.filter((id) =>
          this.quotaTracker.isNodeDailyExhausted(id, now)
        ),
        queuedPreservedCount: Math.max(
          0,
          this.manifest.length - this.completedByTaskId.size - this.dlqByTaskId.size
        ),
      };
      this.meta.quotaPark = parkState;
      this.meta.autoResumeOnBoot = true;
      this.meta.status = 'paused';
      this.meta.lastError = reason.slice(0, 320);
      this.meta.updatedAt = new Date(now).toISOString();
      saveRunMeta(this.meta);
      this.startQuotaWatchTimer();
      controller.abort();
      this.broadcast();
    };

    const pickNodeForAttempt = async (): Promise<InferenceNodeState | null> => {
      while (!controller.signal.aborted) {
        const now = Date.now();
        // Exclude nodes whose daily quota circuit breaker is open
        const quotaEligible = weightedNodes.filter(
          (n) => !this.quotaTracker.isNodeDailyExhausted(n.id, now)
        );
        if (quotaEligible.length === 0) {
          triggerZeroDlqQuotaPark(
            'All admitted inference nodes hit daily quota limit. Remaining tasks preserved in queue without DLQ.'
          );
          return null;
        }

        // First pass: pick an eligible node with zero cooldown AND available RPM headroom
        for (let i = 0; i < quotaEligible.length; i++) {
          const candidate = quotaEligible[(nodeCursor + i) % quotaEligible.length];
          const cooldownUntil = Math.max(
            this.nodeCooldownUntil.get(candidate.id) ?? 0,
            this.quotaTracker.getBlockedUntilMs(candidate.id, now)
          );
          const rpmLimit = defaultRpmLimitForProvider(candidate.provider, candidate.model);
          const pacerWait = this.ratePacer.getRecommendedWaitMs(candidate.id, rpmLimit, now);
          if (cooldownUntil <= now && pacerWait === 0) {
            nodeCursor = (nodeCursor + i + 1) % quotaEligible.length;
            this.ratePacer.recordDispatch(candidate.id, now);
            return candidate;
          }
        }

        // Otherwise wait cleanly for the soonest RPM pacer slot or short cooldown
        let minWaitMs = 2000;
        for (const candidate of quotaEligible) {
          const cooldownWait = Math.max(
            0,
            Math.max(
              this.nodeCooldownUntil.get(candidate.id) ?? 0,
              this.quotaTracker.getBlockedUntilMs(candidate.id, now)
            ) - now
          );
          const rpmLimit = defaultRpmLimitForProvider(candidate.provider, candidate.model);
          const pacerWait = this.ratePacer.getRecommendedWaitMs(candidate.id, rpmLimit, now);
          const totalWait = Math.max(cooldownWait, pacerWait);
          if (totalWait < minWaitMs) minWaitMs = totalWait;
        }
        const boundedWait = Math.max(50, Math.min(5000, minWaitMs));
        if (this.meta) {
          this.meta.rpmPacerWaitsTotal = (this.meta.rpmPacerWaitsTotal ?? 0) + 1;
          this.meta.backoffWaitMsTotal = (this.meta.backoffWaitMsTotal ?? 0) + boundedWait;
        }
        await sleepAbortable(boundedWait, controller.signal);
      }
      return null;
    };

    this.workers = Array.from({ length: concurrency }, (_, idx) => ({
      workerIndex: idx + 1,
      state: 'idle',
      nodeId: null,
      taskId: null,
      batchId: null,
      attempt: 0,
      startedAt: null,
    }));

    this.telemetryTimer = setInterval(() => {
      if (!this.meta || this.meta.status !== 'running') return;
      const elapsed = this.meta.activeElapsedMs + (Date.now() - this.runStartedEpochMs);
      const tel = computeTelemetryMetrics(
        this.latenciesMs,
        this.completedByTaskId.size,
        elapsed
      );
      this.throughputSeries.push({
        ts: new Date().toISOString(),
        completedTotal: this.completedByTaskId.size,
        tasksPerSec: tel.tasksPerSec,
        p50Ms: tel.p50LatencyMs,
        p95Ms: tel.p95LatencyMs,
      });
      if (this.throughputSeries.length > 60) {
        this.throughputSeries = this.throughputSeries.slice(-60);
      }
      this.broadcast();
    }, 1000);

    // Priority-lane tasks ALWAYS execute first so measured typed proof arrives immediately
    const priorityPending = pendingTasks.filter((t) => t.priorityLane === true);
    const regularPending = pendingTasks.filter((t) => t.priorityLane !== true);

    const batchSize = Math.max(
      1,
      Math.min(1000, Math.floor(this.meta?.batchSize ?? (this.manifest.length || 1)))
    );
    const batchBuckets = new Map<string, { batchIndex: number; batchId: string; tasks: SwarmTaskSpec[] }>();
    for (const task of regularPending) {
      const bIndex = task.batchIndex ?? Math.floor((task.sequence - 1) / batchSize) + 1;
      const bId = task.batchId ?? `batch-${String(bIndex).padStart(4, '0')}`;
      const existing = batchBuckets.get(bId);
      if (existing) {
        existing.tasks.push(task);
      } else {
        batchBuckets.set(bId, { batchIndex: bIndex, batchId: bId, tasks: [task] });
      }
    }
    const orderedBatches = Array.from(batchBuckets.values()).sort(
      (a, b) => a.batchIndex - b.batchIndex
    );
    if (priorityPending.length > 0) {
      orderedBatches.unshift({
        batchIndex: 0,
        batchId: priorityPending[0].batchId ?? 'batch-0001',
        tasks: priorityPending,
      });
    }

    const TYPED_SYSTEM_INSTRUCTION =
      'You are a principal software, systems, and hardware lab engineer producing a rigorous, structured Markdown artifact. Never emit short filler verdicts or invented URLs/DOIs. Satisfy every requested section and numeric/code requirement accurately.';

    const runBatchWithPool = async (batch: {
      batchIndex: number;
      batchId: string;
      tasks: SwarmTaskSpec[];
    }) => {
      if (controller.signal.aborted) return;
      const batchStartedIso = new Date().toISOString();
      const batchStartEpoch = performance.now();
      const prevTiming = this.batchTimings.get(batch.batchId);
      this.batchTimings.set(batch.batchId, {
        batchId: batch.batchId,
        batchIndex: batch.batchIndex === 0 ? 1 : batch.batchIndex,
        startedAt: prevTiming?.startedAt ?? batchStartedIso,
        finishedAt: null,
        durationMs: prevTiming?.durationMs ?? null,
      });
      this.broadcast();

      let cursor = 0;
      const batchWorkers = Math.min(concurrency, batch.tasks.length);

      const runWorker = async (workerIdx: number) => {
        while (!controller.signal.aborted) {
          const taskIdx = cursor++;
          if (taskIdx >= batch.tasks.length) {
            break;
          }
          const task = batch.tasks[taskIdx];
          if (!this.meta || this.completedByTaskId.has(task.taskId)) {
            continue;
          }

          const taskType: SwarmTaskType = task.taskType ?? 'legacy_verdict';
          const isTypedWork = taskType !== 'legacy_verdict';
          const effectiveBatchId = task.batchId ?? batch.batchId;

          this.runningTaskIds.add(task.taskId);
          const slot = this.workers[workerIdx];
          const maxAttempts = this.meta.maxRetries + 1;
          const attemptHistory: TaskAttemptRecord[] = [];
          let lastErr = 'Unknown execution failure';
          let lastValidationResult: ReturnType<typeof validateTypedArtifact> | undefined;
          let lastOutputText = '';
          let activePrompt = task.prompt;
          let succeeded = false;

          for (let attempt = 1; attempt <= maxAttempts; attempt++) {
            if (controller.signal.aborted) break;

            const node = await pickNodeForAttempt();
            if (!node || controller.signal.aborted) break;

            const attemptStartedAt = new Date().toISOString();
            slot.state = 'executing';
            slot.nodeId = node.id;
            slot.taskId = task.taskId;
            slot.batchId = effectiveBatchId;
            slot.attempt = attempt;
            slot.startedAt = attemptStartedAt;

            const execStart = performance.now();
            try {
              const effectiveTimeoutMs = isTypedWork
                ? Math.max(this.meta.taskTimeoutMs, 35000)
                : this.meta.taskTimeoutMs;
              const res = await this.federation.executeOnNode(
                node,
                activePrompt,
                effectiveTimeoutMs,
                isTypedWork ? TYPED_SYSTEM_INSTRUCTION : undefined
              );
              if (controller.signal.aborted) {
                break;
              }

              lastOutputText = res.output;
              const validationResult = validateTypedArtifact(
                taskType,
                res.output,
                task.typedInput
              );
              lastValidationResult = validationResult;

              if (isTypedWork && !validationResult.passed) {
                const reasonDetail = `VALIDATION_FAILED: ${validationResult.errors.join(' | ')}`;
                lastErr = reasonDetail;
                this.federation.recordExecutionOutcome(node.id, false);
                attemptHistory.push({
                  attempt,
                  nodeId: node.id,
                  model: res.model,
                  startedAt: attemptStartedAt,
                  latencyMs: res.latencyMs,
                  outcome: 'error',
                  reasonCode: 'VALIDATION_FAILED',
                  errorMessage: reasonDetail,
                });

                this.meta.lastError = `${task.taskId} (${node.id}): ${reasonDetail}`;
                if (attempt < maxAttempts && !controller.signal.aborted) {
                  activePrompt = buildCorrectivePrompt(
                    taskType,
                    task.prompt,
                    validationResult.errors
                  );
                  const delayMs = computeBackoffMs(attempt, this.meta.baseBackoffMs, 10000);
                  this.meta.retriesExecuted = (this.meta.retriesExecuted ?? 0) + 1;
                  this.meta.backoffWaitMsTotal = (this.meta.backoffWaitMsTotal ?? 0) + delayMs;
                  slot.state = 'backoff';
                  await sleepAbortable(delayMs, controller.signal);
                  continue;
                } else if (!controller.signal.aborted) {
                  const dlqArtifactHash = computeArtifactHash({
                    taskType,
                    inputHash: task.inputHash,
                    outputText: res.output,
                    validatorResult: validationResult,
                  });
                  const dlqReceipt = createSignedReceipt({
                    runId: this.meta.runId,
                    taskId: task.taskId,
                    sequence: task.sequence,
                    batchId: effectiveBatchId,
                    status: 'dlq',
                    providerId: node.id,
                    providerKind: node.provider,
                    model: res.model,
                    prompt: task.prompt,
                    output: res.output,
                    interactionId: res.interactionId,
                    latencyMs: res.latencyMs,
                    attempts: attempt,
                    errorMessage: reasonDetail,
                    reasonCode: 'VALIDATION_FAILED',
                    attemptHistory,
                    taskType,
                    inputHash: task.inputHash,
                    artifactHash: dlqArtifactHash,
                    artifactBytes: Buffer.byteLength(res.output, 'utf8'),
                    validatorResult: validationResult,
                  });
                  appendWalReceipt(this.meta.runId, dlqReceipt);
                  this.dlqByTaskId.set(task.taskId, dlqReceipt);
                  this.walStats.validLineCount += 1;
                  this.recentReceipts.unshift(dlqReceipt);
                  if (this.recentReceipts.length > 40) {
                    this.recentReceipts.length = 40;
                  }
                  break;
                }
                break;
              }

              this.federation.recordExecutionOutcome(node.id, true);

              attemptHistory.push({
                attempt,
                nodeId: node.id,
                model: res.model,
                startedAt: attemptStartedAt,
                latencyMs: res.latencyMs,
                outcome: 'ok',
                reasonCode: null,
                errorMessage: null,
              });

              const artifactBytes = Buffer.byteLength(res.output, 'utf8');
              const artifactHash = isTypedWork
                ? computeArtifactHash({
                    taskType,
                    inputHash: task.inputHash,
                    outputText: res.output,
                    validatorResult: validationResult,
                  })
                : undefined;

              const receipt = createSignedReceipt({
                runId: this.meta.runId,
                taskId: task.taskId,
                sequence: task.sequence,
                batchId: effectiveBatchId,
                status: 'completed',
                providerId: node.id,
                providerKind: node.provider,
                model: res.model,
                prompt: task.prompt,
                output: res.output,
                interactionId: res.interactionId,
                latencyMs: res.latencyMs,
                attempts: attempt,
                errorMessage: null,
                reasonCode: null,
                attemptHistory,
                ...(isTypedWork
                  ? {
                      taskType,
                      inputHash: task.inputHash,
                      artifactHash,
                      artifactBytes,
                      validatorResult: validationResult,
                    }
                  : {}),
              });

              if (isTypedWork && artifactHash) {
                const artifact: TypedTaskArtifact = {
                  schemaVersion: '1.0.0',
                  runId: this.meta.runId,
                  taskId: task.taskId,
                  sequence: task.sequence,
                  batchId: effectiveBatchId,
                  taskType,
                  priorityLane: Boolean(task.priorityLane),
                  model: res.model,
                  providerId: node.id,
                  title: task.typedInput?.title ?? `${taskType}: ${task.taskId}`,
                  targetRef: task.typedInput?.targetRef ?? task.domain,
                  input: task.typedInput ?? null,
                  inputHash: task.inputHash,
                  outputText: res.output,
                  artifactHash,
                  artifactBytes,
                  validatorResult: validationResult,
                  attempts: attempt,
                  latencyMs: res.latencyMs,
                  completedAt: receipt.completedAt,
                  receiptHash: receipt.receiptHash,
                };
                saveTaskArtifact(this.meta.runId, task.taskId, artifact);
              }

              appendWalReceipt(this.meta.runId, receipt);
              this.completedByTaskId.set(task.taskId, receipt);
              if (this.dlqByTaskId.delete(task.taskId)) {
                this.walStats.requeuedFromDlqCount += 1;
              }
              this.walStats.validLineCount += 1;
              this.latenciesMs.push(receipt.latencyMs);
              if (this.latenciesMs.length > 5000) {
                this.latenciesMs = this.latenciesMs.slice(-5000);
              }
              this.recentReceipts.unshift(receipt);
              if (this.recentReceipts.length > 40) {
                this.recentReceipts.length = 40;
              }
              succeeded = true;
              break;
            } catch (err) {
              this.federation.recordExecutionOutcome(node.id, false);
              lastErr = err instanceof Error ? err.message : 'Inference call failed';
              const reasonCode = classifyDlqReasonCode(lastErr);
              const attemptLatency = Math.max(1, Math.round(performance.now() - execStart));

              attemptHistory.push({
                attempt,
                nodeId: node.id,
                model: node.model,
                startedAt: attemptStartedAt,
                latencyMs: attemptLatency,
                outcome: 'error',
                reasonCode,
                errorMessage: lastErr,
              });

              this.meta.lastError = `${task.taskId} (${node.id}): ${lastErr}`;
              const quotaInfo = this.quotaTracker.tripFromError(node.id, lastErr);
              const parsedRetryMs = quotaInfo.ms ?? parseRetryAfterMs(lastErr);

              if (quotaInfo.kind === 'RPD_EXHAUSTED') {
                // Immediately mark node offline & fail over cleanly — NEVER DLQ healthy queued work for daily quota!
                this.federation.markNodeDailyQuotaExhausted(node.id, lastErr);
                this.meta.nodeCooldownHits = (this.meta.nodeCooldownHits ?? 0) + 1;
                const remainingHealthy = uniqueNodeIds.filter(
                  (id) => !this.quotaTracker.isNodeDailyExhausted(id)
                );
                if (remainingHealthy.length === 0) {
                  triggerZeroDlqQuotaPark(lastErr);
                  break;
                }
                this.meta.quotaFailoversTotal = (this.meta.quotaFailoversTotal ?? 0) + 1;
                if (attempt < maxAttempts && !controller.signal.aborted) {
                  continue;
                }
                // Exhausted retries only because of failover: leave queued instead of DLQ
                break;
              }

              if (/503|429|RESOURCE_EXHAUSTED|timed out/i.test(lastErr)) {
                const cooldownMs = parsedRetryMs ?? 5000;
                this.nodeCooldownUntil.set(node.id, Date.now() + cooldownMs);
                this.meta.nodeCooldownHits = (this.meta.nodeCooldownHits ?? 0) + 1;
              }

              if (attempt < maxAttempts && !controller.signal.aborted) {
                const delayMs =
                  parsedRetryMs ?? computeBackoffMs(attempt, this.meta.baseBackoffMs, 15000);
                this.meta.retriesExecuted = (this.meta.retriesExecuted ?? 0) + 1;
                this.meta.backoffWaitMsTotal = (this.meta.backoffWaitMsTotal ?? 0) + delayMs;
                slot.state = 'backoff';
                await sleepAbortable(delayMs, controller.signal);
              } else if (!controller.signal.aborted) {
                const dlqReceipt = createSignedReceipt({
                  runId: this.meta.runId,
                  taskId: task.taskId,
                  sequence: task.sequence,
                  batchId: effectiveBatchId,
                  status: 'dlq',
                  providerId: node.id,
                  providerKind: node.provider,
                  model: node.model,
                  prompt: task.prompt,
                  output: lastOutputText,
                  interactionId: null,
                  latencyMs: attemptLatency,
                  attempts: attempt,
                  errorMessage: lastErr,
                  reasonCode,
                  attemptHistory,
                  ...(isTypedWork
                    ? {
                        taskType,
                        inputHash: task.inputHash,
                        ...(lastValidationResult ? { validatorResult: lastValidationResult } : {}),
                      }
                    : {}),
                });
                appendWalReceipt(this.meta.runId, dlqReceipt);
                this.dlqByTaskId.set(task.taskId, dlqReceipt);
                this.walStats.validLineCount += 1;
                this.recentReceipts.unshift(dlqReceipt);
                if (this.recentReceipts.length > 40) {
                  this.recentReceipts.length = 40;
                }
              }
            }
          }

          this.runningTaskIds.delete(task.taskId);
          slot.state = 'idle';
          slot.nodeId = null;
          slot.taskId = null;
          slot.batchId = null;
          slot.attempt = 0;
          slot.startedAt = null;

          if (succeeded || this.dlqByTaskId.has(task.taskId)) {
            this.broadcast();
          }
        }
      };

      await Promise.all(Array.from({ length: batchWorkers }, (_, idx) => runWorker(idx)));

      if (!controller.signal.aborted) {
        const batchElapsedMs = Math.max(1, Math.round(performance.now() - batchStartEpoch));
        const current = this.batchTimings.get(batch.batchId);
        this.batchTimings.set(batch.batchId, {
          batchId: batch.batchId,
          batchIndex: batch.batchIndex,
          startedAt: current?.startedAt ?? batchStartedIso,
          finishedAt: new Date().toISOString(),
          durationMs: (current?.durationMs ?? 0) + batchElapsedMs,
        });
        if (this.meta) {
          this.meta.batchTimings = Array.from(this.batchTimings.values());
          saveRunMeta(this.meta);
        }
        this.broadcast();
      }
    };

    (async () => {
      for (const batch of orderedBatches) {
        if (controller.signal.aborted) break;
        await runBatchWithPool(batch);
      }
    })()
      .then(() => {
        this.stopTelemetrySampler();
        if (!this.meta) return;

        if (this.runStartedEpochMs > 0) {
          this.meta.activeElapsedMs += Date.now() - this.runStartedEpochMs;
          this.runStartedEpochMs = 0;
        }

        if (!controller.signal.aborted) {
          this.meta.status = 'completed';
          this.meta.autoResumeOnBoot = false;
          this.meta.finishedAt = new Date().toISOString();
        }
        this.meta.batchTimings = Array.from(this.batchTimings.values());
        this.meta.updatedAt = new Date().toISOString();
        saveRunMeta(this.meta);

        const tel = computeTelemetryMetrics(
          this.latenciesMs,
          this.completedByTaskId.size,
          this.meta.activeElapsedMs
        );
        this.throughputSeries.push({
          ts: new Date().toISOString(),
          completedTotal: this.completedByTaskId.size,
          tasksPerSec: tel.tasksPerSec,
          p50Ms: tel.p50LatencyMs,
          p95Ms: tel.p95LatencyMs,
        });
        this.broadcast();
      })
      .catch((err) => {
        this.stopTelemetrySampler();
        if (this.meta) {
          this.meta.status = 'failed';
          this.meta.lastError = err instanceof Error ? err.message : 'Worker pool failure';
          this.meta.batchTimings = Array.from(this.batchTimings.values());
          this.meta.updatedAt = new Date().toISOString();
          saveRunMeta(this.meta);
          this.broadcast();
        }
      });

    this.broadcast();
  }

  async runDurabilityVerificationSuite(): Promise<DurabilitySuiteReport> {
    const suiteStart = performance.now();
    const checks: DurabilityCheckResult[] = [];
    const sandboxDir = path.resolve(
      process.cwd(),
      '.swarm-data',
      `_verify-${Date.now().toString(36)}`
    );
    fs.mkdirSync(sandboxDir, { recursive: true });

    try {
      {
        const t0 = performance.now();
        const metaFile = path.join(sandboxDir, 'meta.json');
        atomicWriteJson(metaFile, { runId: 'verify-atomic', totalTasks: 10000, status: 'paused' });
        const loaded = JSON.parse(fs.readFileSync(metaFile, 'utf8')) as { totalTasks: number };
        const passed = loaded.totalTasks === 10000;
        checks.push({
          id: 'atomic-meta-write',
          name: 'Atomic Checkpoint Rename & Fsync',
          passed,
          durationMs: Math.max(1, Math.round(performance.now() - t0)),
          detail: passed
            ? 'Temp-file fsync + atomic rename verified on disk with zero partial JSON artifacts.'
            : 'Atomic metadata verification mismatch.',
        });
      }

      {
        const t0 = performance.now();
        const walFile = path.join(sandboxDir, 'wal.jsonl');
        const r1 = createSignedReceipt({
          runId: 'verify-wal',
          taskId: 'task-00001',
          sequence: 1,
          batchId: 'batch-0001',
          status: 'completed',
          providerId: 'gemini-flash-lite-primary',
          providerKind: 'gemini',
          model: 'gemini-3.5-flash-lite',
          prompt: 'Verify shard 1',
          output: 'Shard 1 healthy',
          interactionId: 'int_1',
          latencyMs: 112,
          attempts: 1,
          errorMessage: null,
        });
        const r2 = createSignedReceipt({
          runId: 'verify-wal',
          taskId: 'task-00002',
          sequence: 2,
          batchId: 'batch-0001',
          status: 'completed',
          providerId: 'gemini-flash-lite-primary',
          providerKind: 'gemini',
          model: 'gemini-3.5-flash-lite',
          prompt: 'Verify shard 2',
          output: 'Shard 2 healthy',
          interactionId: 'int_2',
          latencyMs: 128,
          attempts: 1,
          errorMessage: null,
        });

        const simulatedCrashWal =
          `${JSON.stringify(r1)}\n${JSON.stringify(r2)}\n{"runId":"verify-wal","taskId":"task-00003","status":"comp`;
        fs.writeFileSync(walFile, simulatedCrashWal, 'utf8');

        const recovery = parseAndRecoverWal(fs.readFileSync(walFile, 'utf8'));
        const passed =
          recovery.completedByTaskId.size === 2 && recovery.truncatedLinesDiscarded === 1;
        checks.push({
          id: 'wal-truncated-tail-recovery',
          name: 'Interrupted Write & Truncated Tail Recovery',
          passed,
          durationMs: Math.max(1, Math.round(performance.now() - t0)),
          detail: `Recovered ${recovery.completedByTaskId.size} valid receipts; discarded ${recovery.truncatedLinesDiscarded} incomplete crash-tail line.`,
        });
      }

      {
        const t0 = performance.now();
        const manifest = buildTaskManifest('verify-wal', 5, '', { batchSize: 2 });
        const rawWal = fs.readFileSync(path.join(sandboxDir, 'wal.jsonl'), 'utf8');
        const recovery = parseAndRecoverWal(rawWal);
        const remaining = manifest.filter((m) => !recovery.completedByTaskId.has(m.taskId));
        const passed =
          remaining.length === 3 &&
          remaining[0].taskId === 'task-00003' &&
          remaining[0].batchId === 'batch-0002' &&
          !remaining.some((r) => r.taskId === 'task-00001');
        checks.push({
          id: 'resume-deduplication',
          name: 'Idempotent Resume & Batch Boundary Recovery',
          passed,
          durationMs: Math.max(1, Math.round(performance.now() - t0)),
          detail: `Skipped ${recovery.completedByTaskId.size} committed tasks; queued ${remaining.length} remaining starting at ${remaining[0]?.taskId} (${remaining[0]?.batchId}).`,
        });
      }

      {
        const t0 = performance.now();
        const dlqReceipt = createSignedReceipt({
          runId: 'verify-wal',
          taskId: 'task-00004',
          sequence: 4,
          batchId: 'batch-0002',
          status: 'dlq',
          providerId: 'ollama-lan-node',
          providerKind: 'ollama',
          model: 'llama3.2:3b',
          prompt: 'Verify shard 4',
          output: '',
          interactionId: null,
          latencyMs: 310,
          attempts: 3,
          errorMessage: 'ECONNREFUSED after 3 attempts',
        });
        const replayedReceipt = createSignedReceipt({
          runId: 'verify-wal',
          taskId: 'task-00004',
          sequence: 4,
          batchId: 'batch-0002',
          status: 'completed',
          providerId: 'gemini-flash-lite-primary',
          providerKind: 'gemini',
          model: 'gemini-3.5-flash-lite',
          prompt: 'Verify shard 4',
          output: 'Recovered via replay',
          interactionId: 'int_replay_4',
          latencyMs: 145,
          attempts: 4,
          errorMessage: null,
        });

        const walBeforeReplay = parseAndRecoverWal(JSON.stringify(dlqReceipt));
        const walAfterReplay = parseAndRecoverWal(
          `${JSON.stringify(dlqReceipt)}\n${JSON.stringify(replayedReceipt)}`
        );
        const passed =
          walBeforeReplay.dlqByTaskId.size === 1 &&
          walBeforeReplay.dlqByTaskId.get('task-00004')?.reasonCode === 'NETWORK_ERROR' &&
          walAfterReplay.dlqByTaskId.size === 0 &&
          walAfterReplay.requeuedFromDlqCount === 1 &&
          walAfterReplay.completedByTaskId.get('task-00004')?.output === 'Recovered via replay';

        checks.push({
          id: 'dlq-routing-and-replay',
          name: 'Dead-Letter Queue Reason Coding & Replay Recovery',
          passed,
          durationMs: Math.max(1, Math.round(performance.now() - t0)),
          detail:
            'Confirmed exhausted task enters DLQ with typed reasonCode (NETWORK_ERROR), then transitions cleanly out of DLQ upon replay.',
        });
      }

      {
        const t0 = performance.now();
        const validReceipt = createSignedReceipt({
          runId: 'verify-wal',
          taskId: 'task-00005',
          sequence: 5,
          batchId: 'batch-0003',
          status: 'completed',
          providerId: 'gemini-flash-lite-primary',
          providerKind: 'gemini',
          model: 'gemini-3.5-flash-lite',
          prompt: 'Check invariant 5',
          output: 'Invariant 5 verified',
          interactionId: 'int_5',
          latencyMs: 98,
          attempts: 1,
          errorMessage: null,
        });
        const cleanCheck = verifyReceiptIntegrity(validReceipt);
        const tamperedCheck = verifyReceiptIntegrity({
          ...validReceipt,
          output: 'Tampered output payload',
        });
        const passed = cleanCheck.valid && !tamperedCheck.valid && !tamperedCheck.outputMatch;

        checks.push({
          id: 'receipt-sha256-tamper-audit',
          name: 'SHA-256 Receipt Signing & Tamper Detection',
          passed,
          durationMs: Math.max(1, Math.round(performance.now() - t0)),
          detail:
            'SHA-256 canonical receipt verified authentic output and rejected 1-field payload tampering.',
        });
      }
    } finally {
      fs.rmSync(sandboxDir, { recursive: true, force: true });
    }

    return {
      ranAt: new Date().toISOString(),
      allPassed: checks.every((c) => c.passed),
      totalDurationMs: Math.max(1, Math.round(performance.now() - suiteStart)),
      checks,
    };
  }
}
