import { sha256Hex, type RunManifestReport, type TaskReceipt } from './swarmCore.ts';

export interface MerkleProofStep {
  direction: 'left' | 'right';
  hash: string;
}

export interface MerkleInclusionProof {
  leafIndex: number;
  leafHash: string;
  taskId: string;
  root: string;
  leafCount: number;
  depth: number;
  steps: MerkleProofStep[];
}

export interface MerkleTreeSummary {
  root: string;
  leafCount: number;
  depth: number;
  orderedTaskIds: string[];
  orderedLeafHashes: string[];
}

/**
 * Deterministic binary SHA-256 Merkle tree over ordered receipt hashes.
 * Uses odd-leaf duplication matching standard Merkle audit logs.
 */
export function buildMerkleLayers(leafHashes: string[]): string[][] {
  if (leafHashes.length === 0) {
    return [[sha256Hex('EMPTY_MERKLE_TREE')]];
  }
  const layers: string[][] = [leafHashes.map((h) => h.trim().toLowerCase())];
  while (layers[layers.length - 1].length > 1) {
    const prev = layers[layers.length - 1];
    const next: string[] = [];
    for (let i = 0; i < prev.length; i += 2) {
      const left = prev[i];
      const right = i + 1 < prev.length ? prev[i + 1] : prev[i];
      next.push(sha256Hex(`${left}:${right}`));
    }
    layers.push(next);
  }
  return layers;
}

export function buildMerkleTreeFromReceipts(receipts: TaskReceipt[]): MerkleTreeSummary {
  const ordered = [...receipts].sort((a, b) => a.sequence - b.sequence || a.taskId.localeCompare(b.taskId));
  const orderedTaskIds = ordered.map((r) => r.taskId);
  const orderedLeafHashes = ordered.map((r) => r.receiptHash.toLowerCase());
  const layers = buildMerkleLayers(orderedLeafHashes);
  return {
    root: layers[layers.length - 1][0],
    leafCount: orderedLeafHashes.length,
    depth: Math.max(0, layers.length - 1),
    orderedTaskIds,
    orderedLeafHashes,
  };
}

export function generateMerkleProof(
  receipts: TaskReceipt[],
  taskId: string
): MerkleInclusionProof | null {
  const ordered = [...receipts].sort((a, b) => a.sequence - b.sequence || a.taskId.localeCompare(b.taskId));
  const leafIndex = ordered.findIndex((r) => r.taskId === taskId);
  if (leafIndex === -1) return null;

  const leafHashes = ordered.map((r) => r.receiptHash.toLowerCase());
  const layers = buildMerkleLayers(leafHashes);
  const steps: MerkleProofStep[] = [];

  let idx = leafIndex;
  for (let level = 0; level < layers.length - 1; level++) {
    const layer = layers[level];
    const isRightNode = idx % 2 === 1;
    const siblingIdx = isRightNode ? idx - 1 : Math.min(idx + 1, layer.length - 1);
    steps.push({
      direction: isRightNode ? 'left' : 'right',
      hash: layer[siblingIdx],
    });
    idx = Math.floor(idx / 2);
  }

  return {
    leafIndex,
    leafHash: leafHashes[leafIndex],
    taskId,
    root: layers[layers.length - 1][0],
    leafCount: leafHashes.length,
    depth: Math.max(0, layers.length - 1),
    steps,
  };
}

export function verifyMerkleProof(proof: MerkleInclusionProof): {
  valid: boolean;
  computedRoot: string;
  expectedRoot: string;
} {
  let acc = proof.leafHash.trim().toLowerCase();
  for (const step of proof.steps) {
    const sibling = step.hash.trim().toLowerCase();
    acc =
      step.direction === 'left'
        ? sha256Hex(`${sibling}:${acc}`)
        : sha256Hex(`${acc}:${sibling}`);
  }
  const expectedRoot = proof.root.trim().toLowerCase();
  return {
    valid: acc === expectedRoot,
    computedRoot: acc,
    expectedRoot,
  };
}

export interface AimdAdjustmentEvent {
  ts: string;
  prevLimit: number;
  nextLimit: number;
  reason: 'additive-increase' | 'multiplicative-decrease-429' | 'multiplicative-decrease-latency';
  recentErrorRate: number;
  recentAvgLatencyMs: number;
}

export interface AimdDecision {
  nextLimit: number;
  changed: boolean;
  reason: AimdAdjustmentEvent['reason'] | 'hold';
}

/**
 * Pure Additive Increase / Multiplicative Decrease (AIMD) concurrency controller.
 * - Immediately halves concurrency (clamped >= 1) on rate-limit/timeout spikes.
 * - Gently reduces concurrency when p95 latency spikes > 2.5x target latency.
 * - Increments concurrency by +1 when error rate is 0 and latency stays well under target.
 */
