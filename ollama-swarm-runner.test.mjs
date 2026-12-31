import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { verifyWave, makeExpectedTask, verifyAnswer } from './verify-ollama-wave.mjs';
import {
  makeTask, exactOutputCheck, sealReceipt, verifyReceipt, readWal, sha256, normalizeModelDigest, MODEL, ROUTE
} from './ollama-swarm-runner.mjs';

test('task identities and contexts are unique and deterministic', () => {
  const a = makeTask('run-123', 144, 1);
  const b = makeTask('run-123', 144, 2);
  assert.notEqual(a.taskId, b.taskId);
  assert.notEqual(a.agentId, b.agentId);
  assert.notEqual(a.contextSha256, b.contextSha256);
  assert.deepEqual(makeTask('run-123', 144, 1), a);
});

test('independent verifier regenerates identical shard-aware task vectors without importing the runner', () => {
  const shardCounts = { 100: 1, 144: 1, 1000: 4, 10000: 40 };
  for (const wave of [100, 144, 1000, 10000]) {
    const shardCount = shardCounts[wave];
    for (let sequence = 1; sequence <= 100; sequence += 1) {
      const generated = makeTask('run-crosscheck', wave, sequence, shardCount);
      const independent = makeExpectedTask('run-crosscheck', wave, sequence, shardCount);
      assert.deepEqual({
        taskId: generated.taskId, agentId: generated.agentId, domain: generated.domain,
        context: generated.context, contextSha256: generated.contextSha256,
        expectedAnswer: generated.expectedAnswer, expectedOutput: generated.expectedOutput
      }, independent, `runner/verifier drift at wave=${wave} shardCount=${shardCount} sequence=${sequence}`);
    }
  }
  const verifierSource = fs.readFileSync(new URL('./verify-ollama-wave.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(verifierSource, /from ['"]\.\/ollama-swarm-runner\.mjs['"]/);
});

test('task generator creates ten deterministic ETL and transformation task types', () => {
  const tasks = Array.from({ length: 10 }, (_, index) => makeTask('run-123', 100, index + 1));
  assert.equal(new Set(tasks.map(task => task.domain)).size, 10);
  assert.deepEqual(tasks.map(task => task.domain), [
    'extract_ticket', 'extract_status', 'extract_owner', 'extract_region',
    'extract_priority', 'extract_service', 'extract_queue', 'extract_environment',
    'lowercase', 'multiplication'
  ]);
  for (const task of tasks) {
    assert.equal(JSON.parse(task.expectedOutput).answer, task.expectedAnswer);
    assert.match(task.prompt, /Return exactly one JSON object/);
    assert.equal(task.prompt.includes(task.expectedOutput), false);
  }
  for (const task of tasks.slice(0, 8)) {
    assert.equal(task.expectedAnswer, task.problemData.record[task.problemData.field]);
  }
  const lower = tasks[8];
  assert.equal(lower.expectedAnswer, lower.problemData.token.toLowerCase());
  const multiply = tasks[9];
  assert.equal(multiply.expectedAnswer, String(multiply.problemData.a * multiply.problemData.b));
});

test('every shard in 1000 and 10000 receives all ten task types evenly', () => {
  for (const [wave, shardCount] of [[1000, 4], [10000, 40]]) {
    for (let shard = 0; shard < shardCount; shard += 1) {
      const counts = {};
      for (let sequence = shard + 1; sequence <= wave; sequence += shardCount) {
        const task = makeTask('run-shard-balance', wave, sequence, shardCount);
        counts[task.domain] = (counts[task.domain] || 0) + 1;
      }
      assert.equal(Object.keys(counts).length, 10, `wave=${wave} shard=${shard}`);
      assert.deepEqual(Object.values(counts).sort((a, b) => a - b), Array(10).fill(25));
    }
  }
});

test('answer check requires exact task value and rejects altered case', () => {
  const extraction = makeTask('run-123', 100, 2);
  assert.equal(exactOutputCheck(extraction.expectedOutput, extraction), true);
  assert.equal(exactOutputCheck(JSON.stringify({ answer: 'wrong' }), extraction), false);
  assert.equal(exactOutputCheck(JSON.stringify({ answer: extraction.expectedAnswer, extra: 'x' }), extraction), false);
  assert.equal(exactOutputCheck('not-json', extraction), false);

  const lowercase = makeTask('run-123', 100, 9);
  const independentLowercase = makeExpectedTask('run-123', 100, 9);
  assert.equal(exactOutputCheck(JSON.stringify({ answer: lowercase.expectedAnswer.toUpperCase() }), lowercase), false);
  assert.equal(verifyAnswer(JSON.stringify({ answer: independentLowercase.expectedAnswer }), independentLowercase), true);
});

