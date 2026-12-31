import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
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

test('exact output contract accepts only the four task-bound fields', () => {
  const task = makeTask('run-123', 144, 1);
  assert.equal(exactOutputCheck(task.expectedOutput, task), true);
  assert.equal(exactOutputCheck(JSON.stringify({ task_id: task.taskId }), task), false);
  assert.equal(exactOutputCheck(JSON.stringify({ ...JSON.parse(task.expectedOutput), extra: 'x' }), task), false);
  assert.equal(exactOutputCheck('not-json', task), false);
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

test('workflow is Gemma-only and uses public standard GitHub runners', () => {
  const workflow = fs.readFileSync(new URL('./.github/workflows/ollama-10k-swarm.yml', import.meta.url), 'utf8');
  assert.match(workflow, /runs-on:\s*ubuntu-latest/);
  assert.match(workflow, /gemma3:1b/);
  assert.match(workflow, /144/);
  assert.match(workflow, /1000/);
  assert.match(workflow, /10000/);
  assert.doesNotMatch(workflow, /generativelanguage\.googleapis\.com|GEMINI_API_KEY|GOOGLE_API_KEY|llama\.cpp|llamacpp/i);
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

test('task identities remain distinct across the 144, 1000 and 10000 stages', () => {
  const ids = [144, 1000, 10000].map((wave) => makeTask('run-123', wave, 1).taskId);
  assert.equal(new Set(ids).size, 3);
});
