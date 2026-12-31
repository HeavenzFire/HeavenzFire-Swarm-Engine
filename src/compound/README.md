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

## Attractor topology contract

The companion `attractorTopology.ts` module ports the saved preregistered classical graph definitions:

- Directed transitions; recurrent components are SCCs of at least two nodes or singleton self-loops.
- Attractor retention is the intersection of baseline and recovered recurrent-edge sets divided by baseline recurrent-edge count; empty denominator returns `null`.
- Cycle retention uses exact canonical directed simple cycles of lengths 2–8; empty baseline cycle inventory returns `null`.
- Sparse topology keeps top-k outgoing transitions per source, ordered by descending count and ascending destination ID; primary preregistered k=4, secondary k=2/8/16.
- Full topology keeps observed transitions with count >=2, without top-k truncation.

The prior saved protocol also requires a source system, feature schema, sampling interval, units, frozen quantizer, held-out trajectories, matched controls, paired seeds, bootstrap uncertainty, and resource accounting before confirmatory claims. The existing packet reconstruction pilot is explicitly **not** confirmatory: its reconstructed mean was 0.504688 versus packet-supplied 0.7322, and it did not meet the preregistered graph-SCC/cycle endpoint or 512-state replication. These are historical pilot results, not a result of this branch.

Run both contract suites:

```sh
node --experimental-strip-types --test src/compound/equationEvaluator.test.ts src/compound/attractorTopology.test.ts
```

## Compound dependency topology

`equationTopology.ts` derives a graph from the formula registry without assigning semantic meanings to symbols. A symbol with one executable producer is a unique dependency; a symbol with multiple producers is marked ambiguous; a symbol whose only producer is symbolic-only is marked blocked; and a symbol with no producer is an external input. No producer is selected by name, agent order, or guesswork.

This exposes the current integration blocker: several output symbols are reused across agents (for example `F`, `C`, `M`, and `T`). The formulas therefore cannot safely be chained as one global namespace until the variable dictionary and agent-scoped binding rules are specified. The topology report makes these ambiguities visible instead of hiding them in runtime routing.

## Project anchor and source lineage

- Owner-supplied 10K anchor: run39; 10,000 receipts; DLQ 0; `gemma3:1b`; zero paid. This branch does not rerun or alter that execution.
- Attractor graph source: `HeavenzFire/HeavenzFire`, branch `feat/attractor-topology-preregistered-20261221`, current observed HEAD `8793a82839fcf78ae4cb1134a0e910f44bd9c7d7`. This branch ports the graph metric definitions, not the historical pilot's scientific claims.
- Separate Living Topology source: `HeavenzFire/HeavenzFire`, branch `feat/pbpk-living-topology-engine-20261219`, current observed HEAD `2524ce3024cf8fb4283b958c799c62ea53eff49a`. Its three parents are previous-state, compartment-lineage, and genesis/owner anchors; its ledger uses three replica shards plus XOR parity for one-stripe recovery. It remains a separate implementation and has not been merged or copied into this engine branch.
- Historical attractor pilot packet values and reconstruction values are not new measurements from this branch. The pilot's own report classifies it as a reconstruction pilot, not a confirmatory graph-SCC/cycle experiment.

## Current measured contract result

At code commit `0970408618f22c06e25e139e2dff48124bee26ad`, GitHub Actions run `53051705104` completed successfully: 22 tests passed, 0 failed, 0 skipped. The only subsequent commit at the time this note was added changes this README; the evaluator, registry, and topology code are unchanged from the tested commit.

Registry inventory: 64 total records — 57 ordinary algebraic formulas, 5 symbolic-only records, 1 identity, and 1 refusal. This is a source-preservation count, not a count of validated scientific laws.
