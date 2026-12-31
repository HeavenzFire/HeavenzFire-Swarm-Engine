/** Classical directed-graph topology metrics ported from the preregistered attractor protocol. */
export type DirectedEdge = readonly [source: number, destination: number];
export type WeightedTransition = Readonly<{ source: number; destination: number; count: number }>;

function validateNode(node: number): void {
  if (!Number.isSafeInteger(node) || node < 0) throw new RangeError('Node IDs must be nonnegative safe integers.');
}

export function normalizeEdges(edges: Iterable<DirectedEdge>): Set<string> {
  const normalized = new Set<string>();
  for (const edge of edges) {
    const [source, destination] = edge;
    validateNode(source);
    validateNode(destination);
    normalized.add(`${source}:${destination}`);
  }
  return normalized;
}

function decodeEdge(edge: string): DirectedEdge {
  const [source, destination] = edge.split(':').map(Number);
  return [source, destination];
}

export function stronglyConnectedComponents(
  nodes: Iterable<number>,
  edgeSet: Set<string>
): number[][] {
  const adjacency = new Map<number, number[]>();
  const reverse = new Map<number, number[]>();
  for (const node of nodes) {
    validateNode(node);
    adjacency.set(node, []);
    reverse.set(node, []);
  }
  for (const key of edgeSet) {
    const [source, destination] = decodeEdge(key);
    if (!adjacency.has(source)) adjacency.set(source, []);
    if (!adjacency.has(destination)) adjacency.set(destination, []);
    if (!reverse.has(source)) reverse.set(source, []);
    if (!reverse.has(destination)) reverse.set(destination, []);
    adjacency.get(source)!.push(destination);
    reverse.get(destination)!.push(source);
  }
  for (const row of adjacency.values()) row.sort((a, b) => a - b);
  for (const row of reverse.values()) row.sort((a, b) => a - b);

  const visited = new Set<number>();
  const order: number[] = [];
  for (const start of [...adjacency.keys()].sort((a, b) => a - b)) {
    if (visited.has(start)) continue;
    visited.add(start);
    const stack: Array<{ node: number; exiting: boolean }> = [{ node: start, exiting: false }];
    while (stack.length) {
      const frame = stack.pop()!;
      if (frame.exiting) {
        order.push(frame.node);
        continue;
      }
      stack.push({ node: frame.node, exiting: true });
      const row = adjacency.get(frame.node) ?? [];
      for (let i = row.length - 1; i >= 0; i--) {
        const next = row[i];
        if (!visited.has(next)) {
          visited.add(next);
          stack.push({ node: next, exiting: false });
        }
      }
    }
  }

  visited.clear();
  const components: number[][] = [];
  for (const start of order.reverse()) {
    if (visited.has(start)) continue;
    const component: number[] = [];
    const stack = [start];
    visited.add(start);
    while (stack.length) {
      const node = stack.pop()!;
      component.push(node);
      for (const next of reverse.get(node) ?? []) {
        if (!visited.has(next)) {
          visited.add(next);
          stack.push(next);
        }
      }
    }
    components.push(component.sort((a, b) => a - b));
  }
  return components.sort((a, b) => a[0] - b[0]);
}

export function recurrentComponents(nodes: Iterable<number>, edges: Set<string>): number[][] {
  return stronglyConnectedComponents(nodes, edges).filter(
    (component) => component.length > 1 || edges.has(`${component[0]}:${component[0]}`)
  );
}

export function recurrentEdges(nodes: Iterable<number>, edges: Set<string>): Set<string> {
  const result = new Set<string>();
  for (const component of recurrentComponents(nodes, edges)) {
    const members = new Set(component);
    for (const key of edges) {
      const [source, destination] = decodeEdge(key);
      if (members.has(source) && members.has(destination)) result.add(key);
    }
  }
  return result;
}

function canonicalCycle(cycle: number[]): string {
  const rotations = cycle.map((_, index) => cycle.slice(index).concat(cycle.slice(0, index)));
  const canonical = rotations.sort((a, b) => {
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
    return 0;
  })[0];
  return canonical.join('>');
}

export function simpleCycles(
  edges: Set<string>,
  minLength = 2,
  maxLength = 8,
  cap = 100_000
): Set<string> {
  if (!Number.isSafeInteger(minLength) || !Number.isSafeInteger(maxLength) ||
      minLength < 1 || maxLength < minLength || !Number.isSafeInteger(cap) || cap < 1) {
    throw new RangeError('Invalid cycle bounds.');
  }
  const adjacency = new Map<number, number[]>();
  const nodes = new Set<number>();
  for (const key of edges) {
    const [source, destination] = decodeEdge(key);
    nodes.add(source);
    nodes.add(destination);
    if (!adjacency.has(source)) adjacency.set(source, []);
    adjacency.get(source)!.push(destination);
  }
  for (const row of adjacency.values()) row.sort((a, b) => a - b);

  const found = new Set<string>();
  for (const start of [...nodes].sort((a, b) => a - b)) {
    const path = [start];
    const used = new Set([start]);
    const walk = (current: number): void => {
      for (const next of adjacency.get(current) ?? []) {
        if (next === start && path.length >= minLength) {
          found.add(canonicalCycle(path));
          if (found.size > cap) throw new RangeError(`Cycle cap ${cap} exceeded.`);
        } else if (next > start && !used.has(next) && path.length < maxLength) {
          used.add(next);
          path.push(next);
          walk(next);
          path.pop();
          used.delete(next);
        }
      }
    };
    walk(start);
  }
  return found;
}

