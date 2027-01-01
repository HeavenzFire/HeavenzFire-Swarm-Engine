import { createHash } from "node:crypto";

function encode(value) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new TypeError("non-finite number");
    return JSON.stringify(value === 0 ? 0 : value);
  }
  if (Array.isArray(value)) return `[${value.map(encode).join(",")}]`;
  if (typeof value === "object") {
    const entries = Object.keys(value).sort().map((key) => {
      if (value[key] === undefined) throw new TypeError("undefined property");
      return `${JSON.stringify(key)}:${encode(value[key])}`;
    });
    return `{${entries.join(",")}}`;
  }
  throw new TypeError("unsupported JSON value");
}

const digest = (text) => createHash("sha256").update(text, "utf8").digest("hex");

export function independentlyVerifyReceipt(receipt, expectedPreviousHash = null) {
  const errors = [];
  if (!receipt || typeof receipt !== "object" || Array.isArray(receipt)) {
    return { valid: false, errors: ["receipt must be an object"] };
  }
  if (receipt.previous_receipt_hash !== expectedPreviousHash) errors.push("chain predecessor mismatch");
  const supplied = receipt.receipt_hash;
  if (typeof supplied !== "string" || !/^[a-f0-9]{64}$/i.test(supplied)) {
    errors.push("malformed receipt digest");
  } else {
    const fields = {};
    for (const key of Object.keys(receipt)) if (key !== "receipt_hash") fields[key] = receipt[key];
    if (digest(encode(fields)) !== supplied) errors.push("receipt digest mismatch");
  }
  return { valid: errors.length === 0, errors };
}

export function independentlyCheckEuler({ vertices, edges, faces }) {
  const index = new Map(vertices.map((v, i) => [v, i]));
  if (index.size !== vertices.length) throw new Error("duplicate vertices");
  const parent = vertices.map((_, i) => i);
  const root = (i) => {
    while (parent[i] !== i) { parent[i] = parent[parent[i]]; i = parent[i]; }
    return i;
  };
  for (const edge of edges) {
    if (!Array.isArray(edge) || edge.length !== 2 || !index.has(edge[0]) || !index.has(edge[1])) {
      throw new Error("invalid edge endpoint");
    }
    const a = root(index.get(edge[0])), b = root(index.get(edge[1]));
    if (a !== b) parent[a] = b;
  }
  const components = new Set(vertices.map((_, i) => root(i))).size;
  const residual = vertices.length - edges.length + faces - (components + 1);
  return { valid: residual === 0, components, residual };
}

function graphAdjacency(vertices, edges) {
  const ids = new Set(vertices);
  if (ids.size !== vertices.length) throw new Error("duplicate vertices");
  const adj = new Map(vertices.map((v) => [v, new Set()]));
  for (const [a, b] of edges) {
    if (!ids.has(a) || !ids.has(b)) throw new Error("unknown endpoint");
    if (a !== b) { adj.get(a).add(b); adj.get(b).add(a); }
  }
  return adj;
}

/** Independent factorial reference, intentionally capped at eight vertices. */
export function independentlyComputeTreewidth(vertices, edges, maxVertices = 8) {
  if (vertices.length > maxVertices) return { status: "abstain", exact: false, reason: "reference verifier size cap exceeded" };
  const initial = graphAdjacency(vertices, edges);
  let optimum = Number.POSITIVE_INFINITY;
  const used = new Set();
  function search(adj, width) {
    if (used.size === vertices.length) { optimum = Math.min(optimum, width); return; }
    if (width >= optimum) return;
    for (const v of vertices) {
      if (used.has(v)) continue;
      const neighbors = [...adj.get(v)].filter((x) => !used.has(x));
      if (Math.max(width, neighbors.length) >= optimum) continue;
      const next = new Map([...adj].map(([x, ns]) => [x, new Set(ns)]));
      for (let i = 0; i < neighbors.length; i++) {
        for (let j = i + 1; j < neighbors.length; j++) {
          next.get(neighbors[i]).add(neighbors[j]);
          next.get(neighbors[j]).add(neighbors[i]);
        }
      }
      used.add(v);
      search(next, Math.max(width, neighbors.length));
      used.delete(v);
    }
  }
  search(initial, 0);
  return { status: "pass", exact: true, treewidth: optimum === Number.POSITIVE_INFINITY ? 0 : optimum };
}
