import assert from 'node:assert/strict';
import test from 'node:test';
import {
  BudgetCeilingTracker,
  NodeRatePacer,
  QuotaCircuitTracker,
  TokenRatePacer,
  defaultRpmLimitForProvider,
  estimateTokenCount,
  formatCompactDuration,
  parseRetryAfterInfo,
} from './quotaCore.ts';

test('parseRetryAfterInfo parses composite hours/minutes/seconds and detects RPD exhaustion', () => {
  const now = Date.UTC(2026, 11, 30, 23, 40, 0);

  const daily = parseRetryAfterInfo(
    '429 Rate limit exceeded for model gemini-3.5-flash-lite (limit: 500 requests per day on Free Tier). Please retry in 8h19m51s.',
    now
  );
  assert.equal(daily.kind, 'RPD_EXHAUSTED');
  assert.equal(daily.limitPerDay, 500);
  assert.equal(daily.ms, (8 * 3600 + 19 * 60 + 51) * 1000 + 5000);
  assert.ok(daily.retryAfterIso);

  const rpm = parseRetryAfterInfo(
    '429 Rate limit exceeded for model gemini-3.5-flash-lite (limit: 15 requests per minute). Please retry in 9.5s.',
    now
  );
  assert.equal(rpm.kind, 'RPM_BURST');
  assert.equal(rpm.limitPerDay, null);
  assert.equal(rpm.ms, 10250);

  const clean = parseRetryAfterInfo('HTTP 500 internal error', now);
  assert.equal(clean.kind, 'NONE');
  assert.equal(clean.ms, null);

  assert.equal(formatCompactDuration((8 * 3600 + 17 * 60) * 1000), '8h 17m');
  assert.equal(formatCompactDuration(252_000), '4m 12s');
  assert.equal(formatCompactDuration(9_000), '9s');
});

test('NodeRatePacer enforces rolling 60s RPM window and leaves local LAN nodes uncapped', () => {
  const pacer = new NodeRatePacer();
  const t0 = 1_000_000;

  assert.equal(defaultRpmLimitForProvider('ollama', 'llama3.2:3b'), 0);
  assert.equal(defaultRpmLimitForProvider('gemini', 'gemini-3.5-flash-lite'), 14);

  // Local uncapped node never waits
  for (let i = 0; i < 50; i++) {
    assert.equal(pacer.getRecommendedWaitMs('ollama-1', 0, t0), 0);
    pacer.recordDispatch('ollama-1', t0);
  }

  // Gemini capped at 3 RPM waits on 4th call until window rolls past oldest timestamp
  for (let i = 0; i < 3; i++) {
    assert.equal(pacer.getRecommendedWaitMs('gem-1', 3, t0 + i * 1000), 0);
    pacer.recordDispatch('gem-1', t0 + i * 1000);
  }
  const waitMs = pacer.getRecommendedWaitMs('gem-1', 3, t0 + 10_000);
  assert.ok(waitMs >= 50_000 && waitMs <= 51_000);

  const util = pacer.getUtilization('gem-1', 3, t0 + 10_000);
  assert.equal(util.usedInWindow, 3);
  assert.equal(util.headroomPct, 0);

  // Once window rolls over, slot re-opens cleanly
  assert.equal(pacer.getRecommendedWaitMs('gem-1', 3, t0 + 61_000), 0);
});

test('QuotaCircuitTracker isolates RPD_EXHAUSTED, refuses downgrade, and detects all-exhausted', () => {
  const tracker = new QuotaCircuitTracker();
  const pacer = new NodeRatePacer();
  const now = 5_000_000;

  const info = tracker.tripFromError(
    'gem-primary',
    '429 limit: 500 requests per day on Free Tier. Please retry in 8h10m.',
    now
  );
  assert.equal(info.kind, 'RPD_EXHAUSTED');
  assert.equal(tracker.isNodeDailyExhausted('gem-primary', now + 1000), true);
  assert.equal(tracker.areAllDailyExhausted(['gem-primary', 'ollama-lan'], now + 1000), false);

  // Subsequent transient error must NOT downgrade the daily lock
  const followUp = tracker.tripFromError('gem-primary', '429 Please retry in 5s', now + 2000);
  assert.equal(followUp.kind, 'RPD_EXHAUSTED');
  assert.equal(tracker.isNodeDailyExhausted('gem-primary', now + 30_000), true);

  // When every active node hits daily quota, areAllDailyExhausted triggers zero-DLQ park
  tracker.tripFromError('gem-backup', '429 limit: 20 requests per day. Please retry in 6h.', now);
  assert.equal(tracker.areAllDailyExhausted(['gem-primary', 'gem-backup'], now + 1000), true);

  const soonest = tracker.getSoonestResetMs(['gem-primary', 'gem-backup'], now);
  assert.equal(soonest, now + 6 * 3600 * 1000 + 5000);

  const snap = tracker.getSnapshot(
    [
      { id: 'gem-primary', rpmLimit: 14 },
      { id: 'gem-backup', rpmLimit: 10 },
    ],
    pacer,
    now
  );
  assert.equal(snap[0].state, 'rpd_exhausted');
  assert.equal(snap[0].limitPerDay, 500);
  assert.equal(snap[1].limitPerDay, 20);
});

test('TokenRatePacer enforces rolling 60s TPM window and BudgetCeilingTracker blocks overspend', () => {
  const tpm = new TokenRatePacer();
  const t0 = 2_000_000;

  assert.equal(estimateTokenCount(''), 0);
  assert.equal(estimateTokenCount('abcd1234'), 2);

  tpm.recordTokens('gem-1', 800, t0);
  assert.equal(tpm.getRecommendedWaitMs('gem-1', 200, 1000, t0 + 1000), 0);
  const waitMs = tpm.getRecommendedWaitMs('gem-1', 400, 1000, t0 + 5000);
  assert.ok(waitMs >= 55_000 && waitMs <= 56_000);

  const util = tpm.getUtilization('gem-1', 1000, t0 + 5000);
  assert.equal(util.usedTokensInWindow, 800);
  assert.equal(util.headroomPct, 20);

  // Explicit budget ceiling halts once projected spend exceeds cap
  const budget = new BudgetCeilingTracker({
    maxBudgetUsd: 0.001,
    inputUsdPer1M: 0.1,
    outputUsdPer1M: 0.4,
  });
  assert.equal(budget.canDispatch(500, 500), true);
  budget.recordUsage(5000, 1500); // $0.0005 + $0.0006 = $0.0011 >= $0.001
  assert.equal(budget.getStatus().exhausted, true);
  assert.equal(budget.canDispatch(100, 100), false);
});
