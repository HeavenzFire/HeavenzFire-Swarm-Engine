'use strict';

const { ENGINES, probeEngine, inferEngine, digestOutput } = require('./engine-runtime.cjs');
const { manifest, services, ramGuardMiB, concurrency, persistence } = require('./swarm-config.cjs');
const http = require('node:http');
const os = require('node:os');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const readline = require('node:readline');

const MODEL = process.env.HF_DEV_QWEN_MODEL || 'qwen2.5:0.5b';
const OLLAMA = 'http://127.0.0.1:11434';
const REQUIRED_RAM_MB = ramGuardMiB;
const MAX_RSS_MB = 6144;
const MAX_PROMPT_CHARS = 12000;
const DATA_DIR = process.env.HF_DEV_DATA_DIR || path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), '.local', 'share'), 'HeavenzFire', 'DevPlugin');
const LEDGER = process.env.HF_DEV_RECEIPT_PATH || path.join(DATA_DIR, persistence.receipts.file);
const DEAD_LETTER_QUEUE = process.env.HF_DEV_DLQ_PATH || path.join(DATA_DIR, persistence.deadLetterQueue.file);
const CHECKPOINT = process.env.HF_DEV_CHECKPOINT_PATH || path.join(DATA_DIR, persistence.checkpoint.file);
const ZERO_HASH = '0'.repeat(64);

const TOOLS = [
  { name: 'hf_dev_launcher_status', description: 'Measure local MCP, orchestrator, and PeerLink health and report observed PIDs; reboot persistence remains unverified unless independently exposed.', inputSchema: { type: 'object', properties: {}, additionalProperties: false }, annotations: { readOnlyHint: true } },
  { name: 'hf_dev_ram_gate', description: 'Measure free RAM and process RSS, and verify the exact local Qwen model is already installed. Never downloads or unloads models.', inputSchema: { type: 'object', properties: { model: { type: 'string', maxLength: 128 } }, additionalProperties: false }, annotations: { readOnlyHint: true } },
  { name: 'hf_dev_brain_infer', description: 'Run one real local Ollama Qwen inference only after RAM and installed-model admission. Records inference or fail-closed separately; prompt and response are not written to receipts.', inputSchema: { type: 'object', properties: { prompt: { type: 'string', minLength: 1, maxLength: MAX_PROMPT_CHARS }, workerId: { type: 'string', pattern: '^[A-Za-z0-9._-]{1,64}$' }, runId: { type: 'string', maxLength: 128 }, shardId: { type: 'string', maxLength: 128 } }, required: ['prompt', 'workerId', 'runId', 'shardId'], additionalProperties: false }, annotations: { openWorldHint: false } },
  { name: 'hf_dev_engine_probe', description: 'Probe one allowlisted local inference engine and list models actually reported by its loopback runtime.', inputSchema: { type: 'object', properties: { engine: { type: 'string', enum: Object.keys(ENGINES) } }, required: ['engine'], additionalProperties: false }, annotations: { readOnlyHint: true, openWorldHint: false } },
  { name: 'hf_dev_engine_infer', description: 'Execute one real chat or embedding inference request against an allowlisted loopback engine after RAM and model-presence admission; writes a hashed receipt and fails closed.', inputSchema: { type: 'object', properties: { engine: { type: 'string', enum: Object.keys(ENGINES) }, task: { type: 'string', enum: ['chat', 'embeddings'] }, model: { type: 'string', minLength: 1, maxLength: 256 }, prompt: { type: 'string', maxLength: MAX_PROMPT_CHARS }, input: { type: 'string' }, workerId: { type: 'string', pattern: '^[A-Za-z0-9._:-]{1,128}$' }, runId: { type: 'string', pattern: '^[A-Za-z0-9._:-]{1,128}$' }, shardId: { type: 'string', pattern: '^[A-Za-z0-9._:-]{1,128}$' } }, required: ['engine', 'task', 'model', 'workerId', 'runId', 'shardId'], additionalProperties: false }, annotations: { openWorldHint: false } },
  { name: 'hf_dev_receipts', description: 'Read the local append-only worker receipt ledger and aggregate logical, concurrent, inference, and fail-closed counts.', inputSchema: { type: 'object', properties: { runId: { type: 'string', maxLength: 128 }, workerId: { type: 'string', maxLength: 64 } }, additionalProperties: false }, annotations: { readOnlyHint: true } },
  { name: 'hf_dev_swarm_launch', description: 'Request admission for the smallest swarm slice. Fails closed unless dispatch adapter, exact commit, job-scoped GitHub token identity, and explicit dispatch approval are proven. Never reads or returns token values.', inputSchema: { type: 'object', properties: { logicalWorkers: { type: 'integer', minimum: 1, maximum: 10000 }, shards: { type: 'integer', minimum: 1, maximum: 100 }, workersPerShard: { type: 'integer', minimum: 1, maximum: 100 }, sourceCommit: { type: 'string', pattern: '^[a-f0-9]{40}$' }, dispatchApproved: { type: 'boolean' } }, required: ['logicalWorkers', 'shards', 'workersPerShard', 'sourceCommit', 'dispatchApproved'], additionalProperties: false }, annotations: { destructiveHint: true, openWorldHint: true } }
];