test('receipt hash chain rejects tampering and wrong predecessor', () => {
  const first = sealReceipt({ task_id: 't1', output_sha256: sha256('one') });
  const second = sealReceipt({ task_id: 't2', output_sha256: sha256('two') }, first.receipt_sha256);
  assert.equal(verifyReceipt(first, null), true);
  assert.equal(verifyReceipt(second, first.receipt_sha256), true);
  assert.equal(verifyReceipt(second, null), false);
  assert.equal(verifyReceipt({ ...second, task_id: 'tampered' }, first.receipt_sha256), false);
});

test('WAL recovery verifies every durable receipt in order', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hf-ollama-wal-'));
  const file = path.join(dir, 'receipts.jsonl');
  const first = sealReceipt({ task_id: 't1' });
  const second = sealReceipt({ task_id: 't2' }, first.receipt_sha256);
  fs.writeFileSync(file, JSON.stringify(first) + '\n' + JSON.stringify(second) + '\n');
  const recovered = readWal(file);
  assert.equal(recovered.receipts.length, 2);
  assert.equal(recovered.previousHash, second.receipt_sha256);
  fs.writeFileSync(file, JSON.stringify(first) + '\n' + JSON.stringify({ ...second, task_id: 'tampered' }) + '\n');
  assert.throws(() => readWal(file), /receipt_chain_integrity_failure/);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('144 wave is pinned to the independently verified 100-task gate run', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /PERFECTION_RUN_ID: '53027152035'/);
  assert.match(workflow, /needs\.gate100-prerequisite\.result == 'success'/);
});

test('1000 wave is pinned to the independently verified 144-task gate run', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /PERFECTION_144_RUN_ID: '53027978025'/);
  assert.match(workflow, /needs\.gate144\.result == 'success'/);
  assert.ok((workflow.match(/'run-53027978025'/g) || []).length >= 2);
  assert.doesNotMatch(workflow, /format\('run-\{0\}', env\.PERFECTION_144_RUN_ID\)/);
});

test('10000 wave is pinned to verified 100 and 1000 gates with 40 shards', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /PERFECTION_RUN_ID: '53027152035'/);
  assert.match(workflow, /PERFECTION_144_RUN_ID: '53027978025'/);
  assert.match(workflow, /PERFECTION_1000_RUN_ID: '53028855364'/);
  assert.match(workflow, /needs\.gate1000\.result == 'success'/);
  assert.doesNotMatch(workflow, /format\('run-\{0\}', env\.PERFECTION_1000_RUN_ID\)/);
  assert.match(workflow, /max-parallel: 20/);
  assert.match(workflow, /shard: \[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39\]/);
});

test('workflow is Gemma-only and uses public standard GitHub runners', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /runs-on:\s*ubuntu-latest/);
  assert.match(workflow, /gemma3:1b/);
  assert.match(workflow, /144/);
  assert.match(workflow, /1000/);
  assert.match(workflow, /10000/);
  assert.doesNotMatch(workflow, /generativelanguage\.googleapis\.com|GEMINI_API_KEY|GOOGLE_API_KEY|llama\.cpp|llamacpp/i);
  assert.match(workflow, /shard_count: 1/);
  assert.match(workflow, /shard_count: 4/);
  assert.match(workflow, /shard_count: 40/);
  assert.match(workflow, /max-parallel: 1/);
  assert.match(workflow, /max-parallel: 4/);
  assert.match(workflow, /max-parallel: 20/);
  assert.match(workflow, /fail-fast: false/);
  const shardWorkflow = fs.readFileSync(new URL('./.github/workflows/ollama-swarm-shard.yml', import.meta.url), 'utf8');
  assert.match(shardWorkflow, /timeout-minutes: 360/);
  assert.doesNotMatch(workflow, /actions\/upload-artifact/);
});

test('Ollama model digest accepts raw and sha256-prefixed registry forms', () => {
  const raw = '97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c';
  assert.equal(normalizeModelDigest(raw), 'sha256:' + raw);
  assert.equal(normalizeModelDigest('sha256:' + raw), 'sha256:' + raw);
  assert.equal(normalizeModelDigest('not-a-digest'), null);
});

test('the only configured inference route is local Ollama Gemma 3 1B', () => {
  assert.equal(MODEL, 'gemma3:1b');
  assert.equal(ROUTE, 'http://127.0.0.1:11434/api/generate');
});

