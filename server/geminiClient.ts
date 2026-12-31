import { GoogleGenAI } from '@google/genai';

const ALLOWED_GEMINI_MODELS = new Set([
  'gemini-helium',
  'gemini-3.5-flash-lite',
  'gemini-4-hydrogen',
]);

let cachedClient: GoogleGenAI | null = null;
let cachedKey: string | undefined;

function getGeminiClient(): GoogleGenAI | null {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey || apiKey === 'MY_GEMINI_API_KEY') {
    return null;
  }
  if (!cachedClient || cachedKey !== apiKey) {
    cachedClient = new GoogleGenAI({
      apiKey,
      httpOptions: {
        headers: { 'User-Agent': 'aistudio-build' },
      },
    });
    cachedKey = apiKey;
  }
  return cachedClient;
}

export function isGeminiConfigured(): boolean {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  return Boolean(apiKey && apiKey !== 'MY_GEMINI_API_KEY');
}

export function normalizeGeminiModel(model: string): string {
  const trimmed = model.trim();
  if (ALLOWED_GEMINI_MODELS.has(trimmed)) {
    return trimmed;
  }
  return 'gemini-helium';
}

export interface GeminiExecutionResult {
  output: string;
  interactionId: string | null;
  latencyMs: number;
  model: string;
}

export async function executeGeminiTask(
  model: string,
  prompt: string,
  timeoutMs = 20000,
  systemInstruction?: string
): Promise<GeminiExecutionResult> {
  const ai = getGeminiClient();
  if (!ai) {
    throw new Error('GEMINI_API_KEY is not configured in server environment.');
  }

  const safeModel = normalizeGeminiModel(model);
  const start = performance.now();

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const timeoutPromise = new Promise<never>((_resolve, reject) => {
      const id = setTimeout(() => {
        reject(new Error(`Gemini request timed out after ${timeoutMs}ms`));
      }, timeoutMs);
      controller.signal.addEventListener('abort', () => clearTimeout(id), { once: true });
    });

    const resolvedSystemInstruction =
      systemInstruction?.trim() ||
      'You are a high-throughput distributed worker node executing a verification micro-task. Return a concise, factual response.';

    const interaction = await Promise.race([
      ai.interactions.create({
        model: safeModel,
        input: prompt,
        system_instruction: resolvedSystemInstruction,
        generation_config: {
          thinking_level: safeModel === 'gemini-helium' ? 'minimal' : 'low',
        },
        store: false,
      }),
      timeoutPromise,
    ]);

    const latencyMs = Math.max(1, Math.round(performance.now() - start));
    const text = interaction.output_text?.trim() ?? '';
    if (!text) {
      throw new Error(`Empty output returned from ${safeModel}`);
    }

    return {
      output: text,
      interactionId: interaction.id ?? null,
      latencyMs,
      model: safeModel,
    };
  } finally {
    controller.abort();
    clearTimeout(timer);
  }
}

export async function probeGeminiNode(
  model: string,
  configuredWorkers: number
): Promise<{
  admitted: boolean;
  operationalSlots: number;
  latencyMs: number | null;
  note: string;
}> {
  if (!isGeminiConfigured()) {
    return {
      admitted: false,
      operationalSlots: 0,
      latencyMs: null,
      note: 'GEMINI_API_KEY missing in Secrets panel; 0 operational slots admitted.',
    };
  }

  const safeModel = normalizeGeminiModel(model);
  const probeCount = Math.max(1, Math.min(2, configuredWorkers));
  const start = performance.now();

  try {
    // Run a bounded admission concurrency check against real Interactions API
    const probes = Array.from({ length: probeCount }, (_, idx) =>
      executeGeminiTask(safeModel, `Admission probe #${idx + 1}: reply with "ADMITTED".`, 15000)
    );
    const settled = await Promise.allSettled(probes);
    const successes = settled.filter(
      (r): r is PromiseFulfilledResult<GeminiExecutionResult> => r.status === 'fulfilled'
    );
    const failures = settled.filter((r): r is PromiseRejectedResult => r.status === 'rejected');

    if (successes.length === 0) {
      const firstErr = failures[0]?.reason instanceof Error ? failures[0].reason.message : 'Probe failed';
      return {
        admitted: false,
        operationalSlots: 0,
        latencyMs: null,
        note: `Admission rejected (${firstErr}).`,
      };
    }

    const avgLatency = Math.round(
      successes.reduce((acc, s) => acc + s.value.latencyMs, 0) / successes.length
    );

    if (failures.length > 0) {
      const partialSlots = Math.max(1, Math.floor((configuredWorkers * successes.length) / probeCount));
      return {
        admitted: true,
        operationalSlots: partialSlots,
        latencyMs: avgLatency,
        note: `Degraded admission: ${successes.length}/${probeCount} concurrent probes succeeded (${Math.round(performance.now() - start)}ms).`,
      };
    }

    return {
      admitted: true,
      operationalSlots: configuredWorkers,
      latencyMs: avgLatency,
      note: `Verified ${probeCount}/${probeCount} concurrent probes on ${safeModel} (avg ${avgLatency}ms).`,
    };
  } catch (err) {
    return {
      admitted: false,
      operationalSlots: 0,
      latencyMs: null,
      note: err instanceof Error ? err.message : 'Gemini probe failed',
    };
  }
}

export async function executeGeminiStructuredJson<T>(
  preferredModel: string,
  prompt: string,
  schema: Record<string, unknown>,
  timeoutMs = 30000
): Promise<{ data: T; model: string; latencyMs: number; interactionId: string | null }> {
  const ai = getGeminiClient();
  if (!ai) {
    throw new Error('GEMINI_API_KEY is not configured in server environment.');
  }

  const candidateModels = Array.from(
    new Set([normalizeGeminiModel(preferredModel), 'gemini-3.5-flash-lite', 'gemini-helium'])
  );

  let lastError: Error = new Error('Structured Gemini execution failed.');
  for (const candidate of candidateModels) {
    const start = performance.now();
    const controller = new AbortController();
    try {
      const timeoutPromise = new Promise<never>((_resolve, reject) => {
        const id = setTimeout(() => {
          reject(new Error(`Gemini structured request timed out after ${timeoutMs}ms`));
        }, timeoutMs);
        controller.signal.addEventListener('abort', () => clearTimeout(id), { once: true });
      });

      const interaction = await Promise.race([
        ai.interactions.create({
          model: candidate,
          input: prompt,
          system_instruction:
            'You are a principal distributed systems and R&D analyst. Output valid JSON matching the schema and cite exact task IDs from the evidence.',
          response_format: {
            type: 'text',
            mime_type: 'application/json',
            schema,
          } as never,
          store: false,
        }),
        timeoutPromise,
      ]);

      const raw = interaction.output_text?.trim() ?? '';
      if (!raw) {
        throw new Error(`Empty JSON response from ${candidate}`);
      }
      const parsed = JSON.parse(raw) as T;
      return {
        data: parsed,
        model: candidate,
        latencyMs: Math.max(1, Math.round(performance.now() - start)),
        interactionId: interaction.id ?? null,
      };
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err));
      const msg = lastError.message;
      // Fallback to next free-tier pool only on rate limit / transient upstream issue
      if (!/429|RESOURCE_EXHAUSTED|503|timed out/i.test(msg)) {
        break;
      }
    } finally {
      controller.abort();
    }
  }

  throw lastError;
}
