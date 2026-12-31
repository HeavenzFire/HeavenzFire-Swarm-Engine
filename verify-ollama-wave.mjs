import fs from 'node:fs';
import path from 'node:path';
import { makeTask, exactOutputCheck, sha256, verifyReceipt } from './ollama-swarm-runner.mjs';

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
      receipt.task_type !== expectedTask.domain || receipt.quality_check !== 'task-specific-exact-answer') return false;
  return exactOutputCheck(receipt.output, expectedTask);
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
      const expectedTask = makeTask(runId, wave, receipt.task_sequence);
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
      .map((seq) => makeTask(runId, wave, seq).taskId);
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
