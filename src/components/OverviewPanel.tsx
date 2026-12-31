import { useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Download,
  Lightbulb,
  Play,
  RotateCcw,
} from 'lucide-react';
import { formatCompactDuration } from '../engine/quotaCore';
import { parseCustomTaskInputs, RESEARCH_CAMPAIGNS } from '../engine/swarmCore';
import type { InferenceNodeState, RunSummarySnapshot, TaskReceipt } from '../types/swarm';

interface OverviewPanelProps {
  snapshot: RunSummarySnapshot | null;
  nodes: InferenceNodeState[];
  busyAction: boolean;
  synthesizing: boolean;
  onStartRun: (config: {
    name: string;
    totalTasks: number;
    batchSize: number;
    requestedWorkers: number;
    maxRetries: number;
    baseBackoffMs: number;
    promptTemplate: string;
    campaignId?: string;
    customPromptsRaw?: string;
  }) => Promise<void>;
  onReplayDlq: () => void;
  onSynthesizeRun: () => Promise<void>;
  onInspectReceipt: (receipt: TaskReceipt) => void;
}

const TASK_PRESETS = [12, 50, 250, 1000, 10000];

export function OverviewPanel({
  snapshot,
  nodes,
  busyAction,
  synthesizing,
  onStartRun,
  onReplayDlq,
  onSynthesizeRun,
  onInspectReceipt,
}: OverviewPanelProps) {
  const [runName, setRunName] = useState('MicroFederation R&D Slice');
  const [workloadMode, setWorkloadMode] = useState<string>('compute-arch');
  const [totalTasks, setTotalTasks] = useState(12);
  const [batchSize, setBatchSize] = useState(4);
  const [requestedWorkers, setRequestedWorkers] = useState(12);
  const [maxRetries, setMaxRetries] = useState(2);
  const [baseBackoffMs, setBaseBackoffMs] = useState(350);
  const [promptTemplate, setPromptTemplate] = useState('');
  const [customPromptsRaw, setCustomPromptsRaw] = useState(
    'Propose an HBM bandwidth compression fix for KV-cache paging in autoregressive inference.\nDesign a deterministic WAL recovery check for partial crash writes under high load.'
  );

  const admittedNodes = nodes.filter(
    (n) =>
      n.enabled &&
      (n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded') &&
      n.operationalSlots > 0
  );
  const operationalSlots = admittedNodes.reduce((acc, n) => acc + n.operationalSlots, 0);
  const configuredWorkers = nodes
    .filter((n) => n.enabled)
    .reduce((acc, n) => acc + n.configuredWorkers, 0);

  const isRunning = snapshot?.meta.status === 'running';
  const completionPct = snapshot
    ? Math.min(
        100,
        Math.round((snapshot.counts.completed / Math.max(1, snapshot.counts.total)) * 100)
      )
    : 0;

  const series = snapshot?.throughputSeries ?? [];
  const maxRate = Math.max(1, ...series.map((p) => p.tasksPerSec));

  const customCount =
    workloadMode === 'custom' ? parseCustomTaskInputs(customPromptsRaw).length : 0;
  const effectivePlannedTasks = workloadMode === 'custom' ? Math.max(1, customCount) : totalTasks;
  const plannedBatches = Math.ceil(effectivePlannedTasks / Math.max(1, batchSize));
  const selectedCampaign = RESEARCH_CAMPAIGNS.find((c) => c.id === workloadMode);

  return (
    <div className="space-y-6">
      {snapshot?.backpressure.quotaPark && (
        <section className="bg-amber-50 border border-amber-200 rounded-xl px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-amber-900">
          <div className="flex items-start gap-2.5">
            <Clock className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold">
                Quota Guard Parked ·{' '}
                {snapshot.backpressure.quotaPark.queuedPreservedCount.toLocaleString()} queued tasks preserved (0 false DLQ)
              </span>
              <span className="block text-[11px] text-amber-800 mt-0.5">
                All active cloud pools reached daily quota. Attach a LAN Ollama/llama.cpp node in Inference Admission or wait for automatic resume on reset.
              </span>
            </div>
          </div>
          {snapshot.backpressure.quotaPark.resumeAtIso && (
            <span className="font-mono tabular-nums font-semibold text-amber-950 whitespace-nowrap shrink-0">
              Reset in{' '}
              {formatCompactDuration(
                Math.max(0, Date.parse(snapshot.backpressure.quotaPark.resumeAtIso) - Date.now())
              )}
            </span>
          )}
        </section>
      )}

      {/* 4-Column Telemetry Strip */}
      <section
        aria-label="Swarm Telemetry Summary"
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
      >
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Task Completion</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="font-mono tabular-nums text-2xl font-semibold text-slate-900">
              {snapshot ? snapshot.counts.completed.toLocaleString() : '0'}
            </span>
            <span className="font-mono tabular-nums text-xs text-slate-500">
              / {snapshot ? snapshot.counts.total.toLocaleString() : effectivePlannedTasks.toLocaleString()} ({completionPct}%)
            </span>
          </div>
          <div className="mt-3 h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
            <div
              className="h-full bg-blue-600 transition-all duration-300"
              style={{ width: `${completionPct}%` }}
            />
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono tabular-nums">
            Queued {snapshot?.counts.queued.toLocaleString() ?? '0'} · DLQ{' '}
            {snapshot?.counts.dlq.toLocaleString() ?? '0'} · Batch {snapshot?.meta.batchSize ?? batchSize}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Measured Throughput</div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono tabular-nums text-2xl font-semibold text-slate-900">
              {snapshot ? snapshot.telemetry.tasksPerSec.toFixed(2) : '0.00'}
            </span>
            <span className="text-xs text-slate-500">tasks / sec</span>
          </div>
          <div className="mt-3 text-xs text-slate-500 font-mono tabular-nums flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
            <span>{snapshot ? (snapshot.meta.activeElapsedMs / 1000).toFixed(1) : '0.0'}s</span>
            <span>·</span>
            <span className="font-semibold text-slate-800">{snapshot?.meta.status ?? 'idle'}</span>
            <span>·</span>
            <span className="break-all">{snapshot?.modelId ?? 'gemini-3.5-flash-lite'}</span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Inference Latency (p50 / p95)</div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono tabular-nums text-2xl font-semibold text-slate-900">
              {snapshot ? `${snapshot.telemetry.p50LatencyMs} ms` : '—'}
            </span>
            <span className="font-mono tabular-nums text-xs text-slate-500">
              p95 {snapshot ? `${snapshot.telemetry.p95LatencyMs} ms` : '—'}
            </span>
          </div>
          <div className="mt-3 text-xs text-slate-500 font-mono tabular-nums">
            Avg {snapshot?.telemetry.avgLatencyMs ?? 0} ms · p99 {snapshot?.telemetry.p99LatencyMs ?? 0} ms
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Admitted Operational Slots</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="font-mono tabular-nums text-2xl font-semibold text-slate-900">
              {operationalSlots}
            </span>
            <span className="font-mono tabular-nums text-xs text-slate-500">
              of {configuredWorkers} configured
            </span>
          </div>
          <div className="mt-3 text-xs text-slate-600 font-mono tabular-nums">
            Pool {snapshot?.backpressure.effectiveConcurrency ?? Math.min(requestedWorkers, operationalSlots)}/{snapshot?.backpressure.requestedWorkers ?? requestedWorkers} · RSS {snapshot?.system.rssMb ?? '—'} MB
          </div>
        </div>
      </section>

      {/* Main Split: Launch Config + Throughput / Batches / Synthesis / Receipts */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Launch Configuration Form */}
        <section className="xl:col-span-5 bg-white border border-slate-200 rounded-xl p-6">
          <div className="flex items-center justify-between pb-4 border-b border-slate-200">
            <div>
              <h2 className="font-display text-base font-semibold text-slate-900">
                Launch Real Swarm Benchmark
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Batched bounded workers executing real inference with SHA-256 WAL receipts.
              </p>
            </div>
          </div>

          <form
            className="mt-5 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void onStartRun({
                name: runName,
                totalTasks: effectivePlannedTasks,
                batchSize: Math.max(1, Math.min(effectivePlannedTasks, batchSize)),
                requestedWorkers,
                maxRetries,
                baseBackoffMs,
                promptTemplate,
                campaignId:
                  workloadMode !== 'standard' && workloadMode !== 'custom'
                    ? workloadMode
                    : undefined,
                customPromptsRaw: workloadMode === 'custom' ? customPromptsRaw : undefined,
              });
            }}
          >
            <div>
              <label htmlFor="swarm-run-name" className="block text-xs font-medium text-slate-700 mb-1">
                Benchmark Name
              </label>
              <input
                id="swarm-run-name"
                type="text"
                required
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>

            <div>
              <label htmlFor="swarm-campaign" className="block text-xs font-medium text-slate-700 mb-1">
                Workload / R&amp;D Campaign
              </label>
              <select
                id="swarm-campaign"
                value={workloadMode}
                onChange={(e) => setWorkloadMode(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
              >
                {RESEARCH_CAMPAIGNS.map((c) => (
                  <option key={c.id} value={c.id}>
                    R&amp;D: {c.label}
                  </option>
                ))}
                <option value="standard">Standard Distributed Triage</option>
                <option value="custom">Custom R&amp;D Task List (Lines / JSONL)</option>
              </select>
              {selectedCampaign && (
                <p className="text-[11px] text-slate-500 mt-1">{selectedCampaign.description}</p>
              )}
            </div>

            {workloadMode === 'custom' ? (
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="swarm-custom-tasks" className="text-xs font-medium text-slate-700">
                    Custom R&amp;D Prompts (1 line or JSONL per task)
                  </label>
                  <span className="text-xs font-mono text-slate-500">{customCount} tasks</span>
                </div>
                <textarea
                  id="swarm-custom-tasks"
                  rows={4}
                  value={customPromptsRaw}
                  onChange={(e) => setCustomPromptsRaw(e.target.value)}
                  className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="swarm-total-tasks" className="text-xs font-medium text-slate-700">
                    Logical Task Count
                  </label>
                  <span className="text-xs font-mono text-slate-500">1 – 10,000 tasks</span>
                </div>
                <div className="flex flex-wrap gap-1.5 mb-2">
                  {TASK_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => {
                        setTotalTasks(preset);
                        setBatchSize(preset <= 24 ? Math.min(4, preset) : 25);
                      }}
                      className={`px-2.5 py-1 text-xs font-mono rounded-md border transition-colors whitespace-nowrap ${
                        totalTasks === preset
                          ? 'bg-blue-50 border-blue-600 text-blue-700 font-semibold'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      {preset.toLocaleString()}
                    </button>
                  ))}
                </div>
                <input
                  id="swarm-total-tasks"
                  type="number"
                  min={1}
                  max={10000}
                  value={totalTasks}
                  onChange={(e) => {
                    const next = Math.max(1, Math.min(10000, Number(e.target.value) || 1));
                    setTotalTasks(next);
                  }}
                  className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label htmlFor="swarm-batch-size" className="block text-xs font-medium text-slate-700 mb-1">
                  Batch Size
                </label>
                <input
                  id="swarm-batch-size"
                  type="number"
                  min={1}
                  max={1000}
                  value={batchSize}
                  onChange={(e) =>
                    setBatchSize(Math.max(1, Math.min(1000, Number(e.target.value) || 1)))
                  }
                  className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
              <div>
                <label htmlFor="swarm-workers" className="block text-xs font-medium text-slate-700 mb-1">
                  Pool Cap
                </label>
                <input
                  id="swarm-workers"
                  type="number"
                  min={1}
                  max={32}
                  value={requestedWorkers}
                  onChange={(e) =>
                    setRequestedWorkers(Math.max(1, Math.min(32, Number(e.target.value) || 1)))
                  }
                  className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
              <div>
                <label htmlFor="swarm-retries" className="block text-xs font-medium text-slate-700 mb-1">
                  Max Retries
                </label>
                <input
                  id="swarm-retries"
                  type="number"
                  min={0}
                  max={5}
                  value={maxRetries}
                  onChange={(e) =>
                    setMaxRetries(Math.max(0, Math.min(5, Number(e.target.value) || 0)))
                  }
                  className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
              <div>
                <label htmlFor="swarm-backoff" className="block text-xs font-medium text-slate-700 mb-1">
                  Backoff (ms)
                </label>
                <input
                  id="swarm-backoff"
                  type="number"
                  min={100}
                  max={5000}
                  step={50}
                  value={baseBackoffMs}
                  onChange={(e) =>
                    setBaseBackoffMs(Math.max(100, Math.min(5000, Number(e.target.value) || 350)))
                  }
                  className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
            </div>

            {workloadMode !== 'custom' && (
              <div>
                <label
                  htmlFor="swarm-prompt-template"
                  className="block text-xs font-medium text-slate-700 mb-1"
                >
                  Prompt Override (optional — leave blank for campaign vectors)
                </label>
                <textarea
                  id="swarm-prompt-template"
                  rows={2}
                  placeholder="Optional custom template with {{taskId}}, {{domain}}, {{vector}}"
                  value={promptTemplate}
                  onChange={(e) => setPromptTemplate(e.target.value)}
                  className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>
            )}

            <div className="pt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 font-mono">
              <span>
                Plan: <strong className="text-slate-900">{plannedBatches}</strong> batch(es) ×{' '}
                {batchSize} · Effective{' '}
                <strong className="text-slate-900">
                  {Math.min(requestedWorkers, operationalSlots)}
                </strong>{' '}
                workers
              </span>
              {requestedWorkers > operationalSlots && (
                <span className="text-amber-700 font-medium">
                  Capped by {operationalSlots} admitted slots
                </span>
              )}
            </div>

            <div className="flex items-center gap-3 pt-1">
              <button
                type="submit"
                disabled={busyAction || isRunning}
                className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors whitespace-nowrap"
              >
                <Play className="w-4 h-4" />
                <span>{isRunning ? 'Swarm Executing...' : 'Launch Swarm'}</span>
              </button>

              {snapshot && snapshot.counts.dlq > 0 && !isRunning && (
                <button
                  type="button"
                  onClick={onReplayDlq}
                  disabled={busyAction}
                  className="inline-flex items-center gap-2 px-3.5 py-2.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Replay DLQ ({snapshot.counts.dlq})</span>
                </button>
              )}
            </div>
          </form>
        </section>

        {/* Right Column: Throughput, Bounded Pool, Batches, Synthesis & Receipts */}
        <section className="xl:col-span-7 space-y-6">
          <div className="bg-white border border-slate-200 rounded-xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-slate-200">
              <div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Throughput, Concurrency &amp; Backpressure
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Real-time tasks/sec curve paired with bounded worker slots, retries, and node cooldowns.
                </p>
              </div>
              {snapshot && (
                <span className="font-mono text-xs tabular-nums text-slate-600">
                  Pool {snapshot.backpressure.effectiveConcurrency}/{snapshot.backpressure.requestedWorkers} · Retries {snapshot.backpressure.retriesExecuted} · Cooldowns {snapshot.backpressure.nodeCooldownHits}
                </span>
              )}
            </div>

            <div className="mt-4">
              {series.length === 0 ? (
                <div className="h-32 flex items-center justify-center border border-dashed border-slate-200 rounded-lg text-xs text-slate-500">
                  Launch a swarm slice to record live throughput and p50/p95 latency samples.
                </div>
              ) : (
                <div className="h-32 flex items-end gap-1.5 pt-4 pb-1 px-2 border border-slate-200 rounded-lg bg-slate-50/50">
                  {series.map((pt, idx) => {
                    const heightPct = Math.max(8, Math.round((pt.tasksPerSec / maxRate) * 100));
                    return (
                      <div
                        key={`${pt.ts}-${idx}`}
                        title={`${pt.tasksPerSec} tasks/s · p50 ${pt.p50Ms}ms · p95 ${pt.p95Ms}ms`}
                        className="flex-1 bg-blue-600/85 hover:bg-blue-700 rounded-t-sm transition-all"
                        style={{ height: `${heightPct}%` }}
                      />
                    );
                  })}
                </div>
              )}
            </div>

            {snapshot && (
              <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-mono tabular-nums text-slate-600 py-2 border-y border-slate-100">
                <span>Admitted Slots: <strong className="text-slate-900">{snapshot.backpressure.admittedSlots}</strong></span>
                <span>Capacity Gap: <strong className="text-slate-900">{snapshot.backpressure.capacityGap}</strong></span>
                <span>Backoff Wait: <strong className="text-slate-900">{snapshot.backpressure.backoffWaitMsTotal} ms</strong></span>
                <span>Cooldown Active: <strong className="text-slate-900">{snapshot.backpressure.activeCooldowns.length}</strong></span>
              </div>
            )}

            {/* Bounded Worker Slots */}
            <div className="mt-4">
              <div className="text-xs font-medium text-slate-700 mb-2">
                Bounded Worker Pool Slots
              </div>
              {!snapshot || snapshot.workers.length === 0 ? (
                <p className="text-xs text-slate-500">
                  Worker pool is idle. Start or resume a run to observe live slot assignments.
                </p>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
                  {snapshot.workers.map((w) => {
                    const stateColor =
                      w.state === 'executing'
                        ? 'border-blue-300 bg-blue-50/50 text-blue-900'
                        : w.state === 'backoff'
                          ? 'border-amber-300 bg-amber-50/60 text-amber-900'
                          : 'border-slate-200 bg-slate-50 text-slate-600';
                    return (
                      <div
                        key={w.workerIndex}
                        className={`border rounded-lg px-3 py-2 text-xs ${stateColor}`}
                      >
                        <div className="flex items-center justify-between font-mono">
                          <span className="font-semibold">W{String(w.workerIndex).padStart(2, '0')}</span>
                          <span>{w.state}</span>
                        </div>
                        <div className="mt-1 font-mono text-[11px] truncate text-slate-600">
                          {w.taskId ? `${w.taskId} · ${w.batchId ?? ''}` : 'standby'}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Batch Execution Waves */}
          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <h2 className="font-display text-base font-semibold text-slate-900">
                Batch Execution Waves
              </h2>
              {snapshot && (
                <span className="text-xs font-mono tabular-nums text-slate-500">
                  {snapshot.batches.length} batch(es) · size {snapshot.meta.batchSize}
                </span>
              )}
            </div>

            {!snapshot || snapshot.batches.length === 0 ? (
              <div className="px-6 py-6 text-center text-xs text-slate-500">
                No batch waves scheduled yet.
              </div>
            ) : (
              <div className="overflow-x-auto max-h-60 overflow-y-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <th className="py-2 px-4 font-medium">Batch ID</th>
                      <th className="py-2 px-4 font-medium">Status</th>
                      <th className="py-2 px-4 font-medium text-right">Completed / DLQ / Total</th>
                      <th className="py-2 px-4 font-medium text-right">Avg Task</th>
                      <th className="py-2 px-4 font-medium text-right">Wave Timing</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {snapshot.batches.map((b) => (
                      <tr key={b.batchId} className="hover:bg-slate-50">
                        <td className="py-2 px-4 font-mono font-medium text-slate-900 whitespace-nowrap">
                          {b.batchId}
                        </td>
                        <td className="py-2 px-4 whitespace-nowrap font-medium">
                          {b.status === 'completed' && <span className="text-emerald-700">Completed</span>}
                          {b.status === 'running' && <span className="text-blue-700">Executing</span>}
                          {b.status === 'partial' && <span className="text-amber-700">Partial</span>}
                          {b.status === 'pending' && <span className="text-slate-500">Queued</span>}
                        </td>
                        <td className="py-2 px-4 font-mono tabular-nums text-right text-slate-700 whitespace-nowrap">
                          {b.completed} / {b.dlq} / {b.totalTasks}
                        </td>
                        <td className="py-2 px-4 font-mono tabular-nums text-right text-slate-700 whitespace-nowrap">
                          {b.avgLatencyMs > 0 ? `${b.avgLatencyMs} ms` : '—'}
                        </td>
                        <td className="py-2 px-4 font-mono tabular-nums text-right text-slate-700 whitespace-nowrap">
                          {b.durationMs !== null ? `${b.durationMs} ms` : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Grounded R&D Synthesis Brief */}
          <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-200">
              <div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Technical Synthesis &amp; Research Brief
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Synthesize breakthroughs, bottlenecks, and next experiments citing exact verified task IDs.
                </p>
              </div>
              <button
                type="button"
                disabled={synthesizing || !snapshot || snapshot.counts.completed < 1}
                onClick={() => void onSynthesizeRun()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap shrink-0"
              >
                <Lightbulb className="w-3.5 h-3.5" />
                <span>{synthesizing ? 'Synthesizing…' : 'Synthesize Verified Findings'}</span>
              </button>
            </div>

            {!snapshot?.synthesis ? (
              <p className="text-xs text-slate-500">
                Complete at least 1 real task, then click <strong className="text-slate-700">Synthesize Verified Findings</strong> to distill grounded insights from disk WAL receipts.
              </p>
            ) : (
              <div className="space-y-4 text-xs">
                <div className="text-slate-500 font-mono">
                  Model {snapshot.synthesis.model} · {snapshot.synthesis.receiptCountAnalyzed} receipts analyzed · {new Date(snapshot.synthesis.generatedAt).toLocaleTimeString()}
                </div>
                <p className="text-sm text-slate-800 leading-relaxed">
                  {snapshot.synthesis.executiveBrief}
                </p>
                {snapshot.synthesis.topBreakthroughs.length > 0 && (
                  <div className="space-y-2.5 pt-2 border-t border-slate-100">
                    <div className="font-semibold text-slate-900">Verified Breakthroughs</div>
                    {snapshot.synthesis.topBreakthroughs.map((item, i) => (
                      <div key={i} className="space-y-1">
                        <div className="font-medium text-slate-900">{item.title}</div>
                        <p className="text-slate-600">{item.detail}</p>
                        {item.citedTaskIds.length > 0 && (
                          <div className="font-mono text-[11px] text-blue-700">
                            Cited: {item.citedTaskIds.join(' · ')}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {snapshot.synthesis.recommendedExperiments.length > 0 && (
                  <div className="space-y-1 pt-2 border-t border-slate-100">
                    <div className="font-semibold text-slate-900">Recommended Next Experiments</div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-600">
                      {snapshot.synthesis.recommendedExperiments.map((exp, i) => (
                        <li key={i}>{exp}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Recent Durable Receipts */}
          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-base font-semibold text-slate-900">
                Recent Cryptographic Receipts
              </h2>
              <div className="flex items-center gap-3 text-xs">
                {snapshot && (
                  <a
                    href={`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/manifest?download=1`}
                    download={`${snapshot.meta.runId}-manifest.json`}
                    className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-800 font-medium whitespace-nowrap"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Manifest JSON</span>
                  </a>
                )}
                <span className="text-slate-500 font-mono tabular-nums">
                  {snapshot?.recentReceipts.length ?? 0} latest
                </span>
              </div>
            </div>

            {!snapshot || snapshot.recentReceipts.length === 0 ? (
              <div className="px-6 py-8 text-center text-xs text-slate-500">
                No signed receipts persisted yet. Completed and DLQ tasks write SHA-256 receipts to WAL.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <th className="py-2.5 px-3 font-medium">Task</th>
                      <th className="py-2.5 px-3 font-medium">Batch</th>
                      <th className="py-2.5 px-3 font-medium">Status</th>
                      <th className="py-2.5 px-3 font-medium">Model</th>
                      <th className="py-2.5 px-3 font-medium text-right">Latency</th>
                      <th className="py-2.5 px-3 font-medium">Receipt</th>
                      <th className="py-2.5 px-3 font-medium text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {snapshot.recentReceipts.slice(0, 10).map((r) => (
                      <tr key={`${r.taskId}-${r.attempts}-${r.completedAt}`} className="hover:bg-slate-50">
                        <td className="py-2.5 px-3 font-mono font-medium text-slate-900 whitespace-nowrap">
                          {r.taskId}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-slate-500 whitespace-nowrap">
                          {r.batchId ?? 'batch-0001'}
                        </td>
                        <td className="py-2.5 px-3 whitespace-nowrap">
                          {r.status === 'completed' ? (
                            <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              Completed
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-red-700 font-medium">
                              <AlertCircle className="w-3.5 h-3.5" />
                              {r.reasonCode ? `DLQ · ${r.reasonCode}` : 'DLQ'}
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-slate-700 whitespace-nowrap">
                          {r.model}
                        </td>
                        <td className="py-2.5 px-3 font-mono tabular-nums text-right text-slate-700 whitespace-nowrap">
                          {r.latencyMs} ms
                        </td>
                        <td className="py-2.5 px-3 font-mono text-slate-500 whitespace-nowrap">
                          {r.receiptHash.slice(0, 10)}…
                        </td>
                        <td className="py-2.5 px-3 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => onInspectReceipt(r)}
                            className="text-blue-600 hover:text-blue-800 font-medium"
                          >
                            Verify
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
