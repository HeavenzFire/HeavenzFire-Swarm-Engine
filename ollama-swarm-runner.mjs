import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { performance } from 'node:perf_hooks';

export const MODEL = 'gemma3:1b';
export const ROUTE = 'http://127.0.0.1:11434/api/generate';
const TASK_TYPES = [
  'extract_ticket', 'extract_status', 'extract_owner', 'extract_region',
  'extract_priority', 'extract_service', 'extract_queue', 'extract_environment',
  'lowercase', 'multiplication'
];

export function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest('hex');
}

export function makeTask(runId, wave, sequence, shardCount = 1) {
  const taskId = `hf-${runId}-w${wave}-t${String(sequence).padStart(5, '0')}`;
  const agentId = `agent-${runId}-w${wave}-${String(sequence).padStart(5, '0')}`;
  const seed = Buffer.from(sha256(`${runId}|${wave}|${sequence}`), 'hex');
  const pick = (index, min, max) => min + (seed[index] % (max - min + 1));
  if (!Number.isInteger(shardCount) || shardCount < 1) throw new Error('invalid_task_shard_count');
  const type = TASK_TYPES[Math.floor((sequence - 1) / shardCount) % TASK_TYPES.length];
  let problem;
  let expectedAnswer;
  let problemData;

  switch (type) {
    case 'extract_ticket':
    case 'extract_status':
    case 'extract_owner':
    case 'extract_region':
    case 'extract_priority':
    case 'extract_service':
    case 'extract_queue':
    case 'extract_environment': {
      const record = {
        ticket: `HF-${pick(7, 1000, 9999)}`,
        status: ['active', 'paused', 'pending', 'closed'][pick(6, 0, 3)],
        owner: `worker-${pick(8, 1, 48)}`,
        region: ['north', 'south', 'east', 'west'][pick(18, 0, 3)],
        priority: ['P0', 'P1', 'P2'][pick(19, 0, 2)],
        service: ['billing', 'identity', 'search', 'storage'][pick(20, 0, 3)],
        queue: ['triage', 'ops', 'support', 'batch'][pick(21, 0, 3)],
        environment: ['prod', 'staging', 'dev', 'test'][pick(22, 0, 3)]
      };
      const field = type.replace('extract_', '');
      problemData = { record, field };
      problem = `Extract the exact string value of the "${field}" field from this JSON record: ${JSON.stringify(record)}`;
      expectedAnswer = record[field];
      break;
    }
    case 'lowercase': {
      const words = ['ALPHA', 'BRAVO', 'CHARLIE', 'DELTA'];
      const token = words[pick(12, 0, words.length - 1)];
      problemData = { token };
      problem = `Convert the entire word ${token} to lowercase. Preserve every letter.`;
      expectedAnswer = token.toLowerCase();
      break;
    }
    case 'multiplication': {
      const a = pick(14, 2, 12), b = pick(15, 2, 12);
      problemData = { a, b };
      problem = `Calculate ${a} multiplied by ${b}.`;
      expectedAnswer = String(a * b);
      break;
    }
    default:
      throw new Error('unknown_task_type');
  }

  const context = `Independent ${type} task ${sequence} in wave ${wave}. ${problem}`;
  const contextSha256 = sha256(context);
  const challenge = sha256(`${runId}|${wave}|${sequence}|${contextSha256}`).slice(0, 24);
  const expectedOutput = JSON.stringify({ answer: expectedAnswer });
  return {
    runId, wave, sequence, taskId, agentId, domain: type, context, contextSha256,
    challenge, problemData, expectedAnswer, expectedOutput,
    prompt: `Solve the task. ${problem} Return exactly one JSON object with one string field named "answer". Do not include the expected answer from memory or add any other fields.`
  };
}

export function exactOutputCheck(output, task) {
  try {
    const value = JSON.parse(String(output).trim());
    if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
    const keys = Object.keys(value);
    if (keys.length !== 1 || keys[0] !== 'answer' || typeof value.answer !== 'string') return false;
    return value.answer.trim() === task.expectedAnswer.trim();
  } catch {
    return false;
  }
}

export function sealReceipt(fields, previousHash = null) {
  const unsigned = { ...fields, previous_receipt_sha256: previousHash };
  return { ...unsigned, receipt_sha256: sha256(JSON.stringify(unsigned)) };
}

