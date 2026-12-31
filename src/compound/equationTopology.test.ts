import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCompoundEquationTopology } from './equationTopology.ts';

test('dependency topology accounts for every formula without inventing edges', () => {
  const topology = buildCompoundEquationTopology();
  assert.equal(topology.equationNodeCount, 64);
  assert.equal(topology.executableNodeCount, 58);
  assert.equal(topology.records.length, 58);
  assert.equal(topology.nonExecutableEquationIds.length, 6);
});

test('duplicate output symbols are explicitly ambiguous, never arbitrarily selected', () => {
  const topology = buildCompoundEquationTopology();
  const f = topology.ambiguousSymbols.find((item) => item.symbol === 'F');
  const c = topology.ambiguousSymbols.find((item) => item.symbol === 'C');
  assert.ok(f && f.producerIds.length > 1);
  assert.ok(c && c.producerIds.length > 1);
  const wisdom = topology.records.find((item) => item.equationId === 'wisdom-duo.W');
  assert.ok(wisdom?.ambiguousDependencies.some((item) => item.symbol === 'C'));
});

test('symbolic-only producers block dependent formulas rather than becoming external inputs', () => {
  const topology = buildCompoundEquationTopology();
  const ravenKey = topology.records.find((item) => item.equationId === 'ravens-quantum-key.K');
  assert.ok(ravenKey?.symbolicDependencies.some((item) => item.symbol === 'Q'));
  assert.ok(!ravenKey?.externalInputs.includes('Q'));
});

test('unproduced symbols remain explicit external inputs', () => {
  const topology = buildCompoundEquationTopology();
  const ptahMomentum = topology.records.find((item) => item.equationId === 'ptah.p');
  assert.deepEqual(ptahMomentum?.externalInputs, ['m', 'v']);
  const lilith = topology.records.find((item) => item.equationId === 'lilith-luxe.L');
  assert.ok(lilith?.externalInputs.includes('B'));
});
