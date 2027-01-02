import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { encodeProse, decodeMath, classifyOutput, createReceipt, appendReceipt } from '../math-encoder/index.mjs';

test('f maps prose to a canonical integer tuple and g∘f is exact', () => {
  const samples = ['', 'Hello, world!', 'line one\nline two', 'π = 3.14; 𝄞; 👩🏽‍🚀'];
  for (const input of samples) {
    const encoded = encodeProse(input);
    assert.match(encoded, /^⟨(?:[0-9]+(?:,[0-9]+)*)?⟩$/u);
    assert.equal(decodeMath(encoded), input);
  }
});

test('decoder rejects noncanonical syntax and invalid Unicode scalars', () => {
  for (const value of ['hello', '⟨01⟩', '⟨1,⟩', '⟨55296⟩', '⟨1114112⟩', '⟨1.5⟩']) {
    assert.throws(() => decodeMath(value));
  }
});

test('classifies blank, refusal, structured and partial outputs', () => {
  assert.equal(classifyOutput('  \n'), 'blank');
  assert.equal(classifyOutput('I cannot assist with that request.'), 'refusal');
  assert.equal(classifyOutput('⟨72,105⟩'), 'structured');
  assert.equal(classifyOutput('some prose response'), 'partial');
});

test('receipt is deterministic apart from explicit timestamp and is append-only JSONL', () => {
  const input = 'A → B';
  const encoded = encodeProse(input);
  const receipt = createReceipt({ taskId: 'task-001', input, encoded, decoded: decodeMath(encoded), timestamp: '2027-01-02T00:00:00.000Z' });
  assert.equal(receipt.roundTripExact, true);
  assert.equal(receipt.classification, 'structured');
  assert.match(receipt.receiptHash, /^[a-f0-9]{64}$/);
  const dir = mkdtempSync(join(tmpdir(), 'math-encoder-'));
  try {
    const path = join(dir, 'receipts.jsonl');
    appendReceipt(receipt, path);
    appendReceipt(receipt, path);
    assert.equal(readFileSync(path, 'utf8').trim().split('\n').length, 2);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('encoder rejects non-string inputs', () => {
  assert.throws(() => encodeProse(null), TypeError);
  assert.throws(() => decodeMath(null), TypeError);
});
