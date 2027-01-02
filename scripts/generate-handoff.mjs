#!/usr/bin/env node
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

const USAGE = `Usage:
  node scripts/generate-handoff.mjs --input <receipt.json> [--output <packet.md>] [--force]
  node scripts/generate-handoff.mjs --help

Receipt format (unknown fields are rejected):
{
  "runId": "53266013213",
  "branch": "feat/example",
  "headSha": "<40-hex commit>",
  "status": "success|failure|cancelled|partial",
  "startedAt": "2027-01-02T07:00:00Z",
  "finishedAt": "2027-01-02T07:05:00Z",
  "tasks": { "planned": 100, "completed": 100, "failed": 0, "skipped": 0 },
  "engines": ["engine-a", "engine-b"],
  "notes": ["Optional factual note"]
}
`;

const allowed = new Set(["runId", "branch", "headSha", "status", "startedAt", "finishedAt", "tasks", "engines", "notes"]);
const statuses = new Set(["success", "failure", "cancelled", "partial"]);
const integer = (n) => Number.isSafeInteger(n) && n >= 0;
function fail(message) { throw new Error(message); }
function validate(r) {
  if (!r || typeof r !== "object" || Array.isArray(r)) fail("receipt must be a JSON object");
  for (const key of Object.keys(r)) if (!allowed.has(key)) fail(`unsupported receipt field: ${key}`);
  for (const key of ["runId", "branch", "headSha", "status", "startedAt", "finishedAt", "tasks", "engines"]) {
    if (!(key in r)) fail(`missing required field: ${key}`);
  }
  if (typeof r.runId !== "string" || !/^[A-Za-z0-9._:-]{1,80}$/.test(r.runId)) fail("runId must be 1-80 safe identifier characters");
  if (typeof r.branch !== "string" || !/^[A-Za-z0-9._/-]{1,200}$/.test(r.branch) || r.branch.startsWith("/") || r.branch.includes("..")) fail("branch must be a safe branch name");
  if (typeof r.headSha !== "string" || !/^[a-f0-9]{40}$/i.test(r.headSha)) fail("headSha must be a full 40-character commit SHA");
  if (!statuses.has(r.status)) fail("status must be success, failure, cancelled, or partial");
  const start = Date.parse(r.startedAt), end = Date.parse(r.finishedAt);
  if (!Number.isFinite(start) || !Number.isFinite(end) || new Date(start).toISOString() !== r.startedAt || new Date(end).toISOString() !== r.finishedAt) fail("timestamps must be valid ISO-8601 UTC strings");
  if (end < start) fail("finishedAt must not precede startedAt");
  if (!r.tasks || typeof r.tasks !== "object" || Array.isArray(r.tasks)) fail("tasks must be an object");
  for (const key of ["planned", "completed", "failed", "skipped"]) if (!integer(r.tasks[key])) fail(`tasks.${key} must be a non-negative integer`);
  if (r.tasks.completed + r.tasks.failed + r.tasks.skipped > r.tasks.planned) fail("completed + failed + skipped cannot exceed planned");
  if (!Array.isArray(r.engines) || r.engines.some(x => typeof x !== "string" || !x.trim() || x.length > 100)) fail("engines must be an array of non-empty names");
  if (r.notes !== undefined && (!Array.isArray(r.notes) || r.notes.some(x => typeof x !== "string" || x.length > 1000))) fail("notes must be an array of strings (max 1000 chars each)");
  return { ...r, notes: r.notes ?? [] };
}
function render(r) {
  const duration = (Date.parse(r.finishedAt) - Date.parse(r.startedAt)) / 1000;
  const lines = [
    "# Swarm execution handoff",
    "",
    `- Run: ${r.runId}`,
    `- Result: **${r.status.toUpperCase()}**`,
    `- Branch: \`${r.branch}\``,
    `- Head: \`${r.headSha}\``,
    `- Started: ${r.startedAt}`,
    `- Finished: ${r.finishedAt}`,
    `- Elapsed: ${duration} seconds`,
    "",
    "## Task accounting",
    "",
    "| Planned | Completed | Failed | Skipped | Unaccounted |",
    "|---:|---:|---:|---:|---:|",
    `| ${r.tasks.planned} | ${r.tasks.completed} | ${r.tasks.failed} | ${r.tasks.skipped} | ${r.tasks.planned - r.tasks.completed - r.tasks.failed - r.tasks.skipped} |`,
    "",
    "## Engines",
    "",
    ...(r.engines.length ? r.engines.map(x => `- ${x}`) : ["- None reported"]),
    "",
    "## Operator notes",
    "",
    ...(r.notes.length ? r.notes.map(x => `- ${x.replace(/[\r\n]/g, " ")}`) : ["- None supplied"]),
    "",
    "## Verification boundary",
    "",
    "- This packet reflects only the supplied receipt; it does not independently verify provider inference, CI, billing, quota, or worker liveness.",
    "- Attach the source workflow run URL and independently verified test/check results before treating this handoff as complete.",
    "- Do not include API keys, tokens, credentials, personal data, or raw environment dumps in receipts.",
    ""
  ];
  return lines.join("\n");
}
async function main(argv) {
  if (argv.includes("--help") || argv.length === 0) { process.stdout.write(USAGE); return; }
  let input, output, force = false;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--input" && argv[i + 1]) input = argv[++i];
    else if (argv[i] === "--output" && argv[i + 1]) output = argv[++i];
    else if (argv[i] === "--force") force = true;
    else fail(`unknown or incomplete argument: ${argv[i]}\n${USAGE}`);
  }
  if (!input) fail("--input is required");
  const receipt = validate(JSON.parse(await readFile(resolve(input), "utf8")));
  const packet = render(receipt);
  if (!output) { process.stdout.write(packet); return; }
  const target = resolve(output);
  if (!force) {
    try { await readFile(target); fail(`refusing to overwrite ${target}; pass --force`); }
    catch (error) { if (error.code !== "ENOENT") throw error; }
  }
  await writeFile(target, packet, { encoding: "utf8", flag: force ? "w" : "wx" });
  process.stdout.write(`Wrote handoff packet: ${target}\n`);
}
main(process.argv.slice(2)).catch(error => { process.stderr.write(`handoff: ${error.message}\n`); process.exitCode = 1; });