export function verifyReceipt(receipt, expectedPreviousHash = null) {
  if (!receipt || receipt.previous_receipt_sha256 !== expectedPreviousHash) return false;
  const { receipt_sha256: supplied, ...unsigned } = receipt;
  return typeof supplied === 'string' && supplied === sha256(JSON.stringify(unsigned));
}

export function readWal(walPath) {
  const receipts = [];
  let previousHash = null;
  if (!fs.existsSync(walPath)) return { receipts, previousHash };
  const lines = fs.readFileSync(walPath, 'utf8').split(/\r?\n/);
  for (const line of lines) {
    if (!line.trim()) continue;
    const receipt = JSON.parse(line);
    if (!verifyReceipt(receipt, previousHash)) throw new Error('receipt_chain_integrity_failure');
    receipts.push(receipt);
    previousHash = receipt.receipt_sha256;
  }
  return { receipts, previousHash };
}

function atomicJson(filePath, value) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const temp = filePath + '.tmp-' + process.pid;
  const fd = fs.openSync(temp, 'w');
  try { fs.writeFileSync(fd, JSON.stringify(value, null, 2) + '\n', 'utf8'); fs.fsyncSync(fd); }
  finally { fs.closeSync(fd); }
  fs.renameSync(temp, filePath);
}

function appendWal(filePath, receipt) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const fd = fs.openSync(filePath, 'a');
  try { fs.writeSync(fd, JSON.stringify(receipt) + '\n', null, 'utf8'); fs.fsyncSync(fd); }
  finally { fs.closeSync(fd); }
}

export function normalizeModelDigest(value) {
  if (typeof value !== 'string') return null;
  const raw = value.startsWith('sha256:') ? value.slice(7) : value;
  return /^[a-f0-9]{64}$/i.test(raw) ? 'sha256:' + raw.toLowerCase() : null;
}

async function modelDigest(fetchImpl) {
  const response = await fetchImpl('http://127.0.0.1:11434/api/tags', { signal: AbortSignal.timeout(15000) });
  if (!response.ok) throw new Error('ollama_tags_http_' + response.status);
  const body = await response.json();
  const models = Array.isArray(body.models) ? body.models : [];
  const entry = models.find((item) => item.name === MODEL);
  const normalized = normalizeModelDigest(entry?.digest);
  if (!entry || !normalized) {
    const observed = models.map((item) => ({
      name: item.name,
      digest_length: typeof item.digest === 'string' ? item.digest.length : null,
      digest_prefix: typeof item.digest === 'string' ? item.digest.slice(0, 7) : null
    }));
    throw new Error('gemma_model_or_digest_not_verified:' + JSON.stringify(observed));
  }
  return normalized;
}

