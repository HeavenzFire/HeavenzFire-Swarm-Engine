import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const TASK_TYPES = [
  'addition', 'parity', 'ordering', 'extraction', 'triage',
  'comparison', 'lowercase', 'multiplication', 'time_conversion', 'incident_classification'
];

export function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest('hex');
}

export function makeExpectedTask(runId, wave, sequence) {
  const taskId = `hf-${runId}-w${wave}-t${String(sequence).padStart(5, '0')}`;
  const agentId = `agent-${runId}-w${wave}-${String(sequence).padStart(5, '0')}`;
  const seed = Buffer.from(sha256(`${runId}|${wave}|${sequence}`), 'hex');
  const pick = (index, min, max) => min + (seed[index] % (max - min + 1));
  const domain = TASK_TYPES[(sequence - 1) % TASK_TYPES.length];
  let problem;
  let expectedAnswer;
  switch (domain) {
    case 'addition': {
      const a = pick(0, 1, 20), b = pick(1, 1, 20);
      problem = `Calculate ${a} + ${b}.`;
      expectedAnswer = String(a + b);
      break;
    }
    case 'parity': {
      const value = pick(2, 1, 20);
      problem = `Classify the integer ${value} as even or odd.`;
      expectedAnswer = value % 2 === 0 ? 'even' : 'odd';
      break;
    }
    case 'ordering': {
      const values = [pick(3, 1, 20), pick(4, 1, 20)];
      problem = `Put the smaller integer first and the larger integer second. Return the two values separated by one comma with no spaces: ${values[0]} and ${values[1]}.`;
      expectedAnswer = [...values].sort((a, b) => a - b).join(',');
      break;
    }
    case 'extraction': {
      const statuses = ['active', 'paused', 'pending', 'closed'];
      const status = statuses[pick(6, 0, statuses.length - 1)];
      const record = `ticket=HF-${pick(7, 1000, 9999)}; owner=worker-${pick(8, 1, 48)}; status=${status}; region=west`;
      problem = `Extract the status value from this record: ${record}`;
      expectedAnswer = status;
      break;
    }
    case 'triage': {
      const score = pick(9, 1, 10);
      problem = `Triage severity score ${score}: scores 1-3 are low, 4-7 are medium, and 8-10 are high. Return the label.`;
      expectedAnswer = score <= 3 ? 'low' : score <= 7 ? 'medium' : 'high';
      break;
    }
    case 'comparison': {
      const a = pick(10, 1, 20), b = pick(11, 1, 20);
      problem = `A = ${a}. B = ${b}. Is A greater than B? Return yes if A > B; otherwise return no.`;
      expectedAnswer = a > b ? 'yes' : 'no';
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
    case 'time_conversion': {
      const minutes = pick(16, 1, 10);
      problem = `Convert ${minutes} minutes to seconds. Return the integer only as a string value.`;
      expectedAnswer = String(minutes * 60);
      break;
    }
    case 'incident_classification': {
      const cases = [
        { text: 'The parcel arrived ahead of schedule and every item is present.', answer: 'on_time' },
        { text: 'The delivery is late and the recipient has not received the parcel.', answer: 'delayed' },
        { text: 'The parcel arrived but one listed item is missing.', answer: 'incomplete' },
        { text: 'The outer package and its contents were damaged in transit.', answer: 'damaged' }
      ];
      const item = cases[pick(17, 0, cases.length - 1)];
      problem = `Classify this delivery report as on_time, delayed, incomplete, or damaged: "${item.text}"`;
      expectedAnswer = item.answer;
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
    const normalize = answer => {
      const trimmed = answer.trim();
      if (task.domain === 'triage' || task.domain === 'incident_classification') return trimmed.toLowerCase();
      if (task.domain === 'ordering') return trimmed.replace(/\\s+/g, '');
      return trimmed;
    };
    return normalize(value.answer) === normalize(task.expectedAnswer);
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
      if (!verifyReceipt(receipt, previous)) throw new Error(`receipt_chain_invalid_shard_${shard}`);
      previous = receipt.receipt_sha256;
      const expectedTask = makeExpectedTask(runId, wave, receipt.task_sequence);
      if (receipt.task_id !== expectedTask.taskId || receipt.agent_id !== expectedTask.agentId ||
          receipt.context_sha256 !== expectedTask.contextSha256 || receipt.independent_context !== expectedTask.context ||
          receipt.run_id !== runId || receipt.wave !== wave || receipt.shard_id !== shard ||
          receipt.shard_count !== shardCount || receipt.model !== 'gemma3:1b' ||
          !/^sha256:[a-f0-9]{64}$/.test(receipt.model_digest) ||
          receipt.provider_route !== 'http://127.0.0.1:11434/api/generate' ||
          receipt.task_type !== expectedTask.domain || receipt.expected_output !== expectedTask.expectedOutput ||
          receipt.gemini_calls !== 0 || receipt.paid_calls !== 0 ||
          typeof receipt.agent_id !== 'string' || typeof receipt.task_id !== 'string' ||
          sha256(receipt.output) !== receipt.output_sha256) {
        throw new Error(`receipt_contract_invalid_shard_${shard}`);
      }
      if (receipt.inference_executed && (!Number.isFinite(receipt.latency_ms) || receipt.latency_ms < 1 ||
          !Number.isFinite(Date.parse(receipt.start_at)) || !Number.isFinite(Date.parse(receipt.end_at)))) {
        throw new Error(`inference_measurement_invalid_shard_${shard}`);
      }
      if (receipt.status === 'completed' && !verifyExact(receipt, expectedTask)) throw new Error(`exact_output_check_failed_shard_${shard}`);
      all.push(receipt);
    }
    const receiptCompletedIds = new Set(receipts.filter((r) => r.status === 'completed' && r.exact_output_check).map((r) => r.task_id));
    if (checkpoint.run_id !== runId || checkpoint.wave !== wave || checkpoint.shard_id !== shard ||
        checkpoint.last_receipt_sha256 !== previous || checkpoint.receipt_count !== receipts.length ||
        checkpoint.wal_sha256 !== sha256(fs.readFileSync(walPath, 'utf8')) ||
        checkpoint.completed_task_ids.length !== receiptCompletedIds.size ||
        checkpoint.completed_task_ids.some((id) => !receiptCompletedIds.has(id))) {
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
