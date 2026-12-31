import { COMPOUND_EQUATIONS } from './equationRegistry.ts';

export interface SymbolReference {
  symbol: string;
  producerIds: string[];
}

export interface EquationDependencyRecord {
  equationId: string;
  agent: string;
  outputSymbol: string;
  externalInputs: string[];
  uniqueDependencies: SymbolReference[];
  ambiguousDependencies: SymbolReference[];
  symbolicDependencies: SymbolReference[];
}

export interface CompoundEquationTopology {
  equationNodeCount: number;
  executableNodeCount: number;
  nonExecutableEquationIds: string[];
  records: EquationDependencyRecord[];
  ambiguousSymbols: SymbolReference[];
}

/**
 * Derive only syntactic dependencies. Repeated output symbols are reported as
 * ambiguous instead of being silently wired to an arbitrary agent.
 */
export function buildCompoundEquationTopology(): CompoundEquationTopology {
  const producers = new Map<string, string[]>();
  for (const equation of COMPOUND_EQUATIONS) {
    if (!equation.lhs) continue;
    const current = producers.get(equation.lhs) ?? [];
    current.push(equation.id);
    producers.set(equation.lhs, current);
  }

  const executable = COMPOUND_EQUATIONS.filter((equation) => equation.executableExpression);
  const records: EquationDependencyRecord[] = [];
  const ambiguousBySymbol = new Map<string, string[]>();

  for (const equation of executable) {
    const identifiers = [...new Set(
      equation.executableExpression!.match(/[A-Za-z_][A-Za-z0-9_]*/g) ?? []
    )].sort();
    const externalInputs: string[] = [];
    const uniqueDependencies: SymbolReference[] = [];
    const ambiguousDependencies: SymbolReference[] = [];
    const symbolicDependencies: SymbolReference[] = [];

    for (const symbol of identifiers) {
      const producerIds = producers.get(symbol) ?? [];
      if (producerIds.length === 0) {
        externalInputs.push(symbol);
        continue;
      }
      if (producerIds.length > 1) {
        const reference = { symbol, producerIds: [...producerIds].sort() };
        ambiguousDependencies.push(reference);
        ambiguousBySymbol.set(symbol, reference.producerIds);
        continue;
      }
      const producer = COMPOUND_EQUATIONS.find((candidate) => candidate.id === producerIds[0]);
      if (!producer?.executableExpression) {
        symbolicDependencies.push({ symbol, producerIds: [...producerIds] });
      } else {
        uniqueDependencies.push({ symbol, producerIds: [...producerIds] });
      }
    }

    records.push({
      equationId: equation.id,
      agent: equation.agent,
      outputSymbol: equation.lhs!,
      externalInputs,
      uniqueDependencies,
      ambiguousDependencies,
      symbolicDependencies,
    });
  }

  const ambiguousSymbols = [...ambiguousBySymbol]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([symbol, producerIds]) => ({ symbol, producerIds }));

  return {
    equationNodeCount: COMPOUND_EQUATIONS.length,
    executableNodeCount: executable.length,
    nonExecutableEquationIds: COMPOUND_EQUATIONS
      .filter((equation) => !equation.executableExpression)
      .map((equation) => equation.id),
    records,
    ambiguousSymbols,
  };
}
