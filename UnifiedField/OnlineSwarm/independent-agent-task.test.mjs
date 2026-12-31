import test from 'node:test';
import assert from 'node:assert/strict';
import { buildIndependentTask, taskIdentity } from './independent-agent-task.mjs';

test('each logical task receives a unique stable agent_id and task_id', () => {
  const tasks = Array.from({ length: 25 }, (_, taskIndex) => buildIndependentTask({ runId: 'run-42', shard: 3, taskIndex }));
  assert.equal(new Set(tasks.map(task => task.taskId)).size, 25);
  assert.equal(new Set(tasks.map(task => task.agentId)).size, 25);
  assert.equal(new Set(tasks.map(task => task.contextSha256)).size, 25);
  assert.ok(tasks.every(task => task.taskId.startsWith('run-42:shard:3:task:')));
});

test('each agent receives a distinct isolated single-request context with no shared result', () => {
  const a = buildIndependentTask({ runId: 'run-42', shard: 0, taskIndex: 0 });
  const b = buildIndependentTask({ runId: 'run-42', shard: 0, taskIndex: 1 });
  assert.notEqual(a.prompt, b.prompt);
  assert.notEqual(a.contextSha256, b.contextSha256);
  assert.equal(a.context.isolation, 'independent-agent-single-task-context');
  assert.equal(b.context.isolation, 'independent-agent-single-task-context');
  assert.equal(a.context.task_id, a.taskId);
  assert.equal(b.context.agent_id, b.agentId);
  assert.equal(Object.hasOwn(a, 'result'), false);
  assert.equal(Object.hasOwn(b, 'result'), false);
});

test('identity is deterministic for retries but changes across tasks and shards', () => {
  const first = taskIdentity({ runId: 'run-42', shard: 0, taskIndex: 7 });
  assert.deepEqual(first, taskIdentity({ runId: 'run-42', shard: 0, taskIndex: 7 }));
  assert.notEqual(first.taskId, taskIdentity({ runId: 'run-42', shard: 1, taskIndex: 7 }).taskId);
  assert.notEqual(first.agentId, taskIdentity({ runId: 'run-42', shard: 0, taskIndex: 8 }).agentId);
});

test('invalid identity components fail closed', () => {
  assert.throws(() => taskIdentity({ runId: '', shard: 0, taskIndex: 0 }), /run_id_invalid/);
  assert.throws(() => taskIdentity({ runId: 'run', shard: -1, taskIndex: 0 }), /shard_invalid/);
  assert.throws(() => taskIdentity({ runId: 'run', shard: 0, taskIndex: -1 }), /task_index_invalid/);
});
