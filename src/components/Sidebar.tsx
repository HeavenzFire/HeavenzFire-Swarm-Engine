import { Activity, Database, FlaskConical, Layers, Plug, Server, ShieldCheck, X } from 'lucide-react';
import type { NavSection, RunSummarySnapshot, SwarmRunMeta } from '../types/swarm';

interface SidebarProps {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  snapshot: RunSummarySnapshot | null;
  runs: SwarmRunMeta[];
  onSelectRun: (runId: string) => void;
  admittedSlots: number;
  configuredSlots: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: typeof Activity }> = [
  { id: 'overview', label: 'Swarm Control', icon: Activity },
  { id: 'quality', label: 'Quality & Lab', icon: FlaskConical },
  { id: 'nodes', label: 'Inference Admission', icon: Server },
  { id: 'manifest', label: '10k Task Ledger', icon: Layers },
  { id: 'durability', label: 'Durability & Manifest', icon: ShieldCheck },
  { id: 'mcp', label: 'MCP Bridge', icon: Plug },
];

export function Sidebar({
  activeSection,
  onSelectSection,
  snapshot,
  runs,
  onSelectRun,
  admittedSlots,
  configuredSlots,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col justify-between bg-white border-r border-slate-200">
      <div>
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
          <span className="font-display text-base font-bold tracking-tight text-slate-900 whitespace-nowrap">
            HeavenzFire Swarm
          </span>
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="lg:hidden p-2 text-slate-500 hover:text-slate-900 rounded-md"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav aria-label="Primary navigation" className="p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectSection(item.id);
                  onCloseMobile();
                }}
                aria-current={active ? 'page' : undefined}
                className={`w-full flex items-center gap-3 px-3 py-2.5 text-sm font-medium rounded-lg transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-blue-50 text-blue-700'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="px-4 pt-4 pb-2 border-t border-slate-200 mt-2">
          <label
            htmlFor="run-history-select"
            className="block text-xs font-medium text-slate-500 mb-1.5"
          >
            Checkpoint History
          </label>
          {runs.length === 0 ? (
            <p className="text-xs text-slate-400">No saved runs on disk yet.</p>
          ) : (
            <select
              id="run-history-select"
              value={snapshot?.meta.runId ?? ''}
              onChange={(e) => {
                if (e.target.value) onSelectRun(e.target.value);
              }}
              className="w-full px-2.5 py-2 text-xs font-mono bg-slate-50 border border-slate-200 rounded-md text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              {runs.map((r) => (
                <option key={r.runId} value={r.runId}>
                  {r.runId} · {r.status} ({r.totalTasks})
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="p-4 border-t border-slate-200 space-y-2.5 text-xs">
        <div className="flex items-center justify-between text-slate-600">
          <span className="flex items-center gap-1.5">
            <Database className="w-3.5 h-3.5 text-slate-400" />
            Admitted Slots
          </span>
          <span className="font-mono tabular-nums font-semibold text-slate-900">
            {admittedSlots} / {configuredSlots}
          </span>
        </div>
        {snapshot && (
          <div className="flex items-center justify-between text-slate-600">
            <span>WAL Receipts</span>
            <span className="font-mono tabular-nums font-semibold text-slate-900">
              {snapshot.counts.completed.toLocaleString()} / {snapshot.counts.total.toLocaleString()}
            </span>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block w-64 shrink-0 h-screen sticky top-0">
        {navContent}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative w-64 max-w-[85vw] h-full z-10">{navContent}</div>
        </div>
      )}
    </>
  );
}
