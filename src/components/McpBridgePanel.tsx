import { useEffect, useState } from 'react';
import { CheckCircle2, Play, RefreshCw, Terminal, XCircle } from 'lucide-react';
import type {
  McpBridgeStatusSnapshot,
  McpSelfTestReport,
  RunSummarySnapshot,
} from '../types/swarm';

interface McpBridgePanelProps {
  snapshot: RunSummarySnapshot | null;
  onRefreshState: () => Promise<void>;
}

const DEFAULT_ARGS_BY_TOOL: Record<string, string> = {
  swarm_status: '{}',
  swarm_list_receipts: '{\n  "status": "all",\n  "page": 1,\n  "pageSize": 10\n}',
  swarm_inspect_dlq: '{}',
  swarm_get_manifest: '{}',
  swarm_launch_slice:
    '{\n  "name": "MCP Triggered Slice",\n  "totalTasks": 6,\n  "batchSize": 3,\n  "requestedWorkers": 6,\n  "maxRetries": 2\n}',
  swarm_pause: '{}',
  swarm_resume: '{}',
  swarm_replay_dlq: '{}',
};

export function McpBridgePanel({ snapshot, onRefreshState }: McpBridgePanelProps) {
  const [bridge, setBridge] = useState<McpBridgeStatusSnapshot | null>(null);
  const [selfTestReport, setSelfTestReport] = useState<McpSelfTestReport | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(false);
  const [runningSelfTest, setRunningSelfTest] = useState(false);

  const [selectedTool, setSelectedTool] = useState('swarm_status');
  const [argsJson, setArgsJson] = useState(DEFAULT_ARGS_BY_TOOL.swarm_status);
  const [invokingTool, setInvokingTool] = useState(false);
  const [rpcExchange, setRpcExchange] = useState<{
    request: unknown;
    response: unknown;
    durationMs: number;
  } | null>(null);
  const [toolError, setToolError] = useState<string | null>(null);

  const loadBridgeStatus = async () => {
    setLoadingStatus(true);
    try {
      const resp = await fetch('/api/mcp/status');
      if (resp.ok) {
        const json = (await resp.json()) as { bridge: McpBridgeStatusSnapshot };
        setBridge(json.bridge);
      }
    } finally {
      setLoadingStatus(false);
    }
  };

  useEffect(() => {
    void loadBridgeStatus();
  }, [snapshot?.meta.runId, snapshot?.meta.status]);

  const handleSelfTest = async () => {
    setRunningSelfTest(true);
    setToolError(null);
    try {
      const resp = await fetch('/api/mcp/self-test', { method: 'POST' });
      const json = (await resp.json()) as {
        report?: McpSelfTestReport;
        bridge?: McpBridgeStatusSnapshot;
        error?: string;
      };
      if (!resp.ok) throw new Error(json.error ?? 'MCP self-test failed.');
      if (json.report) setSelfTestReport(json.report);
      if (json.bridge) setBridge(json.bridge);
    } catch (err) {
      setToolError(err instanceof Error ? err.message : 'MCP self-test failed.');
    } finally {
      setRunningSelfTest(false);
    }
  };

  const handleInvokeTool = async () => {
    setToolError(null);
    let parsedArgs: Record<string, unknown>;
    try {
      parsedArgs = JSON.parse(argsJson || '{}') as Record<string, unknown>;
    } catch {
      setToolError('Arguments must be valid JSON.');
      return;
    }

    const rpcReq = {
      jsonrpc: '2.0' as const,
      id: `ui-${Date.now()}`,
      method: 'tools/call',
      params: {
        name: selectedTool,
        arguments: parsedArgs,
      },
    };

    setInvokingTool(true);
    const t0 = performance.now();
    try {
      const resp = await fetch('/api/mcp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(rpcReq),
      });
      const rpcResp = (await resp.json()) as unknown;
      const durationMs = Math.max(1, Math.round(performance.now() - t0));
      setRpcExchange({ request: rpcReq, response: rpcResp, durationMs });
      await loadBridgeStatus();
      if (
        selectedTool === 'swarm_launch_slice' ||
        selectedTool === 'swarm_pause' ||
        selectedTool === 'swarm_resume' ||
        selectedTool === 'swarm_replay_dlq'
      ) {
        await onRefreshState();
      }
    } catch (err) {
      setToolError(err instanceof Error ? err.message : 'Failed to invoke MCP endpoint.');
    } finally {
      setInvokingTool(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* MCP Bridge Overview & Self-Test */}
      <section className="bg-white border border-slate-200 rounded-xl p-6">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-slate-200">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-900">
              HeavenzFire Swarm MCP Bridge
            </h2>
            <p className="text-xs text-slate-600 mt-1 max-w-2xl">
              Model Context Protocol (JSON-RPC 2.0) bridge exposing bounded slice execution, status, pause/resume, receipt listing, DLQ inspection/replay, and Run Manifest retrieval using server-side keys only.
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600 font-mono tabular-nums">
              <span>
                Server: <strong className="text-slate-900">{bridge?.serverName ?? 'heavenzfire-swarm-mcp'}</strong>
              </span>
              <span className="text-slate-300" aria-hidden="true">·</span>
              <span>
                Protocol: <strong className="text-slate-900">{bridge?.protocolVersion ?? '2024-11-05'}</strong>
              </span>
              <span className="text-slate-300" aria-hidden="true">·</span>
              <span>
                Health:{' '}
                <strong className={bridge?.health === 'degraded' ? 'text-amber-700' : 'text-emerald-700'}>
                  {bridge?.health ?? 'healthy'}
                </strong>
              </span>
              <span className="text-slate-300" aria-hidden="true">·</span>
              <span>
                Secrets: <strong className="text-slate-900">Server Env Only (Zero Browser Exposure)</strong>
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => void loadBridgeStatus()}
              disabled={loadingStatus}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingStatus ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => void handleSelfTest()}
              disabled={runningSelfTest}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 whitespace-nowrap"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{runningSelfTest ? 'Running MCP Self-Test…' : 'Run Measured Self-Test'}</span>
            </button>
          </div>
        </div>

        {/* Transports & Last Call Status */}
        <div className="mt-5 grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div>
            <h3 className="text-xs font-semibold text-slate-900 mb-2">Active MCP Transports</h3>
            <dl className="space-y-2 text-xs border border-slate-200 rounded-lg p-3.5 bg-slate-50/50">
              {(bridge?.transports ?? []).map((t) => (
                <div key={t.kind} className="flex items-center justify-between gap-4">
                  <dt className="text-slate-600 font-medium">{t.kind}</dt>
                  <dd className="font-mono text-slate-900 truncate">{t.endpoint}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div>
            <h3 className="text-xs font-semibold text-slate-900 mb-2">Last Bridge Invocation</h3>
            <div className="border border-slate-200 rounded-lg p-3.5 bg-slate-50/50 text-xs">
              {bridge?.lastCall ? (
                <div className="space-y-1">
                  <div className="flex items-center justify-between font-mono">
                    <span className="font-semibold text-slate-900">
                      {bridge.lastCall.method}
                      {bridge.lastCall.toolName ? ` · ${bridge.lastCall.toolName}` : ''}
                    </span>
                    <span className={bridge.lastCall.ok ? 'text-emerald-700' : 'text-red-700'}>
                      {bridge.lastCall.ok ? 'OK' : 'ERR'} · {bridge.lastCall.durationMs} ms
                    </span>
                  </div>
                  <p className="text-slate-600">{bridge.lastCall.summary}</p>
                </div>
              ) : (
                <p className="text-slate-500">
                  No MCP JSON-RPC calls recorded yet. Run the measured self-test or invoke a tool below.
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Measured Self-Test Report */}
        {selfTestReport && (
          <div className="mt-6 pt-5 border-t border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span
                className={`inline-flex items-center gap-1.5 font-semibold ${
                  selfTestReport.allPassed ? 'text-emerald-700' : 'text-red-700'
                }`}
              >
                {selfTestReport.allPassed ? (
                  <CheckCircle2 className="w-4 h-4" />
                ) : (
                  <XCircle className="w-4 h-4" />
                )}
                {selfTestReport.allPassed
                  ? `All ${selfTestReport.steps.length} MCP round-trip checks passed (0 external spend)`
                  : 'One or more MCP self-test steps failed'}
              </span>
              <span className="font-mono tabular-nums text-slate-500">
                Total {selfTestReport.totalDurationMs} ms · {new Date(selfTestReport.ranAt).toLocaleTimeString()}
              </span>
            </div>

            <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
              {selfTestReport.steps.map((st) => (
                <div key={st.step} className="px-4 py-3 flex items-start justify-between gap-4 text-xs bg-white">
                  <div className="flex items-start gap-2.5">
                    {st.passed ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                    ) : (
                      <XCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                    )}
                    <div>
                      <div className="font-semibold text-slate-900">{st.step}</div>
                      <p className="text-slate-600 mt-0.5">{st.detail}</p>
                    </div>
                  </div>
                  <span className="font-mono tabular-nums text-slate-500 whitespace-nowrap">
                    {st.durationMs} ms
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Registered Tools + Interactive JSON-RPC Console */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <section className="xl:col-span-6 bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
            <h3 className="font-display text-sm font-semibold text-slate-900">
              Registered MCP Tools ({bridge?.tools.length ?? 0})
            </h3>
            <span className="text-xs font-mono text-slate-500">JSON-RPC tools/list</span>
          </div>

          <div className="divide-y divide-slate-200">
            {(bridge?.tools ?? []).map((tool) => {
              const propNames = Object.keys(
                ((tool.inputSchema as { properties?: Record<string, unknown> }).properties ?? {})
              );
              return (
                <div key={tool.name} className="p-4 flex items-start justify-between gap-4 hover:bg-slate-50">
                  <div className="min-w-0">
                    <div className="font-mono text-xs font-semibold text-slate-900">{tool.name}</div>
                    <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">{tool.description}</p>
                    <div className="text-[11px] font-mono text-slate-500 mt-1">
                      Params: {propNames.length > 0 ? propNames.join(', ') : 'none'}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedTool(tool.name);
                      setArgsJson(DEFAULT_ARGS_BY_TOOL[tool.name] ?? '{}');
                    }}
                    className="px-2.5 py-1 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 rounded-md whitespace-nowrap shrink-0"
                  >
                    Select
                  </button>
                </div>
              );
            })}
          </div>
        </section>

        <section className="xl:col-span-6 bg-white border border-slate-200 rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200">
            <div>
              <h3 className="font-display text-sm font-semibold text-slate-900">
                Interactive MCP Tool Console
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Dispatch a live JSON-RPC 2.0 <code className="font-mono">tools/call</code> request against <code className="font-mono">/api/mcp</code>.
              </p>
            </div>
            <Terminal className="w-4 h-4 text-slate-400" />
          </div>

          {toolError && (
            <div role="alert" className="px-3 py-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg">
              {toolError}
            </div>
          )}

          <div>
            <label htmlFor="mcp-tool-select" className="block text-xs font-medium text-slate-700 mb-1">
              MCP Tool Name
            </label>
            <select
              id="mcp-tool-select"
              value={selectedTool}
              onChange={(e) => {
                setSelectedTool(e.target.value);
                setArgsJson(DEFAULT_ARGS_BY_TOOL[e.target.value] ?? '{}');
              }}
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              {(bridge?.tools ?? []).map((t) => (
                <option key={t.name} value={t.name}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="mcp-tool-args" className="block text-xs font-medium text-slate-700 mb-1">
              Arguments (JSON)
            </label>
            <textarea
              id="mcp-tool-args"
              rows={4}
              value={argsJson}
              onChange={(e) => setArgsJson(e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-slate-200 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <button
            type="button"
            onClick={() => void handleInvokeTool()}
            disabled={invokingTool}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 text-xs font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-50 whitespace-nowrap"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{invokingTool ? 'Invoking MCP Tool…' : `Invoke ${selectedTool}`}</span>
          </button>

          {rpcExchange && (
            <div className="space-y-2 pt-2 border-t border-slate-200">
              <div className="flex items-center justify-between text-xs text-slate-600 font-mono">
                <span>JSON-RPC Response</span>
                <span>{rpcExchange.durationMs} ms</span>
              </div>
              <pre className="p-3 rounded-lg border border-slate-200 bg-slate-50 font-mono text-[11px] text-slate-800 overflow-x-auto max-h-72 overflow-y-auto">
                {JSON.stringify(rpcExchange.response, null, 2)}
              </pre>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
