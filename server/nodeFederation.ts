import fs from 'node:fs';
import path from 'node:path';
import type { InferenceNodeState, ProviderKind } from '../src/engine/swarmCore.ts';
import { executeGeminiTask, probeGeminiNode } from './geminiClient.ts';

const DATA_ROOT = path.resolve(process.cwd(), '.swarm-data');
const NODES_FILE = path.join(DATA_ROOT, 'nodes.json');

const DEFAULT_NODES: InferenceNodeState[] = [
  {
    id: 'gemini-flash-lite-primary',
    name: 'Gemini 3.5 Flash-Lite Swarm Pool',
    provider: 'gemini',
    endpoint: 'https://generativelanguage.googleapis.com',
    model: 'gemini-3.5-flash-lite',
    configuredWorkers: 12,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Awaiting live concurrent inference probe.',
    enabled: true,
    completedCount: 0,
    failedCount: 0,
  },
  {
    id: 'gemini-helium-primary',
    name: 'Gemini Helium Pool',
    provider: 'gemini',
    endpoint: 'https://generativelanguage.googleapis.com',
    model: 'gemini-helium',
    configuredWorkers: 8,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Awaiting live concurrent inference probe.',
    enabled: true,
    completedCount: 0,
    failedCount: 0,
  },
  {
    id: 'gemini-hydrogen-pool',
    name: 'Gemini 4 Hydrogen Pool',
    provider: 'gemini',
    endpoint: 'https://generativelanguage.googleapis.com',
    model: 'gemini-4-hydrogen',
    configuredWorkers: 4,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Awaiting live concurrent inference probe.',
    enabled: true,
    completedCount: 0,
    failedCount: 0,
  },
  {
    id: 'ollama-lan-node',
    name: 'Ollama Local / LAN Node',
    provider: 'ollama',
    endpoint: 'http://127.0.0.1:11434',
    model: 'llama3.2:3b',
    configuredWorkers: 4,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Awaiting LAN /api/tags & inference probe.',
    enabled: true,
    completedCount: 0,
    failedCount: 0,
  },
  {
    id: 'llamacpp-lan-node',
    name: 'llama.cpp Worker Server',
    provider: 'llamacpp',
    endpoint: 'http://127.0.0.1:8080',
    model: 'qwen2.5-7b-instruct',
    configuredWorkers: 4,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Awaiting /v1/models & completion inference probe.',
    enabled: true,
    completedCount: 0,
    failedCount: 0,
  },,
  {
    id: 'llama31-ollama-node',
    name: 'Meta Llama 3.1 8B Instruct',
    provider: 'ollama',
    endpoint: process.env.OLLAMA_LLAMA31_ENDPOINT ?? 'http://127.0.0.1:11434',
    model: process.env.OLLAMA_LLAMA31_MODEL ?? 'llama3.1',
    configuredWorkers: 1,
    operationalSlots: 0,
    admissionStatus: 'unverified',
    lastProbeAt: null,
    probeLatencyMs: null,
    admissionNote: 'Provisioning target only; must pass /api/tags and live inference admission before use.',
    enabled: false,
    completedCount: 0,
    failedCount: 0,
  }
];

function ensureDataDir(): void {
  if (!fs.existsSync(DATA_ROOT)) {
    fs.mkdirSync(DATA_ROOT, { recursive: true });
  }
}

function isMetadataHostBlocked(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  return (
    lower === '169.254.169.254' ||
    lower === 'metadata.google.internal' ||
    lower === 'metadata' ||
    lower.startsWith('169.254.') ||
    lower === '0.0.0.0' ||
    lower === '[::]' ||
    lower.startsWith('[fe80:') ||
    lower.startsWith('[fd00:ec2:')
  );
}

export function validateInferenceEndpoint(rawEndpoint: string, provider: ProviderKind): string {
  if (provider === 'gemini') {
    return 'https://generativelanguage.googleapis.com';
  }
  let parsed: URL;
  try {
    parsed = new URL(rawEndpoint.trim());
  } catch {
    throw new Error('Invalid endpoint URL format.');
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Endpoint URL must use http: or https: protocol.');
  }
  if (isMetadataHostBlocked(parsed.hostname)) {
    throw new Error('Blocked metadata or unspecified host address.');
  }
  return parsed.origin;
}

export class NodeFederationManager {
  private nodes: InferenceNodeState[] = [];

  constructor() {
    this.load();
  }

