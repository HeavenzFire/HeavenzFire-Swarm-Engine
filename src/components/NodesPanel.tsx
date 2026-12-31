import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Plus, RefreshCw, Shield, Trash2, XCircle } from 'lucide-react';
import { formatCompactDuration } from '../engine/quotaCore';
import type { InferenceNodeState, ProviderKind, RunSummarySnapshot } from '../types/swarm';

interface NodesPanelProps {
  nodes: InferenceNodeState[];
  snapshot: RunSummarySnapshot | null;
  geminiConfigured: boolean;
  probingNodeId: string | null;
  busyAction: boolean;
  onProbeNode: (nodeId: string) => Promise<void>;
  onProbeAll: () => Promise<void>;
  onToggleNode: (nodeId: string, enabled: boolean) => Promise<void>;
  onUpdateWorkers: (nodeId: string, configuredWorkers: number) => Promise<void>;
  onAddNode: (input: {
    name: string;
    provider: ProviderKind;
    endpoint: string;
    model: string;
    configuredWorkers: number;
  }) => Promise<void>;
  onRemoveNode: (nodeId: string) => Promise<void>;
}

export function NodesPanel({
  nodes,
  snapshot,
  geminiConfigured,
  probingNodeId,
  busyAction,
  onProbeNode,
  onProbeAll,
  onToggleNode,
  onUpdateWorkers,
  onAddNode,
  onRemoveNode,
}: NodesPanelProps) {
  const [name, setName] = useState('');
  const [provider, setProvider] = useState<ProviderKind>('ollama');
  const [endpoint, setEndpoint] = useState('http://192.168.1.50:11434');
  const [model, setModel] = useState('llama3.2:3b');
  const [workers, setWorkers] = useState(4);
  const [formError, setFormError] = useState<string | null>(null);

  const configuredTotal = nodes
    .filter((n) => n.enabled)
    .reduce((acc, n) => acc + n.configuredWorkers, 0);
  const operationalTotal = nodes
    .filter((n) => n.enabled && (n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded'))
    .reduce((acc, n) => acc + n.operationalSlots, 0);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!name.trim() || !model.trim()) {
      setFormError('Node name and model ID are required.');
      return;
    }
    try {
      await onAddNode({
        name: name.trim(),
        provider,
        endpoint: endpoint.trim(),
        model: model.trim(),
        configuredWorkers: workers,
      });
      setName('');
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register node.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Admission Summary Banner */}
      <section className="bg-white border border-slate-200 rounded-xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="font-display text-base font-semibold text-slate-900">
            MicroFederation Inference Admission
          </h2>
          <p className="text-xs text-slate-600 mt-1 max-w-2xl">
            Configured workers do not count as operational capacity until an admission probe verifies endpoint reachability, loaded model availability, and concurrent slot execution.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600 font-mono tabular-nums">
            <span>
              Admitted Slots: <strong className="text-slate-900">{operationalTotal}</strong>
            </span>
            <span className="text-slate-300" aria-hidden="true">·</span>
            <span>
              Configured Workers: <strong className="text-slate-900">{configuredTotal}</strong>
            </span>
            <span className="text-slate-300" aria-hidden="true">·</span>
            <span>
              Server Gemini Key:{' '}
              <strong className={geminiConfigured ? 'text-emerald-700' : 'text-red-700'}>
                {geminiConfigured ? 'Present' : 'Not Configured'}
              </strong>
            </span>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void onProbeAll()}
          disabled={busyAction}
          className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 whitespace-nowrap shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busyAction ? 'animate-spin' : ''}`} />
          <span>Run Full Admission Sweep</span>
        </button>
      </section>

      {/* Quota Guard, RPM Pacer & Zero-DLQ Circuit Breaker */}
      <section className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-blue-600 shrink-0" />
            <h3 className="font-display text-sm font-semibold text-slate-900">
              Quota Guard, RPM Pacer &amp; Elastic Failover
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-mono tabular-nums text-slate-600">
            <span>
              RPM Pacer Waits:{' '}
              <strong className="text-slate-900">
                {snapshot?.backpressure.rpmPacerWaitsTotal ?? 0}
              </strong>
            </span>
            <span className="text-slate-300" aria-hidden="true">·</span>
            <span>
              Failovers:{' '}
              <strong className="text-slate-900">
                {snapshot?.backpressure.quotaFailoversTotal ?? 0}
              </strong>
            </span>
          </div>
        </div>

        {snapshot?.backpressure.quotaPark && (
          <div className="px-4 py-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="flex items-start gap-2">
              <Clock className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <div className="font-semibold">
                  Zero-DLQ Quota Park Active ·{' '}
                  {snapshot.backpressure.quotaPark.queuedPreservedCount.toLocaleString()} tasks safely queued
                </div>
                <p className="text-[11px] text-amber-800 mt-0.5">
                  Daily quota exhausted on active cloud pools. Workers parked cleanly instead of throwing queued work into DLQ. Auto-resumes on reset or as soon as a LAN / OpenAI-compatible node passes admission.
                </p>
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
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
          {(snapshot?.backpressure.quotaNodes ?? []).map((q) => {
            const nodeName = nodes.find((n) => n.id === q.nodeId)?.model ?? q.nodeId;
            return (
              <div
                key={q.nodeId}
                className={`border rounded-lg p-3 text-xs ${
                  q.state === 'rpd_exhausted'
                    ? 'border-red-200 bg-red-50/40'
                    : q.state === 'rpm_cooldown'
                      ? 'border-amber-200 bg-amber-50/40'
                      : 'border-slate-200 bg-slate-50/50'
                }`}
              >
                <div className="font-mono font-semibold text-slate-900 truncate" title={q.nodeId}>
                  {nodeName}
                </div>
                <div className="mt-1 font-mono tabular-nums text-[11px]">
                  {q.state === 'rpd_exhausted' ? (
                    <span className="text-red-700 font-semibold">
                      RPD Cap{q.limitPerDay ? ` (${q.limitPerDay}/d)` : ''} · {formatCompactDuration(q.remainingMs)}
                    </span>
                  ) : q.state === 'rpm_cooldown' ? (
                    <span className="text-amber-700 font-semibold">
                      Cooldown · {formatCompactDuration(q.remainingMs)}
                    </span>
                  ) : (
                    <span className="text-emerald-700 font-medium">
                      {q.rpmLimit > 0
                        ? `RPM ${q.usedInWindow}/${q.rpmLimit} (${q.headroomPct}% free)`
                        : 'Uncapped (LAN / External)'}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        <p className="text-[11px] text-slate-500">
          To execute past Gemini Free Tier daily caps immediately with real inference, attach a local Ollama or llama.cpp server below, or register an OpenAI-compatible endpoint (server-side <span className="font-mono">OPENAI_COMPAT_API_KEY</span> env var, zero secrets in browser).
        </p>
      </section>

      {/* Nodes Table */}
      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h3 className="font-display text-sm font-semibold text-slate-900">
            Configured Federation Endpoints
          </h3>
          <span className="text-xs font-mono text-slate-500">{nodes.length} nodes registered</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="py-3 px-4 font-medium">Node / Provider</th>
                <th className="py-3 px-4 font-medium">Endpoint &amp; Model</th>
                <th className="py-3 px-4 font-medium">Admission Status</th>
                <th className="py-3 px-4 font-medium text-right">Operational / Configured</th>
                <th className="py-3 px-4 font-medium text-right">Latency</th>
                <th className="py-3 px-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {nodes.map((node) => {
                const isProbing = probingNodeId === node.id || node.admissionStatus === 'probing';
                return (
                  <tr key={node.id} className={!node.enabled ? 'bg-slate-50/70 opacity-70' : 'hover:bg-slate-50'}>
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-medium text-slate-900">{node.name}</div>
                      <div className="text-[11px] font-mono text-slate-500 mt-0.5">
                        {node.provider} · {node.completedCount} ok / {node.failedCount} err
                      </div>
                    </td>
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-mono text-slate-700">{node.endpoint}</div>
                      <div className="font-mono text-[11px] text-slate-500 mt-0.5">{node.model}</div>
                    </td>
                    <td className="py-3.5 px-4 align-top max-w-xs">
                      <div className="flex items-center gap-1.5 font-medium">
                        {node.admissionStatus === 'admitted' && (
                          <span className="inline-flex items-center gap-1 text-emerald-700">
                            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                            Admitted
                          </span>
                        )}
                        {node.admissionStatus === 'degraded' && (
                          <span className="inline-flex items-center gap-1 text-amber-700">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                            Degraded
                          </span>
                        )}
                        {node.admissionStatus === 'offline' && (
                          <span className="inline-flex items-center gap-1 text-red-700">
                            <XCircle className="w-3.5 h-3.5 shrink-0" />
                            Offline
                          </span>
                        )}
                        {(node.admissionStatus === 'unverified' || node.admissionStatus === 'probing') && (
                          <span className="text-slate-600">
                            {isProbing ? 'Probing…' : 'Unverified'}
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">
                        {node.admissionNote}
                      </p>
                    </td>
                    <td className="py-3.5 px-4 align-top text-right font-mono tabular-nums whitespace-nowrap">
                      <div className="font-semibold text-slate-900">
                        {node.operationalSlots} / {node.configuredWorkers}
                      </div>
                      <div className="mt-1 inline-flex items-center gap-1">
                        <label htmlFor={`workers-${node.id}`} className="sr-only">
                          Configured workers for {node.name}
                        </label>
                        <input
                          id={`workers-${node.id}`}
                          type="number"
                          min={1}
                          max={32}
                          value={node.configuredWorkers}
                          onChange={(e) => {
                            const val = Math.max(1, Math.min(32, Number(e.target.value) || 1));
                            void onUpdateWorkers(node.id, val);
                          }}
                          className="w-14 px-1.5 py-0.5 text-right border border-slate-200 rounded bg-white text-xs"
                        />
                      </div>
                    </td>
                    <td className="py-3.5 px-4 align-top text-right font-mono tabular-nums text-slate-700 whitespace-nowrap">
                      {node.probeLatencyMs !== null ? `${node.probeLatencyMs} ms` : '—'}
                    </td>
                    <td className="py-3.5 px-4 align-top text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void onProbeNode(node.id)}
                          disabled={isProbing || busyAction}
                          className="px-2.5 py-1.5 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 rounded-md disabled:opacity-50"
                        >
                          {isProbing ? 'Probing…' : 'Probe'}
                        </button>
                        <button
                          type="button"
                          onClick={() => void onToggleNode(node.id, !node.enabled)}
                          className="px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-md"
                        >
                          {node.enabled ? 'Disable' : 'Enable'}
                        </button>
                        {!node.id.startsWith('gemini-helium') && (
                          <button
                            type="button"
                            onClick={() => void onRemoveNode(node.id)}
                            aria-label={`Remove node ${node.name}`}
                            className="p-1.5 text-slate-400 hover:text-red-600 rounded-md"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Register LAN / Federated Inference Node */}
      <section className="bg-white border border-slate-200 rounded-xl p-6">
        <h3 className="font-display text-sm font-semibold text-slate-900">
          Add LAN or Federated Inference Node
        </h3>
        <p className="text-xs text-slate-500 mt-0.5">
          Register an Ollama, llama.cpp, OpenAI-compatible LAN node, or additional Gemini model slot.
        </p>

        {formError && (
          <div role="alert" className="mt-3 px-3 py-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg">
            {formError}
          </div>
        )}

        <form onSubmit={(e) => void handleCreate(e)} className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
          <div className="lg:col-span-1">
            <label htmlFor="add-node-name" className="block text-xs font-medium text-slate-700 mb-1">
              Node Label
            </label>
            <input
              id="add-node-name"
              type="text"
              placeholder="LAN Rig 02"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <div className="lg:col-span-1">
            <label htmlFor="add-node-provider" className="block text-xs font-medium text-slate-700 mb-1">
              Provider
            </label>
            <select
              id="add-node-provider"
              value={provider}
              onChange={(e) => {
                const next = e.target.value as ProviderKind;
                setProvider(next);
                if (next === 'gemini') {
                  setEndpoint('https://generativelanguage.googleapis.com');
                  setModel('gemini-3.5-flash-lite');
                } else if (next === 'ollama') {
                  setEndpoint('http://192.168.1.50:11434');
                  setModel('llama3.2:3b');
                } else {
                  setEndpoint('http://192.168.1.51:8080');
                  setModel('qwen2.5-7b-instruct');
                }
              }}
              className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              <option value="ollama">Ollama</option>
              <option value="llamacpp">llama.cpp</option>
              <option value="openai-compat">OpenAI-Compatible</option>
              <option value="gemini">Gemini Interactions API</option>
            </select>
          </div>

          <div className="lg:col-span-2">
            <label htmlFor="add-node-endpoint" className="block text-xs font-medium text-slate-700 mb-1">
              Endpoint URL
            </label>
            <input
              id="add-node-endpoint"
              type="url"
              value={endpoint}
              disabled={provider === 'gemini'}
              onChange={(e) => setEndpoint(e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-900 disabled:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <div className="lg:col-span-1">
            <label htmlFor="add-node-model" className="block text-xs font-medium text-slate-700 mb-1">
              Model ID
            </label>
            <input
              id="add-node-model"
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <div className="lg:col-span-1 flex items-end gap-2">
            <div className="w-20">
              <label htmlFor="add-node-workers" className="block text-xs font-medium text-slate-700 mb-1">
                Workers
              </label>
              <input
                id="add-node-workers"
                type="number"
                min={1}
                max={32}
                value={workers}
                onChange={(e) => setWorkers(Math.max(1, Math.min(32, Number(e.target.value) || 1)))}
                className="w-full px-2.5 py-2 text-xs font-mono tabular-nums bg-white border border-slate-200 rounded-lg"
              />
            </div>
            <button
              type="submit"
              className="flex-1 inline-flex items-center justify-center gap-1.5 px-3.5 py-2 text-xs font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 whitespace-nowrap"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add</span>
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