export async function runShard({
  runId, wave, shard, shardCount, evidenceDir = 'evidence',
  fetchImpl = fetch, maxAttempts = 3, replayDlq = false
}) {
  if (!/^[A-Za-z0-9_-]{3,64}$/.test(runId)) throw new Error('invalid_run_id');
  if (![100, 144, 1000, 10000].includes(wave)) throw new Error('invalid_wave');
  if (!Number.isInteger(shard) || !Number.isInteger(shardCount) || shardCount < 1 || shard < 0 || shard >= shardCount) {
    throw new Error('invalid_shard');
  }
  const started = new Date().toISOString();
  const tRun = performance.now();
  fs.mkdirSync(evidenceDir, { recursive: true });
  const walPath = path.join(evidenceDir, 'receipts.jsonl');
  const checkpointPath = path.join(evidenceDir, 'checkpoint.json');
  const dlqPath = path.join(evidenceDir, 'dlq.jsonl');
  const recovered = readWal(walPath);
  let previousHash = recovered.previousHash;
  const completed = new Set(recovered.receipts.filter((r) => r.status === 'completed' && r.exact_output_check).map((r) => r.task_id));
  const existingDlq = new Map();
  if (fs.existsSync(dlqPath)) {
    for (const line of fs.readFileSync(dlqPath, 'utf8').split(/\r?\n/)) {
      if (!line.trim()) continue;
      const item = JSON.parse(line);
      existingDlq.set(item.task_id, item);
    }
  }
  const digest = await modelDigest(fetchImpl);
  const taskCount = Math.ceil((wave - shard) / shardCount);
  const tasks = Array.from({ length: taskCount }, (_, i) => makeTask(runId, wave, shard + 1 + i * shardCount, shardCount));
  const taskLatencies = recovered.receipts.filter((r) => r.inference_executed).map((r) => r.latency_ms);
  const failedTasks = new Map(existingDlq);
  for (const id of completed) failedTasks.delete(id);
  let newlyAttempted = 0;
  const logProgress = processed => {
    if (processed % 10 === 0 || processed === tasks.length) console.log(JSON.stringify({
      event: 'shard_progress', run_id: runId, wave, shard_id: shard, shard_count: shardCount,
      processed, task_count: tasks.length, completed: completed.size, dlq: failedTasks.size,
      inference_calls: taskLatencies.length
    }));
  };

  for (let taskIndex = 0; taskIndex < tasks.length; taskIndex++) {
    const task = tasks[taskIndex];
    if (completed.has(task.taskId)) {
      failedTasks.delete(task.taskId);
      logProgress(taskIndex + 1);
      continue;
    }
    if (failedTasks.has(task.taskId) && !replayDlq) { logProgress(taskIndex + 1); continue; }
    newlyAttempted++;
    let success = false;
    let lastError = 'exact_output_mismatch';
    for (let attempt = 1; attempt <= maxAttempts && !success; attempt++) {
      const startAt = new Date().toISOString();
      const t0 = performance.now();
      let output = '';
      let inferenceExecuted = false;
      let modelName = MODEL;
      let errorMessage = null;
      try {
        const response = await fetchImpl(ROUTE, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            model: MODEL, prompt: task.prompt, format: { type: 'object', properties: { answer: { type: 'string' } }, required: ['answer'], additionalProperties: false }, keep_alive: '5m', stream: false,
            options: { temperature: 0, seed: task.sequence, num_ctx: 512, num_predict: 64 }
          }),
          signal: AbortSignal.timeout(60000)
        });
        if (!response.ok) throw new Error('ollama_generate_http_' + response.status);
        const result = await response.json();
        modelName = result.model || MODEL;
        output = String(result.response || '').trim();
        inferenceExecuted = result.done === true && modelName === MODEL && output.length > 0;
        if (!inferenceExecuted) throw new Error('ollama_inference_not_confirmed');
      } catch (error) {
        errorMessage = error instanceof Error ? error.message : String(error);
      }
      const endAt = new Date().toISOString();
      const latency = Math.max(1, Math.round(performance.now() - t0));
      const exact = inferenceExecuted && exactOutputCheck(output, task);
      const status = exact ? 'completed' : 'failed';
      lastError = exact ? '' : (errorMessage || 'exact_output_mismatch');
      const fields = {
        schema: 'heavenzfire.ollama-inference-receipt.v1',
        run_id: runId, wave, shard_id: shard, shard_count: shardCount,
        agent_id: task.agentId, task_id: task.taskId, task_sequence: task.sequence,
        independent_context: task.context, context_sha256: task.contextSha256,
        model: MODEL, model_digest: digest, provider_route: ROUTE,
        start_at: startAt, end_at: endAt, latency_ms: latency,
        status, inference_executed: inferenceExecuted,
        output, output_sha256: sha256(output),
        expected_output: task.expectedOutput, exact_output_check: exact,
        task_type: task.domain,
        quality_check: exact ? 'task-specific-answer-check' : 'failed',
        attempt, gemini_calls: 0, paid_calls: 0, error: lastError || null
      };
      const receipt = sealReceipt(fields, previousHash);
      appendWal(walPath, receipt);
      previousHash = receipt.receipt_sha256;
      if (inferenceExecuted) taskLatencies.push(latency);
      if (exact) {
        success = true;
        completed.add(task.taskId);
        failedTasks.delete(task.taskId);
      }
      const checkpoint = {
        schema: 'heavenzfire.ollama-checkpoint.v1', run_id: runId, wave,
        shard_id: shard, shard_count: shardCount,
        completed_task_ids: [...completed].sort(),
        dlq_task_ids: [...failedTasks.keys()].sort(),
        last_task_id: task.taskId, receipt_count: countWalLines(walPath),
        inference_count: taskLatencies.length, last_receipt_sha256: previousHash,
        updated_at: endAt, wal_sha256: sha256(fs.readFileSync(walPath, 'utf8'))
      };
      atomicJson(checkpointPath, checkpoint);
    }
    if (!success) {
      failedTasks.set(task.taskId, {
        task_id: task.taskId, agent_id: task.agentId, run_id: runId,
        wave, shard_id: shard, task_type: task.domain, model: MODEL, model_digest: digest,
        provider_route: ROUTE, attempts: maxAttempts, last_error: lastError,
        status: 'dlq', gemini_calls: 0, paid_calls: 0,
        updated_at: new Date().toISOString()
      });
    }
    fs.writeFileSync(dlqPath, [...failedTasks.values()].map((item) => JSON.stringify(item)).join('\n') + (failedTasks.size ? '\n' : ''), 'utf8');
    atomicJson(checkpointPath, {
      schema: 'heavenzfire.ollama-checkpoint.v1', run_id: runId, wave,
      shard_id: shard, shard_count: shardCount,
      completed_task_ids: [...completed].sort(), dlq_task_ids: [...failedTasks.keys()].sort(),
      last_task_id: task.taskId, receipt_count: countWalLines(walPath),
      inference_count: taskLatencies.length, last_receipt_sha256: previousHash,
      updated_at: new Date().toISOString(), wal_sha256: sha256(fs.readFileSync(walPath, 'utf8'))
    });
    logProgress(taskIndex + 1);
  }

  fs.writeFileSync(dlqPath, [...failedTasks.values()].map((item) => JSON.stringify(item)).join('\n') + (failedTasks.size ? '\n' : ''), 'utf8');
  const finalWal = readWal(walPath);
  const inferenceReceipts = finalWal.receipts.filter((r) => r.inference_executed);
  const sorted = inferenceReceipts.map((r) => r.latency_ms).sort((a, b) => a - b);
  const percentile = (p) => sorted.length ? sorted[Math.min(sorted.length - 1, Math.ceil(p * sorted.length) - 1)] : null;
  const dlqCount = failedTasks.size;
  const completedCount = completed.size;
  const ended = new Date().toISOString();
  const totalMs = Math.max(1, Math.round(performance.now() - tRun));
  const summary = {
    schema: 'heavenzfire.ollama-shard-summary.v1', run_id: runId, wave,
    shard_id: shard, shard_count: shardCount, model: MODEL, model_digest: digest,
    attempted_count: tasks.length, newly_attempted_count: newlyAttempted,
    completed_count: completedCount, failed_count: dlqCount, dlq_count: dlqCount,
    inference_count: inferenceReceipts.length, receipt_count: finalWal.receipts.length,
    actual_concurrency: 1, started_at: started, ended_at: ended,
    total_ms: totalMs, tasks_per_second: completedCount / (totalMs / 1000),
    p50_latency_ms: percentile(0.50), p95_latency_ms: percentile(0.95), p99_latency_ms: percentile(0.99),
    gemini_calls: 0, paid_calls: 0,
    receipts_sha256: sha256(fs.readFileSync(walPath, 'utf8')),
    checkpoint_sha256: fs.existsSync(checkpointPath) ? sha256(fs.readFileSync(checkpointPath, 'utf8')) : null
  };
  atomicJson(path.join(evidenceDir, 'summary.json'), summary);
  return summary;
}

function countWalLines(filePath) {
  if (!fs.existsSync(filePath)) return 0;
  return fs.readFileSync(filePath, 'utf8').split(/\r?\n/).filter(Boolean).length;
}

function argsFrom(argv) {
  const values = {};
  for (const arg of argv.slice(2)) {
    const match = arg.match(/^--([^=]+)=(.*)$/);
    if (match) values[match[1]] = match[2];
  }
  return values;
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  const args = argsFrom(process.argv);
  runShard({
    runId: args['run-id'] || process.env.HF_LOGICAL_RUN_ID,
    wave: Number(args.wave), shard: Number(args.shard), shardCount: Number(args['shard-count']),
    evidenceDir: args['evidence-dir'] || 'evidence',
    replayDlq: args['replay-dlq'] === 'true'
  }).then((summary) => {
    console.log(JSON.stringify(summary));
    if (summary.dlq_count > 0 || summary.completed_count !== summary.attempted_count) process.exitCode = 1;
  }).catch((error) => {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  });
}
