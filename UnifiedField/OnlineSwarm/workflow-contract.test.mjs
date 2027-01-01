import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const workflow = fs.readFileSync(path.join(root, '.github/workflows/gemini-online-swarm.yml'), 'utf8');
const legacy = fs.readFileSync(path.join(root, '.github/workflows/gemini-cloud-canary.yml'), 'utf8');

test('all cloud quota and budget defaults are zero', () => {
  for (const name of ['total_rpm', 'total_tpm', 'total_rpd', 'budget_usd']) {
    const input = workflow.match(new RegExp(`\\n      ${name}:([\\s\\S]*?)\\n      [a-z_]+:|\\n      ${name}:([\\s\\S]*?)\\n\\npermissions:`));
    assert.ok(input, `${name} input exists`);
    assert.match(input[0], /default: 0/);
  }
});

test('live Gemini job requires main authorization and all explicit confirmations', () => {
  assert.match(workflow, /authorize_main_branch == true/);
  assert.match(workflow, /github\.ref == 'refs\/heads\/main'/);
  assert.match(workflow, /approve_live_inference == true/);
  assert.match(workflow, /confirm_free_tier_no_billing == true/);
  assert.match(workflow, /confirm_project_quota_limits == true/);
});

test('canary defaults to one shard and twenty tasks', () => {
  assert.match(workflow, /shard_count:[\s\S]*?default: 1/);
  assert.match(workflow, /tasks_per_shard:[\s\S]*?default: 20/);
  assert.match(workflow, /max_parallel:[\s\S]*?default: 1/);
  assert.match(workflow, /parallel<1\|\|parallel>64/);
});

test('legacy Gemini workflow jobs are disabled', () => {
  assert.match(legacy, /preflight:\s*\n\s+if: false/);
  assert.match(legacy, /execute_shard:\s*\n\s+if: false/);
});

test('pull-request validation supplies safe planning defaults when workflow_dispatch inputs are absent', () => {
  for (const expected of ["MODE: ${{ inputs.mode || 'canary' }}", 'SHARD_COUNT: ${{ inputs.shard_count || 1 }}', 'TASKS: ${{ inputs.tasks_per_shard || 20 }}', 'PARALLEL: ${{ inputs.max_parallel || 1 }}', 'RPM: ${{ inputs.total_rpm || 0 }}', 'TPM: ${{ inputs.total_tpm || 0 }}', 'RPD: ${{ inputs.total_rpd || 0 }}', 'BUDGET: ${{ inputs.budget_usd || 0 }}']) {
    assert.ok(workflow.includes(expected), 'missing safe non-dispatch default: ' + expected);
  }
});

test('RPD job conditions use arithmetic-free comparisons and guard exact reservation before credentials', () => {
  assert.ok(workflow.includes('inputs.total_rpd > inputs.tasks_per_shard'));
  assert.ok(workflow.includes('inputs.total_rpd <= inputs.tasks_per_shard'));
  assert.doesNotMatch(workflow, /inputs\.total_rpd\s*[<>]=?\s*inputs\.tasks_per_shard\s*\+/);
  assert.ok(workflow.includes('(( RPD >= TASKS + 2 ))'));
  const guard = workflow.indexOf('Enforce exact RPD reservation before credential access');
  const credentials = workflow.indexOf('Check credential presence and bounds');
  assert.ok(guard >= 0 && credentials > guard, 'exact reservation must be checked before credential access');
});
