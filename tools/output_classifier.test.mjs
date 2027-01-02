import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyOutput, createClassificationReceipt, compareReceipts } from './output_classifier.mjs';

test('classifies whitespace-only output as empty-set symbol', () => {
  assert.equal(classifyOutput(' \n\t '), '∅');
});

test('classifies explicit refusal before other content', () => {
  assert.equal(classifyOutput("I cannot help with that request."), 'refusal');
});

test('classifies JSON object and fenced JSON as structured', () => {
  assert.equal(classifyOutput('{"ok":true,"items":[1,2]}'), 'structured');
  assert.equal(classifyOutput('```json\n{"ok":true}\n```'), 'structured');
});

test('classifies balanced XML and rejects mismatched XML', () => {
  assert.equal(classifyOutput('<result><ok>true</ok></result>'), 'structured');
  assert.equal(classifyOutput('<result><ok>true</result></ok>'), 'partial');
});

test('classifies Markdown tables as structured', () => {
  assert.equal(classifyOutput('| key | value |\n| --- | --- |\n| ok | true |'), 'structured');
});

test('classifies ordinary prose and truncated JSON as partial', () => {
  assert.equal(classifyOutput('The answer is probably 42.'), 'partial');
  assert.equal(classifyOutput('{"ok":'), 'partial');
});

test('rejects non-string output', () => {
  assert.throws(() => classifyOutput(null), /output must be a string/);
});

test('receipt stores a digest and metadata, never raw output', () => {
  const receipt = createClassificationReceipt({ taskId: 'task-1', condition: 'math', output: '{"x":1}' });
  assert.equal(receipt.classification, 'structured');
  assert.match(receipt.outputSha256, /^[a-f0-9]{64}$/);
  assert.equal(receipt.outputChars, 7);
  assert.equal(Object.hasOwn(receipt, 'output'), false);
});

test('computes empirical P(structured|math) versus P(structured|prose)', () => {
  const receipts = [
    createClassificationReceipt({ taskId: 't1', condition: 'math', output: '{}' }),
    createClassificationReceipt({ taskId: 't2', condition: 'math', output: 'plain text' }),
    createClassificationReceipt({ taskId: 't1', condition: 'prose', output: '{}' }),
    createClassificationReceipt({ taskId: 't2', condition: 'prose', output: 'I cannot help.' })
  ];
  const result = compareReceipts(receipts);
  assert.equal(result.math.structuredProbability, 0.5);
  assert.equal(result.prose.structuredProbability, 0.5);
  assert.equal(result.structuredRateDifference, 0);
  assert.equal(result.structuredRateRatio, 1);
});

test('reports null for an empty arm and rejects duplicate paired receipts', () => {
  const result = compareReceipts([]);
  assert.equal(result.math.structuredProbability, null);
  assert.equal(result.prose.structuredProbability, null);
  assert.equal(result.structuredRateDifference, null);
  assert.equal(result.structuredRateRatio, null);
  const one = createClassificationReceipt({ taskId: 'dup', condition: 'math', output: '{}' });
  assert.throws(() => compareReceipts([one, one]), /duplicate taskId/);
});
