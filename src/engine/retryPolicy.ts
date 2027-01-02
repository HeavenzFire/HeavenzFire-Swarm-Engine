/**
 * Shared, dependency-free retry policy for provider/model lanes.
 * Retry-After is treated as a lower bound: jitter may delay a retry, never advance it.
 */

export interface RetryPolicy {
  baseDelayMs: number;
  maxDelayMs: number;
  maxAttempts: number;
  jitterRatio: number;
}

export interface ParsedRetryAfter {
  delayMs: number | null;
  source: 'delta-seconds' | 'http-date' | 'invalid';
}

export const DEFAULT_RETRY_POLICY: Readonly<RetryPolicy> = Object.freeze({
  baseDelayMs: 350,
  maxDelayMs: 15_000,
  maxAttempts: 3,
  jitterRatio: 0.2,
});

/** Per-lane defaults can be overridden without changing global retry behavior. */
export const LANE_RETRY_POLICIES: Readonly<Record<string, Readonly<RetryPolicy>>> = Object.freeze({
  gemini: Object.freeze({ baseDelayMs: 1_000, maxDelayMs: 60_000, maxAttempts: 3, jitterRatio: 0.2 }),
  ollama: Object.freeze({ baseDelayMs: 250, maxDelayMs: 8_000, maxAttempts: 3, jitterRatio: 0.2 }),
  llamacpp: Object.freeze({ baseDelayMs: 250, maxDelayMs: 8_000, maxAttempts: 3, jitterRatio: 0.2 }),
  'openai-compat': Object.freeze({ baseDelayMs: 1_000, maxDelayMs: 30_000, maxAttempts: 3, jitterRatio: 0.2 }),
});

export function getLaneRetryPolicy(
  lane: string,
  overrides: Partial<RetryPolicy> = {}
): RetryPolicy {
  const base = LANE_RETRY_POLICIES[lane] ?? DEFAULT_RETRY_POLICY;
  return {
    baseDelayMs: overrides.baseDelayMs ?? base.baseDelayMs,
    maxDelayMs: overrides.maxDelayMs ?? base.maxDelayMs,
    maxAttempts: overrides.maxAttempts ?? base.maxAttempts,
    jitterRatio: overrides.jitterRatio ?? base.jitterRatio,
  };
}

/** Parses RFC Retry-After delta-seconds or HTTP-date. Invalid values abstain. */
export function parseRetryAfterHeader(
  value: string | null | undefined,
  nowMs = Date.now()
): ParsedRetryAfter {
  const raw = (value ?? '').trim();
  if (!raw) return { delayMs: null, source: 'invalid' };

  // RFC delta-seconds is a non-negative integer; do not accept NaN/Infinity.
  if (/^\d+(?:\.\d+)?$/.test(raw)) {
    const seconds = Number(raw);
    if (Number.isFinite(seconds) && seconds >= 0) {
      return { delayMs: Math.ceil(seconds * 1_000), source: 'delta-seconds' };
    }
    return { delayMs: null, source: 'invalid' };
  }

  const timestamp = Date.parse(raw);
  if (!Number.isFinite(timestamp)) return { delayMs: null, source: 'invalid' };
  return { delayMs: Math.max(0, timestamp - nowMs), source: 'http-date' };
}

function boundedRandom(randomFn: () => number): number {
  const value = randomFn();
  if (!Number.isFinite(value)) return 0.5;
  return Math.max(0, Math.min(1, value));
}

/** Exponential backoff with symmetric bounded jitter and overflow-safe saturation. */
export function computeExponentialBackoffMs(
  attempt: number,
  policy: Partial<RetryPolicy> = {},
  randomFn: () => number = Math.random
): number {
  const effective = { ...DEFAULT_RETRY_POLICY, ...policy };
  const base = Number.isFinite(effective.baseDelayMs) ? Math.max(0, effective.baseDelayMs) : DEFAULT_RETRY_POLICY.baseDelayMs;
  const cap = Number.isFinite(effective.maxDelayMs) ? Math.max(0, effective.maxDelayMs) : DEFAULT_RETRY_POLICY.maxDelayMs;
  const ratio = Number.isFinite(effective.jitterRatio) ? Math.max(0, Math.min(0.5, effective.jitterRatio)) : DEFAULT_RETRY_POLICY.jitterRatio;
  const safeAttempt = Number.isFinite(attempt) ? Math.max(1, Math.floor(attempt)) : 1;
  const exponent = Math.min(52, safeAttempt - 1);
  const raw = base * 2 ** exponent;
  const ceiling = Math.min(cap, Number.MAX_SAFE_INTEGER);
  const nominal = Math.min(ceiling, Number.isFinite(raw) ? raw : ceiling);
  const span = nominal * ratio;
  const jittered = nominal + (boundedRandom(randomFn) * 2 - 1) * span;
  return Math.max(0, Math.min(ceiling, Math.round(jittered)));
}

/**
 * Retry-After wins over computed backoff. Positive-only jitter spreads clients
 * after the server's requested minimum and never retries before that minimum.
 */
export function computeLaneRetryDelayMs(
  lane: string,
  attempt: number,
  retryAfter: string | null | undefined,
  nowMs = Date.now(),
  randomFn: () => number = Math.random,
  overrides: Partial<RetryPolicy> = {}
): number {
  const policy = getLaneRetryPolicy(lane, overrides);
  const parsed = parseRetryAfterHeader(retryAfter, nowMs);
  if (parsed.delayMs === null) return computeExponentialBackoffMs(attempt, policy, randomFn);

  const floor = parsed.delayMs;
  const spread = floor * Math.max(0, Math.min(0.5, policy.jitterRatio));
  return Math.max(floor, Math.round(floor + boundedRandom(randomFn) * spread));
}

/** Whether another attempt is permitted; attempt is 1-based. */
export function canRetry(attempt: number, policy: Partial<RetryPolicy> = {}): boolean {
  const maxAttempts = Number.isFinite(policy.maxAttempts)
    ? Math.max(1, Math.floor(policy.maxAttempts!))
    : DEFAULT_RETRY_POLICY.maxAttempts;
  return Number.isFinite(attempt) && attempt >= 1 && attempt < maxAttempts;
}
