import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  FileJson,
  Play,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type {
  DurabilitySuiteReport,
  RunManifestReport,
  RunSummarySnapshot,
} from '../types/swarm';

interface DurabilityPanelProps {
  snapshot: RunSummarySnapshot | null;
  report: DurabilitySuiteReport | null;
  runningSuite: boolean;
  busyAction: boolean;
  onRunDurabilitySuite: () => Promise<void>;
  onReplayDlq: (taskIds?: string[]) => Promise<void>;
}

export function DurabilityPanel({
  snapshot,
  report,
  runningSuite,
  busyAction,
  onRunDurabilitySuite,
  onReplayDlq,
}: DurabilityPanelProps) {
  const [manifestReport, setManifestReport] = useState<RunManifestReport | null>(null);
  const [loadingManifest, setLoadingManifest] = useState(false);
  const [showRawJson, setShowRawJson] = useState(false);

  const runId = snapshot?.meta.runId ?? '';

  useEffect(() => {
    if (!runId) {
      setManifestReport(null);
      return;
    }
    let cancelled = false;
    setLoadingManifest(true);
    fetch(`/api/runs/${encodeURIComponent(runId)}/manifest`)
      .then((res) => (res.ok ? res.json() : null))
      .then((json: { manifest?: RunManifestReport } | null) => {
        if (!cancelled) setManifestReport(json?.manifest ?? null);
      })
      .catch(() => {
        if (!cancelled) setManifestReport(null);
      })
      .finally(() => {
        if (!cancelled) setLoadingManifest(false);
      });
    return () => {
      cancelled = true;
    };
  }, [runId, snapshot?.counts.completed, snapshot?.counts.dlq, snapshot?.meta.status]);

  const dlqSummary = snapshot?.dlqSummary;
  const reasonEntries = Object.entries(dlqSummary?.byReasonCode ?? {});

  return (
    <div className="space-y-6">
      {/* Live Durability & Chaos Verification Suite */}
      <section className="bg-white border border-slate-200 rounded-xl p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-slate-200">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-900">
              Durability &amp; Crash-Recovery Verification Suite
            </h2>
            <p className="text-xs text-slate-600 mt-1 max-w-2xl">
              Executes live filesystem tests on atomic checkpoint writes, truncated crash-tail WAL healing, idempotent resume deduplication, DLQ reason coding &amp; replay, and SHA-256 tamper rejection.
            </p>
          </div>

          <button
            type="button"
            onClick={() => void onRunDurabilitySuite()}
            disabled={runningSuite}
            className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 whitespace-nowrap shrink-0"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{runningSuite ? 'Running Verification…' : 'Run Durability Suite'}</span>
          </button>
        </div>

        {!report ? (
          <div className="py-10 text-center text-xs text-slate-500">
            Click <strong className="text-slate-800">Run Durability Suite</strong> to execute all 5 persistence and recovery checks against the disk WAL layer.
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 font-medium">
                {report.allPassed ? (
                  <span className="inline-flex items-center gap-1.5 text-emerald-700">
                    <ShieldCheck className="w-4 h-4" />
                    All {report.checks.length} durability assertions passed
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-red-700">
                    <XCircle className="w-4 h-4" />
                    One or more durability assertions failed
                  </span>
                )}
              </div>
              <span className="font-mono tabular-nums text-slate-500">
                Executed {new Date(report.ranAt).toLocaleTimeString()} · {report.totalDurationMs} ms total
              </span>
            </div>

            <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
              {report.checks.map((check) => (
                <div key={check.id} className="p-4 flex items-start justify-between gap-4 bg-white">
                  <div className="flex items-start gap-3">
                    {check.passed ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
                    ) : (
                      <XCircle className="w-4 h-4 text-red-600 mt-0.5 shrink-0" />
                    )}
                    <div>
                      <div className="text-xs font-semibold text-slate-900">{check.name}</div>
                      <p className="text-xs text-slate-600 mt-0.5">{check.detail}</p>
                    </div>
                  </div>
                  <span className="font-mono tabular-nums text-xs text-slate-500 whitespace-nowrap">
                    {check.durationMs} ms
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Run Manifest JSON Viewer & Download */}
      <section className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
          <div>
            <h3 className="font-display text-sm font-semibold text-slate-900">
              Run Manifest &amp; Cryptographic Digest Summary
            </h3>
            <p className="text-xs text-slate-600 mt-0.5">
              Downloadable JSON manifest capturing run configuration, model ID, batch timing, concurrency, p50/p95/p99 latency, SHA-256 WAL hashes, and DLQ breakdown.
            </p>
          </div>

          {snapshot && (
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setShowRawJson((v) => !v)}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap"
              >
                <FileJson className="w-3.5 h-3.5" />
                <span>{showRawJson ? 'Hide Raw JSON' : 'Inspect Raw JSON'}</span>
              </button>
              <a
                href={`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/manifest?download=1`}
                download={`${snapshot.meta.runId}-manifest.json`}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download Manifest JSON</span>
              </a>
              <a
                href={`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/export`}
                download={`${snapshot.meta.runId}-receipts.jsonl`}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5" />
                <span>WAL JSONL</span>
              </a>
            </div>
          )}
        </div>

        {!snapshot ? (
          <p className="text-xs text-slate-500">
            Select or launch a swarm run to inspect its structured JSON manifest and WAL digests.
          </p>
        ) : loadingManifest && !manifestReport ? (
          <p className="text-xs text-slate-500">Computing run manifest and WAL SHA-256 digests…</p>
        ) : manifestReport ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
              <dl className="space-y-2">
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <dt className="text-slate-500">Run ID / Model ID</dt>
                  <dd className="font-mono text-slate-900">
                    {manifestReport.runId} · {manifestReport.modelId}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <dt className="text-slate-500">Batch &amp; Concurrency</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {manifestReport.settings.batchCount} batch(es) × {manifestReport.settings.batchSize} · {manifestReport.settings.effectiveConcurrency}/{manifestReport.settings.requestedWorkers} workers
                  </dd>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <dt className="text-slate-500">Task Counts</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {manifestReport.counts.completed} ok · {manifestReport.counts.dlq} dlq · {manifestReport.counts.queued} queued
                  </dd>
                </div>
                <div className="flex items-center justify-between py-1">
                  <dt className="text-slate-500">Latency (p50 / p95 / p99)</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {manifestReport.performance.p50LatencyMs} / {manifestReport.performance.p95LatencyMs} / {manifestReport.performance.p99LatencyMs} ms
                  </dd>
                </div>
              </dl>

              <dl className="space-y-2">
                <div className="flex items-center justify-between gap-4 py-1 border-b border-slate-100">
                  <dt className="text-slate-500 shrink-0">WAL File SHA-256</dt>
                  <dd className="font-mono text-slate-900 truncate">{manifestReport.hashes.walSha256}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-1 border-b border-slate-100">
                  <dt className="text-slate-500 shrink-0">Receipt Chain Root</dt>
                  <dd className="font-mono text-slate-900 truncate">{manifestReport.hashes.receiptChainRootSha256}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-1 border-b border-slate-100">
                  <dt className="text-slate-500 shrink-0">Verified Receipts</dt>
                  <dd className="font-mono tabular-nums text-emerald-700 font-semibold">
                    {manifestReport.hashes.verifiedReceipts} / {manifestReport.hashes.totalReceipts} valid
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-1">
                  <dt className="text-slate-500 shrink-0">WAL Recovery Stats</dt>
                  <dd className="font-mono tabular-nums text-slate-700">
                    {snapshot.walStats.validLineCount} lines · {snapshot.walStats.truncatedLinesDiscarded} healed · {snapshot.walStats.duplicateLinesDeduplicated} dedup
                  </dd>
                </div>
              </dl>
            </div>

            {showRawJson && (
              <pre className="p-4 rounded-lg border border-slate-200 bg-slate-50 font-mono text-[11px] text-slate-800 overflow-x-auto max-h-80 overflow-y-auto">
                {JSON.stringify(manifestReport, null, 2)}
              </pre>
            )}
          </div>
        ) : null}
      </section>

      {/* Dead-Letter Queue Reason Codes, Attempt History & Replay */}
      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="font-display text-sm font-semibold text-slate-900">
              Dead-Letter Queue (DLQ) Diagnostics &amp; Replay
            </h3>
            <p className="text-xs text-slate-500 mt-0.5 font-mono tabular-nums">
              Current DLQ: {dlqSummary?.totalDlq ?? 0} · Requeued &amp; Recovered: {dlqSummary?.requeuedCount ?? 0}
              {reasonEntries.length > 0
                ? ` · Reasons: ${reasonEntries.map(([code, count]) => `${code}=${count}`).join(', ')}`
                : ''}
            </p>
          </div>

          <button
            type="button"
            disabled={!snapshot || (dlqSummary?.totalDlq ?? 0) === 0 || snapshot.meta.status === 'running' || busyAction}
            onClick={() => void onReplayDlq()}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap shrink-0"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Replay All DLQ ({dlqSummary?.totalDlq ?? 0})</span>
          </button>
        </div>

        {!dlqSummary || dlqSummary.items.length === 0 ? (
          <div className="px-6 py-8 text-center text-xs text-slate-500">
            Dead-Letter Queue is empty for this run. Exhausted retries route here with typed reason codes and full attempt history.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th className="py-2.5 px-4 font-medium">Task</th>
                  <th className="py-2.5 px-4 font-medium">Batch</th>
                  <th className="py-2.5 px-4 font-medium">Reason Code</th>
                  <th className="py-2.5 px-4 font-medium">Attempts &amp; Error Trace</th>
                  <th className="py-2.5 px-4 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {dlqSummary.items.map((item) => (
                  <tr key={item.taskId} className="hover:bg-slate-50">
                    <td className="py-3 px-4 font-mono font-medium text-slate-900 whitespace-nowrap align-top">
                      {item.taskId}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-500 whitespace-nowrap align-top">
                      {item.batchId}
                    </td>
                    <td className="py-3 px-4 font-mono font-semibold text-red-700 whitespace-nowrap align-top">
                      {item.reasonCode}
                    </td>
                    <td className="py-3 px-4 align-top">
                      <div className="text-slate-800 font-medium">
                        {item.attempts} attempt(s) · {item.providerId} ({item.model})
                      </div>
                      <div className="text-[11px] text-red-600 mt-0.5">{item.errorMessage}</div>
                      {item.attemptHistory.length > 0 && (
                        <div className="mt-1 font-mono text-[11px] text-slate-500">
                          History:{' '}
                          {item.attemptHistory
                            .map((a) => `#${a.attempt}[${a.reasonCode ?? a.outcome}:${a.latencyMs}ms]`)
                            .join(' -> ')}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap align-top">
                      <button
                        type="button"
                        disabled={snapshot?.meta.status === 'running' || busyAction}
                        onClick={() => void onReplayDlq([item.taskId])}
                        className="px-2.5 py-1.5 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 rounded-md disabled:opacity-40 whitespace-nowrap"
                      >
                        Requeue Task
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
