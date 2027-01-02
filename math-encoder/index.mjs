import { createHash } from 'node:crypto';
import { appendFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';

const hash = (value) => createHash('sha256').update(value, 'utf8').digest('hex');

/**
 * Reversible, math-only transport encoding of Unicode scalar values.
 * The representation is an integer tuple: ⟨c₁,c₂,…,cₙ⟩.
 * This preserves text exactly; it does not claim to infer semantic equations.
 */
export function encodeProse(input) {
  if (typeof input !== 'string') throw new TypeError('input must be a string');
  const scalars = Array.from(input, (char) => char.codePointAt(0));
  return scalars.length === 0 ? '⟨⟩' : `⟨${scalars.join(',')}⟩`;
}

export function decodeMath(encoded) {
  if (typeof encoded !== 'string') throw new TypeError('encoded must be a string');
  if (encoded === '⟨⟩') return '';
  const match = /^⟨(0|[1-9][0-9]*(?:,(?:0|[1-9][0-9]*))*)⟩$/u.exec(encoded);
  if (!match) throw new SyntaxError('Expected canonical integer tuple ⟨n₁,n₂,…,nₖ⟩');
  const values = match[1].split(',').map(Number);
  for (const value of values) {
    if (!Number.isSafeInteger(value) || value < 0 || value > 0x10ffff ||
        (value >= 0xd800 && value <= 0xdfff)) {
      throw new RangeError(`Invalid Unicode scalar value: ${value}`);
    }
  }
  return String.fromCodePoint(...values);
}

export function classifyOutput(output) {
  if (typeof output !== 'string' || output.trim() === '') return 'blank';
  if (/\b(i cannot|i can't|i am unable|i’m unable|as an ai|i must refuse|cannot assist)\b/i.test(output)) return 'refusal';
  try {
    decodeMath(output);
    return 'structured';
  } catch {
    return 'partial';
  }
}

export function createReceipt({ taskId, input, encoded, decoded, observedOutput = encoded, timestamp = new Date().toISOString() }) {
  if (typeof taskId !== 'string' || taskId.length === 0) throw new TypeError('taskId is required');
  const classification = classifyOutput(observedOutput);
  const body = {
    schema: 'heavenzfire.math-encoder.receipt.v1',
    taskId,
    inputHash: hash(input),
    encodedHash: hash(encoded),
    decodedHash: hash(decoded),
    classification,
    roundTripExact: decoded === input,
    timestamp,
  };
  return { ...body, receiptHash: hash(JSON.stringify(body)) };
}

export function appendReceipt(receipt, filePath) {
  const target = resolve(filePath);
  mkdirSync(dirname(target), { recursive: true });
  appendFileSync(target, `${JSON.stringify(receipt)}\n`, { encoding: 'utf8', flag: 'a' });
  return target;
}
