export type QuotaFailureKind = 'NONE' | 'RPM_BURST' | 'RPD_EXHAUSTED';

export interface ParsedRetryAfterInfo {
  ms: number | null;
  kind: QuotaFailureKind;
  limitPerDay: number | null;
  retryAfterIso: string | null;
}

export interface NodeQuotaStatusSnapshot {
  nodeId: string;
  state: 'ok' | 'rpm_cooldown' | 'rpd_exhausted';
  blockedUntilMs: number | null;
  remainingMs: number;
  resetIso: string | null;
  limitPerDay: number | null;
  rpmLimit: number;
  usedInWindow: number;
  headroomPct: number;
  reason: string | null;
}

export interface TokenUtilizationSnapshot {
  usedTokensInWindow: number;
  tpmLimit: number;
  headroomPct: number;
}

export interface BudgetStatusSnapshot {
  inputTokens: number;
  outputTokens: number;
  estimatedCostUsd: number;
  maxBudgetUsd: number;
  exhausted: boolean;
  remainingUsd: number;
}

/**
 * Conservative token estimator (~4 chars/token) for pre-dispatch TPM and budget checks
 * when upstream provider usage metadata is not yet returned.
 */
export function estimateTokenCount(text: string): number {
  const len = (text ?? '').length;
  if (len === 0) return 0;
  return Math.max(1, Math.ceil(len / 4));
}

/**
 * Rolling 60-second tokens-per-minute (TPM) pacer.
 * Prevents dispatching bursts that breach Google AI Studio TPM quotas.
 */
export class TokenRatePacer {
  private readonly windowMs = 60_000;
  private entriesByNode = new Map<string, Array<{ ts: number; tokens: number }>>();

  private prune(nodeId: string, nowMs: number): Array<{ ts: number; tokens: number }> {
    const existing = this.entriesByNode.get(nodeId) ?? [];
    const cutoff = nowMs - this.windowMs;
    const active = existing.filter((e) => e.ts > cutoff);
    this.entriesByNode.set(nodeId, active);
    return active;
  }

  getRecommendedWaitMs(
    nodeId: string,
    estimatedTokens: number,
    tpmLimit: number,
    nowMs = Date.now()
  ): number {
    if (!Number.isFinite(tpmLimit) || tpmLimit <= 0) return 0;
    const active = this.prune(nodeId, nowMs);
    const used = active.reduce((acc, e) => acc + e.tokens, 0);
    if (used + Math.max(0, estimatedTokens) <= tpmLimit) return 0;

    // Wait until enough oldest entries expire to free the needed token budget
    let freed = 0;
    const needed = used + Math.max(0, estimatedTokens) - tpmLimit;
    for (const entry of active) {
      freed += entry.tokens;
      if (freed >= needed) {
        return Math.max(50, entry.ts + this.windowMs - nowMs + 150);
      }
    }
    const last = active[active.length - 1];
    return last ? Math.max(50, last.ts + this.windowMs - nowMs + 150) : 0;
  }

  recordTokens(nodeId: string, tokens: number, nowMs = Date.now()): void {
    if (!Number.isFinite(tokens) || tokens <= 0) return;
    const active = this.prune(nodeId, nowMs);
    active.push({ ts: nowMs, tokens: Math.ceil(tokens) });
    this.entriesByNode.set(nodeId, active);
  }

  getUtilization(nodeId: string, tpmLimit: number, nowMs = Date.now()): TokenUtilizationSnapshot {
    const active = this.prune(nodeId, nowMs);
    const used = active.reduce((acc, e) => acc + e.tokens, 0);
    if (!Number.isFinite(tpmLimit) || tpmLimit <= 0) {
      return { usedTokensInWindow: used, tpmLimit: 0, headroomPct: 100 };
    }
    const remaining = Math.max(0, tpmLimit - used);
    return {
      usedTokensInWindow: used,
      tpmLimit,
      headroomPct: Math.round((remaining / tpmLimit) * 100),
    };
  }
}

/**
 * Explicit USD budget ceiling gate.
 * When maxBudgetUsd is 0, only zero-cost / free-tier calls are authorized;
 * once estimated spend reaches maxBudgetUsd, dispatch halts cleanly.
 */
export class BudgetCeilingTracker {
  private inputTokens = 0;
  private outputTokens = 0;
  private readonly maxBudgetUsd: number;
  private readonly inputUsdPer1M: number;
  private readonly outputUsdPer1M: number;

