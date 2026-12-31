import fs from 'node:fs';
import path from 'node:path';
import {
  parseAndRecoverWal,
  type SwarmTaskSpec,
  type TaskReceipt,
  type WalRecoveryResult,
} from '../src/engine/swarmCore.ts';
import type { SwarmRunMeta } from './types.ts';

const SWARM_ROOT = path.resolve(process.cwd(), '.swarm-data');
const RUNS_DIR = path.join(SWARM_ROOT, 'runs');

function sanitizeRunId(runId: string): string {
  if (!/^[a-zA-Z0-9_-]{3,64}$/.test(runId)) {
    throw new Error('Invalid runId format.');
  }
  return runId;
}

function resolveInsideRunsDir(runId: string, filename?: string): string {
  const safeId = sanitizeRunId(runId);
  const runDir = path.resolve(RUNS_DIR, safeId);
  if (!runDir.startsWith(RUNS_DIR + path.sep)) {
    throw new Error('Path escape blocked.');
  }
  if (!filename) {
    return runDir;
  }
  const target = path.resolve(runDir, filename);
  if (!target.startsWith(runDir + path.sep)) {
    throw new Error('File path escape blocked.');
  }
  return target;
}

export function ensureRunsRoot(): void {
  if (!fs.existsSync(RUNS_DIR)) {
    fs.mkdirSync(RUNS_DIR, { recursive: true });
  }
}

export function atomicWriteJson(filePath: string, data: unknown): void {
  const dir = path.dirname(filePath);
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  const tmpPath = `${filePath}.tmp-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
  const fd = fs.openSync(tmpPath, 'w');
  try {
    fs.writeSync(fd, JSON.stringify(data, null, 2), 0, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  fs.renameSync(tmpPath, filePath);
}

export function saveRunMeta(meta: SwarmRunMeta): void {
  ensureRunsRoot();
  const metaPath = resolveInsideRunsDir(meta.runId, 'meta.json');
  atomicWriteJson(metaPath, meta);
}

export function saveRunManifest(runId: string, tasks: SwarmTaskSpec[]): void {
  ensureRunsRoot();
  const manifestPath = resolveInsideRunsDir(runId, 'manifest.json');
  atomicWriteJson(manifestPath, tasks);
}

export function appendWalReceipt(runId: string, receipt: TaskReceipt): void {
  ensureRunsRoot();
  const walPath = resolveInsideRunsDir(runId, 'wal.jsonl');
  const dir = path.dirname(walPath);
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  const line = `${JSON.stringify(receipt)}\n`;
  const fd = fs.openSync(walPath, 'a');
  try {
    fs.writeSync(fd, line, null, 'utf8');
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}

export function loadRunFromDisk(runId: string): {
  meta: SwarmRunMeta;
  manifest: SwarmTaskSpec[];
  recovery: WalRecoveryResult;
} | null {
  ensureRunsRoot();
  const metaPath = resolveInsideRunsDir(runId, 'meta.json');
  const manifestPath = resolveInsideRunsDir(runId, 'manifest.json');
  const walPath = resolveInsideRunsDir(runId, 'wal.jsonl');

  if (!fs.existsSync(metaPath) || !fs.existsSync(manifestPath)) {
    return null;
  }

  const meta = JSON.parse(fs.readFileSync(metaPath, 'utf8')) as SwarmRunMeta;
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8')) as SwarmTaskSpec[];
  const rawWal = fs.existsSync(walPath) ? fs.readFileSync(walPath, 'utf8') : '';
  const recovery = parseAndRecoverWal(rawWal);

  return { meta, manifest, recovery };
}

export function listSavedRunMetas(): SwarmRunMeta[] {
  ensureRunsRoot();
  const entries = fs.readdirSync(RUNS_DIR, { withFileTypes: true });
  const metas: SwarmRunMeta[] = [];
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    try {
      const metaPath = resolveInsideRunsDir(entry.name, 'meta.json');
      if (fs.existsSync(metaPath)) {
        const meta = JSON.parse(fs.readFileSync(metaPath, 'utf8')) as SwarmRunMeta;
        metas.push(meta);
      }
    } catch {
      // Skip malformed directory
    }
  }
  return metas.sort((a, b) => (b.updatedAt > a.updatedAt ? 1 : -1));
}

export function readRawWal(runId: string): string {
  const walPath = resolveInsideRunsDir(runId, 'wal.jsonl');
  if (!fs.existsSync(walPath)) {
    return '';
  }
  return fs.readFileSync(walPath, 'utf8');
}

export function saveRunSynthesis(runId: string, report: unknown): void {
  ensureRunsRoot();
  const synPath = resolveInsideRunsDir(runId, 'synthesis.json');
  atomicWriteJson(synPath, report);
}

export function loadRunSynthesis<T>(runId: string): T | null {
  ensureRunsRoot();
  const synPath = resolveInsideRunsDir(runId, 'synthesis.json');
  if (!fs.existsSync(synPath)) {
    return null;
  }
  try {
    return JSON.parse(fs.readFileSync(synPath, 'utf8')) as T;
  } catch {
    return null;
  }
}

function sanitizeTaskId(taskId: string): string {
  if (!/^[a-zA-Z0-9_-]{3,64}$/.test(taskId)) {
    throw new Error('Invalid taskId format.');
  }
  return taskId;
}

export function saveTaskArtifact(runId: string, taskId: string, artifact: unknown): void {
  ensureRunsRoot();
  const safeTaskId = sanitizeTaskId(taskId);
  const artifactPath = resolveInsideRunsDir(runId, path.join('artifacts', `${safeTaskId}.json`));
  atomicWriteJson(artifactPath, artifact);
}

export function loadTaskArtifact<T>(runId: string, taskId: string): T | null {
  ensureRunsRoot();
  const safeTaskId = sanitizeTaskId(taskId);
  const artifactPath = resolveInsideRunsDir(runId, path.join('artifacts', `${safeTaskId}.json`));
  if (!fs.existsSync(artifactPath)) {
    return null;
  }
  try {
    return JSON.parse(fs.readFileSync(artifactPath, 'utf8')) as T;
  } catch {
    return null;
  }
}