  private load(): void {
    ensureDataDir();
    if (fs.existsSync(NODES_FILE)) {
      try {
        const raw = fs.readFileSync(NODES_FILE, 'utf8');
        const parsed = JSON.parse(raw) as InferenceNodeState[];
        const hasFlashLite = Array.isArray(parsed) && parsed.some((n) => n.id === 'gemini-flash-lite-primary');
        if (Array.isArray(parsed) && parsed.length > 0 && hasFlashLite) {
          this.nodes = parsed;
          return;
        }
      } catch {
        // Fall through to defaults if corrupted or older schema
      }
    }
    this.nodes = DEFAULT_NODES.map((n) => ({ ...n }));
    this.save();
  }

  private save(): void {
    ensureDataDir();
    const tmp = `${NODES_FILE}.tmp-${process.pid}-${Date.now()}`;
    fs.writeFileSync(tmp, JSON.stringify(this.nodes, null, 2), 'utf8');
    fs.renameSync(tmp, NODES_FILE);
  }

  listNodes(): InferenceNodeState[] {
    return this.nodes.map((n) => ({ ...n }));
  }

  getNode(nodeId: string): InferenceNodeState | undefined {
    return this.nodes.find((n) => n.id === nodeId);
  }

  getAdmittedNodes(): InferenceNodeState[] {
    return this.nodes.filter(
      (n) =>
        n.enabled &&
        (n.admissionStatus === 'admitted' || n.admissionStatus === 'degraded') &&
        n.operationalSlots > 0
    );
  }

  addNode(input: {
    name: string;
    provider: ProviderKind;
    endpoint: string;
    model: string;
    configuredWorkers: number;
  }): InferenceNodeState {
    const safeName = input.name.trim().slice(0, 64);
    const safeModel = input.model.trim().slice(0, 64);
    if (!safeName || !safeModel) {
      throw new Error('Node name and model identifier are required.');
    }
    const safeEndpoint = validateInferenceEndpoint(input.endpoint, input.provider);
    const workers = Math.max(1, Math.min(32, Math.floor(input.configuredWorkers || 2)));
    const id = `${input.provider}-${Date.now().toString(36)}`;

    const created: InferenceNodeState = {
      id,
      name: safeName,
      provider: input.provider,
      endpoint: safeEndpoint,
      model: safeModel,
      configuredWorkers: workers,
      operationalSlots: 0,
      admissionStatus: 'unverified',
      lastProbeAt: null,
      probeLatencyMs: null,
      admissionNote: 'Added node; run admission probe to verify operational inference.',
      enabled: true,
      completedCount: 0,
      failedCount: 0,
    };

    this.nodes.push(created);
    this.save();
    return { ...created };
  }

  updateNode(
    nodeId: string,
    patch: Partial<Pick<InferenceNodeState, 'enabled' | 'configuredWorkers' | 'model' | 'endpoint' | 'name'>>
  ): InferenceNodeState {
    const node = this.nodes.find((n) => n.id === nodeId);
    if (!node) {
      throw new Error(`Node ${nodeId} not found.`);
    }
    if (typeof patch.enabled === 'boolean') {
      node.enabled = patch.enabled;
    }
    if (typeof patch.configuredWorkers === 'number' && Number.isFinite(patch.configuredWorkers)) {
      node.configuredWorkers = Math.max(1, Math.min(32, Math.floor(patch.configuredWorkers)));
      if (node.admissionStatus === 'admitted') {
        node.admissionStatus = 'unverified';
        node.operationalSlots = 0;
        node.admissionNote = 'Worker count changed; re-run admission probe.';
      }
    }
    if (typeof patch.model === 'string' && patch.model.trim()) {
      node.model = patch.model.trim().slice(0, 64);
    }
    if (typeof patch.name === 'string' && patch.name.trim()) {
      node.name = patch.name.trim().slice(0, 64);
    }
    if (typeof patch.endpoint === 'string' && patch.endpoint.trim()) {
      node.endpoint = validateInferenceEndpoint(patch.endpoint, node.provider);
      node.admissionStatus = 'unverified';
      node.operationalSlots = 0;
      node.admissionNote = 'Endpoint updated; re-run admission probe.';
    }
    this.save();
    return { ...node };
  }

  removeNode(nodeId: string): boolean {
    const before = this.nodes.length;
    this.nodes = this.nodes.filter((n) => n.id !== nodeId);
    if (this.nodes.length !== before) {
      this.save();
      return true;
    }
    return false;
  }

