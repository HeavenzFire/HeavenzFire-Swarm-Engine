import readline from 'node:readline';
import { verifyReceiptIntegrity } from '../src/engine/swarmCore.ts';
import { SwarmMcpBridge } from './mcpBridge.ts';
import { SwarmEngineCoordinator } from './swarmRunner.ts';

const coordinator = new SwarmEngineCoordinator();
const bridge = new SwarmMcpBridge({
  createAndStartRun: (input) => coordinator.createAndStartRun(input),
  getSnapshot: () => coordinator.getSnapshot(),
  selectRun: (runId) => coordinator.selectRun(runId),
  pauseActiveRun: () => coordinator.pauseActiveRun(),
  resumeRun: (runId, includeDlq, onlyTaskIds) =>
    coordinator.resumeRun(runId, includeDlq, onlyTaskIds),
  getManifestPage: (params) => coordinator.getManifestPage(params),
  getDlqSummary: (runId) => coordinator.getDlqSummary(runId),
  replayDlq: (runId, taskIds) => coordinator.replayDlq(runId, taskIds),
  getRunManifest: (runId) => coordinator.getRunManifest(runId),
  verifyReceipt: verifyReceiptIntegrity,
});

const rl = readline.createInterface({
  input: process.stdin,
  crlfDelay: Infinity,
});

rl.on('line', (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    process.stdout.write(
      `${JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } })}\n`
    );
    return;
  }
  void bridge.handleJsonRpc(parsed).then((resp) => {
    if (resp) {
      process.stdout.write(`${JSON.stringify(resp)}\n`);
    }
  });
});
