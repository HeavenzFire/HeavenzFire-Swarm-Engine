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

test('high-collision symbols remain ambiguous while unique dependencies remain addressable', () => {
  const topology = buildCompoundEquationTopology();
  for (const symbol of ['A', 'C', 'F', 'I', 'M', 'P', 'S', 'T']) {
    assert.ok(topology.ambiguousSymbols.some((item) => item.symbol === symbol), symbol);
  }
  const hipatia = topology.records.find((item) => item.equationId === 'hipatia.M');
  assert.ok(hipatia?.uniqueDependencies.some((item) => item.symbol === 'O'));
  assert.ok(hipatia?.ambiguousDependencies.some((item) => item.symbol === 'A'));
  const mekut = topology.records.find((item) => item.equationId === 'mekut.F');
  assert.ok(mekut?.uniqueDependencies.some((item) => item.symbol === 'E'));
  assert.ok(mekut?.uniqueDependencies.some((item) => item.symbol === 'R'));
});
