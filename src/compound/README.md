# Compound Swarm Equation Layer

## Purpose

This folder preserves the equation set supplied for the compound swarm and provides a deterministic evaluator for the ordinary real-arithmetic subset.

## Evidence boundaries

- The registry preserves source expressions and associates them with their named agents.
- Variable meanings, units, dimensions, normalization, calibration, and empirical validity have **not** been supplied or inferred.
- A successful numeric evaluation proves only that a defined arithmetic expression was evaluated correctly for the supplied bindings. It does not prove intelligence, wisdom, reasoning quality, or physical meaning.
- Symbolic expressions that need sums, integrals, complex numbers, vectors, derivatives, or physical boundary conditions remain recorded but are not passed to the scalar evaluator.
- SolarGuard's refusal is retained as a refusal record; no formula is fabricated for it.

## Current executable subset

- Ordinary scalar arithmetic: addition, subtraction, multiplication, division, unary signs, parentheses, and finite decimal/scientific literals.
- Inputs must be explicitly bound to finite JavaScript numbers.
- Missing symbols, invalid tokens, division by zero, and non-finite intermediate/final values fail closed.
- No `eval`, dynamic function construction, implicit unit conversion, or automatic fallback exists.

## Preserved symbolic-only entries

- Harmonia's indexed summation `Σfᵢaᵢ`: summation bounds and indexed data contract are unspecified.
- Quantum Thinkers' expectation integral: domain, measure, wavefunction, operator, and boundary conditions are unspecified.
- Quantum Thinkers' uncertainty relation: a constraint, not a scalar evaluation.
- Quantum Thinkers' Lorentz expression: vector calculus and field/time-derivative contracts are unspecified.
- Caligula's wave expression: complex-valued evaluation and spatial/time parameters are unspecified.

## Required next specification before scientific interpretation

1. Define every symbol with a stable name and owner.
2. Declare units and dimensions for every variable and output.
3. State valid ranges, normalization, and whether negative values are permitted.
4. Specify whether equations are independent features, a dependency graph, constraints, or dynamical laws.
5. Resolve cycles and define the update/order semantics for compound outputs.
6. Provide reference vectors with independently calculated expected results.
7. Add calibration and held-out validation before describing any output as a measure of intelligence.

## Test

```sh
node --experimental-strip-types --test src/compound/equationEvaluator.test.ts
```

CI runs the same deterministic contract suite. CI success validates implementation contracts only; it does not validate the scientific theory.