  recordExecutionOutcome(nodeId: string, ok: boolean): void {
    const node = this.nodes.find((n) => n.id === nodeId);
    if (!node) return;
    if (ok) {
      node.completedCount += 1;
    } else {
      node.failedCount += 1;
    }
  }

  markNodeDailyQuotaExhausted(nodeId: string, note: string): void {
    const node = this.nodes.find((n) => n.id === nodeId);
    if (!node) return;
    node.admissionStatus = 'offline';
    node.operationalSlots = 0;
    node.admissionNote = note.slice(0, 320);
    node.lastProbeAt = new Date().toISOString();
    this.save();
  }

  async probeNode(nodeId: string): Promise<InferenceNodeState> {
    const node = this.nodes.find((n) => n.id === nodeId);
    if (!node) {
      throw new Error(`Node ${nodeId} not found.`);
    }

    node.admissionStatus = 'probing';
    const now = new Date().toISOString();

    if (node.provider === 'gemini') {
      const res = await probeGeminiNode(node.model, node.configuredWorkers);
      node.lastProbeAt = now;
      node.probeLatencyMs = res.latencyMs;
      node.operationalSlots = res.operationalSlots;
      node.admissionStatus = res.admitted
        ? res.operationalSlots < node.configuredWorkers
          ? 'degraded'
          : 'admitted'
        : 'offline';
      node.admissionNote = res.note;
      this.save();
      return { ...node };
    }

    // Strict JSON + live inference probe for Ollama / llama.cpp / OpenAI-compatible LAN nodes
    const origin = validateInferenceEndpoint(node.endpoint, node.provider);
    const start = performance.now();

    try {
      if (node.provider === 'ollama') {
        const tagsResp = await fetch(`${origin}/api/tags`, {
          method: 'GET',
          signal: AbortSignal.timeout(3000),
          redirect: 'error',
        });
        const ctype = tagsResp.headers.get('content-type') ?? '';
        if (!tagsResp.ok || !ctype.includes('application/json')) {
          node.lastProbeAt = now;
          node.probeLatencyMs = Math.max(1, Math.round(performance.now() - start));
          node.operationalSlots = 0;
          node.admissionStatus = 'offline';
          node.admissionNote = `Rejected ${origin}/api/tags (HTTP ${tagsResp.status}, content-type=${ctype || 'unknown'}); 0 slots admitted.`;
          this.save();
          return { ...node };
        }
        const body = (await tagsResp.json()) as { models?: Array<{ name?: string }> };
        const names = (body.models ?? []).map((m) => m.name ?? '');
        const modelLoaded = names.some((n) => n === node.model || n.startsWith(`${node.model}:`));
        if (!modelLoaded) {
          node.lastProbeAt = now;
          node.probeLatencyMs = Math.max(1, Math.round(performance.now() - start));
          node.operationalSlots = 0;
          node.admissionStatus = 'degraded';
          node.admissionNote = `Ollama online, but model "${node.model}" not loaded in /api/tags; 0 slots admitted.`;
          this.save();
          return { ...node };
        }

        // Verify real inference generation succeeds
        const gen = await this.executeOnNode(node, 'Admission check: reply OK.', 6000);
        node.lastProbeAt = now;
        node.probeLatencyMs = gen.latencyMs;
        node.operationalSlots = node.configuredWorkers;
        node.admissionStatus = 'admitted';
        node.admissionNote = `Verified /api/tags & live completion on ${node.model} (${gen.latencyMs}ms).`;
        this.save();
        return { ...node };
      }

      // llama.cpp or OpenAI-compatible server: verify /v1/models returns JSON AND /v1/chat/completions succeeds
      const compatHeaders: Record<string, string> = {};
      const compatKey = process.env.OPENAI_COMPAT_API_KEY?.trim();
      if (node.provider === 'openai-compat' && compatKey) {
        compatHeaders.Authorization = `Bearer ${compatKey}`;
      }
      const modelsResp = await fetch(`${origin}/v1/models`, {
        method: 'GET',
        headers: compatHeaders,
        signal: AbortSignal.timeout(3000),
        redirect: 'error',
      });
      const ctype = modelsResp.headers.get('content-type') ?? '';
      if (!modelsResp.ok || !ctype.includes('application/json')) {
        node.lastProbeAt = now;
        node.probeLatencyMs = Math.max(1, Math.round(performance.now() - start));
        node.operationalSlots = 0;
        node.admissionStatus = 'offline';
        node.admissionNote = `Rejected ${origin}/v1/models (HTTP ${modelsResp.status}, content-type=${ctype || 'unknown'}); not a valid inference JSON API.`;
        this.save();
        return { ...node };
      }

      const completion = await this.executeOnNode(node, 'Admission check: reply OK.', 6000);
      node.lastProbeAt = now;
      node.probeLatencyMs = completion.latencyMs;
      node.operationalSlots = node.configuredWorkers;
      node.admissionStatus = 'admitted';
      node.admissionNote = `Verified /v1/models & live completion on ${node.model} (${completion.latencyMs}ms).`;
      this.save();
      return { ...node };
    } catch (err) {
      node.lastProbeAt = now;
      node.probeLatencyMs = null;
      node.operationalSlots = 0;
      node.admissionStatus = 'offline';
      const msg = err instanceof Error ? err.message : 'Connection failed';
      node.admissionNote = `Unreachable or non-inference response at ${origin} (${msg}). 0 operational slots.`;
      this.save();
      return { ...node };
    }
  }

