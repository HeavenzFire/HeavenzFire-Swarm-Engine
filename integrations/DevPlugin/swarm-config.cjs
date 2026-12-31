'use strict';
const fs = require('node:fs');
const path = require('node:path');
const manifestPath = process.env.HF_DEV_SWARM_MANIFEST || path.join(__dirname, 'swarm-manifest.json');
const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8').replace(/^\uFEFF/, ''));
function requireValue(ok, code) { if (!ok) throw new Error('swarm_manifest_invalid:' + code); }
requireValue(manifest.schemaVersion === 1 && manifest.owner === 'HeavenzFire', 'identity');
requireValue(manifest.telemetry?.enabled === false && manifest.telemetry?.mode === 'zero', 'telemetry');
requireValue(manifest.services?.mcp === 'http://127.0.0.1:18888' && manifest.services?.peerLink === 'http://127.0.0.1:18990' && manifest.services?.orchestrator === 'http://127.0.0.1:18797', 'service_endpoints');
requireValue(manifest.resources?.ramGuardMiB === 1536 && manifest.resources?.concurrency === 1, 'resource_limits');
requireValue(manifest.brain?.rule === 'REAL_INFERENCE_OR_FAIL_CLOSED' && manifest.brain?.realInferenceRequired === true && manifest.brain?.failClosedOnMissingEngine === true, 'brain_rule');
requireValue(JSON.stringify(manifest.accounting?.separateCounters) === JSON.stringify(['logical', 'concurrent', 'inference', 'failClosed']), 'accounting');
for (const key of ['receipts', 'deadLetterQueue', 'checkpoint']) requireValue(manifest.persistence?.[key]?.enabled === true, 'persistence_' + key);
requireValue(manifest.persistence.receipts.appendOnly === true && manifest.persistence.receipts.hashChain === 'sha256', 'receipts');
requireValue(manifest.persistence.deadLetterQueue.appendOnly === true && manifest.persistence.deadLetterQueue.hashChain === 'sha256', 'dead_letter_queue');
requireValue(manifest.persistence.checkpoint.atomicReplace === true, 'checkpoint');
module.exports = Object.freeze({ manifest, services: Object.freeze({ mcp: manifest.services.mcp, peerLink: manifest.services.peerLink, orchestrator: manifest.services.orchestrator }), ramGuardMiB: manifest.resources.ramGuardMiB, concurrency: manifest.resources.concurrency, persistence: manifest.persistence });
