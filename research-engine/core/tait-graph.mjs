function assertInteger(value, name, minimum = 0) {
  if (!Number.isSafeInteger(value) || value < minimum) throw new TypeError(`${name} must be a safe integer >= ${minimum}`);
}

export function connectedComponentCount(vertices, edges) {
  const parent = new Map(vertices.map((vertex) => [vertex, vertex]));
  const find = (vertex) => {
    let root = vertex;
    while (parent.get(root) !== root) root = parent.get(root);
    while (parent.get(vertex) !== vertex) {
      const next = parent.get(vertex);
      parent.set(vertex, root);
      vertex = next;
    }
    return root;
  };
  for (const [u, v] of edges) {
    if (!parent.has(u) || !parent.has(v)) throw new Error(`Edge references unknown vertex: ${u}, ${v}`);
    const ru = find(u), rv = find(v);
    if (ru !== rv) parent.set(ru, rv);
  }
  return new Set(vertices.map(find)).size;
}

/**
 * Validate Euler's invariant for a supplied planar embedding.
 * Faces must come from an independently constructed embedding; they are not guessed
 * from V/E because that would make this check circular.
 */
export function validatePlanarEmbedding({ vertices, edges, faces, declaredComponents }) {
  if (!Array.isArray(vertices) || !Array.isArray(edges)) throw new TypeError("vertices and edges must be arrays");
  assertInteger(faces, "faces", 1);
  if (new Set(vertices).size !== vertices.length) throw new Error("vertices must be unique");
  for (const edge of edges) {
    if (!Array.isArray(edge) || edge.length !== 2) throw new TypeError("each edge must be a [u, v] pair");
  }
  const components = connectedComponentCount(vertices, edges);
  if (declaredComponents !== undefined && declaredComponents !== components) {
    throw new Error(`declaredComponents mismatch: expected ${components}, received ${declaredComponents}`);
  }
  const V = vertices.length, E = edges.length, F = faces;
  const lhs = V - E + F;
  const rhs = 1 + components;
  const m = E - V;
  return {
    valid: lhs === rhs,
    vertices: V,
    edges: E,
    components,
    faces: F,
    eulerLhs: lhs,
    eulerRhs: rhs,
    residual: lhs - rhs,
    m,
    equivalentFaceCount: m + components + 1,
    convention: "faces includes the outer face; parallel edges and loops count with multiplicity"
  };
}
