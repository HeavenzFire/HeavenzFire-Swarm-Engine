import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const TASK_TYPES = [
  'extract_ticket', 'extract_status', 'extract_owner', 'extract_region',
  'extract_priority', 'extract_service', 'extract_queue', 'extract_environment',
  'lowercase', 'multiplication'
];

export function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest('hex');
}

export function makeExpectedTask(runId, wave, sequence, shardCount = 1) {
  const taskId = `hf-${runId}-w${wave}-t${String(sequence).padStart(5, '0')}`;
  const agentId = `agent-${runId}-w${wave}-${String(sequence).padStart(5, '0')}`;
  const seed = Buffer.from(sha256(`${runId}|${wave}|${sequence}`), 'hex');
  const pick = (index, min, max) => min + (seed[index] % (max - min + 1));
  if (!Number.isInteger(shardCount) || shardCount < 1) throw new Error('invalid_task_shard_count');
  const domain = TASK_TYPES[Math.floor((sequence - 1) / shardCount) % TASK_TYPES.length];
  let problem;
  let expectedAnswer;
  switch (domain) {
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
      const field = domain.replace('extract_', '');
      problem = `Extract the exact string value of the "${field}" field from this JSON record: ${JSON.stringify(record)}`;
      expectedAnswer = record[field];
      break;
    }
    case 'lowercase': {
      const words = ['ALPHA', 'BRAVO', 'CHARLIE', 'DELTA'];
      const token = words[pick(12, 0, words.length - 1)];
      problem = `Convert the entire word ${token} to lowercase. Preserve every letter.`;
      expectedAnswer = token.toLowerCase();
      break;
    }
    case 'multiplication': {
      const a = pick(14, 2, 12), b = pick(15, 2, 12);
      problem = `Calculate ${a} multiplied by ${b}.`;
      expectedAnswer = String(a * b);
      break;
    }
    default:
      throw new Error('unknown_task_type');
  }
  const context = `Independent ${domain} task ${sequence} in wave ${wave}. ${problem}`;
  const contextSha256 = sha256(context);
  return {
    taskId, agentId, domain, context, contextSha256, expectedAnswer,
    expectedOutput: JSON.stringify({ answer: expectedAnswer })
  };
}

export function verifyAnswer(output, task) {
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

function verifyReceipt(receipt, previousHash) {
  if (receipt.previous_receipt_sha256 !== previousHash) return false;
  const { receipt_sha256, ...unsigned } = receipt;
  return typeof receipt_sha256 === 'string' && receipt_sha256 === sha256(JSON.stringify(unsigned));
}

function readLines(file) {
  if (!fs.existsSync(file)) return [];
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
}
function percentile(values, p) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted.length ? sorted[Math.min(sorted.length - 1, Math.ceil(p * sorted.length) - 1)] : null;
}
function maxOverlap(intervals) {
  const events = [];
  for (const item of intervals) {
    const start = Date.parse(item.start_at), end = Date.parse(item.end_at);
    if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) throw new Error('invalid_inference_time_range');
    events.push([start, 1], [end, -1]);
  }
  events.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  let active = 0, maximum = 0;
  for (const [, delta] of events) { active += delta; maximum = Math.max(maximum, active); }
  return maximum;
}
function verifyExact(receipt, expectedTask) {
  if (sha256(receipt.output) !== receipt.output_sha256) return false;
  if (!receipt.exact_output_check || receipt.expected_output !== expectedTask.expectedOutput ||
      receipt.task_type !== expectedTask.domain || receipt.quality_check !== 'task-specific-answer-check') return false;
  return verifyAnswer(receipt.output, expectedTask);
}

function parseArgs(argv) {
  const out = {};
  for (const raw of argv.slice(2)) {
    const m = raw.match(/^--([^=]+)=(.*)$/);
    if (m) out[m[1]] = m[2];
  }
  return out;
}