  constructor(options: {
    maxBudgetUsd: number;
    inputUsdPer1M?: number;
    outputUsdPer1M?: number;
  }) {
    this.maxBudgetUsd = Math.max(0, Number.isFinite(options.maxBudgetUsd) ? options.maxBudgetUsd : 0);
    // Conservative default list rates for Flash-Lite tier planning
    this.inputUsdPer1M = options.inputUsdPer1M ?? 0.10;
    this.outputUsdPer1M = options.outputUsdPer1M ?? 0.40;
  }

  private estimateCost(inputTok: number, outputTok: number): number {
    return (inputTok / 1_000_000) * this.inputUsdPer1M + (outputTok / 1_000_000) * this.outputUsdPer1M;
  }

  canDispatch(estimatedInputTokens: number, estimatedOutputTokens = 256): boolean {
    if (this.maxBudgetUsd === 0) {
      return true; // Free-tier mode: governed by provider RPM/TPM/RPD caps (no paid spend)
    }
    const projected = this.estimateCost(
      this.inputTokens + Math.max(0, estimatedInputTokens),
      this.outputTokens + Math.max(0, estimatedOutputTokens)
    );
    return projected <= this.maxBudgetUsd;
  }

  recordUsage(inputTok: number, outputTok: number): void {
    this.inputTokens += Math.max(0, Math.ceil(inputTok));
    this.outputTokens += Math.max(0, Math.ceil(outputTok));
  }

  getStatus(): BudgetStatusSnapshot {
    const estimatedCostUsd = Number(this.estimateCost(this.inputTokens, this.outputTokens).toFixed(6));
    const exhausted = this.maxBudgetUsd > 0 && estimatedCostUsd >= this.maxBudgetUsd;
    const remainingUsd = this.maxBudgetUsd > 0 ? Math.max(0, Number((this.maxBudgetUsd - estimatedCostUsd).toFixed(6))) : 0;
    return {
      inputTokens: this.inputTokens,
      outputTokens: this.outputTokens,
      estimatedCostUsd,
      maxBudgetUsd: this.maxBudgetUsd,
      exhausted,
      remainingUsd,
    };
  }
}

/**
 * Parses upstream retry hints including composite durations such as:
 * "Please retry in 8h19m51s", "retry in 12m30s", "retry in 9.5s".
 * Also detects daily quota exhaustion ("requests per day", "RPD", "daily quota").
 */
export function parseRetryAfterInfo(
  errorMessage: string | null | undefined,
  nowMs = Date.now()
): ParsedRetryAfterInfo {
  const msg = (errorMessage ?? '').trim();
  if (!msg) {
    return { ms: null, kind: 'NONE', limitPerDay: null, retryAfterIso: null };
  }

  const dailyLimitMatch = msg.match(/limit:\s*(\d+)\s*requests?\s+per\s+day/i);
  const limitPerDay = dailyLimitMatch ? Number(dailyLimitMatch[1]) : null;
  const mentionsDailyQuota =
    Boolean(dailyLimitMatch) ||
    /requests?\s+per\s+day|per[- ]day\s+(?:limit|quota)|daily\s+quota|\brpd\b/i.test(msg);

  let parsedMs: number | null = null;
  const compositeMatch = msg.match(
    /retry\s+in\s+(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+(?:\.\d+)?)\s*m)?\s*(?:(\d+(?:\.\d+)?)\s*s)?/i
  );
  if (compositeMatch) {
    const h = compositeMatch[1] ? Number(compositeMatch[1]) : 0;
    const m = compositeMatch[2] ? Number(compositeMatch[2]) : 0;
    const s = compositeMatch[3] ? Number(compositeMatch[3]) : 0;
    const totalSec = h * 3600 + m * 60 + s;
    if (Number.isFinite(totalSec) && totalSec > 0) {
      // Small safety buffer so next request clears the upstream window boundary
      const bufferMs = totalSec >= 60 ? 5000 : 750;
      parsedMs = Math.ceil(totalSec * 1000 + bufferMs);
    }
  }

  const isRateLimit = /429|RESOURCE_EXHAUSTED|rate\s*limit|quota/i.test(msg);

  let kind: QuotaFailureKind = 'NONE';
  if (mentionsDailyQuota || (parsedMs !== null && parsedMs >= 10 * 60 * 1000)) {
    kind = 'RPD_EXHAUSTED';
    if (parsedMs === null) {
      // Conservative 1-hour fallback when daily quota is signaled without duration
      parsedMs = 60 * 60 * 1000;
    }
  } else if (isRateLimit) {
    kind = 'RPM_BURST';
    if (parsedMs !== null) {
      parsedMs = Math.max(1000, Math.min(120_000, parsedMs));
    }
  }

  const retryAfterIso =
    parsedMs !== null ? new Date(nowMs + parsedMs).toISOString() : null;

  return {
    ms: parsedMs,
    kind,
    limitPerDay: Number.isFinite(limitPerDay) ? limitPerDay : null,
    retryAfterIso,
  };
}

