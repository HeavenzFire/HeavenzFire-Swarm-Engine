import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";

const cli = new URL("./generate-handoff.mjs", import.meta.url);
const valid = {
  runId: "53266013213",
  branch: "feat/example",
  headSha: "a".repeat(40),
  status: "success",
  startedAt: "2027-01-02T07:00:00.000Z",
  finishedAt: "2027-01-02T07:05:00.000Z",
  tasks: { planned: 10, completed: 9, failed: 1, skipped: 0 },
  engines: ["gemma", "qwen"],
  notes: ["Receipt-backed summary"]
};
async function invoke(args) {
  const dir = await mkdtemp(join(tmpdir(), "swarm-handoff-"));
  return { dir, result: spawnSync(process.execPath, [cli.pathname, ...args], { encoding: "utf8", cwd: dir }) };
}
test("renders task accounting, provenance, and verification boundary", async () => {
  const dir = await mkdtemp(join(tmpdir(), "swarm-handoff-"));
  try {
    const input = join(dir, "receipt.json");
    await writeFile(input, JSON.stringify(valid));
    const result = spawnSync(process.execPath, [cli.pathname, "--input", input], { encoding: "utf8" });
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /53266013213/);
    assert.match(result.stdout, /\| 10 \| 9 \| 1 \| 0 \| 0 \|/);
    assert.match(result.stdout, /does not independently verify provider inference/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("rejects missing required receipt fields", async () => {
  const dir = await mkdtemp(join(tmpdir(), "swarm-handoff-"));
  try {
    const input = join(dir, "bad.json");
    await writeFile(input, JSON.stringify({ ...valid, headSha: undefined }));
    const result = spawnSync(process.execPath, [cli.pathname, "--input", input], { encoding: "utf8" });
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /missing required field: headSha/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("rejects unaccounted task totals and unknown fields", async () => {
  const dir = await mkdtemp(join(tmpdir(), "swarm-handoff-"));
  try {
    const input = join(dir, "bad.json");
    await writeFile(input, JSON.stringify({ ...valid, tasks: { planned: 2, completed: 2, failed: 1, skipped: 0 } }));
    let result = spawnSync(process.execPath, [cli.pathname, "--input", input], { encoding: "utf8" });
    assert.match(result.stderr, /cannot exceed planned/);
    await writeFile(input, JSON.stringify({ ...valid, apiKey: "never-accept-this" }));
    result = spawnSync(process.execPath, [cli.pathname, "--input", input], { encoding: "utf8" });
    assert.match(result.stderr, /unsupported receipt field: apiKey/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("writes output without clobbering and requires --force to replace", async () => {
  const dir = await mkdtemp(join(tmpdir(), "swarm-handoff-"));
  try {
    const input = join(dir, "receipt.json"), output = join(dir, "handoff.md");
    await writeFile(input, JSON.stringify(valid));
    let result = spawnSync(process.execPath, [cli.pathname, "--input", input, "--output", output], { encoding: "utf8" });
    assert.equal(result.status, 0, result.stderr);
    assert.match(await readFile(output, "utf8"), /Swarm execution handoff/);
    result = spawnSync(process.execPath, [cli.pathname, "--input", input, "--output", output], { encoding: "utf8" });
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /refusing to overwrite/);
    result = spawnSync(process.execPath, [cli.pathname, "--input", input, "--output", output, "--force"], { encoding: "utf8" });
    assert.equal(result.status, 0, result.stderr);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("help is available without receipt input", () => {
  const result = spawnSync(process.execPath, [cli.pathname, "--help"], { encoding: "utf8" });
  assert.equal(result.status, 0);
  assert.match(result.stdout, /Receipt format/);
});
