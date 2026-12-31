import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { makeExpectedTask, sha256, verifyWave } from './verify-ollama-wave.mjs';

function buildFixture({ mutateReceipt, mutateCheckpoint } = {}) {
  const runId = 'hardening-test-run';
  const wave = 6;
  const shardCount = 2;
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'hf-receipt-hardening-'));
  const base = Date.parse('2026-12-31T00:00:00.000Z');

  for (let shard = 0; shard < shardCount; shard++) {
    const dir = path.join(root, `wave-${wave}`, `shard-${shard}`);
    fs.mkdirSync(dir, { recursive: true });
    const receipts = [];
    const completedIds = [];
    let previous = null;

    for (let sequence = shard + 1; sequence <= wave; sequence += shardCount) {
      const task = makeExpectedTask(runId, wave, sequence, shardCount);
      const start = new Date(base + sequence * 1000).toISOString();
      const end = new Date(base + sequence * 1000 + 250).toISOString();
      const fields = {
        schema: 'heavenzfire.ollama-inference-receipt.v1',
        run_id: runId, wave, shard_id: shard, shard_count: shardCount,
        agent_id: task.agentId, task_id: task.taskId, task_sequence: sequence,
        independent_context: task.context, context_sha256: task.contextSha256,
        model: 'gemma3:1b', model_digest: 'sha256:' + 'a'.repeat(64),
        provider_route: 'http://127.0.0.1:11434/api/generate',
        start_at: start, end_at: end, latency_ms: 250,
        status: 'completed', inference_executed: true,
        output: task.expectedOutput, output_sha256: sha256(task.expectedOutput),
        expected_output: task.expectedOutput, exact_output_check: true,
        task_type: task.domain, quality_check: 'task-specific-answer-check',
        attempt: 1, gemini_calls: 0, paid_calls: 0, error: null
      };
      if (mutateReceipt) mutateReceipt(fields, { shard, sequence });
      const unsigned = { ...fields, previous_receipt_sha256: previous };
      const receipt = { ...unsigned, receipt_sha256: sha256(JSON.stringify(unsigned)) };
      receipts.push(receipt);
      previous = receipt.receipt_sha256;
      if (receipt.status === 'completed' && receipt.exact_output_check) completedIds.push(receipt.task_id);
    }

    const wal = receipts.map((receipt) => JSON.stringify(receipt)).join('\n') + '\n';
    fs.writeFileSync(path.join(dir, 'receipts.jsonl'), wal);
    fs.writeFileSync(path.join(dir, 'dlq.jsonl'), '');
    const checkpoint = {
      schema: 'heavenzfire.ollama-checkpoint.v1',
      run_id: runId, wave, shard_id: shard, shard_count: shardCount,
      completed_task_ids: completedIds.sort(), dlq_task_ids: [],
      last_receipt_sha256: previous, receipt_count: receipts.length,
      wal_sha256: sha256(wal)
    };
    if (mutateCheckpoint) mutateCheckpoint(checkpoint, { shard });
    fs.writeFileSync(path.join(dir, 'checkpoint.json'), JSON.stringify(checkpoint));
  }

  return { runId, wave, shardCount, root, cleanup: () => fs.rmSync(root, { recursive: true, force: true }) };
}

test('accepts a complete hash-chained fixture with matching checkpoints', () => {
  const fixture = buildFixture();
  try {
    const result = verifyWave(fixture);
    assert.equal(result.attempted, 6);
    assert.equal(result.completed, 6);
    assert.equal(result.inference_count, 6);
    assert.equal(result.dlq, 0);
  } finally {
    fixture.cleanup();
  }
});

test('rejects a completed receipt that does not attest executed inference', () => {
  const fixture = buildFixture({
    mutateReceipt(fields, { shard, sequence }) {
      if (shard === 0 && sequence === 1) fields.inference_executed = false;
    }
  });
  try {
    assert.throws(() => verifyWave(fixture), /receipt_state_invalid_shard_0/);
  } finally {
    fixture.cleanup();
  }
});

test('rejects an unknown receipt status', () => {
  const fixture = buildFixture({
    mutateReceipt(fields, { shard, sequence }) {
      if (shard === 0 && sequence === 1) fields.status = 'success';
    }
  });
  try {
    assert.throws(() => verifyWave(fixture), /receipt_state_invalid_shard_0/);
  } finally {
    fixture.cleanup();
  }
});

test('rejects checkpoint shard-count disagreement', () => {
  const fixture = buildFixture({
    mutateCheckpoint(checkpoint, { shard }) {
      if (shard === 0) checkpoint.shard_count = 40;
    }
  });
  try {
    assert.throws(() => verifyWave(fixture), /checkpoint_integrity_invalid_shard_0/);
  } finally {
    fixture.cleanup();
  }
});

test('rejects duplicate completed IDs in a checkpoint', () => {
  const fixture = buildFixture({
    mutateCheckpoint(checkpoint, { shard }) {
      if (shard === 0) checkpoint.completed_task_ids[1] = checkpoint.completed_task_ids[0];
    }
  });
  try {
    assert.throws(() => verifyWave(fixture), /checkpoint_integrity_invalid_shard_0/);
  } finally {
    fixture.cleanup();
  }
});

test('rejects checkpoint and DLQ identity disagreement', () => {
  const fixture = buildFixture({
    mutateCheckpoint(checkpoint, { shard }) {
      if (shard === 0) checkpoint.dlq_task_ids = ['ghost-task'];
    }
  });
  try {
    assert.throws(() => verifyWave(fixture), /checkpoint_integrity_invalid_shard_0/);
  } finally {
    fixture.cleanup();
  }
});