export function computeAimdConcurrency(params: {
  currentLimit: number;
  minLimit?: number;
  maxLimit: number;
  recentSuccesses: number;
  recentRateLimits: number;
  recentAvgLatencyMs: number;
  targetLatencyMs?: number;
}): AimdDecision {
  const minLimit = Math.max(1, Math.floor(params.minLimit ?? 1));
  const maxLimit = Math.max(minLimit, Math.floor(params.maxLimit));
  const curr = Math.max(minLimit, Math.min(maxLimit, Math.floor(params.currentLimit)));
  const targetLatencyMs = Math.max(500, params.targetLatencyMs ?? 8000);

  if (params.recentRateLimits > 0) {
    const halved = Math.max(minLimit, Math.floor(curr * 0.5));
    return {
      nextLimit: halved,
      changed: halved !== curr,
      reason: halved !== curr ? 'multiplicative-decrease-429' : 'hold',
    };
  }

  if (params.recentAvgLatencyMs > targetLatencyMs * 2.25 && curr > minLimit) {
    const reduced = Math.max(minLimit, Math.floor(curr * 0.75));
    return {
      nextLimit: reduced,
      changed: reduced !== curr,
      reason: reduced !== curr ? 'multiplicative-decrease-latency' : 'hold',
    };
  }

  if (params.recentSuccesses >= 3 && params.recentAvgLatencyMs <= targetLatencyMs && curr < maxLimit) {
    const increased = Math.min(maxLimit, curr + 1);
    return {
      nextLimit: increased,
      changed: increased !== curr,
      reason: 'additive-increase',
    };
  }

  return { nextLimit: curr, changed: false, reason: 'hold' };
}

export interface LatencyHistogramBin {
  label: string;
  minMs: number;
  maxMs: number;
  count: number;
  pct: number;
}

export function computeLatencyHistogram(
  latenciesMs: number[],
  bucketCount = 8
): LatencyHistogramBin[] {
  if (latenciesMs.length === 0) return [];
  const sorted = [...latenciesMs].sort((a, b) => a - b);
  const minVal = sorted[0];
  const maxVal = sorted[sorted.length - 1];
  const safeBuckets = Math.max(3, Math.min(12, Math.floor(bucketCount)));

  if (minVal === maxVal) {
    return [
      {
        label: `${Math.round(minVal)}ms`,
        minMs: Math.round(minVal),
        maxMs: Math.round(maxVal),
        count: sorted.length,
        pct: 100,
      },
    ];
  }

  const width = (maxVal - minVal) / safeBuckets;
  const bins: LatencyHistogramBin[] = Array.from({ length: safeBuckets }, (_, i) => {
    const lo = Math.round(minVal + i * width);
    const hi = i === safeBuckets - 1 ? Math.round(maxVal) : Math.round(minVal + (i + 1) * width);
    return {
      label: `${(lo / 1000).toFixed(1)}-${(hi / 1000).toFixed(1)}s`,
      minMs: lo,
      maxMs: hi,
      count: 0,
      pct: 0,
    };
  });

  for (const v of sorted) {
    const idx = Math.min(safeBuckets - 1, Math.floor((v - minVal) / width));
    bins[idx].count += 1;
  }
  for (const bin of bins) {
    bin.pct = Math.round((bin.count / sorted.length) * 100);
  }
  return bins;
}

export interface ModelLeaderboardEntry {
  model: string;
  providerId: string;
  completedCount: number;
  dlqCount: number;
  successRatePct: number;
  avgLatencyMs: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
  avgQualityScore: number | null;
}

export interface TaskQualityAudit {
  taskId: string;
  score: number;
  verdict: 'PASS' | 'REVISE' | 'FAIL';
  criticModel: string;
  rationale: string;
  latencyMs: number;
  auditedAt: string;
}

export function computeModelLeaderboard(
  receipts: TaskReceipt[],
  qualityAudits?: Record<string, TaskQualityAudit>
): ModelLeaderboardEntry[] {
  const groups = new Map<
    string,
    {
      model: string;
      providerId: string;
      latencies: number[];
      completed: number;
      dlq: number;
      qualityScores: number[];
    }
  >();

  for (const r of receipts) {
    const key = `${r.model}|${r.providerId}`;
    let g = groups.get(key);
    if (!g) {
      g = {
        model: r.model,
        providerId: r.providerId,
        latencies: [],
        completed: 0,
        dlq: 0,
        qualityScores: [],
      };
      groups.set(key, g);
    }
    if (r.status === 'completed') {
      g.completed += 1;
      g.latencies.push(r.latencyMs);
      const qa = qualityAudits?.[r.taskId];
      if (qa && typeof qa.score === 'number') {
        g.qualityScores.push(qa.score);
      }
    } else {
      g.dlq += 1;
    }
  }

  return Array.from(groups.values())
    .map((g) => {
      const total = g.completed + g.dlq;
      const sorted = [...g.latencies].sort((a, b) => a - b);
      const pct = (p: number) =>
        sorted.length === 0
          ? 0
          : Math.round(sorted[Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1))]);
      const avgLatencyMs =
        sorted.length === 0 ? 0 : Math.round(sorted.reduce((a, b) => a + b, 0) / sorted.length);
      const avgQualityScore =
        g.qualityScores.length === 0
          ? null
          : Math.round(g.qualityScores.reduce((a, b) => a + b, 0) / g.qualityScores.length);

      return {
        model: g.model,
        providerId: g.providerId,
        completedCount: g.completed,
        dlqCount: g.dlq,
        successRatePct: total === 0 ? 0 : Number(((g.completed / total) * 100).toFixed(1)),
        avgLatencyMs,
        p50LatencyMs: pct(0.5),
        p95LatencyMs: pct(0.95),
        avgQualityScore,
      };
    })
    .sort((a, b) => b.completedCount - a.completedCount || a.avgLatencyMs - b.avgLatencyMs);
}