/**
 * Formats milliseconds as a compact human-readable duration (e.g., "8h 17m", "4m 12s", "9s").
 */
export function formatCompactDuration(ms: number): string {
  const totalSec = Math.max(0, Math.ceil(ms / 1000));
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  if (h > 0) return m > 0 ? `${h}h ${m}m` : `${h}h`;
  if (m > 0) return s > 0 ? `${m}m ${s}s` : `${m}m`;
  return `${s}s`;
}

/**
 * Rolling 60-second per-node token-bucket/window rate pacer.
 * Spaces dispatches just under each provider's RPM ceiling so Free Tier
 * nodes sustain steady throughput instead of tripping 429 cooldown storms.
 */
export class NodeRatePacer {
  private readonly windowMs = 60_000;
  private timestampsByNode = new Map<string, number[]>();

  private prune(nodeId: string, nowMs: number): number[] {
    const existing = this.timestampsByNode.get(nodeId) ?? [];
    const cutoff = nowMs - this.windowMs;
    const active = existing.filter((ts) => ts > cutoff);
    this.timestampsByNode.set(nodeId, active);
    return active;
  }

  getRecommendedWaitMs(nodeId: string, rpmLimit: number, nowMs = Date.now()): number {
    if (!Number.isFinite(rpmLimit) || rpmLimit <= 0) {
      return 0;
    }
    const active = this.prune(nodeId, nowMs);
    if (active.length < rpmLimit) {
      return 0;
    }
    // Wait until the oldest call inside the 60s window expires + 150ms margin
    const oldest = active[0];
    return Math.max(50, oldest + this.windowMs - nowMs + 150);
  }

  recordDispatch(nodeId: string, nowMs = Date.now()): void {
    const active = this.prune(nodeId, nowMs);
    active.push(nowMs);
    this.timestampsByNode.set(nodeId, active);
  }

  getUtilization(
    nodeId: string,
    rpmLimit: number,
    nowMs = Date.now()
  ): { usedInWindow: number; rpmLimit: number; headroomPct: number } {
    const active = this.prune(nodeId, nowMs);
    if (!Number.isFinite(rpmLimit) || rpmLimit <= 0) {
      return { usedInWindow: active.length, rpmLimit: 0, headroomPct: 100 };
    }
    const remaining = Math.max(0, rpmLimit - active.length);
    return {
      usedInWindow: active.length,
      rpmLimit,
      headroomPct: Math.round((remaining / rpmLimit) * 100),
    };
  }

  clear(): void {
    this.timestampsByNode.clear();
  }
}

interface NodeCircuitRecord {
  kind: 'rpm_cooldown' | 'rpd_exhausted';
  blockedUntilMs: number;
  limitPerDay: number | null;
  reason: string;
}

/**
 * Per-node quota circuit breaker that separates transient RPM bursts
 * from multi-hour daily quota exhaustion (RPD_EXHAUSTED).
 */
export class QuotaCircuitTracker {
  private circuits = new Map<string, NodeCircuitRecord>();

