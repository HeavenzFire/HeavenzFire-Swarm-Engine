import 'dotenv/config';
import fs from 'node:fs';
import path from 'node:path';
import { GoogleGenAI } from '@google/genai';
import { RUNS_DIR, runBoundedSwarm, sha256Hex } from './swarm-runner.mjs';

function parseArgs(argv) {
  const args = {
    tasks: 10000,
    workers: 12,
    retries: 2,
    resume: null,
    probeOnly: false,
    replayDlq: false,
  };
  for (const raw of argv.slice(2)) {
    if (raw.startsWith('--tasks=')) args.tasks = Math.max(1, Math.min(10000, Number(raw.split('=')[1]) || 10000));
    else if (raw.startsWith('--workers=')) args.workers = Math.max(1, Math.min(32, Number(raw.split('=')[1]) || 12));
    else if (raw.startsWith('--retries=')) args.retries = Math.max(0, Math.min(5, Number(raw.split('=')[1]) || 2));
    else if (raw.startsWith('--resume=')) args.resume = raw.split('=')[1];
    else if (raw === '--probe-only') args.probeOnly = true;
    else if (raw === '--replay-dlq') args.replayDlq = true;
  }
  return args;
}

function buildManifest(runId, totalTasks) {
  const domains = ['classification', 'extraction', 'verification', 'summarization', 'triage'];
  const tasks = new Array(totalTasks);
  for (let i = 0; i < totalTasks; i++) {
    const seq = i + 1;
    const taskId = `task-${String(seq).padStart(5, '0')}`;
    const domain = domains[i % domains.length];
    const prompt = `Analyze logical shard ${taskId} (${domain}): output one concise verification verdict in under 20 words.`;
    tasks[i] = {
      taskId,
      sequence: seq,
      domain,
      prompt,
      inputHash: sha256Hex(`${runId}|${taskId}|${prompt}`),
    };
  }
  return tasks;
}