export function buildTransitionCounts(states: Iterable<number>): Map<string, number> {
  const sequence = [...states];
  const counts = new Map<string, number>();
  for (let i = 0; i + 1 < sequence.length; i++) {
    validateNode(sequence[i]);
    validateNode(sequence[i + 1]);
    const key = `${sequence[i]}:${sequence[i + 1]}`;
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return counts;
}

export function fullTransitionEdges(counts: Map<string, number>, minCount = 2): Set<string> {
  if (!Number.isSafeInteger(minCount) || minCount < 1) throw new RangeError('minCount must be >= 1.');
  return new Set([...counts].filter(([, count]) => Number.isSafeInteger(count) && count >= minCount).map(([key]) => key));
}

export function sparseTopKEdges(counts: Map<string, number>, k: number): Set<string> {
  if (!Number.isSafeInteger(k) || k < 1) throw new RangeError('k must be >= 1.');
  const bySource = new Map<number, Array<{ key: string; destination: number; count: number }>>();
  for (const [key, count] of counts) {
    if (!Number.isSafeInteger(count) || count < 1) throw new RangeError('Transition counts must be positive safe integers.');
    const [source, destination] = decodeEdge(key);
    if (!bySource.has(source)) bySource.set(source, []);
    bySource.get(source)!.push({ key, destination, count });
  }
  const result = new Set<string>();
  for (const rows of bySource.values()) {
    rows.sort((a, b) => b.count - a.count || a.destination - b.destination);
    for (const row of rows.slice(0, k)) result.add(row.key);
  }
  return result;
}

export interface TopologyRetentionMetrics {
  nodeCount: number;
  baselineEdgeCount: number;
  recoveredEdgeCount: number;
  baselineRecurrentEdgeCount: number;
  recoveredRecurrentEdgeCount: number;
  baselineCycleCount: number;
  recoveredCycleCount: number;
  attractorTopologyRetention: number | null;
  cycleRetention: number | null;
  baselineCycleLengthHistogram: Record<string, number>;
  recoveredCycleLengthHistogram: Record<string, number>;
}

function histogram(cycles: Set<string>): Record<string, number> {
  const result: Record<string, number> = {};
  for (const cycle of cycles) {
    const length = cycle.split('>').length;
    result[String(length)] = (result[String(length)] ?? 0) + 1;
  }
  return Object.fromEntries(Object.entries(result).sort(([a], [b]) => Number(a) - Number(b)));
}

export function retentionMetrics(
  nodes: Iterable<number>,
  baselineInput: Iterable<DirectedEdge>,
  recoveredInput: Iterable<DirectedEdge>,
  cycleMin = 2,
  cycleMax = 8
): TopologyRetentionMetrics {
  const nodeSet = new Set(nodes);
  for (const node of nodeSet) validateNode(node);
  const baseline = normalizeEdges(baselineInput);
  const recovered = normalizeEdges(recoveredInput);
  const baselineRecurrent = recurrentEdges(nodeSet, baseline);
  const recoveredRecurrent = recurrentEdges(nodeSet, recovered);
  const baselineCycles = simpleCycles(baseline, cycleMin, cycleMax);
  const recoveredCycles = simpleCycles(recovered, cycleMin, cycleMax);
  let recurrentIntersection = 0;
  for (const edge of baselineRecurrent) if (recoveredRecurrent.has(edge)) recurrentIntersection++;
  let cycleIntersection = 0;
  for (const cycle of baselineCycles) if (recoveredCycles.has(cycle)) cycleIntersection++;
  return {
    nodeCount: nodeSet.size,
    baselineEdgeCount: baseline.size,
    recoveredEdgeCount: recovered.size,
    baselineRecurrentEdgeCount: baselineRecurrent.size,
    recoveredRecurrentEdgeCount: recoveredRecurrent.size,
    baselineCycleCount: baselineCycles.size,
    recoveredCycleCount: recoveredCycles.size,
    attractorTopologyRetention: baselineRecurrent.size ? recurrentIntersection / baselineRecurrent.size : null,
    cycleRetention: baselineCycles.size ? cycleIntersection / baselineCycles.size : null,
    baselineCycleLengthHistogram: histogram(baselineCycles),
    recoveredCycleLengthHistogram: histogram(recoveredCycles),
  };
}
