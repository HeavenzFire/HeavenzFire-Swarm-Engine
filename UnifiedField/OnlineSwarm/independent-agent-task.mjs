import crypto from 'node:crypto';

function safePart(value, name) {
  const text = String(value ?? '');
  if (!text || !/^[a-zA-Z0-9._-]{1,128}$/.test(text)) throw new Error(name + '_invalid');
  return text;
}

export function taskIdentity({ runId, shard, taskIndex }) {
  const run = safePart(runId, 'run_id');
  const shardNumber = Number(shard);
  const index = Number(taskIndex);
  if (!Number.isSafeInteger(shardNumber) || shardNumber < 0) throw new Error('shard_invalid');
  if (!Number.isSafeInteger(index) || index < 0) throw new Error('task_index_invalid');
  const taskId = run + ':shard:' + shardNumber + ':task:' + index;
  const agentId = 'gemini-agent:' + crypto.createHash('sha256').update(taskId).digest('hex').slice(0, 24);
  const context = { isolation: 'single-request-no-history', runId: run, shard: shardNumber, taskId, agentId };
  const contextSha256 = crypto.createHash('sha256').update(JSON.stringify(context)).digest('hex');
  return { runId: run, shard: shardNumber, taskIndex: index, taskId, agentId, contextSha256 };
}

export function buildIndependentTask(identityInput) {
  const identity = taskIdentity(identityInput);
  const context = {
    run_id: identity.runId,
    shard: identity.shard,
    task_id: identity.taskId,
    agent_id: identity.agentId,
    context_sha256: identity.contextSha256,
    isolation: 'independent-agent-single-task-context'
  };
  const prompt = [
    'You are an independent HeavenzFire inference agent.',
    'Execute only the task identified below. Do not reuse another agent result, fixture, prior conversation, or shared state.',
    'Return one compact JSON object with task_id, agent_id, status, and result.',
    'Do not claim external actions.',
    'Independent task context:',
    JSON.stringify(context)
  ].join('\\n');
  return Object.freeze({ ...identity, context: Object.freeze(context), prompt });
}