export interface RunComparisonReport {
  baseline: {
    runId: string;
    name: string;
    modelId: string;
    completed: number;
    dlq: number;
    tasksPerSec: number;
    p50LatencyMs: number;
    p95LatencyMs: number;
    p99LatencyMs: number;
    effectiveConcurrency: number;
    batchSize: number;
    allReceiptsValid: boolean;
  };
  candidate: {
    runId: string;
    name: string;
    modelId: string;
    completed: number;
    dlq: number;
    tasksPerSec: number;
    p50LatencyMs: number;
    p95LatencyMs: number;
    p99LatencyMs: number;
    effectiveConcurrency: number;
    batchSize: number;
    allReceiptsValid: boolean;
  };
  deltas: {
    throughputRatio: number | null;
    throughputDeltaPct: number | null;
    p50DeltaPct: number | null;
    p95DeltaPct: number | null;
    dlqRateDeltaPts: number;
    winner: 'candidate' | 'baseline' | 'tie';
  };
}

export function compareRunManifests(
  baseline: RunManifestReport,
  candidate: RunManifestReport
): RunComparisonReport {
  const bRate = baseline.performance.tasksPerSec;
  const cRate = candidate.performance.tasksPerSec;
  const bP50 = baseline.performance.p50LatencyMs;
  const cP50 = candidate.performance.p50LatencyMs;
  const bP95 = baseline.performance.p95LatencyMs;
  const cP95 = candidate.performance.p95LatencyMs;

  const bTotal = Math.max(1, baseline.counts.completed + baseline.counts.dlq);
  const cTotal = Math.max(1, candidate.counts.completed + candidate.counts.dlq);
  const bDlqPct = (baseline.counts.dlq / bTotal) * 100;
  const cDlqPct = (candidate.counts.dlq / cTotal) * 100;

  const throughputRatio = bRate > 0 ? Number((cRate / bRate).toFixed(2)) : null;
  const throughputDeltaPct = bRate > 0 ? Number((((cRate - bRate) / bRate) * 100).toFixed(1)) : null;
  const p50DeltaPct = bP50 > 0 ? Number((((cP50 - bP50) / bP50) * 100).toFixed(1)) : null;
  const p95DeltaPct = bP95 > 0 ? Number((((cP95 - bP95) / bP95) * 100).toFixed(1)) : null;
  const dlqRateDeltaPts = Number((cDlqPct - bDlqPct).toFixed(1));

  let winner: 'candidate' | 'baseline' | 'tie' = 'tie';
  if (cRate > bRate && cDlqPct <= bDlqPct) {
    winner = 'candidate';
  } else if (bRate > cRate && bDlqPct <= cDlqPct) {
    winner = 'baseline';
  } else if (cDlqPct < bDlqPct) {
    winner = 'candidate';
  } else if (bDlqPct < cDlqPct) {
    winner = 'baseline';
  }

  return {
    baseline: {
      runId: baseline.runId,
      name: baseline.name,
      modelId: baseline.modelId,
      completed: baseline.counts.completed,
      dlq: baseline.counts.dlq,
      tasksPerSec: bRate,
      p50LatencyMs: bP50,
      p95LatencyMs: bP95,
      p99LatencyMs: baseline.performance.p99LatencyMs,
      effectiveConcurrency: baseline.settings.effectiveConcurrency,
      batchSize: baseline.settings.batchSize,
      allReceiptsValid: baseline.hashes.allReceiptsValid,
    },
    candidate: {
      runId: candidate.runId,
      name: candidate.name,
      modelId: candidate.modelId,
      completed: candidate.counts.completed,
      dlq: candidate.counts.dlq,
      tasksPerSec: cRate,
      p50LatencyMs: cP50,
      p95LatencyMs: cP95,
      p99LatencyMs: candidate.performance.p99LatencyMs,
      effectiveConcurrency: candidate.settings.effectiveConcurrency,
      batchSize: candidate.settings.batchSize,
      allReceiptsValid: candidate.hashes.allReceiptsValid,
    },
    deltas: {
      throughputRatio,
      throughputDeltaPct,
      p50DeltaPct,
      p95DeltaPct,
      dlqRateDeltaPts,
      winner,
    },
  };
}