function sha256(value) { return crypto.createHash('sha256').update(value).digest('hex'); }
function safeId(value, fallback) { return typeof value === 'string' && /^[A-Za-z0-9._:-]{1,128}$/.test(value) ? value : fallback; }
function readLedger() {
  if (!fs.existsSync(LEDGER)) return [];
  const stat = fs.lstatSync(LEDGER);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 8 * 1024 * 1024) throw new Error('receipt_ledger_unavailable_or_oversized');
  const raw = fs.readFileSync(LEDGER, 'utf8');
  if (raw && !raw.endsWith('\n')) throw new Error('receipt_ledger_torn_tail');
  const rows = raw ? raw.trimEnd().split('\n').map(line => JSON.parse(line)) : [];
  let previousHash = ZERO_HASH;
  rows.forEach((row, index) => {
    const payload = { sequence: row.sequence, timestamp: row.timestamp, runId: row.runId, shardId: row.shardId, workerId: row.workerId, logical: row.logical, concurrent: row.concurrent, inference: row.inference, failClosed: row.failClosed, model: row.model, error: row.error, previousHash: row.previousHash };
    if (row.sequence !== index + 1 || row.previousHash !== previousHash || row.hash !== sha256(JSON.stringify(payload))) throw new Error('receipt_ledger_integrity_failure');
    previousHash = row.hash;
  });
  return rows;
}
function appendReceipt(input) {
  fs.mkdirSync(path.dirname(LEDGER), { recursive: true });
  const rows = readLedger();
  const previousHash = rows.length ? rows[rows.length - 1].hash : ZERO_HASH;
  const payload = {
    sequence: rows.length + 1,
    timestamp: new Date().toISOString(),
    runId: safeId(input.runId, 'unassigned'),
    shardId: safeId(input.shardId, 'unassigned'),
    workerId: safeId(input.workerId, 'dev-plugin'),
    logical: Number(input.logical || 0),
    concurrent: Number(input.concurrent || 0),
    inference: Number(input.inference || 0),
    failClosed: Number(input.failClosed || 0),
    model: input.model || null,
    error: input.error ? String(input.error).slice(0, 240) : null,
    previousHash
  };
  const row = { ...payload, hash: sha256(JSON.stringify(payload)) };
  const fd = fs.openSync(LEDGER, fs.constants.O_WRONLY | fs.constants.O_APPEND | fs.constants.O_CREAT | (fs.constants.O_NOFOLLOW || 0), 0o600);
  try { fs.writeSync(fd, JSON.stringify(row) + '\n'); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  return row;
}
function readDeadLetters() {
  if (!fs.existsSync(DEAD_LETTER_QUEUE)) return [];
  const stat = fs.lstatSync(DEAD_LETTER_QUEUE);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 8 * 1024 * 1024) throw new Error('dead_letter_queue_unavailable_or_oversized');
  const raw = fs.readFileSync(DEAD_LETTER_QUEUE, 'utf8');
  if (raw && !raw.endsWith('\n')) throw new Error('dead_letter_queue_torn_tail');
  const rows = raw ? raw.trimEnd().split('\n').map(line => JSON.parse(line)) : [];
  let previousHash = ZERO_HASH;
  rows.forEach((row, index) => {
    const payload = { sequence: row.sequence, timestamp: row.timestamp, runId: row.runId, shardId: row.shardId, workerId: row.workerId, category: row.category, reason: row.reason, logical: row.logical, inference: row.inference, failClosed: row.failClosed, previousHash: row.previousHash };
    if (row.sequence !== index + 1 || row.previousHash !== previousHash || row.hash !== sha256(JSON.stringify(payload))) throw new Error('dead_letter_queue_integrity_failure');
    previousHash = row.hash;
  });
  return rows;
}
function appendDeadLetter(input) {
  fs.mkdirSync(path.dirname(DEAD_LETTER_QUEUE), { recursive: true });
  const rows = readDeadLetters();
  const payload = { sequence: rows.length + 1, timestamp: new Date().toISOString(), runId: safeId(input.runId, 'unassigned'), shardId: safeId(input.shardId, 'unassigned'), workerId: safeId(input.workerId, 'heavenzfire-dev'), category: safeId(input.category, 'INFERENCE_FAIL_CLOSED'), reason: String(input.error || 'unspecified_failure').replace(/Bearer\s+\S+/gi, 'Bearer [redacted]').slice(0, 240), logical: Number(input.logical || 0), inference: Number(input.inference || 0), failClosed: Number(input.failClosed || 0), previousHash: rows.length ? rows[rows.length - 1].hash : ZERO_HASH };
  const row = { ...payload, hash: sha256(JSON.stringify(payload)) };
  const fd = fs.openSync(DEAD_LETTER_QUEUE, fs.constants.O_WRONLY | fs.constants.O_APPEND | fs.constants.O_CREAT | (fs.constants.O_NOFOLLOW || 0), 0o600);
  try { fs.writeSync(fd, JSON.stringify(row) + '\n'); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  return row;
}
function readCheckpoint() {
  if (!fs.existsSync(CHECKPOINT)) return null;
  const stat = fs.lstatSync(CHECKPOINT);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 1024 * 1024) throw new Error('checkpoint_unavailable_or_oversized');
  const value = JSON.parse(fs.readFileSync(CHECKPOINT, 'utf8'));
  if (value.schemaVersion !== 1 || !Number.isSafeInteger(value.lastReceiptSequence) || typeof value.lastReceiptHash !== 'string') throw new Error('checkpoint_integrity_failure');
  return value;
}
function writeCheckpoint(input, receipt, deadLetter) {
  fs.mkdirSync(path.dirname(CHECKPOINT), { recursive: true });
  if (fs.existsSync(CHECKPOINT)) { const stat = fs.lstatSync(CHECKPOINT); if (!stat.isFile() || stat.isSymbolicLink()) throw new Error('checkpoint_path_not_regular_file'); }
  const prior = readCheckpoint();
  const checkpoint = { schemaVersion: 1, updatedAt: new Date().toISOString(), status: input.status || 'RECORDED', lastReceiptSequence: receipt.sequence, lastReceiptHash: receipt.hash, lastDeadLetterSequence: deadLetter ? deadLetter.sequence : (prior?.lastDeadLetterSequence || 0), runId: receipt.runId, shardId: receipt.shardId, workerId: receipt.workerId, counters: { logical: receipt.logical, concurrent: receipt.concurrent, inference: receipt.inference, failClosed: receipt.failClosed } };
  const temp = `${CHECKPOINT}.${process.pid}.tmp`;
  fs.writeFileSync(temp, JSON.stringify(checkpoint) + '\n', { encoding: 'utf8', flag: 'wx', mode: 0o600 });
  try { fs.renameSync(temp, CHECKPOINT); } catch (error) { try { fs.unlinkSync(temp); } catch {} throw error; }
  return checkpoint;
}
function recordOutcome(input) {
  const receipt = appendReceipt(input);
  const deadLetter = receipt.failClosed > 0 ? appendDeadLetter(input) : null;
  const checkpoint = writeCheckpoint({ status: input.status || (receipt.inference > 0 ? 'INFERENCE_MEASURED' : 'FAIL_CLOSED') }, receipt, deadLetter);
  return { receipt, deadLetter, checkpoint };
}
async function getJson(url, timeoutMs = 1500) {
  const response = await fetch(url, { signal: AbortSignal.timeout(timeoutMs), redirect: 'error' });
  const data = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, data };
}
async function launcherStatus() {
  const endpoints = {
    mcp: new URL('/health', services.mcp).toString(),
    orchestrator: new URL('/health', services.orchestrator).toString(),
    peerlink: new URL('/health', services.peerLink).toString()
  };
  const services = {};
  for (const [name, url] of Object.entries(endpoints)) {
    try { const r = await getJson(url); services[name] = { reachable: r.ok, status: r.status, pid: Number.isInteger(r.data.pid) ? r.data.pid : null, service: r.data.service || null }; }
    catch { services[name] = { reachable: false, status: null, pid: null, service: null }; }
  }
  return { services, devPluginPid: process.pid, rebootSurvival: 'NOT_VERIFIED', telemetry: 'DISABLED', ramGuardMiB: REQUIRED_RAM_MB, concurrency, note: 'Health responses prove current reachability only; no scheduled-task or post-reboot evidence is exposed by these endpoints.' };
}
async function ramGate(model = MODEL) {
  if (typeof model !== 'string' || !/^[A-Za-z0-9._:/-]{1,128}$/.test(model)) return { admitted: false, status: 'MODEL_NAME_INVALID' };
  const freeRamMb = Math.floor(os.freemem() / 1048576);
  const totalRamMb = Math.floor(os.totalmem() / 1048576);
  const processRssMb = Math.ceil(process.memoryUsage().rss / 1048576);
  let installed = false;
  let inventoryStatus = 'UNAVAILABLE';
  try {
    const r = await getJson(`${OLLAMA}/api/tags`, 2500);
    inventoryStatus = r.ok ? 'MEASURED' : `HTTP_${r.status}`;
    installed = r.ok && Array.isArray(r.data.models) && r.data.models.some(item => item.name === model || item.model === model);
  } catch { inventoryStatus = 'UNREACHABLE'; }
  const reasons = [];
  if (freeRamMb < REQUIRED_RAM_MB) reasons.push('FREE_RAM_BELOW_1536_MIB');
  if (processRssMb > MAX_RSS_MB) reasons.push('PROCESS_RSS_ABOVE_6144_MIB');
  if (!installed) reasons.push('MODEL_NOT_VERIFIED_INSTALLED');
  return { admitted: reasons.length === 0, status: reasons.length ? 'FAIL_CLOSED' : 'ADMITTED', model, freeRamMb, totalRamMb, processRssMb, requiredFreeRamMiB: REQUIRED_RAM_MB, maxProcessRssMiB: MAX_RSS_MB, concurrency, modelInstalled: installed, inventoryStatus, reasons };
}
async function infer(args) {
  const runId = safeId(args.runId, 'invalid-run');
  const shardId = safeId(args.shardId, 'unassigned');
  const workerId = safeId(args.workerId, 'invalid-worker');
  const gate = await ramGate();
  if (!gate.admitted) {
    const recorded = recordOutcome({ runId, shardId, workerId, logical: 1, concurrent: 0, inference: 0, failClosed: 1, model: gate.model, error: gate.reasons.join(','), status: 'FAIL_CLOSED', category: 'BRAIN_ADMISSION_FAIL_CLOSED' });
    return { ok: false, status: 'FAIL_CLOSED', inference: 0, failClosed: 1, gate, ...recorded };
  }
  const started = Date.now();
  try {
    const result = await inferEngine({ engine: 'ollama', task: 'chat', model: gate.model, prompt: args.prompt });
    const outputSha256 = digestOutput(result.output);
    const recorded = recordOutcome({ runId, shardId, workerId, logical: 1, concurrent: 1, inference: 1, failClosed: 0, model: result.model, status: 'INFERENCE_MEASURED' });
    return { ok: true, status: 'INFERENCE_MEASURED', inference: 1, failClosed: 0, model: result.model, latencyMs: Date.now() - started, response: result.output, outputSha256, ...recorded };
  } catch (error) {
    const recorded = recordOutcome({ runId, shardId, workerId, logical: 1, concurrent: 0, inference: 0, failClosed: 1, model: gate.model, error: error.message, status: 'FAIL_CLOSED', category: 'BRAIN_INFERENCE_FAIL_CLOSED' });
    return { ok: false, status: 'FAIL_CLOSED', inference: 0, failClosed: 1, error: String(error.message || error), ...recorded };
  }
}
function receipts(args = {}) {
  const rows = readLedger().filter(row => (!args.runId || row.runId === args.runId) && (!args.workerId || row.workerId === args.workerId));
  const deadLetters = readDeadLetters().filter(row => !args.runId || row.runId === args.runId);
  return { count: rows.length, logical: rows.reduce((n, r) => n + r.logical, 0), concurrent: rows.reduce((n, r) => n + r.concurrent, 0), inference: rows.reduce((n, r) => n + r.inference, 0), failClosed: rows.reduce((n, r) => n + r.failClosed, 0), deadLetterCount: deadLetters.length, checkpoint: readCheckpoint(), receipts: rows };
}
async function callTool(name, args = {}) {
  if (name === 'hf_dev_launcher_status') return launcherStatus();
  if (name === 'hf_dev_ram_gate') return ramGate(args.model || MODEL);
  if (name === 'hf_dev_brain_infer') {
    if (typeof args.prompt !== 'string' || !args.prompt.trim() || args.prompt.length > MAX_PROMPT_CHARS) throw new Error('prompt_required_or_too_large');
    for (const key of ['workerId', 'runId', 'shardId']) if (!/^[A-Za-z0-9._:-]{1,128}$/.test(String(args[key] || ''))) throw new Error(`${key}_invalid`);
    return infer(args);
  }
  if (name === 'hf_dev_engine_probe') {
    if (!Object.hasOwn(ENGINES, args.engine)) throw new Error('engine_not_executable');
    return probeEngine(args.engine);
  }
  if (name === 'hf_dev_engine_infer') {
    if (!Object.hasOwn(ENGINES, args.engine)) throw new Error('engine_not_executable');
    if (!['chat', 'embeddings'].includes(args.task)) throw new Error('task_not_supported_by_execution_slice');
    if (typeof args.model !== 'string' || !args.model.trim() || args.model.length > 256) throw new Error('model_required');
    if (args.task === 'chat' && (typeof args.prompt !== 'string' || !args.prompt.trim() || args.prompt.length > MAX_PROMPT_CHARS)) throw new Error('prompt_required_or_too_large');
    if (args.task === 'embeddings' && !(typeof args.input === 'string' || (Array.isArray(args.input) && args.input.length > 0 && args.input.length <= 64 && args.input.every(x => typeof x === 'string' && x.length <= MAX_PROMPT_CHARS)))) throw new Error('embedding_input_required_or_invalid');
    for (const key of ['workerId', 'runId', 'shardId']) if (!/^[A-Za-z0-9._:-]{1,128}$/.test(String(args[key] || ''))) throw new Error(key + '_invalid');
    const freeRamMb = Math.floor(os.freemem() / 1048576);
    const processRssMb = Math.ceil(process.memoryUsage().rss / 1048576);
    if (freeRamMb < REQUIRED_RAM_MB || processRssMb > MAX_RSS_MB) {
      const reason = freeRamMb < REQUIRED_RAM_MB ? 'FREE_RAM_BELOW_1536_MIB' : 'PROCESS_RSS_ABOVE_6144_MIB';
      const receipt = appendReceipt({ runId: args.runId, shardId: args.shardId, workerId: args.workerId, logical: 1, concurrent: 0, inference: 0, failClosed: 1, model: args.model, error: reason });
      return { ok: false, status: 'FAIL_CLOSED', engine: args.engine, inference: 0, failClosed: 1, freeRamMb, processRssMb, receipt };
    }
    const probe = await probeEngine(args.engine);
    if (!probe.models.includes(args.model)) {
      const receipt = appendReceipt({ runId: args.runId, shardId: args.shardId, workerId: args.workerId, logical: 1, concurrent: 0, inference: 0, failClosed: 1, model: args.model, error: 'MODEL_NOT_REPORTED_BY_ENGINE' });
      return { ok: false, status: 'FAIL_CLOSED', engine: args.engine, inference: 0, failClosed: 1, probe, receipt };
    }
    const started = Date.now();
    try {
      const result = await inferEngine({ engine: args.engine, task: args.task, model: args.model, prompt: args.prompt, input: args.input });
      const outputSha256 = digestOutput(result.output);
      const receipt = appendReceipt({ runId: args.runId, shardId: args.shardId, workerId: args.workerId, logical: 1, concurrent: 1, inference: 1, failClosed: 0, model: result.model, error: null });
      return { ok: true, status: 'INFERENCE_MEASURED', engine: args.engine, model: result.model, task: args.task, output: result.output, outputSha256, latencyMs: Date.now() - started, inference: 1, failClosed: 0, receipt };
    } catch (error) {
      const receipt = appendReceipt({ runId: args.runId, shardId: args.shardId, workerId: args.workerId, logical: 1, concurrent: 0, inference: 0, failClosed: 1, model: args.model, error: error.message });
      return { ok: false, status: 'FAIL_CLOSED', engine: args.engine, inference: 0, failClosed: 1, error: error.message, receipt };
    }
  }
  if (name === 'hf_dev_receipts') return receipts(args);
  if (name === 'hf_dev_swarm_launch') {
    const { logicalWorkers, shards, workersPerShard, sourceCommit, dispatchApproved } = args;
    if (!Number.isSafeInteger(logicalWorkers) || logicalWorkers < 1 || logicalWorkers > 10000 ||
        !Number.isSafeInteger(shards) || shards < 1 || shards > 100 ||
        !Number.isSafeInteger(workersPerShard) || workersPerShard < 1 || workersPerShard > 100 ||
        !/^[a-f0-9]{40}$/.test(String(sourceCommit || '')) || typeof dispatchApproved !== 'boolean') {
      throw new Error('invalid_swarm_launch_request');
    }
    if (logicalWorkers !== shards * workersPerShard) throw new Error('logical_worker_count_must_equal_shards_times_workers_per_shard');
    const receipt = appendReceipt({ runId: `admission-${Date.now()}`, shardId: 'admission', workerId: 'dev-admission', logical: logicalWorkers, concurrent: 0, inference: 0, failClosed: logicalWorkers, error: 'NO_VERIFIED_JOB_SCOPED_GITHUB_TOKEN_OR_DISPATCH_ADAPTER' });
    return { status: 'FAIL_CLOSED_NO_DISPATCH', logical: logicalWorkers, concurrent: 0, inference: 0, failClosed: logicalWorkers, sourceCommit, dispatchApproved, githubTokenIdentity: process.env.GITHUB_TOKEN ? 'PRESENT_IN_PROCESS_NOT_PROVEN_JOB_SCOPED' : 'MISSING', dispatchAdapter: 'NOT_CONFIGURED', launched: false, receipt, required: ['verified workflow dispatch adapter', 'job-scoped GITHUB_TOKEN identity with least-privilege workflow permissions', 'explicit dispatch approval'] };
  }
  throw new Error('unknown_tool');
}