  tripFromError(
    nodeId: string,
    errorMessage: string,
    nowMs = Date.now(),
    fallbackRpmCooldownMs = 5000
  ): ParsedRetryAfterInfo {
    const info = parseRetryAfterInfo(errorMessage, nowMs);
    if (info.kind === 'RPD_EXHAUSTED' && info.ms !== null) {
      this.circuits.set(nodeId, {
        kind: 'rpd_exhausted',
        blockedUntilMs: nowMs + info.ms,
        limitPerDay: info.limitPerDay,
        reason: errorMessage.slice(0, 260),
      });
    } else if (info.kind === 'RPM_BURST' || /503|timed out/i.test(errorMessage)) {
      const waitMs = info.ms ?? fallbackRpmCooldownMs;
      const existing = this.circuits.get(nodeId);
      // Do not downgrade an active daily quota lock to a short RPM cooldown
      if (existing?.kind === 'rpd_exhausted' && existing.blockedUntilMs > nowMs) {
        return {
          ms: existing.blockedUntilMs - nowMs,
          kind: 'RPD_EXHAUSTED',
          limitPerDay: existing.limitPerDay,
          retryAfterIso: new Date(existing.blockedUntilMs).toISOString(),
        };
      }
      this.circuits.set(nodeId, {
        kind: 'rpm_cooldown',
        blockedUntilMs: nowMs + waitMs,
        limitPerDay: existing?.limitPerDay ?? null,
        reason: errorMessage.slice(0, 260),
      });
    }
    return info;
  }

  seedDailyExhausted(
    nodeId: string,
    blockedUntilMs: number,
    limitPerDay: number | null,
    reason: string
  ): void {
    this.circuits.set(nodeId, {
      kind: 'rpd_exhausted',
      blockedUntilMs,
      limitPerDay,
      reason: reason.slice(0, 260),
    });
  }

  clearNode(nodeId: string): void {
    this.circuits.delete(nodeId);
  }

  clearAll(): void {
    this.circuits.clear();
  }

  isNodeDailyExhausted(nodeId: string, nowMs = Date.now()): boolean {
    const rec = this.circuits.get(nodeId);
    if (!rec) return false;
    if (rec.blockedUntilMs <= nowMs) {
      this.circuits.delete(nodeId);
      return false;
    }
    return rec.kind === 'rpd_exhausted';
  }

  getBlockedUntilMs(nodeId: string, nowMs = Date.now()): number {
    const rec = this.circuits.get(nodeId);
    if (!rec) return 0;
    if (rec.blockedUntilMs <= nowMs) {
      this.circuits.delete(nodeId);
      return 0;
    }
    return rec.blockedUntilMs;
  }

  areAllDailyExhausted(nodeIds: string[], nowMs = Date.now()): boolean {
    if (nodeIds.length === 0) return false;
    return nodeIds.every((id) => this.isNodeDailyExhausted(id, nowMs));
  }

  getSoonestResetMs(nodeIds: string[], nowMs = Date.now()): number | null {
    let soonest: number | null = null;
    for (const id of nodeIds) {
      const until = this.getBlockedUntilMs(id, nowMs);
      if (until > nowMs && (soonest === null || until < soonest)) {
        soonest = until;
      }
    }
    return soonest;
  }

  getSnapshot(
    nodes: Array<{ id: string; rpmLimit: number }>,
    pacer: NodeRatePacer,
    nowMs = Date.now()
  ): NodeQuotaStatusSnapshot[] {
    return nodes.map(({ id, rpmLimit }) => {
      const rec = this.circuits.get(id);
      const util = pacer.getUtilization(id, rpmLimit, nowMs);
      if (rec && rec.blockedUntilMs > nowMs) {
        return {
          nodeId: id,
          state: rec.kind,
          blockedUntilMs: rec.blockedUntilMs,
          remainingMs: rec.blockedUntilMs - nowMs,
          resetIso: new Date(rec.blockedUntilMs).toISOString(),
          limitPerDay: rec.limitPerDay,
          rpmLimit,
          usedInWindow: util.usedInWindow,
          headroomPct: util.headroomPct,
          reason: rec.reason,
        };
      }
      if (rec && rec.blockedUntilMs <= nowMs) {
        this.circuits.delete(id);
      }
      return {
        nodeId: id,
        state: 'ok',
        blockedUntilMs: null,
        remainingMs: 0,
        resetIso: null,
        limitPerDay: null,
        rpmLimit,
        usedInWindow: util.usedInWindow,
        headroomPct: util.headroomPct,
        reason: null,
      };
    });
  }
}

export function defaultRpmLimitForProvider(provider: string, model: string): number {
  if (provider === 'ollama' || provider === 'llamacpp') return 0; // Local LAN: uncapped by cloud quota
  if (provider === 'openai-compat') return 0; // Respect upstream headers dynamically
  if (/flash-lite/i.test(model)) return 14; // Pace just under Gemini Free Tier 15 RPM
  return 10;
}
