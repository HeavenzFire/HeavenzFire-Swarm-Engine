#!/usr/bin/env node
/**
 * Standalone Online Gemini Cloud Canary Runner
 * Target: Google AI Studio via @google/genai Interactions API (NO local Ollama, NO simulated workers).
 *
 * Enforces:
 *   - Strict credential gate (refuses dispatch if GEMINI_API_KEY missing unless --dry-run-gates)
 *   - Matrix cap <= 256 shards, concurrency 1..64, batch size 20..25 (configurable 1..1000)
 *   - Rolling 60s RPM & TPM pacing gates
 *   - Explicit USD budget ceiling gate
 *   - 8-10s timeout default with DLQ reason-code routing
 *   - Zero-DLQ park on daily quota exhaustion (RPD_EXHAUSTED)
 *   - Buffered fsync'd WAL receipts (wal.jsonl) with SHA-256 receipt hashes + manifest.json
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const DEPRECATED_MODELS = new Set([
  'gemini-1.5-flash',
  'gemini-1.5-pro',
  'gemini-pro',
  'gemini-2.0-flash',
  'gemini-2.0-pro',
  'gemini-2.0-flash-thinking',
]);

function parseArgs(argv) {
  const opts = {
    mode: 'canary',
    model: 'gemini-3.5-flash-lite',
    totalTasks: 25,
    batchSize: 25,
    concurrency: 32,
    matrixShards: 1,
    shardIndex: 0,
    timeoutMs: 10000,
    rpmLimit: 14,
    tpmLimit: 250000,
    maxBudgetUsd: 0,
    maxRetries: 2,
    runId: `canary-${Date.now().toString(36)}`,
    outDir: '.canary-out',
    preflight: false,
    dryRunGates: false,
  };

  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    if (a === '--preflight') opts.preflight = true;
    else if (a === '--dry-run-gates') opts.dryRunGates = true;
    else if (a === '--mode') opts.mode = next();
    else if (a === '--model') opts.model = next();
    else if (a === '--total-tasks') opts.totalTasks = Number(next());
    else if (a === '--batch-size') opts.batchSize = Number(next());
    else if (a === '--concurrency') opts.concurrency = Number(next());
    else if (a === '--matrix-shards') opts.matrixShards = Number(next());
    else if (a === '--shard-index') opts.shardIndex = Number(next());
    else if (a === '--timeout-ms') opts.timeoutMs = Number(next());
    else if (a === '--rpm-limit') opts.rpmLimit = Number(next());
    else if (a === '--tpm-limit') opts.tpmLimit = Number(next());
    else if (a === '--max-budget-usd') opts.maxBudgetUsd = Number(next());
    else if (a === '--max-retries') opts.maxRetries = Number(next());
    else if (a === '--run-id') opts.runId = next();
    else if (a === '--out-dir') opts.outDir = next();
  }
  return opts;
}

function sha256Hex(value) {
  return crypto.createHash('sha256').update(value, 'utf8').digest('hex');
}

function classifyError(msg) {
  const s = String(msg ?? '');
  if (/requests?\s+per\s+day|daily\s+quota|\brpd\b/i.test(s)) return 'RPD_EXHAUSTED';
  if (/429|RESOURCE_EXHAUSTED|rate\s*limit/i.test(s)) return 'RATE_LIMIT_429';
  if (/timed?\s*out|abort/i.test(s)) return 'TIMEOUT';
  if (/500|502|503|504|unavailable|overloaded/i.test(s)) return 'UPSTREAM_5XX';
  if (/401|403|api[_ ]key|permission|invalid[_ ]argument/i.test(s)) return 'AUTH_OR_CONFIG';
  if (/empty output/i.test(s)) return 'EMPTY_OUTPUT';
  if (/budget/i.test(s)) return 'BUDGET_CEILING';
  return 'UNKNOWN';
}

function validateAndPlan(opts) {
  if (!opts.model || DEPRECATED_MODELS.has(opts.model.trim())) {
    throw new Error(`Model "${opts.model}" is empty or deprecated. Use a supported Google AI Studio model (e.g. gemini-3.5-flash-lite).`);
  }
  const modeCaps = { canary: 25, wave: 1000, full_10k: 10000 };
  if (!(opts.mode in modeCaps)) {
    throw new Error(`Invalid mode "${opts.mode}". Expected canary | wave | full_10k.`);
  }
  const maxForMode = modeCaps[opts.mode];
  const totalTasks = Math.max(1, Math.min(maxForMode, Math.floor(opts.totalTasks || 25)));
  const batchSize = Math.max(1, Math.min(100, Math.floor(opts.batchSize || 25)));
  const concurrency = Math.max(1, Math.min(64, Math.floor(opts.concurrency || 32)));
  const matrixShards = Math.max(1, Math.min(256, Math.floor(opts.matrixShards || 1)));
  if (opts.matrixShards > 256) {
    throw new Error(`matrix_shards=${opts.matrixShards} exceeds hard cap of 256.`);
  }
  const shardIndex = Math.max(0, Math.min(matrixShards - 1, Math.floor(opts.shardIndex || 0)));
  const timeoutMs = Math.max(1000, Math.min(60000, Math.floor(opts.timeoutMs || 10000)));
  const rpmLimit = Math.max(0, Math.floor(opts.rpmLimit || 0));
  const tpmLimit = Math.max(0, Math.floor(opts.tpmLimit || 0));
  const maxBudgetUsd = Math.max(0, Number.isFinite(opts.maxBudgetUsd) ? opts.maxBudgetUsd : 0);

  const effectiveShardCount = Math.min(matrixShards, totalTasks);
  const shards = Array.from({ length: effectiveShardCount }, (_, i) => i);

  // Partition logical task sequences deterministically across shards
  const shardTasks = [];
  for (let seq = 1; seq <= totalTasks; seq++) {
    if ((seq - 1) % effectiveShardCount === shardIndex) {
      const batchIndex = Math.floor((seq - 1) / batchSize) + 1;
      shardTasks.push({
        taskId: `task-${String(seq).padStart(5, '0')}`,
        sequence: seq,
        batchId: `batch-${String(batchIndex).padStart(4, '0')}`,
        prompt: `Online Gemini canary verification task ${seq}/${totalTasks} (${opts.mode}). Return one concise factual engineering check under 24 words.`,
      });
    }
  }

  return {
    mode: opts.mode,
    model: opts.model.trim(),
    totalTasks,
    batchSize,
    concurrency,
    matrixShards: effectiveShardCount,
    shardIndex,
    shards,
    shardTasks,
    timeoutMs,
    rpmLimit,
    tpmLimit,
    maxBudgetUsd,
    maxRetries: Math.max(0, Math.min(5, Math.floor(opts.maxRetries ?? 2))),
    runId: opts.runId,
    outDir: opts.outDir,
  };
}

class SlidingWindowPacer {
  constructor(rpmLimit, tpmLimit) {
    this.rpmLimit = rpmLimit;
    this.tpmLimit = tpmLimit;
    this.windowMs = 60_000;
    this.events = [];
  }

  prune(now) {
    const cutoff = now - this.windowMs;
    while (this.events.length > 0 && this.events[0].ts <= cutoff) {
      this.events.shift();
    }
  }

  async waitForSlot(estimatedTokens) {
    while (true) {
      const now = Date.now();
      this.prune(now);
      const usedTokens = this.events.reduce((a, e) => a + e.tokens, 0);
      const rpmOk = this.rpmLimit === 0 || this.events.length < this.rpmLimit;
      const tpmOk = this.tpmLimit === 0 || usedTokens + estimatedTokens <= this.tpmLimit;
      if (rpmOk && tpmOk) {
        this.events.push({ ts: now, tokens: estimatedTokens });
        return;
      }
      const waitMs = this.events.length > 0
        ? Math.max(100, Math.min(5000, this.events[0].ts + this.windowMs - now + 100))
        : 250;
      await new Promise((r) => setTimeout(r, waitMs));
    }
  }
}

function estimateTokens(text) {
  return Math.max(1, Math.ceil(String(text ?? '').length / 4));
}

function percentile(sorted, p) {
  if (sorted.length === 0) return 0;
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
  return Math.round(sorted[idx]);
}

function writeGithubOutput(key, value) {
  const outputPath = process.env.GITHUB_OUTPUT;
  if (!outputPath) return;
  fs.appendFileSync(outputPath, `${key}=${value}\n`, 'utf8');
}

async function createGeminiClient(apiKey) {
  const { GoogleGenAI } = await import('@google/genai');
  return new GoogleGenAI({
    apiKey,
    httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
  });
}

async function callGeminiOnce(ai, model, prompt, timeoutMs) {
  const start = performance.now();
  const controller = new AbortController();
  try {
    const timeoutPromise = new Promise((_, reject) => {
      const id = setTimeout(() => reject(new Error(`Gemini request timed out after ${timeoutMs}ms`)), timeoutMs);
      controller.signal.addEventListener('abort', () => clearTimeout(id), { once: true });
    });
    const interaction = await Promise.race([
      ai.interactions.create({
        model,
        input: prompt,
        system_instruction: 'Online canary worker executing a real inference check. Reply concisely and factually.',
        generation_config: { thinking_level: model === 'gemini-helium' ? 'minimal' : 'low' },
        store: false,
      }),
      timeoutPromise,
    ]);
    const text = (interaction.output_text ?? '').trim();
    if (!text) throw new Error(`Empty output returned from ${model}`);
    return {
      output: text,
      interactionId: interaction.id ?? null,
      latencyMs: Math.max(1, Math.round(performance.now() - start)),
    };
  } finally {
    controller.abort();
  }
}

function flushBufferedLines(filePath, lines) {
  if (lines.length === 0) return;
  const payload = lines.map((obj) => JSON.stringify(obj)).join('\n') + '\n';
  const fd = fs.openSync(filePath, 'a');
  try {
    fs.writeSync(fd, payload, null, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  lines.length = 0;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const plan = validateAndPlan(opts);

  if (opts.dryRunGates) {
    console.log(JSON.stringify({
      status: 'gates_validated_dry_run',
      simulatedInferenceCalls: 0,
      receiptsEmitted: 0,
      plan: {
        mode: plan.mode,
        model: plan.model,
        totalTasks: plan.totalTasks,
        batchSize: plan.batchSize,
        concurrency: plan.concurrency,
        matrixShards: plan.matrixShards,
        shardIndex: plan.shardIndex,
        shardTaskCount: plan.shardTasks.length,
        timeoutMs: plan.timeoutMs,
        rpmLimit: plan.rpmLimit,
        tpmLimit: plan.tpmLimit,
        maxBudgetUsd: plan.maxBudgetUsd,
      },
    }, null, 2));
    return;
  }

  const apiKey = (process.env.GEMINI_API_KEY ?? '').trim();
  if (!apiKey || apiKey === 'MY_GEMINI_API_KEY') {
    console.error('ERROR: GEMINI_API_KEY is missing or placeholder. Refusing dispatch (0 simulated workers).');
    process.exit(1);
  }

  const ai = await createGeminiClient(apiKey);

  if (opts.preflight) {
    const probe = await callGeminiOnce(ai, plan.model, 'Admission probe: reply ADMITTED.', plan.timeoutMs);
    console.log(`Preflight OK: model=${plan.model} latencyMs=${probe.latencyMs} interactionId=${probe.interactionId ?? 'n/a'}`);
    writeGithubOutput('shards_json', JSON.stringify(plan.shards));
    writeGithubOutput('shard_count', String(plan.matrixShards));
    writeGithubOutput('total_tasks', String(plan.totalTasks));
    writeGithubOutput('run_id', plan.runId);
    return;
  }

  fs.mkdirSync(plan.outDir, { recursive: true });
  const walPath = path.join(plan.outDir, 'wal.jsonl');
  const dlqPath = path.join(plan.outDir, 'dlq.jsonl');
  const manifestPath = path.join(plan.outDir, 'manifest.json');

  const pacer = new SlidingWindowPacer(plan.rpmLimit, plan.tpmLimit);
  const walBuffer = [];
  const dlqBuffer = [];
  const latencies = [];
  let completed = 0;
  let dlq = 0;
  let queuedPreserved = 0;
  let inputTokensTotal = 0;
  let outputTokensTotal = 0;
  let dailyQuotaParked = false;
  let budgetParked = false;
  let cursor = 0;
  const startedAt = new Date().toISOString();
  const wallStart = Date.now();

  const estimatedCostUsd = () =>
    (inputTokensTotal / 1_000_000) * 0.10 + (outputTokensTotal / 1_000_000) * 0.40;

  const workerCount = Math.min(plan.concurrency, Math.max(1, plan.shardTasks.length));
  const runWorker = async () => {
    while (true) {
      if (dailyQuotaParked || budgetParked) break;
      const idx = cursor++;
      if (idx >= plan.shardTasks.length) break;
      const task = plan.shardTasks[idx];
      const estIn = estimateTokens(task.prompt);

      if (plan.maxBudgetUsd > 0 && estimatedCostUsd() >= plan.maxBudgetUsd) {
        budgetParked = true;
        queuedPreserved += plan.shardTasks.length - idx;
        break;
      }

      let lastErr = null;
      let lastReason = 'UNKNOWN';
      let succeeded = false;

      for (let attempt = 1; attempt <= plan.maxRetries + 1; attempt++) {
        if (dailyQuotaParked || budgetParked) break;
        await pacer.waitForSlot(estIn + 128);
        try {
          const res = await callGeminiOnce(ai, plan.model, task.prompt, plan.timeoutMs);
          const estOut = estimateTokens(res.output);
          inputTokensTotal += estIn;
          outputTokensTotal += estOut;
          latencies.push(res.latencyMs);
          const promptHash = sha256Hex(task.prompt);
          const outputHash = sha256Hex(res.output);
          const receiptHash = sha256Hex(JSON.stringify({
            runId: plan.runId,
            taskId: task.taskId,
            model: plan.model,
            promptHash,
            outputHash,
            interactionId: res.interactionId,
          }));
          walBuffer.push({
            runId: plan.runId,
            taskId: task.taskId,
            sequence: task.sequence,
            batchId: task.batchId,
            status: 'completed',
            provider: 'google-ai-studio',
            model: plan.model,
            interactionId: res.interactionId,
            latencyMs: res.latencyMs,
            attempts: attempt,
            promptHash,
            outputHash,
            receiptHash,
            output: res.output,
            completedAt: new Date().toISOString(),
          });
          completed += 1;
          if (walBuffer.length >= 20) flushBufferedLines(walPath, walBuffer);
          succeeded = true;
          break;
        } catch (err) {
          lastErr = err instanceof Error ? err.message : String(err);
          lastReason = classifyError(lastErr);
          if (lastReason === 'RPD_EXHAUSTED') {
            dailyQuotaParked = true;
            queuedPreserved += 1;
            break;
          }
          if (attempt <= plan.maxRetries) {
            await new Promise((r) => setTimeout(r, Math.min(5000, 350 * Math.pow(2, attempt - 1))));
          }
        }
      }

      if (!succeeded && !dailyQuotaParked && !budgetParked) {
        dlq += 1;
        dlqBuffer.push({
          runId: plan.runId,
          taskId: task.taskId,
          sequence: task.sequence,
          batchId: task.batchId,
          status: 'dlq',
          reasonCode: lastReason,
          model: plan.model,
          errorMessage: lastErr,
          failedAt: new Date().toISOString(),
        });
        if (dlqBuffer.length >= 20) flushBufferedLines(dlqPath, dlqBuffer);
      }
    }
  };

  await Promise.all(Array.from({ length: workerCount }, () => runWorker()));
  flushBufferedLines(walPath, walBuffer);
  flushBufferedLines(dlqPath, dlqBuffer);

  const sorted = [...latencies].sort((a, b) => a - b);
  const elapsedMs = Math.max(1, Date.now() - wallStart);
  const walRaw = fs.existsSync(walPath) ? fs.readFileSync(walPath, 'utf8') : '';
  const manifest = {
    runId: plan.runId,
    provider: 'google-ai-studio',
    model: plan.model,
    mode: plan.mode,
    shardIndex: plan.shardIndex,
    matrixShards: plan.matrixShards,
    batchSize: plan.batchSize,
    concurrencyRequested: plan.concurrency,
    concurrencyEffective: workerCount,
    timeoutMs: plan.timeoutMs,
    rpmLimit: plan.rpmLimit,
    tpmLimit: plan.tpmLimit,
    maxBudgetUsd: plan.maxBudgetUsd,
    estimatedCostUsd: Number(estimatedCostUsd().toFixed(6)),
    inputTokensTotal,
    outputTokensTotal,
    counts: {
      shardTotal: plan.shardTasks.length,
      completed,
      dlq,
      queuedPreserved,
    },
    parkedReason: dailyQuotaParked ? 'RPD_EXHAUSTED' : budgetParked ? 'BUDGET_CEILING' : null,
    throughputTasksPerSec: Number((completed / (elapsedMs / 1000)).toFixed(3)),
    latencyMs: {
      p50: percentile(sorted, 0.5),
      p95: percentile(sorted, 0.95),
      p99: percentile(sorted, 0.99),
    },
    walSha256: sha256Hex(walRaw),
    startedAt,
    finishedAt: new Date().toISOString(),
    simulatedWorkers: 0,
  };

  fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2), 'utf8');
  console.log(JSON.stringify(manifest, null, 2));
}

main().catch((err) => {
  console.error('FATAL:', err instanceof Error ? err.message : err);
  process.exit(1);
});
