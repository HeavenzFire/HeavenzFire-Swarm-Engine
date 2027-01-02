import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const workflow = fs.readFileSync('.github/workflows/gemini-independent-agents.yml', 'utf8');

test('pull requests targeting main run the independent workflow verification job', () => {
  assert.match(workflow, /pull_request:\s*\n\s+branches: \[main\]/);
});

test('workflow is dispatchable and runs safe branch-only CI', () => {
  assert.match(workflow, /workflow_dispatch:/);
  assert.match(workflow, /hardbake\/swarm-engine-bootstrap-20261230/);
  assert.match(workflow, /node --test UnifiedField\/OnlineSwarm\/independent-agent-task\.test\.mjs/);
});

test('all quota and budget inputs default to zero', () => {
  for (const key of ['total_rpm', 'total_tpm', 'total_rpd', 'budget_usd']) {
    const block = workflow.match(new RegExp('\\n      ' + key + ':[\\s\\S]*?\\n      [a-z_]+:'));
    assert.ok(block, key + ' input exists');
    assert.match(block[0], /default: 0/);
  }
});

test('live inference is restricted to main and all explicit approvals', () => {
  for (const gate of [
    "github.event.inputs.approve_live_inference == 'true'",
    "github.event.inputs.confirm_free_tier_no_billing == 'true'",
    "github.event.inputs.confirm_project_quota_limits == 'true'",
    "github.event.inputs.authorize_main_branch == 'true'",
    "github.ref == 'refs/heads/main'",
    "github.event_name == 'workflow_dispatch'",
  ]) {
    assert.ok(workflow.includes(gate), 'missing gate: ' + gate);
  }
});

test('secret values are only tested for presence and never printed', () => {
  assert.match(workflow, /secrets\.GEMINI_API_KEY/);
  assert.match(workflow, /secrets\.GOOGLE_API_KEY/);
  assert.match(workflow, /GITHUB_ACTIONS_SECRET_PRESENT=/);
  assert.doesNotMatch(workflow, /echo .*GEMINI_API_KEY\}/);
  assert.doesNotMatch(workflow, /echo .*GOOGLE_API_KEY\}/);
});

test('this independent-agent workflow has no Avatar Body dependency', () => {
  assert.doesNotMatch(workflow, /Avatar Body|avatar-body|HF_AVATAR/);
});


test('independent-agent workflow accepts serial concurrency and defaults to one', () => {
  assert.match(workflow, /max_parallel:[\s\S]*?default: 1/);
  assert.ok(workflow.includes("fromJSON(github.event.inputs.max_parallel || '0') >= 1"));
  assert.ok(workflow.includes("fromJSON(github.event.inputs.max_parallel || '0') <= 64"));
  assert.ok(workflow.includes("max-parallel: ${{ fromJSON(github.event.inputs.max_parallel || '1') }}"));
});


test('RPD job conditions avoid unsupported expression arithmetic and shell guard keeps +2 margin', () => {
  assert.ok(workflow.includes("fromJSON(github.event.inputs.total_rpd || '0') > fromJSON(github.event.inputs.tasks_per_shard || '0')"));
  assert.ok(workflow.includes("fromJSON(github.event.inputs.total_rpd || '0') <= fromJSON(github.event.inputs.tasks_per_shard || '0')"));
  assert.doesNotMatch(workflow, /github\.event\.inputs\.total_rpd\s*[<>]=?\s*github\.event\.inputs\.tasks_per_shard\s*\+/);
  assert.ok(workflow.includes('RPD >= TASKS + 2'));
  assert.ok(workflow.includes('Enforce exact RPD reservation before credential access'));
});