  async probeAllEnabled(): Promise<InferenceNodeState[]> {
    const enabledIds = this.nodes.filter((n) => n.enabled).map((n) => n.id);
    await Promise.all(enabledIds.map((id) => this.probeNode(id)));
    this.save();
    return this.listNodes();
  }

  async executeOnNode(
    node: InferenceNodeState,
    prompt: string,
    timeoutMs: number,
    systemInstruction?: string
  ): Promise<{ output: string; interactionId: string | null; latencyMs: number; model: string }> {
    if (node.provider === 'gemini') {
      return executeGeminiTask(node.model, prompt, timeoutMs, systemInstruction);
    }

    const origin = validateInferenceEndpoint(node.endpoint, node.provider);
    const start = performance.now();
    const isTypedArtifact = Boolean(systemInstruction);

    if (node.provider === 'ollama') {
      const resp = await fetch(`${origin}/api/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: node.model,
          prompt: systemInstruction ? `${systemInstruction}\n\n${prompt}` : prompt,
          stream: false,
          options: { num_predict: isTypedArtifact ? 900 : 64 },
        }),
        signal: AbortSignal.timeout(timeoutMs),
        redirect: 'error',
      });
      const ctype = resp.headers.get('content-type') ?? '';
      if (!resp.ok || !ctype.includes('application/json')) {
        throw new Error(`Ollama returned HTTP ${resp.status} (${ctype})`);
      }
      const data = (await resp.json()) as { response?: string };
      const output = (data.response ?? '').trim();
      if (!output) throw new Error('Ollama returned empty response.');
      return {
        output,
        interactionId: null,
        latencyMs: Math.max(1, Math.round(performance.now() - start)),
        model: node.model,
      };
    }

    const messages: Array<{ role: string; content: string }> = [];
    if (systemInstruction) {
      messages.push({ role: 'system', content: systemInstruction });
    }
    messages.push({ role: 'user', content: prompt });

    const compatHeaders: Record<string, string> = { 'Content-Type': 'application/json' };
    const compatKey = process.env.OPENAI_COMPAT_API_KEY?.trim();
    if (node.provider === 'openai-compat' && compatKey) {
      compatHeaders.Authorization = `Bearer ${compatKey}`;
    }

    const resp = await fetch(`${origin}/v1/chat/completions`, {
      method: 'POST',
      headers: compatHeaders,
      body: JSON.stringify({
        model: node.model,
        messages,
        max_tokens: isTypedArtifact ? 900 : 120,
      }),
      signal: AbortSignal.timeout(timeoutMs),
      redirect: 'error',
    });
    const ctype = resp.headers.get('content-type') ?? '';
    if (!resp.ok || !ctype.includes('application/json')) {
      throw new Error(`${node.provider} returned HTTP ${resp.status} (${ctype})`);
    }
    const data = (await resp.json()) as {
      id?: string;
      choices?: Array<{ message?: { content?: string } }>;
    };
    const output = (data.choices?.[0]?.message?.content ?? '').trim();
    if (!output) throw new Error(`${node.provider} returned empty completion.`);
    return {
      output,
      interactionId: data.id ?? null,
      latencyMs: Math.max(1, Math.round(performance.now() - start)),
      model: node.model,
    };
  }
}
