import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  FlaskConical,
  GitCompare,
  Lock,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { computeLatencyHistogram } from '../engine/frontierCore';
import { TASK_TYPE_LABELS } from '../engine/typedWorkCore';
import type {
  InferenceNodeState,
  MerkleInclusionProof,
  MerkleTreeSummary,
  RunComparisonReport,
  RunSummarySnapshot,
  SwarmRunMeta,
  TaskReceipt,
} from '../types/swarm';

interface QualityLabPanelProps {
  snapshot: RunSummarySnapshot | null;
  runs: SwarmRunMeta[];
  nodes: InferenceNodeState[];
  onInspectReceipt: (receipt: TaskReceipt) => void;
}

export function QualityLabPanel({
  snapshot,
  runs,
  nodes,
  onInspectReceipt,
}: QualityLabPanelProps) {
  const [merkleTree, setMerkleTree] = useState<MerkleTreeSummary | null>(null);
  const [selectedProofTask, setSelectedProofTask] = useState<string>('');
  const [proofJsonInput, setProofJsonInput] = useState<string>('');
  const [proofVerifyResult, setProofVerifyResult] = useState<{
    valid: boolean;
    computedRoot: string;
    expectedRoot: string;
  } | null>(null);
  const [proofError, setProofError] = useState<string | null>(null);

  const [baselineId, setBaselineId] = useState<string>('');
  const [candidateId, setCandidateId] = useState<string>('');
  const [comparison, setComparison] = useState<RunComparisonReport | null>(null);
  const [comparing, setComparing] = useState(false);

  const runId = snapshot?.meta.runId ?? '';

  useEffect(() => {
    if (runs.length >= 2 && !baselineId && !candidateId) {
      setCandidateId(runs[0].runId);
      setBaselineId(runs[1].runId);
    } else if (runs.length === 1 && !candidateId) {
      setCandidateId(runs[0].runId);
    }
  }, [runs, baselineId, candidateId]);

  useEffect(() => {
    if (!runId) {
      setMerkleTree(null);
      return;
    }
    let cancelled = false;
    const qs = selectedProofTask ? `?taskId=${encodeURIComponent(selectedProofTask)}` : '';
    fetch(`/api/runs/${encodeURIComponent(runId)}/merkle${qs}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { tree?: MerkleTreeSummary; proof?: MerkleInclusionProof | null } | null) => {
        if (!cancelled && d?.tree) {
          setMerkleTree(d.tree);
          if (d.proof) {
            setProofJsonInput(JSON.stringify(d.proof, null, 2));
            setProofVerifyResult(null);
            setProofError(null);
          }
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [runId, selectedProofTask, snapshot?.counts.completed, snapshot?.counts.dlq]);

  const handleVerifyProof = async () => {
    setProofError(null);
    setProofVerifyResult(null);
    try {
      const parsed = JSON.parse(proofJsonInput) as MerkleInclusionProof;
      const resp = await fetch('/api/verify/proof', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed),
      });
      const json = (await resp.json()) as {
        valid?: boolean;
        computedRoot?: string;
        expectedRoot?: string;
        error?: string;
      };
      if (!resp.ok) throw new Error(json.error ?? 'Proof verification failed.');
      setProofVerifyResult({
        valid: Boolean(json.valid),
        computedRoot: json.computedRoot ?? '',
        expectedRoot: json.expectedRoot ?? '',
      });
    } catch (err) {
      setProofError(err instanceof Error ? err.message : 'Invalid Merkle proof JSON.');
    }
  };

  const handleCompareRuns = async () => {
    if (!baselineId || !candidateId) return;
    setComparing(true);
    try {
      const resp = await fetch(
        `/api/runs/compare?baseline=${encodeURIComponent(baselineId)}&candidate=${encodeURIComponent(candidateId)}`
      );
      if (resp.ok) {
        const json = (await resp.json()) as { comparison: RunComparisonReport };
        setComparison(json.comparison);
      }
    } finally {
      setComparing(false);
    }
  };

  const handleOpenPriorityArtifact = async (taskId: string) => {
    if (!runId) return;
    const resp = await fetch(
      `/api/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/verify`,
      { method: 'POST' }
    );
    if (resp.ok) {
      const json = (await resp.json()) as { receipt?: TaskReceipt };
      if (json.receipt) onInspectReceipt(json.receipt);
    }
  };

  const histogramBins = computeLatencyHistogram(
    (snapshot?.recentReceipts ?? []).filter((r) => r.status === 'completed').map((r) => r.latencyMs),
    8
  );
  const maxBinCount = Math.max(1, ...histogramBins.map((b) => b.count));

  const priorityLane = snapshot?.priorityLane ?? [];
  const taskTypeStats = snapshot?.taskTypeStats ?? [];
  const totalBytes = taskTypeStats.reduce((acc, s) => acc + s.artifactBytesTotal, 0);
  const typedStats = taskTypeStats.filter((s) => s.taskType !== 'legacy_verdict');
  const typedPassed = typedStats.reduce((acc, s) => acc + s.validationPassed, 0);
  const typedFailed = typedStats.reduce((acc, s) => acc + s.validationFailed, 0);
  const typedPassPct =
    typedPassed + typedFailed === 0
      ? null
      : Number(((typedPassed / (typedPassed + typedFailed)) * 100).toFixed(1));

  const enabledNodes = nodes.filter((n) => n.enabled);

  return (
    <div className="space-y-6">
      {/* Top KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Priority Lane 12</div>
          <div className="mt-1.5 font-mono tabular-nums text-2xl font-bold text-slate-900">
            {priorityLane.filter((p) => p.status === 'completed').length} / {priorityLane.length || 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {priorityLane.filter((p) => p.status === 'dlq').length} DLQ ·{' '}
            {priorityLane.filter((p) => p.status === 'running').length} executing
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Typed Validation Pass %</div>
          <div className="mt-1.5 font-mono tabular-nums text-2xl font-bold text-slate-900">
            {typedPassPct !== null ? `${typedPassPct}%` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
            {typedPassed} pass · {typedFailed} fail
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Persisted Artifact Bytes</div>
          <div className="mt-1.5 font-mono tabular-nums text-2xl font-bold text-slate-900">
            {totalBytes >= 1024 ? `${(totalBytes / 1024).toFixed(1)} KB` : `${totalBytes} B`}
          </div>
          <div className="mt-1 text-xs text-slate-500">Full Markdown + JSON stored on disk</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500">Merkle Audit Root</div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-slate-900 truncate">
            {snapshot?.merkleRootSha256
              ? `${snapshot.merkleRootSha256.slice(0, 16)}…`
              : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
            {merkleTree ? `${merkleTree.leafCount} leaves · depth ${merkleTree.depth}` : 'No tree yet'}
          </div>
        </div>
      </div>

      {/* Per-Task-Type Quality & Throughput Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-blue-600" />
            <h2 className="font-display text-sm font-semibold text-slate-900">
              Typed Workload Quality & Throughput Matrix
            </h2>
          </div>
          <span className="text-xs font-mono text-slate-500">
            Filler rejected via corrective retry → DLQ VALIDATION_FAILED
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="py-2.5 px-4 font-medium">Task Type</th>
                <th className="py-2.5 px-4 font-medium text-right">Total</th>
                <th className="py-2.5 px-4 font-medium text-right">Queued</th>
                <th className="py-2.5 px-4 font-medium text-right">Running</th>
                <th className="py-2.5 px-4 font-medium text-right">Completed</th>
                <th className="py-2.5 px-4 font-medium text-right">DLQ</th>
                <th className="py-2.5 px-4 font-medium text-right">Pass Rate</th>
                <th className="py-2.5 px-4 font-medium text-right">Artifacts</th>
                <th className="py-2.5 px-4 font-medium text-right">p50 / p95</th>
                <th className="py-2.5 px-4 font-medium text-right">Tasks/sec</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 font-mono tabular-nums">
              {taskTypeStats.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-8 text-center font-sans text-slate-500">
                    No typed task telemetry loaded yet.
                  </td>
                </tr>
              ) : (
                taskTypeStats.map((row) => (
                  <tr key={row.taskType} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-sans font-medium text-slate-900 whitespace-nowrap">
                      {row.label}
                    </td>
                    <td className="py-2.5 px-4 text-right text-slate-700">{row.total.toLocaleString()}</td>
                    <td className="py-2.5 px-4 text-right text-slate-500">{row.queued.toLocaleString()}</td>
                    <td className="py-2.5 px-4 text-right text-blue-700">{row.running}</td>
                    <td className="py-2.5 px-4 text-right text-emerald-700 font-semibold">
                      {row.completed.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-4 text-right text-red-700">{row.dlq}</td>
                    <td className="py-2.5 px-4 text-right">
                      {row.validationPassed + row.validationFailed > 0
                        ? `${row.validationPassRatePct}%`
                        : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right text-slate-600">
                      {row.artifactBytesTotal >= 1024
                        ? `${(row.artifactBytesTotal / 1024).toFixed(1)} KB`
                        : `${row.artifactBytesTotal} B`}
                    </td>
                    <td className="py-2.5 px-4 text-right text-slate-700 whitespace-nowrap">
                      {row.completed > 0 ? `${row.p50LatencyMs} / ${row.p95LatencyMs} ms` : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right text-slate-700">
                      {row.tasksPerSec.toFixed(3)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Priority Lane 12 Tracker */}
      {priorityLane.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-sm font-semibold text-slate-900">
                Priority Lane Measured Proof ({priorityLane.length} slots)
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                3 tasks per engineering type prioritized ahead of the remaining batch queue. Click any finished slot to inspect its full artifact and SHA-256 verification.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
            {priorityLane.map((slot) => {
              const clickable = slot.status === 'completed' || slot.status === 'dlq';
              return (
                <button
                  key={slot.taskId}
                  type="button"
                  disabled={!clickable}
                  onClick={() => void handleOpenPriorityArtifact(slot.taskId)}
                  className={`text-left p-3.5 rounded-lg border transition-colors ${
                    slot.status === 'completed'
                      ? 'border-emerald-200 bg-emerald-50/40 hover:bg-emerald-50 cursor-pointer'
                      : slot.status === 'dlq'
                        ? 'border-red-200 bg-red-50/40 hover:bg-red-50 cursor-pointer'
                        : slot.status === 'running'
                          ? 'border-blue-200 bg-blue-50/40 cursor-default'
                          : 'border-slate-200 bg-slate-50/60 cursor-default'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-900">
                      {slot.taskId}
                    </span>
                    <span
                      className={`font-mono text-[11px] font-semibold uppercase ${
                        slot.status === 'completed'
                          ? 'text-emerald-700'
                          : slot.status === 'dlq'
                            ? 'text-red-700'
                            : slot.status === 'running'
                              ? 'text-blue-700'
                              : 'text-slate-500'
                      }`}
                    >
                      {slot.status}
                    </span>
                  </div>
                  <div className="mt-1 text-xs font-medium text-slate-700">
                    {TASK_TYPE_LABELS[slot.taskType]}
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] font-mono text-slate-500">
                    <span>
                      {slot.validatorPassed === true
                        ? `PASS (${slot.validatorScore}%)`
                        : slot.validatorPassed === false
                          ? `FAIL (${slot.validatorScore}%)`
                          : slot.reasonCode ?? 'pending'}
                    </span>
                    <span>{slot.latencyMs ? `${slot.latencyMs} ms` : '—'}</span>
                  </div>
                  {slot.receiptHash && (
                    <div className="mt-1 text-[10px] font-mono text-slate-400 truncate">
                      sha: {slot.receiptHash.slice(0, 14)}… · {slot.artifactBytes} B
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Latency Histogram + Topology Graph */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-sm font-semibold text-slate-900">
              Recent Latency Distribution
            </h2>
            <span className="text-xs font-mono text-slate-500">
              Last {(snapshot?.recentReceipts ?? []).filter((r) => r.status === 'completed').length} completed
            </span>
          </div>

          {histogramBins.length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">
              Waiting for completed task receipts to build histogram.
            </p>
          ) : (
            <div className="space-y-2">
              {histogramBins.map((bin) => {
                const barPct = Math.max(
                  bin.count > 0 ? 4 : 0,
                  Math.round((bin.count / maxBinCount) * 100)
                );
                return (
                  <div
                    key={bin.label}
                    className="grid grid-cols-[88px_1fr_64px] items-center gap-3 text-xs font-mono tabular-nums"
                  >
                    <span className="text-slate-600 whitespace-nowrap">{bin.label}</span>
                    <svg
                      viewBox="0 0 100 10"
                      preserveAspectRatio="none"
                      className="w-full h-3.5 rounded overflow-hidden bg-slate-100"
                      aria-label={`${bin.label}: ${bin.count} tasks`}
                    >
                      <rect x="0" y="0" width={barPct} height="10" rx="2" fill="#2563eb" />
                    </svg>
                    <span className="text-right text-slate-700 whitespace-nowrap">
                      {bin.count} ({bin.pct}%)
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-sm font-semibold text-slate-900">
              MicroFederation Topology
            </h2>
            <span className="text-xs font-mono text-slate-500">
              {enabledNodes.filter((n) => n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded').length} admitted / {enabledNodes.length} enabled
            </span>
          </div>

          <svg
            viewBox="0 0 460 210"
            role="img"
            aria-label="Swarm coordinator connected to federated inference nodes"
            className="w-full h-52 bg-slate-50 border border-slate-200 rounded-lg"
          >
            {/* Coordinator Hub */}
            <rect x="16" y="75" width="128" height="60" rx="8" fill="#0f172a" />
            <text x="80" y="101" textAnchor="middle" fill="#ffffff" fontSize="11" fontWeight="600">
              Swarm Coordinator
            </text>
            <text x="80" y="118" textAnchor="middle" fill="#94a3b8" fontSize="9.5">
              WAL + Merkle Engine
            </text>

            {enabledNodes.slice(0, 5).map((node, idx, arr) => {
              const spacing = arr.length <= 1 ? 0 : 164 / (arr.length - 1);
              const cy = arr.length <= 1 ? 105 : 23 + idx * spacing;
              const isAdmitted =
                node.admissionStatus === 'admitted' || node.admissionStatus === 'degraded';
              const strokeColor = isAdmitted ? '#059669' : '#cbd5e1';
              return (
                <g key={node.id}>
                  <path
                    d={`M 144 105 C 195 105, 195 ${cy}, 244 ${cy}`}
                    fill="none"
                    stroke={strokeColor}
                    strokeWidth={isAdmitted ? '2' : '1.25'}
                    strokeDasharray={isAdmitted ? undefined : '4 4'}
                  />
                  <rect
                    x="244"
                    y={cy - 16}
                    width="200"
                    height="32"
                    rx="6"
                    fill="#ffffff"
                    stroke={strokeColor}
                    strokeWidth="1.5"
                  />
                  <text x="256" y={cy - 1} fill="#0f172a" fontSize="10" fontWeight="600">
                    {node.model.length > 22 ? `${node.model.slice(0, 22)}…` : node.model}
                  </text>
                  <text x="256" y={cy + 11} fill="#64748b" fontSize="8.5">
                    {node.provider} · {node.operationalSlots}/{node.configuredWorkers} slots · {node.admissionStatus}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Zero-Trust Merkle Proof Verifier */}
      <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-slate-700" />
            <h2 className="font-display text-sm font-semibold text-slate-900">
              Zero-Trust Merkle Inclusion Proof Verifier
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="merkle-task-select" className="text-xs text-slate-500">
              Task leaf:
            </label>
            <select
              id="merkle-task-select"
              value={selectedProofTask}
              onChange={(e) => setSelectedProofTask(e.target.value)}
              className="px-2.5 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-md text-slate-800"
            >
              <option value="">Latest receipt</option>
              {(merkleTree?.orderedTaskIds ?? []).slice(-30).reverse().map((id) => (
                <option key={id} value={id}>
                  {id}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void handleVerifyProof()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 whitespace-nowrap"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Verify Proof</span>
            </button>
          </div>
        </div>

        <textarea
          value={proofJsonInput}
          onChange={(e) => setProofJsonInput(e.target.value)}
          rows={6}
          spellCheck={false}
          placeholder="Paste a Merkle inclusion proof JSON to independently verify inclusion against the audit root…"
          className="w-full p-3 text-[11px] font-mono bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
        />

        {proofVerifyResult && (
          <div
            className={`px-4 py-2.5 rounded-lg border text-xs font-mono flex items-center gap-2 ${
              proofVerifyResult.valid
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                : 'bg-red-50 border-red-200 text-red-900'
            }`}
          >
            {proofVerifyResult.valid ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
            ) : (
              <XCircle className="w-4 h-4 text-red-700 shrink-0" />
            )}
            <span className="truncate">
              {proofVerifyResult.valid ? 'VALID INCLUSION PROOF' : 'INVALID PROOF — ROOT MISMATCH'} · computed={proofVerifyResult.computedRoot.slice(0, 16)}… · expected={proofVerifyResult.expectedRoot.slice(0, 16)}…
            </span>
          </div>
        )}

        {proofError && (
          <div className="px-4 py-2.5 rounded-lg border border-red-200 bg-red-50 text-xs text-red-800">
            {proofError}
          </div>
        )}
      </div>

      {/* Cross-Run A/B Benchmark Comparator */}
      <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <GitCompare className="w-4 h-4 text-slate-700" />
            <h2 className="font-display text-sm font-semibold text-slate-900">
              Cross-Run A/B Benchmark Comparator
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Baseline run"
              value={baselineId}
              onChange={(e) => setBaselineId(e.target.value)}
              className="px-2.5 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-md"
            >
              {runs.map((r) => (
                <option key={r.runId} value={r.runId}>
                  Baseline: {r.runId}
                </option>
              ))}
            </select>
            <select
              aria-label="Candidate run"
              value={candidateId}
              onChange={(e) => setCandidateId(e.target.value)}
              className="px-2.5 py-1.5 text-xs font-mono bg-slate-50 border border-slate-200 rounded-md"
            >
              {runs.map((r) => (
                <option key={r.runId} value={r.runId}>
                  Candidate: {r.runId}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void handleCompareRuns()}
              disabled={comparing || !baselineId || !candidateId}
              className="px-3 py-1.5 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:opacity-50 whitespace-nowrap"
            >
              {comparing ? 'Comparing…' : 'Compare Runs'}
            </button>
          </div>
        </div>

        {comparison && (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th className="py-2 px-3 font-sans font-medium">Metric</th>
                  <th className="py-2 px-3 text-right">Baseline ({comparison.baseline.runId})</th>
                  <th className="py-2 px-3 text-right">Candidate ({comparison.candidate.runId})</th>
                  <th className="py-2 px-3 text-right">Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                <tr>
                  <td className="py-2 px-3 font-sans text-slate-700">Completed / DLQ</td>
                  <td className="py-2 px-3 text-right">{comparison.baseline.completed} / {comparison.baseline.dlq}</td>
                  <td className="py-2 px-3 text-right">{comparison.candidate.completed} / {comparison.candidate.dlq}</td>
                  <td className="py-2 px-3 text-right">{comparison.deltas.dlqRateDeltaPts > 0 ? `+${comparison.deltas.dlqRateDeltaPts}` : comparison.deltas.dlqRateDeltaPts} pts DLQ</td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-sans text-slate-700">Throughput (tasks/sec)</td>
                  <td className="py-2 px-3 text-right">{comparison.baseline.tasksPerSec}</td>
                  <td className="py-2 px-3 text-right">{comparison.candidate.tasksPerSec}</td>
                  <td className="py-2 px-3 text-right">
                    {comparison.deltas.throughputRatio !== null ? `${comparison.deltas.throughputRatio}x` : '—'}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-sans text-slate-700">p50 Latency</td>
                  <td className="py-2 px-3 text-right">{comparison.baseline.p50LatencyMs} ms</td>
                  <td className="py-2 px-3 text-right">{comparison.candidate.p50LatencyMs} ms</td>
                  <td className="py-2 px-3 text-right">
                    {comparison.deltas.p50DeltaPct !== null ? `${comparison.deltas.p50DeltaPct}%` : '—'}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 px-3 font-sans text-slate-700">p95 Latency</td>
                  <td className="py-2 px-3 text-right">{comparison.baseline.p95LatencyMs} ms</td>
                  <td className="py-2 px-3 text-right">{comparison.candidate.p95LatencyMs} ms</td>
                  <td className="py-2 px-3 text-right">
                    {comparison.deltas.p95DeltaPct !== null ? `${comparison.deltas.p95DeltaPct}%` : '—'}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
