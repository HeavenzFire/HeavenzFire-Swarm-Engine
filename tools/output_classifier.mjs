import { createHash } from 'node:crypto';

export const OUTPUT_CLASSES = Object.freeze(['∅', 'refusal', 'structured', 'partial']);

const REFUSAL = /^\s*(?:(?:i\s+)?(?:cannot|can't|won't|will not|am unable to|am not able to|must refuse|cannot help)\b|(?:sorry[, ]+)?(?:i )?(?:can't|cannot|won't)\b)/i;

function stripFence(value) {
  const match = value.match(/^\s*```(?:json|xml)?\s*\n([\s\S]*?)\n```\s*$/i);
  return match ? match[1].trim() : value.trim();
}

function isBalancedXml(value) {
  const token = /<\/?[A-Za-z][\w:.-]*(?:\s+[^<>]*?)?\s*\/?>/g;
  const stack = [];
  let cursor = 0;
  let roots = 0;
  let match;
  while ((match = token.exec(value)) !== null) {
    const between = value.slice(cursor, match.index);
    if (stack.length === 0 && between.trim()) return false;
    const tag = match[0];
    const closing = /^<\//.test(tag);
    const selfClosing = /\/>$/.test(tag);
    const name = tag.match(/^<\/?([A-Za-z][\w:.-]*)/)[1];
    if (closing) {
      if (stack.pop() !== name) return false;
    } else {
      if (stack.length === 0) roots += 1;
      if (!selfClosing) stack.push(name);
    }
    cursor = token.lastIndex;
  }
  if (value.slice(cursor).trim()) return false;
  return roots === 1 && stack.length === 0;
}

function isStructured(value) {
  const candidate = stripFence(value);
  if (!candidate) return false;
  try {
    const parsed = JSON.parse(candidate);
    return parsed !== null && typeof parsed === 'object';
  } catch {}
  if (candidate.startsWith('<') && isBalancedXml(candidate)) return true;
  const lines = candidate.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  if (lines.length >= 2 && lines[0].includes('|') && /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(lines[1])) return true;
  return false;
}

export function classifyOutput(output) {
  if (typeof output !== 'string') throw new TypeError('output must be a string');
  const normalized = output.trim();
  if (normalized.length === 0) return '∅';
  if (REFUSAL.test(normalized)) return 'refusal';
  return isStructured(normalized) ? 'structured' : 'partial';
}

export function createClassificationReceipt({ taskId, condition, output }) {
  if (typeof taskId !== 'string' || !taskId.trim()) throw new TypeError('taskId is required');
  if (!['math', 'prose'].includes(condition)) throw new TypeError('condition must be math or prose');
  if (typeof output !== 'string') throw new TypeError('output must be a string');
  return Object.freeze({
    schemaVersion: 1,
    taskId,
    condition,
    classification: classifyOutput(output),
    outputSha256: createHash('sha256').update(output, 'utf8').digest('hex'),
    outputChars: output.length
  });
}

export function compareReceipts(receipts) {
  if (!Array.isArray(receipts)) throw new TypeError('receipts must be an array');
  const groups = { math: [], prose: [] };
  const seen = new Set();
  for (const receipt of receipts) {
    if (!receipt || !Object.hasOwn(groups, receipt.condition) || !OUTPUT_CLASSES.includes(receipt.classification)) {
      throw new TypeError('invalid classification receipt');
    }
    const key = receipt.taskId + ':' + receipt.condition;
    if (seen.has(key)) throw new TypeError('duplicate taskId/condition receipt');
    seen.add(key);
    groups[receipt.condition].push(receipt);
  }
  const summarize = rows => {
    const n = rows.length;
    const counts = Object.fromEntries(OUTPUT_CLASSES.map(label => [label, rows.filter(row => row.classification === label).length]));
    return {
      n,
      counts,
      rates: Object.fromEntries(OUTPUT_CLASSES.map(label => [label, n ? counts[label] / n : null])),
      structuredProbability: n ? counts.structured / n : null
    };
  };
  const math = summarize(groups.math);
  const prose = summarize(groups.prose);
  return {
    math,
    prose,
    structuredRateDifference: math.structuredProbability === null || prose.structuredProbability === null
      ? null : math.structuredProbability - prose.structuredProbability,
    structuredRateRatio: math.structuredProbability === null || prose.structuredProbability === null || prose.structuredProbability === 0
      ? null : math.structuredProbability / prose.structuredProbability
  };
}
