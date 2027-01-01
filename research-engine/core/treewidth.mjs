function normalizeGraph(vertices, edges) {
  if (!Array.isArray(vertices) || !Array.isArray(edges)) throw new TypeError("vertices and edges must be arrays");
  const ids = new Set(vertices);
  if (ids.size !== vertices.length) throw new Error("vertices must be unique");
  const adj = new Map(vertices.map((v) => [v, new Set()]));
  for (const edge of edges) {
    if (!Array.isArray(edge) || edge.length !== 2) throw new TypeError("edges must be [u, v] pairs");
    const [u, v] = edge;
    if (!ids.has(u) || !ids.has(v)) throw new Error("edge references unknown vertex");
    if (u !== v) { adj.get(u).add(v); adj.get(v).add(u); }
  }
  return adj;
}

function eliminate(adj, vertex, remaining) {
  const neighbors = [...adj.get(vertex)].filter((v) => remaining.has(v));
  for (let i = 0; i < neighbors.length; i += 1) {
    for (let j = i + 1; j < neighbors.length; j += 1) {
      adj.get(neighbors[i]).add(neighbors[j]);
      adj.get(neighbors[j]).add(neighbors[i]);
    }
  }
  remaining.delete(vertex);
  return neighbors.length;
}

function score(adj, vertex, remaining) {
  const neighbors = [...adj.get(vertex)].filter((v) => remaining.has(v));
  let missing = 0;
  for (let i = 0; i < neighbors.length; i += 1) {
    for (let j = i + 1; j < neighbors.length; j += 1) {
      if (!adj.get(neighbors[i]).has(neighbors[j])) missing += 1;
    }
  }
  return { missing, degree: neighbors.length, vertex };
}

function compareScore(a, b) {
  return a.missing - b.missing || a.degree - b.degree || String(a.vertex).localeCompare(String(b.vertex));
}

export function evaluateEliminationOrder(vertices, edges, order) {
  const adj = normalizeGraph(vertices, edges);
  if (!Array.isArray(order) || order.length !== vertices.length ||
      new Set(order).size !== vertices.length || order.some((v) => !adj.has(v))) {
    throw new Error("elimination order must be a complete permutation of vertices");
  }
  const remaining = new Set(vertices);
  const widths = [];
  let cost = 0;
  for (const vertex of order) {
    const width = eliminate(adj, vertex, remaining);
    widths.push({ vertex, width });
    cost += 2 ** (width + 1);
  }
  return { order: [...order], treewidthUpperBound: Math.max(0, ...widths.map((x) => x.width)), mergedWidths: widths, modeledCost: cost };
}

export function minFillOrder(vertices, edges) {
  const adj = normalizeGraph(vertices, edges);
  const remaining = new Set(vertices);
  const order = [];
  while (remaining.size) {
    const choice = [...remaining].map((v) => score(adj, v, remaining)).sort(compareScore)[0];
    order.push(choice.vertex);
    eliminate(adj, choice.vertex, remaining);
  }
  return evaluateEliminationOrder(vertices, edges, order);
}

/** Reverse a caller-supplied temporal order and evaluate it on the same graph. */
export function reverseTimeOrder(vertices, edges, temporalOrder) {
  if (!Array.isArray(temporalOrder) || temporalOrder.length !== vertices.length ||
      new Set(temporalOrder).size !== vertices.length ||
      temporalOrder.some((v) => !vertices.includes(v))) {
    throw new Error("temporalOrder must be a complete permutation of vertices");
  }
  return evaluateEliminationOrder(vertices, edges, [...temporalOrder].reverse());
}

/** Exhaustive exact treewidth, deliberately capped to keep runtime predictable. */
export function exactTreewidth(vertices, edges, { maxVertices = 9 } = {}) {
  if (vertices.length > maxVertices) {
    return { exact: false, status: "abstain", reason: `vertex count ${vertices.length} exceeds exact limit ${maxVertices}`, upperBound: minFillOrder(vertices, edges).treewidthUpperBound };
  }
  const upper = minFillOrder(vertices, edges);
  let best = upper.treewidthUpperBound;
  const adj0 = normalizeGraph(vertices, edges);
  const remaining0 = new Set(vertices);
  const order = [];
  let explored = 0;
  function visit(adj, remaining, widthSoFar) {
    explored += 1;
    if (remaining.size === 0) { best = Math.min(best, widthSoFar); return; }
    if (widthSoFar >= best) return;
    const candidates = [...remaining].map((v) => score(adj, v, remaining)).sort(compareScore);
    for (const candidate of candidates) {
      if (Math.max(widthSoFar, candidate.degree) >= best) continue;
      const nextAdj = new Map([...adj].map(([v, ns]) => [v, new Set(ns)]));
      const nextRemaining = new Set(remaining);
      const width = eliminate(nextAdj, candidate.vertex, nextRemaining);
      order.push(candidate.vertex);
      visit(nextAdj, nextRemaining, Math.max(widthSoFar, width));
      order.pop();
      if (best === 0) break;
    }
  }
  visit(adj0, remaining0, 0);
  return { exact: true, status: "pass", treewidth: best, exploredStates: explored, upperBound: upper.treewidthUpperBound };
}