function send(message) { process.stdout.write(JSON.stringify(message) + '\n'); }
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', async line => {
  let msg;
  try { msg = JSON.parse(line); } catch { return; }
  if (msg.method === 'notifications/initialized' || msg.method === 'notifications/cancelled') return;
  if (msg.method === 'initialize') return send({ jsonrpc: '2.0', id: msg.id, result: { protocolVersion: '2025-03-26', capabilities: { tools: {} }, serverInfo: { name: 'heavenzfire-dev', version: '0.1.0' } } });
  if (msg.method === 'ping') return send({ jsonrpc: '2.0', id: msg.id, result: {} });
  if (msg.method === 'tools/list') return send({ jsonrpc: '2.0', id: msg.id, result: { tools: TOOLS } });
  if (msg.method === 'tools/call') {
    try {
      const result = await callTool(msg.params?.name, msg.params?.arguments || {});
      return send({ jsonrpc: '2.0', id: msg.id, result: { content: [{ type: 'text', text: JSON.stringify(result) }], structuredContent: result, isError: false } });
    } catch (error) {
      return send({ jsonrpc: '2.0', id: msg.id, result: { content: [{ type: 'text', text: String(error.message || error) }], isError: true } });
    }
  }
  if (msg.id !== undefined) send({ jsonrpc: '2.0', id: msg.id, error: { code: -32601, message: 'method_not_found' } });
});

module.exports = { TOOLS, callTool, ramGate, receipts, appendReceipt, readLedger };
