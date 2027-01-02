#!/usr/bin/env node
import { createInterface } from 'node:readline';
import { encodeProse, decodeMath, createReceipt, appendReceipt } from './index.mjs';

const receiptPath = process.argv[2];
if (!receiptPath) {
  process.stderr.write('Usage: node math-encoder/runner.mjs <receipts.jsonl> < tasks.jsonl\n');
  process.exitCode = 2;
} else {
  const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of input) {
    if (!line.trim()) continue;
    let task;
    try {
      task = JSON.parse(line);
      if (typeof task.taskId !== 'string' || typeof task.text !== 'string') {
        throw new TypeError('each record requires string taskId and text fields');
      }
      const encoded = encodeProse(task.text);
      const decoded = decodeMath(encoded);
      const receipt = createReceipt({ taskId: task.taskId, input: task.text, encoded, decoded });
      appendReceipt(receipt, receiptPath);
      process.stdout.write(`${JSON.stringify({ taskId: task.taskId, encoded, classification: receipt.classification, roundTripExact: receipt.roundTripExact })}\n`);
    } catch (error) {
      process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
      process.exitCode = 1;
    }
  }
}