async function main() {
  const args = parseArgs(process.argv);
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  const ai =
    apiKey && apiKey !== 'MY_GEMINI_API_KEY'
      ? new GoogleGenAI({
          apiKey,
          httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
        })
      : null;

  const candidateNodes = [
    {
      id: 'gemini-flash-lite-primary',
      provider: 'gemini',
      endpoint: 'https://generativelanguage.googleapis.com',
      model: 'gemini-3.5-flash-lite',
      configuredWorkers: 12,
    },
    {
      id: 'gemini-helium-primary',
      provider: 'gemini',
      endpoint: 'https://generativelanguage.googleapis.com',
      model: 'gemini-helium',
      configuredWorkers: 8,
    },
    {
      id: 'ollama-lan-node',
      provider: 'ollama',
      endpoint: process.env.OLLAMA_ENDPOINT || 'http://127.0.0.1:11434',
      model: process.env.OLLAMA_MODEL || 'llama3.2:3b',
      configuredWorkers: 4,
    },
    {
      id: 'llamacpp-lan-node',
      provider: 'llamacpp',
      endpoint: process.env.LLAMACPP_ENDPOINT || 'http://127.0.0.1:8080',
      model: process.env.LLAMACPP_MODEL || 'qwen2.5-7b-instruct',
      configuredWorkers: 4,
    },
  ];

  async function executeTask(node, task) {
    const t0 = performance.now();
    if (node.provider === 'gemini') {
      if (!ai) throw new Error('GEMINI_API_KEY missing');
      const interaction = await Promise.race([
        ai.interactions.create({
          model: node.model,
          input: task.prompt,
          system_instruction: 'Return a concise, factual response.',
          generation_config: { thinking_level: 'minimal' },
          store: false,
        }),
        new Promise((_, reject) => setTimeout(() => reject(new Error('Gemini request timed out')), 20000)),
      ]);
      const text = interaction.output_text?.trim() ?? '';
      if (!text) throw new Error(`Empty output from ${node.model}`);
      return {
        output: text,
        interactionId: interaction.id ?? null,
        latencyMs: Math.max(1, Math.round(performance.now() - t0)),
        model: node.model,
      };
    }

    if (node.provider === 'ollama') {
      const resp = await fetch(`${node.endpoint}/api/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: node.model, prompt: task.prompt, stream: false, options: { num_predict: 64 } }),
        signal: AbortSignal.timeout(15000),
      });
      const ctype = resp.headers.get('content-type') ?? '';
      if (!resp.ok || !ctype.includes('application/json')) {
        throw new Error(`Ollama HTTP ${resp.status} (${ctype})`);
      }
      const data = await resp.json();
      if (!data.response?.trim()) throw new Error('Empty Ollama output');
      return {
        output: data.response.trim(),
        interactionId: null,
        latencyMs: Math.max(1, Math.round(performance.now() - t0)),
        model: node.model,
      };
    }

    const resp = await fetch(`${node.endpoint}/v1/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: node.model,
        messages: [{ role: 'user', content: task.prompt }],
        max_tokens: 120,
      }),
      signal: AbortSignal.timeout(15000),
    });
    const ctype = resp.headers.get('content-type') ?? '';
    if (!resp.ok || !ctype.includes('application/json')) {
      throw new Error(`${node.provider} HTTP ${resp.status} (${ctype})`);
    }
    const data = await resp.json();
    const out = data.choices?.[0]?.message?.content?.trim();
    if (!out) throw new Error('Empty completion');
    return {
      output: out,
      interactionId: data.id ?? null,
      latencyMs: Math.max(1, Math.round(performance.now() - t0)),
      model: node.model,
    };
  }

  console.log('Running MicroFederation inference admission probes...');
  const admittedNodes = [];
  for (const node of candidateNodes) {
    try {
      const probe = await executeTask(node, {
        taskId: 'admission-probe',
        prompt: 'Admission check: reply OK.',
      });
      admittedNodes.push({ ...node, operationalSlots: node.configuredWorkers });
      console.log(`  [ADMITTED] ${node.id} (${node.model}): ${node.configuredWorkers} slots (${probe.latencyMs}ms)`);
    } catch (err) {
      console.log(`  [OFFLINE ] ${node.id} (${node.endpoint}): 0 slots (${err instanceof Error ? err.message : err})`);
    }
  }

  if (args.probeOnly) {
    console.log(`Admission sweep complete: ${admittedNodes.length} nodes admitted.`);
    return;
  }

  if (admittedNodes.length === 0) {
    console.error('Cannot launch swarm: 0 operational inference slots admitted.');
    process.exitCode = 1;
    return;
  }

  const runId = args.resume || `run-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  const manifestPath = path.join(RUNS_DIR, runId, 'manifest.json');
  const tasks =
    args.resume && fs.existsSync(manifestPath)
      ? JSON.parse(fs.readFileSync(manifestPath, 'utf8'))
      : buildManifest(runId, args.tasks);

  console.log(`Launching durable swarm ${runId} (${tasks.length} logical tasks, pool=${args.workers})...`);
  const summary = await runBoundedSwarm({
    runId,
    name: `CLI ${tasks.length}-Task MicroFederation Swarm`,
    tasks,
    admittedNodes,
    executeTask,
    requestedWorkers: args.workers,
    maxRetries: args.retries,
    includeDlqOnResume: args.replayDlq,
    onProgress: ({ completed, dlq, total, receipt }) => {
      if (completed % 10 === 0 || completed + dlq === total) {
        console.log(
          `  [${receipt.taskId}] completed=${completed}/${total} dlq=${dlq} model=${receipt.model} latency=${receipt.latencyMs}ms sha256=${receipt.receiptHash.slice(0, 12)}`
        );
      }
    },
  });

  console.log('Swarm run finished:', summary.meta.status, summary);
  if (summary.meta.status === 'paused') {
    console.log(`Resume without duplicates: node run-10k-swarm.mjs --resume=${runId}`);
  }
}

void main();
