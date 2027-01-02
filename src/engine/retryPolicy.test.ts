import assert from 'node:assert/strict';
import test from 'node:test';
import {
  canRetry,
  computeExponentialBackoffMs,
  computeLaneRetryDelayMs,
  getLaneRetryPolicy,
  parseRetryAfterHeader,
} from './retryPolicy.ts';

test('Retry-After parses delta-seconds and HTTP dates, including past dates', () => {
  const now = Date.UTC(2027, 0, 2, 0, 0, 0);
  assert.deepEqual(parseRetryAfterHeader('12', now), { delayMs: 12_000, source: 'delta-seconds' });
  assert.deepEqual(parseRetryAfterHeader('0', now), { delayMs: 0, source: 'delta-seconds' });
  assert.deepEqual(parseRetryAfterHeader(new Date(now + 5_000).toUTCString(), now), {
    delayMs: 5_000, source: 'http-date',
  });
  assert.deepEqual(parseRetryAfterHeader(new Date(now - 5_000).toUTCString(), now), {
    delayMs: 0, source: 'http-date',
  });
  assert.equal(parseRetryAfterHeader('not-a-date', now).delayMs, null);
  assert.equal(parseRetryAfterHeader('Infinity', now).delayMs, null);
});

test('exponential backoff is deterministic with bounded symmetric jitter', () => {
  const policy = { baseDelayMs: 400, maxDelayMs: 10_000, jitterRatio: 0.2 };
  assert.equal(computeExponentialBackoffMs(1, policy, () => 0.5), 400);
  assert.equal(computeExponentialBackoffMs(3, policy, () => 0.5), 1_600);
  assert.equal(computeExponentialBackoffMs(1, policy, () => 0), 320);
  assert.equal(computeExponentialBackoffMs(1, policy, () => 1), 480);
  assert.equal(computeExponentialBackoffMs(99_999, policy, () => 0.5), 10_000);
  assert.equal(computeExponentialBackoffMs(Number.NaN, policy, () => Number.NaN), 400);
});

test('Retry-After is a hard minimum and positive jitter never retries early', () => {
  const now = Date.UTC(2027, 0, 2);
  const floor = 8_000;
  assert.equal(computeLaneRetryDelayMs('gemini', 1, '8', now, () => 0), floor);
  assert.equal(computeLaneRetryDelayMs('gemini', 1, '8', now, () => 1), floor + 1_600);
  assert.equal(computeLaneRetryDelayMs('gemini', 3, 'invalid', now, () => 0.5), 4_000);
});

test('lane defaults are explicit and caller overrides are isolated', () => {
  assert.equal(getLaneRetryPolicy('ollama').baseDelayMs, 250);
  assert.equal(getLaneRetryPolicy('gemini').maxDelayMs, 60_000);
  assert.equal(getLaneRetryPolicy('unknown').maxAttempts, 3);
  assert.equal(getLaneRetryPolicy('gemini', { maxAttempts: 5 }).maxAttempts, 5);
  assert.equal(getLaneRetryPolicy('gemini').maxAttempts, 3);
});

test('retry ceiling is 1-based and does not authorize an extra attempt', () => {
  assert.equal(canRetry(1, { maxAttempts: 3 }), true);
  assert.equal(canRetry(2, { maxAttempts: 3 }), true);
  assert.equal(canRetry(3, { maxAttempts: 3 }), false);
  assert.equal(canRetry(0, { maxAttempts: 3 }), false);
});