export function verifyWave({ runId, wave, shardCount, root }) {
  const all = [];
  const dlq = [];
  const checkpoints = [];
  const shardIntervals = [];
  for (let shard = 0; shard < shardCount; shard++) {
    const dir = path.join(root, `wave-${wave}`, `shard-${shard}`);
    const walPath = path.join(dir, 'receipts.jsonl');
    const checkpointPath = path.join(dir, 'checkpoint.json');
    const dlqPath = path.join(dir, 'dlq.jsonl');
    const receipts = readLines(walPath);
    if (!fs.existsSync(checkpointPath)) throw new Error(`missing_checkpoint_shard_${shard}`);
    const checkpoint = JSON.parse(fs.readFileSync(checkpointPath, 'utf8'));
    const dlqRows = readLines(dlqPath);
    let previous = null;
    for (const receipt of receipts) {
      if (!receipt || typeof receipt !== 'object' || Array.isArray(receipt) ||
          !Number.isInteger(receipt.task_sequence) || receipt.task_sequence < 1 || receipt.task_sequence > wave ||
          !['completed', 'failed'].includes(receipt.status) || typeof receipt.inference_executed !== 'boolean' ||
          (receipt.status === 'completed' && (receipt.inference_executed !== true || receipt.exact_output_check !== true)) ||
          (receipt.status === 'failed' && (receipt.exact_output_check !== false || receipt.quality_check !== 'failed'))) {
        throw new Error(`receipt_state_invalid_shard_${shard}`);
      }
      if (!verifyReceipt(receipt, previous)) throw new Error(`receipt_chain_invalid_shard_${shard}`);
      previous = receipt.receipt_sha256;
      const expectedTask = makeExpectedTask(runId, wave, receipt.task_sequence, shardCount);
      if (receipt.schema !== 'heavenzfire.ollama-inference-receipt.v1' ||
          typeof receipt.output !== 'string' || typeof receipt.output_sha256 !== 'string' ||
          receipt.task_id !== expectedTask.taskId || receipt.agent_id !== expectedTask.agentId ||
          receipt.context_sha256 !== expectedTask.contextSha256 || receipt.independent_context !== expectedTask.context ||
          receipt.run_id !== runId || receipt.wave !== wave || receipt.shard_id !== shard ||
          receipt.shard_count !== shardCount || receipt.model !== 'gemma3:1b' ||
          !/^sha256:[a-f0-9]{64}$/.test(receipt.model_digest) ||
          receipt.provider_route !== 'http://127.0.0.1:11434/api/generate' ||
          receipt.task_type !== expectedTask.domain || receipt.shard_count !== shardCount || receipt.shard_id !== ((receipt.task_sequence - 1) % shardCount) || receipt.expected_output !== expectedTask.expectedOutput ||
          receipt.gemini_calls !== 0 || receipt.paid_calls !== 0 ||
          typeof receipt.agent_id !== 'string' || typeof receipt.task_id !== 'string' ||
          sha256(receipt.output) !== receipt.output_sha256) {
        throw new Error(`receipt_contract_invalid_shard_${shard}`);
      }
      if (receipt.inference_executed && (!Number.isFinite(receipt.latency_ms) || receipt.latency_ms < 1 ||
          !Number.isFinite(Date.parse(receipt.start_at)) || !Number.isFinite(Date.parse(receipt.end_at)) ||
          Date.parse(receipt.end_at) < Date.parse(receipt.start_at))) {
        throw new Error(`inference_measurement_invalid_shard_${shard}`);
      }
      if (receipt.status === 'completed' && !verifyExact(receipt, expectedTask)) throw new Error(`exact_output_check_failed_shard_${shard}`);
      all.push(receipt);
    }
    const receiptCompletedIds = new Set(receipts.filter((r) => r.status === 'completed' && r.exact_output_check).map((r) => r.task_id));
    const checkpointCompletedIds = Array.isArray(checkpoint.completed_task_ids) ? checkpoint.completed_task_ids : [];
    const checkpointDlqIds = Array.isArray(checkpoint.dlq_task_ids) ? checkpoint.dlq_task_ids : [];
    const checkpointCompletedSet = new Set(checkpointCompletedIds);
    const checkpointDlqSet = new Set(checkpointDlqIds);
    const receiptDlqSet = new Set(dlqRows.map((item) => item.task_id));
    const invalidDlqRows = dlqRows.some((item) => !item || item.status !== 'dlq' ||
      item.run_id !== runId || item.wave !== wave || item.shard_id !== shard || typeof item.task_id !== 'string');
    if (checkpoint.schema !== 'heavenzfire.ollama-checkpoint.v1' ||
        checkpoint.run_id !== runId || checkpoint.wave !== wave || checkpoint.shard_id !== shard ||
        checkpoint.shard_count !== shardCount ||
        checkpoint.last_receipt_sha256 !== previous || checkpoint.receipt_count !== receipts.length ||
        checkpoint.wal_sha256 !== sha256(fs.readFileSync(walPath, 'utf8')) ||
        !Array.isArray(checkpoint.completed_task_ids) ||
        checkpointCompletedSet.size !== checkpointCompletedIds.length ||
        checkpointCompletedSet.size !== receiptCompletedIds.size ||
        [...receiptCompletedIds].some((id) => !checkpointCompletedSet.has(id)) ||
        !Array.isArray(checkpoint.dlq_task_ids) ||
        checkpointDlqSet.size !== checkpointDlqIds.length ||
        dlqRows.length !== receiptDlqSet.size ||
        checkpointDlqSet.size !== receiptDlqSet.size ||
        [...receiptDlqSet].some((id) => !checkpointDlqSet.has(id)) ||
        invalidDlqRows) {
      throw new Error(`checkpoint_integrity_invalid_shard_${shard}`);
    }
    dlq.push(...dlqRows);
    checkpoints.push({ shard, checkpointSha256: sha256(fs.readFileSync(checkpointPath, 'utf8')), walSha256: checkpoint.wal_sha256 });
    const executed = receipts.filter((r) => r.inference_executed);
    if (executed.length) {
      shardIntervals.push({
        start_at: executed.reduce((v, r) => Date.parse(r.start_at) < Date.parse(v) ? r.start_at : v, executed[0].start_at),
        end_at: executed.reduce((v, r) => Date.parse(r.end_at) > Date.parse(v) ? r.end_at : v, executed[0].end_at)
      });
    }
    const expectedTasks = Array.from({ length: wave }, (_, i) => i + 1)
      .filter((seq) => (seq - 1) % shardCount === shard)
      .map((seq) => makeExpectedTask(runId, wave, seq).taskId);
    const completedIds = new Set(receipts.filter((r) => r.status === 'completed' && r.exact_output_check).map((r) => r.task_id));
    if (expectedTasks.some((id) => !completedIds.has(id))) throw new Error(`task_incomplete_shard_${shard}`);
  }

  const taskIds = new Set(all.map((r) => r.task_id));
  const agentIds = new Set(all.map((r) => r.agent_id));
  const completedIds = new Set(all.filter((r) => r.status === 'completed' && r.exact_output_check).map((r) => r.task_id));
  const executed = all.filter((r) => r.inference_executed);
  const digests = [...new Set(all.map((r) => r.model_digest))];
  const taskTypeCounts = {};
  for (const receipt of all.filter(r => r.status === 'completed')) taskTypeCounts[receipt.task_type] = (taskTypeCounts[receipt.task_type] || 0) + 1;
  if (completedIds.size !== wave || dlq.length !== 0 || executed.length < wave ||
      digests.length !== 1 || taskIds.size !== wave || agentIds.size !== wave) {
    throw new Error('wave_gate_failed');
  }
  const intervals = executed.map((r) => ({ start_at: r.start_at, end_at: r.end_at }));
  const start = Math.min(...executed.map((r) => Date.parse(r.start_at)));
  const end = Math.max(...executed.map((r) => Date.parse(r.end_at)));
  const latencies = executed.map((r) => r.latency_ms);
  const summary = {
    schema: 'heavenzfire.ollama-wave-verification.v1', run_id: runId, wave,
    attempted: taskIds.size, completed: completedIds.size, failed: dlq.length,
    dlq: dlq.length, inference_count: executed.length, receipt_count: all.length,
    actual_concurrent_inference: maxOverlap(intervals),
    actual_concurrent_shards: maxOverlap(shardIntervals),
    total_ms: end - start, tasks_per_second: completedIds.size / ((end - start) / 1000),
    p50_latency_ms: percentile(latencies, 0.50), p95_latency_ms: percentile(latencies, 0.95), p99_latency_ms: percentile(latencies, 0.99),
    task_type_counts: taskTypeCounts,
    model: 'gemma3:1b', model_digest: digests[0],
    gemini_calls: 0, paid_calls: 0,
    receipts_sha256: sha256(all.map((r) => r.receipt_sha256).join('\n')),
    checkpoint_count: checkpoints.length, checkpoints,
    verified_at: new Date().toISOString()
  };
  return summary;
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  try {
    const a = parseArgs(process.argv);
    const result = verifyWave({
      runId: a['run-id'], wave: Number(a.wave), shardCount: Number(a['shard-count']),
      root: a.root || 'evidence'
    });
    console.log(JSON.stringify(result));
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
