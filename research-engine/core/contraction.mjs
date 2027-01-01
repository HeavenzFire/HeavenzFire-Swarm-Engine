import { evaluateEliminationOrder, minFillOrder, reverseTimeOrder } from "./treewidth.mjs";

export function compareContractionOrders({ vertices, edges, temporalOrder }) {
  const minFill = minFillOrder(vertices, edges);
  const reverseTime = reverseTimeOrder(vertices, edges, temporalOrder);
  return {
    instance: { vertexCount: vertices.length, edgeCount: edges.length },
    minFill: {
      order: minFill.order,
      mergedWidth: minFill.treewidthUpperBound,
      modeledCost: minFill.modeledCost
    },
    reverseTime: {
      order: reverseTime.order,
      mergedWidth: reverseTime.treewidthUpperBound,
      modeledCost: reverseTime.modeledCost
    },
    sameInstance: true,
    costRatioReverseToMinFill: reverseTime.modeledCost / minFill.modeledCost,
    units: "modeled sum of 2^(bag size); not measured runtime or memory"
  };
}

export { evaluateEliminationOrder };
