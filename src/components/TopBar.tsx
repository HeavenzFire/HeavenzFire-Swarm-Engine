import { Menu, Pause, Play, RefreshCw } from 'lucide-react';
import type { NavSection, RunSummarySnapshot } from '../types/swarm';

interface TopBarProps {
  activeSection: NavSection;
  snapshot: RunSummarySnapshot | null;
  busyAction: boolean;
  onOpenMobileMenu: () => void;
  onProbeAll: () => void;
  onPauseRun: () => void;
  onResumeRun: () => void;
}

const SECTION_TITLES: Record<NavSection, string> = {
  overview: 'Swarm Control',
  quality: 'Quality & Lab',
  nodes: 'Inference Admission',
  manifest: '10k Task Ledger',
  durability: 'Durability & Manifest',
  mcp: 'MCP Bridge',
};

export function TopBar({
  activeSection,
  snapshot,
  busyAction,
  onOpenMobileMenu,
  onProbeAll,
  onPauseRun,
  onResumeRun,
}: TopBarProps) {
  const status = snapshot?.meta.status ?? 'idle';
  const isRunning = status === 'running';
  const finishedCount = (snapshot?.counts.completed ?? 0) + (snapshot?.counts.dlq ?? 0);
  const canResume = status === 'paused' && finishedCount < (snapshot?.counts.total ?? 0);

  return (
    <header className="sticky top-0 z-30 flex items-center justify-between gap-4 sm:gap-6 px-4 sm:px-6 py-3.5 bg-white border-b border-slate-200">
      <div className="flex items-center gap-2 sm:gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden p-2 -ml-1 text-slate-600 hover:text-slate-900 rounded-md shrink-0"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="flex items-center gap-2 text-sm min-w-0 truncate">
          <span className="hidden sm:inline text-slate-500 whitespace-nowrap">HeavenzFire</span>
          <span className="hidden sm:inline text-slate-300" aria-hidden="true">/</span>
          <h1 className="font-display font-semibold text-slate-900 truncate">
            {SECTION_TITLES[activeSection]}
          </h1>
          {snapshot && (
            <>
              <span className="hidden sm:inline text-slate-300" aria-hidden="true">·</span>
              <span className="hidden sm:inline font-mono text-xs text-slate-500 truncate">
                {snapshot.meta.runId}
              </span>
            </>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        <button
          type="button"
          onClick={onProbeAll}
          disabled={busyAction}
          aria-label="Probe Admission"
          className="inline-flex items-center gap-2 px-2.5 sm:px-3.5 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busyAction ? 'animate-spin' : ''}`} />
          <span className="hidden sm:inline">Probe Admission</span>
          <span className="sm:hidden">Probe</span>
        </button>

        {isRunning ? (
          <button
            type="button"
            onClick={onPauseRun}
            disabled={busyAction}
            className="inline-flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-2 text-xs font-medium text-white bg-amber-600 rounded-lg hover:bg-amber-700 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0"
          >
            <Pause className="w-3.5 h-3.5" />
            <span>Pause Swarm</span>
          </button>
        ) : canResume ? (
          <button
            type="button"
            onClick={onResumeRun}
            disabled={busyAction}
            className="inline-flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-2 text-xs font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0"
          >
            <Play className="w-3.5 h-3.5" />
            <span>Resume</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
