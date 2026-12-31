import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, Search, ShieldCheck } from 'lucide-react';
import type {
  ManifestPageResponse,
  RunSummarySnapshot,
  TaskReceipt,
  VerifyAllReceiptsResult,
} from '../types/swarm';

interface ManifestPanelProps {
  snapshot: RunSummarySnapshot | null;
  onInspectReceipt: (receipt: TaskReceipt) => void;
}

const STATUS_TABS = [
  { id: 'all', label: 'All Tasks' },
  { id: 'completed', label: 'Completed' },
  { id: 'running', label: 'Running' },
  { id: 'queued', label: 'Queued' },
  { id: 'dlq', label: 'Dead-Letter Queue' },
] as const;

const TYPE_FILTER_CHIPS = [
  { id: 'all', label: 'All Types' },
  { id: 'code_review', label: 'Code Review' },
  { id: 'test_generation', label: 'Test Gen' },
  { id: 'research_synthesis', label: 'Research' },
  { id: 'tpms_lab_analysis', label: 'TPMS Lab' },
  { id: 'legacy_verdict', label: 'Legacy' },
] as const;

export function ManifestPanel({ snapshot, onInspectReceipt }: ManifestPanelProps) {
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [taskTypeFilter, setTaskTypeFilter] = useState<string>('all');
  const [search, setSearch] = useState<string>('');
  const [page, setPage] = useState<number>(1);
  const [data, setData] = useState<ManifestPageResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [verifyAllResult, setVerifyAllResult] = useState<VerifyAllReceiptsResult | null>(null);
  const [verifyingAll, setVerifyingAll] = useState<boolean>(false);

  const runId = snapshot?.meta.runId ?? '';

  useEffect(() => {
    setPage(1);
    setVerifyAllResult(null);
  }, [runId, statusFilter, taskTypeFilter, search]);

  useEffect(() => {
    if (!runId) {
      setData(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    const params = new URLSearchParams({
      status: statusFilter,
      taskType: taskTypeFilter,
      search,
      page: String(page),
      pageSize: '25',
    });

    fetch(`/api/runs/${encodeURIComponent(runId)}/tasks?${params.toString()}`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error('Failed to load manifest'))))
      .then((json: ManifestPageResponse) => {
        if (!cancelled) setData(json);
      })
      .catch(() => {
        if (!cancelled) setData(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [runId, statusFilter, taskTypeFilter, search, page, snapshot?.counts.completed, snapshot?.counts.dlq]);

  const handleVerifyAll = async () => {
    if (!runId) return;
    setVerifyingAll(true);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}/verify-all`, {
        method: 'POST',
      });
      if (resp.ok) {
        const json = (await resp.json()) as VerifyAllReceiptsResult;
        setVerifyAllResult(json);
      }
    } finally {
      setVerifyingAll(false);
    }
  };

  if (!runId) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-10 text-center">
        <h2 className="font-display text-base font-semibold text-slate-900">
          No Task Manifest Loaded
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Launch a swarm benchmark from Swarm Control to generate a logical task manifest and inspect signed receipts.
        </p>
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil((data?.totalFiltered ?? 0) / 25));

  return (
    <div className="space-y-4">
      <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-100 rounded-lg">
            {STATUS_TABS.map((tab) => {
              const active = statusFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setStatusFilter(tab.id)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-white text-slate-900 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="relative w-full lg:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <label htmlFor="manifest-search" className="sr-only">
              Search task ID, batch, prompt, or model
            </label>
            <input
              id="manifest-search"
              type="search"
              placeholder="Search task ID, batch, type, or output…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100">
          <span className="text-[11px] font-medium text-slate-500 mr-1">Type:</span>
          {TYPE_FILTER_CHIPS.map((chip) => {
            const active = taskTypeFilter === chip.id;
            return (
              <button
                key={chip.id}
                type="button"
                onClick={() => setTaskTypeFilter(chip.id)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                {chip.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-6 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-3">
            <span className="font-medium text-slate-700">
              Manifest Run <span className="font-mono text-slate-900">{runId}</span>
            </span>
            <span className="font-mono tabular-nums text-slate-500">
              {data ? `${data.totalFiltered.toLocaleString()} matching tasks` : 'Loading…'}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleVerifyAll()}
              disabled={verifyingAll}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 whitespace-nowrap"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>{verifyingAll ? 'Verifying All…' : 'Verify All Receipts'}</span>
            </button>
            <a
              href={`/api/runs/${encodeURIComponent(runId)}/manifest?download=1`}
              download={`${runId}-manifest.json`}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Manifest JSON</span>
            </a>
          </div>
        </div>

        {verifyAllResult && (
          <div
            className={`px-6 py-2.5 border-b text-xs font-mono ${
              verifyAllResult.allValid
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-red-50 border-red-200 text-red-800'
            }`}
          >
            SHA-256 Audit Sweep: {verifyAllResult.verifiedReceipts} / {verifyAllResult.totalReceipts} receipts verified cleanly
            {verifyAllResult.failedReceipts > 0
              ? ` · Invalid tasks: ${verifyAllResult.invalidTaskIds.join(', ')}`
              : ' · Zero hash mismatches'}
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">Task ID</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">Batch</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">Type</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">State</th>
                <th className="py-2.5 px-3 font-medium">Prompt / Artifact Summary</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">Validator</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">Latency</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {loading && !data ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500">
                    Loading task manifest page…
                  </td>
                </tr>
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500">
                    No tasks match the current filter.
                  </td>
                </tr>
              ) : (
                data.items.map(({ spec, status, receipt }) => {
                  const effectiveType = receipt?.taskType ?? spec.taskType ?? 'legacy_verdict';
                  const typeLabel =
                    TYPE_FILTER_CHIPS.find((c) => c.id === effectiveType)?.label ?? effectiveType;
                  return (
                    <tr key={spec.taskId} className="hover:bg-slate-50">
                      <td className="py-2.5 px-3 font-mono font-medium text-slate-900 whitespace-nowrap">
                        {spec.taskId}
                        {spec.priorityLane && (
                          <span className="ml-1.5 text-[10px] font-semibold text-blue-700">P1</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-500 whitespace-nowrap">
                        {receipt?.batchId ?? spec.batchId ?? 'batch-0001'}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-700 whitespace-nowrap">
                        {typeLabel}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap font-medium">
                        {status === 'completed' && <span className="text-emerald-700">Completed</span>}
                        {status === 'running' && <span className="text-blue-700">Executing</span>}
                        {status === 'queued' && <span className="text-slate-500">Queued</span>}
                        {status === 'dlq' && (
                          <span className="text-red-700">
                            DLQ{receipt?.reasonCode ? ` · ${receipt.reasonCode}` : ''}
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 max-w-[260px]">
                        <div className="truncate text-slate-700">
                          {spec.typedInput?.title ?? spec.prompt}
                        </div>
                        {receipt?.output && (
                          <div className="truncate text-[11px] text-slate-500 mt-0.5">
                            {receipt.artifactBytes ? `${receipt.artifactBytes} B · ` : ''}
                            {receipt.output.replace(/\s+/g, ' ').slice(0, 120)}
                          </div>
                        )}
                        {receipt?.errorMessage && (
                          <div className="truncate text-[11px] text-red-600 mt-0.5">
                            Error ({receipt.attempts} attempts): {receipt.errorMessage}
                          </div>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono tabular-nums text-right whitespace-nowrap">
                        {receipt?.validatorResult ? (
                          <span
                            className={
                              receipt.validatorResult.passed ? 'text-emerald-700 font-semibold' : 'text-red-700 font-semibold'
                            }
                          >
                            {receipt.validatorResult.passed ? 'PASS' : 'FAIL'} ({receipt.validatorResult.score}%)
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono tabular-nums text-right text-slate-700 whitespace-nowrap">
                        {receipt ? `${receipt.latencyMs} ms` : '—'}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {receipt ? (
                          <button
                            type="button"
                            onClick={() => onInspectReceipt(receipt)}
                            className="text-blue-600 hover:text-blue-800 font-medium"
                          >
                            Inspect
                          </button>
                        ) : (
                          <span className="text-slate-400">Pending</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Bar */}
        <div className="px-6 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span className="font-mono tabular-nums">
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              aria-label="Previous page"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-white border border-slate-200 rounded-md hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>Prev</span>
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              aria-label="Next page"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-white border border-slate-200 rounded-md hover:bg-slate-50 disabled:opacity-40"
            >
              <span>Next</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