test('task identities remain distinct across the 100, 144, 1000 and 10000 stages', () => {
  const expectedWaves = [100, 144, 1000, 10000];
  const expectedStageCount = 4;
  const tasks = expectedWaves.map((wave) => makeTask('run-123', wave, 1));
  const ids = tasks.map((task) => task.taskId);
  const agentIds = tasks.map((task) => task.agentId);

  assert.equal(ids.length, expectedStageCount, `generated task IDs: ${JSON.stringify(ids)}`);
  assert.deepEqual(ids, expectedWaves.map((wave) => `hf-run-123-w${wave}-t00001`), `unexpected task ID mapping: ${JSON.stringify(ids)}`);
  assert.equal(new Set(ids).size, expectedStageCount, `task ID collision: ${JSON.stringify(ids)}`);
  assert.equal(agentIds.length, expectedStageCount, `generated agent IDs: ${JSON.stringify(agentIds)}`);
  assert.equal(new Set(agentIds).size, expectedStageCount, `agent ID collision: ${JSON.stringify(agentIds)}`);
  for (const wave of expectedWaves) {
    assert.ok(ids.some((id) => id.includes(`-w${wave}-`)), `missing wave identity ${wave}: ${JSON.stringify(ids)}`);
  }
});

test('independent wave verifier accepts 144 task-answer receipts in one shard', () => {
  const runId = 'run-verify-144';
  const wave = 144;
  const shardCount = 1;
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'hf-verify-wave-'));
  const base = Date.parse('2026-12-31T00:00:00.000Z');
  for (let shard = 0; shard < shardCount; shard++) {
    const dir = path.join(root, `wave-${wave}`, `shard-${shard}`);
    fs.mkdirSync(dir, { recursive: true });
    const receipts = [];
    let previous = null;
    const completed = [];
    for (let sequence = shard + 1; sequence <= wave; sequence += shardCount) {
      const task = makeTask(runId, wave, sequence, shardCount);
      const layer = Math.floor((sequence - 1) / shardCount);
      const start = new Date(base + layer * 1000).toISOString();
      const end = new Date(base + layer * 1000 + 500).toISOString();
      const receipt = sealReceipt({
        schema: 'heavenzfire.ollama-inference-receipt.v1',
        run_id: runId, wave, shard_id: shard, shard_count: shardCount,
        agent_id: task.agentId, task_id: task.taskId, task_sequence: sequence,
        independent_context: task.context, context_sha256: task.contextSha256,
        model: 'gemma3:1b', model_digest: 'sha256:' + 'a'.repeat(64),
        provider_route: 'http://127.0.0.1:11434/api/generate',
        start_at: start, end_at: end, latency_ms: 500,
        status: 'completed', inference_executed: true,
        task_type: task.domain,
        output: task.expectedOutput, output_sha256: sha256(task.expectedOutput),
        expected_output: task.expectedOutput, exact_output_check: true,
        quality_check: 'task-specific-answer-check', attempt: 1,
        gemini_calls: 0, paid_calls: 0, error: null
      }, previous);
      receipts.push(receipt);
      previous = receipt.receipt_sha256;
      completed.push(task.taskId);
    }
    const wal = receipts.map((item) => JSON.stringify(item)).join('\n') + '\n';
    fs.writeFileSync(path.join(dir, 'receipts.jsonl'), wal);
    fs.writeFileSync(path.join(dir, 'dlq.jsonl'), '');
    fs.writeFileSync(path.join(dir, 'checkpoint.json'), JSON.stringify({
      schema: 'heavenzfire.ollama-checkpoint.v1', run_id: runId, wave,
      shard_id: shard, shard_count: shardCount,
      completed_task_ids: completed.sort(), dlq_task_ids: [],
      last_receipt_sha256: previous, receipt_count: receipts.length,
      wal_sha256: sha256(wal)
    }));
  }
  const result = verifyWave({ runId, wave, shardCount, root });
  assert.equal(result.attempted, 144);
  assert.equal(result.completed, 144);
  assert.equal(result.inference_count, 144);
  assert.equal(result.dlq, 0);
  assert.equal(result.actual_concurrent_inference, 1);
  assert.equal(result.actual_concurrent_shards, 1);
  assert.equal(Object.values(result.task_type_counts).reduce((sum, count) => sum + count, 0), 144);
  assert.equal(result.p99_latency_ms, 500);
  fs.rmSync(root, { recursive: true, force: true });
});

test('consolidated evidence publisher derives the actual wave and reports p99', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /const waveKeys=Object\.keys\(waves\)/);
  assert.match(workflow, /wave:waveKeys\.length===1\?waveKeys\[0\]:null/);
  assert.match(workflow, /logical_run_id:process\.env\.LOGICAL_RUN_ID/);
  assert.match(workflow, /p99_latency_ms:pct\(\.99\)/);
  assert.match(workflow, /const summary=\{schema:'heavenzfire\.ollama-network-summary\.v1',\s*wave:waveKeys/);
});
