import 'dotenv/config';
import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { verifyReceiptIntegrity, type ProviderKind } from './src/engine/swarmCore.ts';
import { verifyMerkleProof, type MerkleInclusionProof } from './src/engine/frontierCore.ts';
import { formatArtifactMarkdown } from './src/engine/typedWorkCore.ts';
import { isGeminiConfigured } from './server/geminiClient.ts';
import { SwarmMcpBridge } from './server/mcpBridge.ts';
import { SwarmEngineCoordinator } from './server/swarmRunner.ts';

const PORT = 3000;

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  const coordinator = new SwarmEngineCoordinator();
  const mcpBridge = new SwarmMcpBridge({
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
    getTaskArtifact: (runId, taskId) => coordinator.getTaskArtifact(runId, taskId),
    getMerkleTreeAndProof: (runId, taskId) => coordinator.getMerkleTreeAndProof(runId, taskId),
    compareRuns: (baselineRunId, candidateRunId) => coordinator.compareRuns(baselineRunId, candidateRunId),
    verifyReceipt: verifyReceiptIntegrity,
  });

  // Auto-probe enabled nodes on boot asynchronously, then auto-resume checkpointed run if flagged
  void coordinator.federation
    .probeAllEnabled()
    .then(() => coordinator.triggerPendingAutoResume())
    .catch(() => {});

  // Health & Environment Admission Summary
  app.get('/api/health', (_req, res) => {
    res.json({
      ok: true,
      geminiConfigured: isGeminiConfigured(),
      uptimeSec: Math.round(process.uptime()),
    });
  });

  // Federated Inference Nodes API
  app.get('/api/nodes', (_req, res) => {
    res.json({
      nodes: coordinator.federation.listNodes(),
      geminiConfigured: isGeminiConfigured(),
    });
  });

  app.post('/api/nodes', (req, res) => {
    try {
      const { name, provider, endpoint, model, configuredWorkers } = req.body as {
        name?: string;
        provider?: ProviderKind;
        endpoint?: string;
        model?: string;
        configuredWorkers?: number;
      };
      if (!name || !provider || !model) {
        res.status(400).json({ error: 'name, provider, and model are required.' });
        return;
      }
      const allowedProviders: ProviderKind[] = ['gemini', 'ollama', 'llamacpp', 'openai-compat'];
      if (!allowedProviders.includes(provider)) {
        res.status(400).json({ error: 'Unsupported inference provider kind.' });
        return;
      }
      const node = coordinator.federation.addNode({
        name,
        provider,
        endpoint: endpoint ?? 'http://127.0.0.1:11434',
        model,
        configuredWorkers: Number(configuredWorkers ?? 4),
      });
      res.status(201).json({ node });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to add node.' });
    }
  });

  app.patch('/api/nodes/:nodeId', (req, res) => {
    try {
      const node = coordinator.federation.updateNode(req.params.nodeId, req.body ?? {});
      res.json({ node });
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Node update failed.' });
    }
  });

  app.delete('/api/nodes/:nodeId', (req, res) => {
    const removed = coordinator.federation.removeNode(req.params.nodeId);
    if (!removed) {
      res.status(404).json({ error: 'Node not found.' });
      return;
    }
    res.json({ ok: true });
  });

  app.post('/api/nodes/probe-all', async (_req, res) => {
    try {
      const nodes = await coordinator.federation.probeAllEnabled();
      coordinator.syncQuotaStateFromNodes();
      res.json({ nodes });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Probe sweep failed.' });
    }
  });

  app.post('/api/nodes/:nodeId/probe', async (req, res) => {
    try {
      const node = await coordinator.federation.probeNode(req.params.nodeId);
      coordinator.syncQuotaStateFromNodes();
      res.json({ node });
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Node probe failed.' });
    }
  });

  // Swarm Runs API
  app.get('/api/runs', (_req, res) => {
    res.json({
      runs: coordinator.listRuns(),
      activeSnapshot: coordinator.getSnapshot(),
    });
  });

  app.get('/api/runs/active', (_req, res) => {
    res.json({
      snapshot: coordinator.getSnapshot(),
      runs: coordinator.listRuns(),
    });
  });

  app.get('/api/runs/compare', (req, res) => {
    try {
      const baseline = typeof req.query.baseline === 'string' ? req.query.baseline.trim() : '';
      const candidate = typeof req.query.candidate === 'string' ? req.query.candidate.trim() : '';
      if (!baseline || !candidate) {
        res.status(400).json({ error: 'baseline and candidate query parameters are required.' });
        return;
      }
      const comparison = coordinator.compareRuns(baseline, candidate);
      res.json({ comparison });
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Comparison failed.' });
    }
  });

  app.post('/api/verify/proof', (req, res) => {
    try {
      const body = req.body as Partial<MerkleInclusionProof>;
      if (
        !body ||
        typeof body.leafHash !== 'string' ||
        typeof body.root !== 'string' ||
        !Array.isArray(body.steps)
      ) {
        res.status(400).json({ error: 'Proof must include leafHash, root, and steps array.' });
        return;
      }
      const result = verifyMerkleProof(body as MerkleInclusionProof);
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Proof verification failed.' });
    }
  });

  app.post('/api/runs/start', async (req, res) => {
    try {
      const snapshot = await coordinator.createAndStartRun(req.body ?? {});
      res.status(201).json({ snapshot });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to start swarm.' });
    }
  });

  app.post('/api/runs/pause', async (_req, res) => {
    try {
      const snapshot = await coordinator.pauseActiveRun();
      res.json({ snapshot });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to pause swarm.' });
    }
  });

  app.post('/api/runs/:runId/select', (req, res) => {
    try {
      const snapshot = coordinator.selectRun(req.params.runId);
      res.json({ snapshot });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to select run.' });
    }
  });

  app.post('/api/runs/:runId/resume', async (req, res) => {
    try {
      const snapshot = await coordinator.resumeRun(req.params.runId, false);
      res.json({ snapshot });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to resume run.' });
    }
  });

  app.get('/api/runs/:runId/dlq', (req, res) => {
    try {
      const dlq = coordinator.getDlqSummary(req.params.runId);
      res.json({ dlq });
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'DLQ lookup failed.' });
    }
  });

  app.post('/api/runs/:runId/replay-dlq', async (req, res) => {
    try {
      const body = (req.body ?? {}) as { taskIds?: unknown };
      const taskIds = Array.isArray(body.taskIds)
        ? body.taskIds.filter((t): t is string => typeof t === 'string' && t.trim().length > 0)
        : undefined;
      const snapshot = await coordinator.replayDlq(req.params.runId, taskIds);
      res.json({ snapshot });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Failed to replay DLQ.' });
    }
  });

  app.get('/api/runs/:runId/manifest', (req, res) => {
    try {
      const manifest = coordinator.getRunManifest(req.params.runId);
      if (req.query.download === '1' || req.query.download === 'true') {
        res.setHeader('Content-Type', 'application/json; charset=utf-8');
        res.setHeader(
          'Content-Disposition',
          `attachment; filename="${manifest.runId}-manifest.json"`
        );
        res.send(JSON.stringify(manifest, null, 2));
        return;
      }
      res.json({ manifest });
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Manifest not found.' });
    }
  });

  app.post('/api/runs/:runId/verify-all', (req, res) => {
    try {
      const result = coordinator.verifyAllReceipts(req.params.runId);
      res.json(result);
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Verify-all failed.' });
    }
  });

  app.post('/api/runs/:runId/synthesize', async (req, res) => {
    try {
      const out = await coordinator.synthesizeRun(req.params.runId);
      res.json(out);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Synthesis failed.' });
    }
  });

  // Live SSE telemetry stream
  app.get('/api/runs/events', (req, res) => {
    res.setHeader('Content-Type', 'text/event-stream');
    res.setHeader('Cache-Control', 'no-cache');
    res.setHeader('Connection', 'keep-alive');
    res.flushHeaders();

    const initial = coordinator.getSnapshot();
    if (initial) {
      res.write(`data: ${JSON.stringify(initial)}\n\n`);
    }

    const unsubscribe = coordinator.subscribe((snapshot) => {
      res.write(`data: ${JSON.stringify(snapshot)}\n\n`);
    });

    const heartbeat = setInterval(() => {
      res.write(': keepalive\n\n');
    }, 15000);

    req.on('close', () => {
      clearInterval(heartbeat);
      unsubscribe();
    });
  });

  // Paginated 10k Logical Task Manifest & Receipt Inspection
  app.get('/api/runs/:runId/tasks', (req, res) => {
    try {
      const result = coordinator.getManifestPage({
        runId: req.params.runId,
        status: typeof req.query.status === 'string' ? req.query.status : 'all',
        taskType: typeof req.query.taskType === 'string' ? req.query.taskType : 'all',
        search: typeof req.query.search === 'string' ? req.query.search : '',
        page: Number(req.query.page ?? 1),
        pageSize: Number(req.query.pageSize ?? 25),
      });
      res.json(result);
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Manifest query failed.' });
    }
  });

  app.get('/api/runs/:runId/artifacts/:taskId', (req, res) => {
    try {
      const artifact = coordinator.getTaskArtifact(req.params.runId, req.params.taskId);
      if (!artifact) {
        res.status(404).json({ error: 'Artifact not found for task.' });
        return;
      }
      const shouldDownload = req.query.download === '1' || req.query.download === 'true';
      const format = req.query.format === 'md' ? 'md' : 'json';
      if (shouldDownload) {
        if (format === 'md') {
          res.setHeader('Content-Type', 'text/markdown; charset=utf-8');
          res.setHeader(
            'Content-Disposition',
            `attachment; filename="${artifact.runId}-${artifact.taskId}.md"`
          );
          res.send(formatArtifactMarkdown(artifact));
          return;
        }
        res.setHeader('Content-Type', 'application/json; charset=utf-8');
        res.setHeader(
          'Content-Disposition',
          `attachment; filename="${artifact.runId}-${artifact.taskId}.json"`
        );
        res.send(JSON.stringify(artifact, null, 2));
        return;
      }
      res.json({ artifact });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Artifact lookup failed.' });
    }
  });

  app.get('/api/runs/:runId/merkle', (req, res) => {
    try {
      const taskId = typeof req.query.taskId === 'string' ? req.query.taskId : undefined;
      const out = coordinator.getMerkleTreeAndProof(req.params.runId, taskId);
      res.json(out);
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Merkle lookup failed.' });
    }
  });

  app.post('/api/runs/:runId/upgrade-queued', (req, res) => {
    try {
      const body = (req.body ?? {}) as { priorityCount?: number };
      const priorityCount = Math.max(4, Math.min(48, Math.floor(Number(body.priorityCount ?? 12))));
      const result = coordinator.upgradeQueuedWorkload(req.params.runId, priorityCount);
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Queue upgrade failed.' });
    }
  });

  app.post('/api/runs/:runId/tasks/:taskId/verify', (req, res) => {
    try {
      const receipt = coordinator.getTaskReceipt(req.params.runId, req.params.taskId);
      if (!receipt) {
        res.status(404).json({ error: 'Receipt not found for task.' });
        return;
      }
      const verification = verifyReceiptIntegrity(receipt);
      res.json({ receipt, verification });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : 'Verification failed.' });
    }
  });

  app.get('/api/runs/:runId/export', (req, res) => {
    try {
      const bundle = coordinator.exportRunAuditBundle(req.params.runId);
      res.setHeader('Content-Type', 'application/x-ndjson; charset=utf-8');
      res.setHeader(
        'Content-Disposition',
        `attachment; filename="${bundle.meta.runId}-receipts.jsonl"`
      );
      res.send(bundle.rawWal);
    } catch (err) {
      res.status(404).json({ error: err instanceof Error ? err.message : 'Export failed.' });
    }
  });

  // Automated Durability & Crash-Recovery Verification Suite
  app.post('/api/durability/verify', async (_req, res) => {
    try {
      const report = await coordinator.runDurabilityVerificationSuite();
      res.json({ report });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Durability check failed.' });
    }
  });

  // Model Context Protocol (MCP) JSON-RPC 2.0 Bridge Endpoints
  app.get('/api/mcp/status', (_req, res) => {
    res.json({ bridge: mcpBridge.getStatus() });
  });

  app.post('/api/mcp/self-test', async (_req, res) => {
    try {
      const report = await mcpBridge.runMeasuredSelfTest();
      res.json({ report, bridge: mcpBridge.getStatus() });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'MCP self-test failed.' });
    }
  });

  app.post('/api/mcp', async (req, res) => {
    try {
      if (Array.isArray(req.body)) {
        const responses = (
          await Promise.all(req.body.map((item) => mcpBridge.handleJsonRpc(item)))
        ).filter((r) => r !== null);
        res.json(responses);
        return;
      }
      const response = await mcpBridge.handleJsonRpc(req.body);
      if (response === null) {
        res.status(204).end();
        return;
      }
      res.json(response);
    } catch (err) {
      res.status(400).json({
        jsonrpc: '2.0',
        id: null,
        error: { code: -32700, message: err instanceof Error ? err.message : 'Invalid MCP payload' },
      });
    }
  });

  // Vite middleware in dev, static dist in production
  const isProd = process.env.NODE_ENV === 'production' && fs.existsSync(path.resolve(process.cwd(), 'dist'));
  if (isProd) {
    const distDir = path.resolve(process.cwd(), 'dist');
    app.use(express.static(distDir));
    app.get('/{*path}', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`HeavenzFire Swarm Engine listening on http://localhost:${PORT}`);
  });
}

void startServer();
