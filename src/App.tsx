import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, X } from 'lucide-react';
import { DurabilityPanel } from './components/DurabilityPanel';
import { ManifestPanel } from './components/ManifestPanel';
import { McpBridgePanel } from './components/McpBridgePanel';
import { NodesPanel } from './components/NodesPanel';
import { OverviewPanel } from './components/OverviewPanel';
import { QualityLabPanel } from './components/QualityLabPanel';
import { ReceiptInspectorModal } from './components/ReceiptInspectorModal';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import type {
  DurabilitySuiteReport,
  InferenceNodeState,
  NavSection,
  ProviderKind,
  RunSummarySnapshot,
  SwarmRunMeta,
  TaskReceipt,
} from './types/swarm';

export default function App() {
  const [activeSection, setActiveSection] = useState<NavSection>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [nodes, setNodes] = useState<InferenceNodeState[]>([]);
  const [geminiConfigured, setGeminiConfigured] = useState(true);
  const [runs, setRuns] = useState<SwarmRunMeta[]>([]);
  const [snapshot, setSnapshot] = useState<RunSummarySnapshot | null>(null);
  const [durabilityReport, setDurabilityReport] = useState<DurabilitySuiteReport | null>(null);
  const [inspectedReceipt, setInspectedReceipt] = useState<TaskReceipt | null>(null);

  const [busyAction, setBusyAction] = useState(false);
  const [probingNodeId, setProbingNodeId] = useState<string | null>(null);
  const [runningSuite, setRunningSuite] = useState(false);
  const [synthesizing, setSynthesizing] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadInitialState = useCallback(async () => {
    try {
      const [nodesResp, runsResp] = await Promise.all([
        fetch('/api/nodes'),
        fetch('/api/runs/active'),
      ]);

      if (nodesResp.ok) {
        const nodesData = (await nodesResp.json()) as {
          nodes: InferenceNodeState[];
          geminiConfigured: boolean;
        };
        setNodes(nodesData.nodes);
        setGeminiConfigured(nodesData.geminiConfigured);
      }

      if (runsResp.ok) {
        const runsData = (await runsResp.json()) as {
          snapshot: RunSummarySnapshot | null;
          runs: SwarmRunMeta[];
        };
        setSnapshot(runsData.snapshot);
        setRuns(runsData.runs);
      }
    } catch {
      setErrorMessage('Failed to load swarm engine state from server.');
    }
  }, []);

  useEffect(() => {
    void loadInitialState();

    const evtSource = new EventSource('/api/runs/events');
    evtSource.onmessage = (event) => {
      try {
        const nextSnap = JSON.parse(event.data) as RunSummarySnapshot;
        setSnapshot(nextSnap);
      } catch {
        // Ignore keepalive / malformed chunk
      }
    };

    const nodePoll = setInterval(() => {
      fetch('/api/nodes')
        .then((r) => (r.ok ? r.json() : null))
        .then((d: { nodes: InferenceNodeState[]; geminiConfigured: boolean } | null) => {
          if (d) {
            setNodes(d.nodes);
            setGeminiConfigured(d.geminiConfigured);
          }
        })
        .catch(() => {});
    }, 5000);

    return () => {
      evtSource.close();
      clearInterval(nodePoll);
    };
  }, [loadInitialState]);

  const admittedSlots = nodes
    .filter((n) => n.enabled && (n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded'))
    .reduce((acc, n) => acc + n.operationalSlots, 0);
  const configuredSlots = nodes
    .filter((n) => n.enabled)
    .reduce((acc, n) => acc + n.configuredWorkers, 0);

  const handleProbeAll = async () => {
    setBusyAction(true);
    setErrorMessage(null);
    try {
      const resp = await fetch('/api/nodes/probe-all', { method: 'POST' });
      const data = (await resp.json()) as { nodes?: InferenceNodeState[]; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Probe sweep failed.');
      if (data.nodes) setNodes(data.nodes);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Probe sweep failed.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleProbeNode = async (nodeId: string) => {
    setProbingNodeId(nodeId);
    setErrorMessage(null);
    try {
      const resp = await fetch(`/api/nodes/${encodeURIComponent(nodeId)}/probe`, {
        method: 'POST',
      });
      const data = (await resp.json()) as { node?: InferenceNodeState; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Node probe failed.');
      if (data.node) {
        setNodes((prev) => prev.map((n) => (n.id === nodeId ? data.node! : n)));
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Node probe failed.');
    } finally {
      setProbingNodeId(null);
    }
  };

  const handleToggleNode = async (nodeId: string, enabled: boolean) => {
    const resp = await fetch(`/api/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
    });
    if (resp.ok) {
      const data = (await resp.json()) as { node: InferenceNodeState };
      setNodes((prev) => prev.map((n) => (n.id === nodeId ? data.node : n)));
    }
  };

  const handleUpdateWorkers = async (nodeId: string, configuredWorkers: number) => {
    const resp = await fetch(`/api/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ configuredWorkers }),
    });
    if (resp.ok) {
      const data = (await resp.json()) as { node: InferenceNodeState };
      setNodes((prev) => prev.map((n) => (n.id === nodeId ? data.node : n)));
    }
  };

  const handleAddNode = async (input: {
    name: string;
    provider: ProviderKind;
    endpoint: string;
    model: string;
    configuredWorkers: number;
  }) => {
    const resp = await fetch('/api/nodes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
    });
    const data = (await resp.json()) as { node?: InferenceNodeState; error?: string };
    if (!resp.ok) throw new Error(data.error ?? 'Failed to add node.');
    if (data.node) setNodes((prev) => [...prev, data.node!]);
  };

  const handleRemoveNode = async (nodeId: string) => {
    const resp = await fetch(`/api/nodes/${encodeURIComponent(nodeId)}`, { method: 'DELETE' });
    if (resp.ok) {
      setNodes((prev) => prev.filter((n) => n.id !== nodeId));
    }
  };

  const handleStartRun = async (config: {
    name: string;
    totalTasks: number;
    batchSize: number;
    requestedWorkers: number;
    maxRetries: number;
    baseBackoffMs: number;
    promptTemplate: string;
    campaignId?: string;
    customPromptsRaw?: string;
  }) => {
    setBusyAction(true);
    setErrorMessage(null);
    try {
      const resp = await fetch('/api/runs/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to start swarm run.');
      if (data.snapshot) {
        setSnapshot(data.snapshot);
        await loadInitialState();
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to start swarm run.');
    } finally {
      setBusyAction(false);
    }
  };

  const handlePauseRun = async () => {
    setBusyAction(true);
    setErrorMessage(null);
    try {
      const resp = await fetch('/api/runs/pause', { method: 'POST' });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to pause run.');
      if (data.snapshot) {
        setSnapshot(data.snapshot);
        await loadInitialState();
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to pause run.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleResumeRun = async () => {
    if (!snapshot) return;
    setBusyAction(true);
    setErrorMessage(null);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/resume`, {
        method: 'POST',
      });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to resume run.');
      if (data.snapshot) {
        setSnapshot(data.snapshot);
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to resume run.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleReplayDlq = async (taskIds?: string[]) => {
    if (!snapshot) return;
    setBusyAction(true);
    setErrorMessage(null);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/replay-dlq`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(taskIds && taskIds.length > 0 ? { taskIds } : {}),
      });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to replay DLQ.');
      if (data.snapshot) setSnapshot(data.snapshot);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to replay DLQ.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleSynthesizeRun = async () => {
    if (!snapshot) return;
    setSynthesizing(true);
    setErrorMessage(null);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(snapshot.meta.runId)}/synthesize`, {
        method: 'POST',
      });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to synthesize findings.');
      if (data.snapshot) setSnapshot(data.snapshot);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to synthesize findings.');
    } finally {
      setSynthesizing(false);
    }
  };

  const handleSelectRun = async (runId: string) => {
    setErrorMessage(null);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}/select`, {
        method: 'POST',
      });
      const data = (await resp.json()) as { snapshot?: RunSummarySnapshot; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Failed to switch run.');
      if (data.snapshot) setSnapshot(data.snapshot);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to switch run.');
    }
  };

  const handleRunDurabilitySuite = async () => {
    setRunningSuite(true);
    setErrorMessage(null);
    try {
      const resp = await fetch('/api/durability/verify', { method: 'POST' });
      const data = (await resp.json()) as { report?: DurabilitySuiteReport; error?: string };
      if (!resp.ok) throw new Error(data.error ?? 'Durability check failed.');
      if (data.report) setDurabilityReport(data.report);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Durability check failed.');
    } finally {
      setRunningSuite(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        snapshot={snapshot}
        runs={runs}
        onSelectRun={(id) => void handleSelectRun(id)}
        admittedSlots={admittedSlots}
        configuredSlots={configuredSlots}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopBar
          activeSection={activeSection}
          snapshot={snapshot}
          busyAction={busyAction}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onProbeAll={() => void handleProbeAll()}
          onPauseRun={() => void handlePauseRun()}
          onResumeRun={() => void handleResumeRun()}
        />

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto space-y-6">
          {errorMessage && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 px-4 py-3 text-xs text-red-800 bg-red-50 border border-red-200 rounded-xl"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                <span>{errorMessage}</span>
              </div>
              <button
                type="button"
                onClick={() => setErrorMessage(null)}
                aria-label="Dismiss error banner"
                className="text-red-500 hover:text-red-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {activeSection === 'overview' && (
            <OverviewPanel
              snapshot={snapshot}
              nodes={nodes}
              busyAction={busyAction}
              synthesizing={synthesizing}
              onStartRun={handleStartRun}
              onReplayDlq={() => void handleReplayDlq()}
              onSynthesizeRun={handleSynthesizeRun}
              onInspectReceipt={setInspectedReceipt}
            />
          )}

          {activeSection === 'quality' && (
            <QualityLabPanel
              snapshot={snapshot}
              runs={runs}
              nodes={nodes}
              onInspectReceipt={setInspectedReceipt}
            />
          )}

          {activeSection === 'nodes' && (
            <NodesPanel
              nodes={nodes}
              snapshot={snapshot}
              geminiConfigured={geminiConfigured}
              probingNodeId={probingNodeId}
              busyAction={busyAction}
              onProbeNode={handleProbeNode}
              onProbeAll={handleProbeAll}
              onToggleNode={handleToggleNode}
              onUpdateWorkers={handleUpdateWorkers}
              onAddNode={handleAddNode}
              onRemoveNode={handleRemoveNode}
            />
          )}

          {activeSection === 'manifest' && (
            <ManifestPanel snapshot={snapshot} onInspectReceipt={setInspectedReceipt} />
          )}

          {activeSection === 'durability' && (
            <DurabilityPanel
              snapshot={snapshot}
              report={durabilityReport}
              runningSuite={runningSuite}
              busyAction={busyAction}
              onRunDurabilitySuite={handleRunDurabilitySuite}
              onReplayDlq={handleReplayDlq}
            />
          )}

          {activeSection === 'mcp' && (
            <McpBridgePanel snapshot={snapshot} onRefreshState={loadInitialState} />
          )}
        </main>
      </div>

      <ReceiptInspectorModal
        receipt={inspectedReceipt}
        onClose={() => setInspectedReceipt(null)}
      />
    </div>
  );
}
