import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

export const SWARM_DATA_DIR = path.resolve(process.cwd(), '.swarm-data');
export const RUNS_DIR = path.join(SWARM_DATA_DIR, 'runs');

export function sha256Hex(input) {
  return crypto.createHash('sha256').update(input, 'utf8').digest('hex');
}

export function sanitizeRunId(runId) {
  if (!/^[a-zA-Z0-9_-]{3,64}$/.test(runId)) {
    throw new Error(`Invalid runId: ${runId}`);
  }
  return runId;
}

export function atomicWriteJson(filePath, value) {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true });
  const tmp = `${filePath}.tmp-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
  const fd = fs.openSync(tmp, 'w');
  try {
    fs.writeSync(fd, JSON.stringify(value, null, 2), 0, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  fs.renameSync(tmp, filePath);
}

export function appendWalLine(walPath, receipt) {
  fs.mkdirSync(path.dirname(walPath), { recursive: true });
  const fd = fs.openSync(walPath, 'a');
  try {
    fs.writeSync(fd, `${JSON.stringify(receipt)}\n`, null, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}

export function recoverWal(walPath) {
  const completedByTaskId = new Map();
  const dlqByTaskId = new Map();
  let truncatedLinesDiscarded = 0;

  if (!fs.existsSync(walPath)) {
    return { completedByTaskId, dlqByTaskId, truncatedLinesDiscarded };
  }

  const lines = fs.readFileSync(walPath, 'utf8').split(/\r?\n/);
  for (const raw of lines) {
    const trimmed = raw.trim();
    if (!trimmed) continue;
    try {
      const rec = JSON.parse(trimmed);
      if (!rec || typeof rec.taskId !== 'string' || typeof rec.receiptHash !== 'string') {
        truncatedLinesDiscarded++;
        continue;
      }
      if (rec.status === 'completed') {
        completedByTaskId.set(rec.taskId, rec);
        dlqByTaskId.delete(rec.taskId);
      } else if (rec.status === 'dlq' && !completedByTaskId.has(rec.taskId)) {
        dlqByTaskId.set(rec.taskId, rec);
      }
    } catch {
      truncatedLinesDiscarded++;
    }
  }

  return { completedByTaskId, dlqByTaskId, truncatedLinesDiscarded };
}

export function createSignedReceipt(params) {
  const promptHash = sha256Hex(params.prompt);
  const outputHash = sha256Hex(params.output);
  const completedAt = params.completedAt ?? new Date().toISOString();
  const unsigned = {
    runId: params.runId,
    taskId: params.taskId,
    sequence: params.sequence,
    status: params.status,
    providerId: params.providerId,
    providerKind: params.providerKind,
    model: params.model,
    prompt: params.prompt,
    output: params.output,
    promptHash,
    outputHash,
    interactionId: params.interactionId ?? null,
    latencyMs: params.latencyMs,
    attempts: params.attempts,
    errorMessage: params.errorMessage ?? null,
    completedAt,
  };
  const receiptHash = sha256Hex(
    JSON.stringify({
      runId: unsigned.runId,
      taskId: unsigned.taskId,
      sequence: unsigned.sequence,
      status: unsigned.status,
      providerId: unsigned.providerId,
      providerKind: unsigned.providerKind,
      model: unsigned.model,
      promptHash: unsigned.promptHash,
      outputHash: unsigned.outputHash,
      interactionId: unsigned.interactionId,
      latencyMs: unsigned.latencyMs,
      attempts: unsigned.attempts,
      errorMessage: unsigned.errorMessage,
      completedAt: unsigned.completedAt,
    })
  );
  return { ...unsigned, receiptHash };
}

export function computeBackoffMs(attempt, baseDelayMs = 350, maxDelayMs = 15000) {
  const exp = Math.min(maxDelayMs, baseDelayMs * Math.pow(2, Math.max(0, attempt - 1)));
  const jitter = exp * 0.2 * (Math.random() * 2 - 1);
  return Math.max(50, Math.round(exp + jitter));
}

export async function runBoundedSwarm({
  runId,
  name,
  tasks,
  admittedNodes,
  executeTask,
  requestedWorkers = 12,
  maxRetries = 2,
  baseBackoffMs = 350,
  includeDlqOnResume = false,
  onProgress,
}) {
  const safeId = sanitizeRunId(runId);
  const runDir = path.join(RUNS_DIR, safeId);
  const metaPath = path.join(runDir, 'meta.json');
  const manifestPath = path.join(runDir, 'manifest.json');
  const walPath = path.join(runDir, 'wal.jsonl');

  const operationalSlots = admittedNodes.reduce((acc, n) => acc + (n.operationalSlots || 0), 0);
  const effectiveConcurrency = Math.min(requestedWorkers, operationalSlots);
  if (admittedNodes.length === 0 || effectiveConcurrency <= 0) {
    throw new Error('Admission rejected: 0 operational inference slots available.');
  }

  const recovery = recoverWal(walPath);
  const pending = tasks.filter((t) => {
    if (recovery.completedByTaskId.has(t.taskId)) return false;
    if (!includeDlqOnResume && recovery.dlqByTaskId.has(t.taskId)) return false;
    return true;
  });

  const existingMeta = fs.existsSync(metaPath)
    ? JSON.parse(fs.readFileSync(metaPath, 'utf8'))
    : null;
  const now = new Date().toISOString();
  const meta = {
    runId: safeId,
    name: name ?? existingMeta?.name ?? `Swarm Run ${safeId}`,
    totalTasks: tasks.length,
    requestedWorkers,
    maxRetries,
    baseBackoffMs,
    taskTimeoutMs: existingMeta?.taskTimeoutMs ?? 20000,
    promptTemplate: existingMeta?.promptTemplate ?? '',
    status: 'running',
    createdAt: existingMeta?.createdAt ?? now,
    updatedAt: now,
    startedAt: existingMeta?.startedAt ?? now,
    finishedAt: null,
    activeElapsedMs: existingMeta?.activeElapsedMs ?? 0,
    effectiveConcurrency,
    admittedSlotsAtStart: operationalSlots,
    lastError: null,
  };

  atomicWriteJson(metaPath, meta);
  if (!fs.existsSync(manifestPath)) {
    atomicWriteJson(manifestPath, tasks);
  }

  const weightedNodes = [];
  for (const node of admittedNodes) {
    for (let i = 0; i < Math.max(1, node.operationalSlots); i++) {
      weightedNodes.push(node);
    }
  }
  const cooldownUntil = new Map();
  let cursor = 0;
  let nodeCursor = 0;
  let aborted = false;
  const startEpoch = Date.now();

  const pickNode = () => {
    const t = Date.now();
    for (let i = 0; i < weightedNodes.length; i++) {
      const candidate = weightedNodes[(nodeCursor + i) % weightedNodes.length];
      if ((cooldownUntil.get(candidate.id) ?? 0) <= t) {
        nodeCursor = (nodeCursor + i + 1) % weightedNodes.length;
        return candidate;
      }
    }
    const fallback = weightedNodes[nodeCursor % weightedNodes.length];
    nodeCursor = (nodeCursor + 1) % weightedNodes.length;
    return fallback;
  };

  const handleSig = () => {
    aborted = true;
  };
  process.once('SIGINT', handleSig);
  process.once('SIGTERM', handleSig);

  const worker = async () => {
    while (!aborted) {
      const idx = cursor++;
      if (idx >= pending.length) break;
      const task = pending[idx];
      let lastErr = 'Unknown error';

      for (let attempt = 1; attempt <= maxRetries + 1; attempt++) {
        if (aborted) break;
        const node = pickNode();
        const t0 = performance.now();
        try {
          const res = await executeTask(node, task);
          if (aborted) break;
          const receipt = createSignedReceipt({
            runId: safeId,
            taskId: task.taskId,
            sequence: task.sequence,
            status: 'completed',
            providerId: node.id,
            providerKind: node.provider,
            model: res.model ?? node.model,
            prompt: task.prompt,
            output: res.output,
            interactionId: res.interactionId ?? null,
            latencyMs: res.latencyMs ?? Math.max(1, Math.round(performance.now() - t0)),
            attempts: attempt,
            errorMessage: null,
          });
          appendWalLine(walPath, receipt);
          recovery.completedByTaskId.set(task.taskId, receipt);
          recovery.dlqByTaskId.delete(task.taskId);
          onProgress?.({
            completed: recovery.completedByTaskId.size,
            dlq: recovery.dlqByTaskId.size,
            total: tasks.length,
            receipt,
          });
          break;
        } catch (err) {
          lastErr = err instanceof Error ? err.message : String(err);
          meta.lastError = `${task.taskId} (${node.id}): ${lastErr}`;
          if (/503|429|RESOURCE_EXHAUSTED|timed out/i.test(lastErr)) {
            cooldownUntil.set(node.id, Date.now() + 5000);
          }
          if (attempt <= maxRetries && !aborted) {
            await new Promise((r) => setTimeout(r, computeBackoffMs(attempt, baseBackoffMs)));
          } else if (!aborted) {
            const dlqReceipt = createSignedReceipt({
              runId: safeId,
              taskId: task.taskId,
              sequence: task.sequence,
              status: 'dlq',
              providerId: node.id,
              providerKind: node.provider,
              model: node.model,
              prompt: task.prompt,
              output: '',
              interactionId: null,
              latencyMs: Math.max(1, Math.round(performance.now() - t0)),
              attempts: attempt,
              errorMessage: lastErr,
            });
            appendWalLine(walPath, dlqReceipt);
            recovery.dlqByTaskId.set(task.taskId, dlqReceipt);
            onProgress?.({
              completed: recovery.completedByTaskId.size,
              dlq: recovery.dlqByTaskId.size,
              total: tasks.length,
              receipt: dlqReceipt,
            });
          }
        }
      }
    }
  };

  await Promise.all(Array.from({ length: effectiveConcurrency }, () => worker()));

  process.removeListener('SIGINT', handleSig);
  process.removeListener('SIGTERM', handleSig);

  meta.activeElapsedMs += Date.now() - startEpoch;
  meta.updatedAt = new Date().toISOString();
  meta.status = aborted ? 'paused' : 'completed';
  if (!aborted) {
    meta.finishedAt = meta.updatedAt;
  }
  atomicWriteJson(metaPath, meta);

  return {
    meta,
    completedCount: recovery.completedByTaskId.size,
    dlqCount: recovery.dlqByTaskId.size,
    truncatedLinesDiscarded: recovery.truncatedLinesDiscarded,
  };
}
