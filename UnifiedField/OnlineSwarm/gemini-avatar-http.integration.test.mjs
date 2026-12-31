import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import { spawn } from 'node:child_process';
import { runCanary } from './gemini-canary-runner.mjs';

async function unusedPort() {
  const server = net.createServer();
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  return port;
}

test('20 injected Gemini results traverse real Avatar Body HTTP perception API', async () => {
  const root = path.resolve(process.cwd());
  const stateRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'hf-avatar-http-state-'));
  const evidence = fs.mkdtempSync(path.join(os.tmpdir(), 'hf-avatar-http-evidence-'));
  const port = await unusedPort();
  const base = `http://127.0.0.1:${port}`;
  const child = spawn(process.execPath, ['UnifiedField/AvatarBody/avatar-body-server.cjs'], {
    cwd: root,
    env: { ...process.env, HEAVENZFIRE_AVATAR_BODY_BIND_HOST: '127.0.0.1', HEAVENZFIRE_AVATAR_BODY_PORT: String(port), HEAVENZFIRE_STATE_ROOT: stateRoot },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let output = '';
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  child.stdout.on('data', chunk => { output += chunk; });
  child.stderr.on('data', chunk => { output += chunk; });
  try {
    await new Promise((resolve, reject) => {
      const ready = `listening at ${base}`;
      const onData = chunk => { output += chunk; if (output.includes(ready)) { child.stdout.off('data', onData); resolve(); } };
      child.stdout.on('data', onData);
      child.once('error', reject);
      child.once('exit', code => reject(new Error(`avatar_body_exit_${code}: ${output}`)));
    });
    const health = await fetch(`${base}/health`);
    assert.equal(health.status, 200);
    const healthBody = await health.json();
    assert.equal(healthBody.agentCount, 16);
    assert.equal(healthBody.physicalActuationEnabled, false);

    let generations = 0;
    const fetcher = async (url, options = {}) => {
      if (String(url).startsWith(`${base}/`)) return fetch(url, options);
      if (String(url).endsWith(':countTokens')) return new Response(JSON.stringify({ totalTokens: 500 }), { status: 200, headers: { 'content-type': 'application/json' } });
      if (options.method === 'GET') return new Response(JSON.stringify({ supportedGenerationMethods: ['generateContent'] }), { status: 200, headers: { 'content-type': 'application/json' } });
      const prompt = JSON.parse(options.body).contents[0].parts[0].text;
      const task = Number(prompt.match(/task=(\d+)/)?.[1]);
      generations++;
      return new Response(JSON.stringify({ usageMetadata: { promptTokenCount: 40, candidatesTokenCount: 12, thoughtsTokenCount: 3 }, candidates: [{ content: { parts: [{ text: JSON.stringify({ task, status: 'fixture-result' }) }] } }] }), { status: 200, headers: { 'content-type': 'application/json' } });
    };
    const summary = await runCanary({ apiKey: 'fixture-only-not-a-secret', model: 'gemini-3.5-flash-lite', runId: 'avatar-http-fixture', tasks: 20, parallel: 32, rpm: 60000, tpm: 60000, rpd: 22, budget: 0.01, avatarUrl: base, out: evidence, fetcher });
    const observationsResponse = await fetch(`${base}/api/observations?agentId=architect&limit=50`);
    assert.equal(observationsResponse.status, 200);
    const observationsBody = await observationsResponse.json();
    assert.equal(observationsBody.observations.length, 20);
    assert.equal(generations, 20);
    assert.equal(summary.inference, 20);
    assert.equal(summary.avatar_delivered, 20);
    assert.equal(summary.real_provider_inference, false);
    assert.equal(summary.execution_mode, 'injected_test_transport');
    assert.deepEqual(observationsBody.observations[0].data.result, { task: 0, status: 'fixture-result' });
    process.stdout.write(JSON.stringify({ avatar_health_http: health.status, avatar_perception_http: observationsResponse.status, avatar_agent_observations: observationsBody.observations.length, provider_fixture_calls: generations, real_provider_inference: summary.real_provider_inference }) + '\n');
  } finally {
    if (!child.killed) { child.kill(); await new Promise(resolve => child.once('exit', resolve)); }
    fs.rmSync(stateRoot, { recursive: true, force: true });
    fs.rmSync(evidence, { recursive: true, force: true });
  }
});