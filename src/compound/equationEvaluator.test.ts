import test from 'node:test';
import assert from 'node:assert/strict';
import {
  COMPOUND_EQUATIONS,
  COMPOUND_EQUATION_COUNTS,
} from './equationRegistry.ts';
import {
  EquationEvaluationError,
  evaluateAgentEquations,
  evaluateCompoundEquation,
  evaluateRealExpression,
} from './equationEvaluator.ts';

test('registry preserves unique agent-scoped formula identities and all equation classes', () => {
  const ids = COMPOUND_EQUATIONS.map((item) => item.id);
  assert.equal(new Set(ids).size, ids.length);
  assert.ok(COMPOUND_EQUATION_COUNTS.total > 50);
  assert.ok(COMPOUND_EQUATION_COUNTS.algebraic > 0);
  assert.equal(COMPOUND_EQUATION_COUNTS.refusal, 1);
  assert.ok(COMPOUND_EQUATION_COUNTS.symbolic >= 3);
  assert.equal(COMPOUND_EQUATIONS.find((item) => item.id === 'solarguard.refusal')?.kind, 'refusal');
});

test('registry has the exact supplied inventory count and preserves source notation', () => {
  assert.equal(COMPOUND_EQUATION_COUNTS.total, 64);
  assert.equal(COMPOUND_EQUATION_COUNTS.algebraic, 57);
  assert.equal(COMPOUND_EQUATION_COUNTS.symbolic, 5);
  assert.equal(COMPOUND_EQUATION_COUNTS.identity, 1);
  assert.equal(COMPOUND_EQUATION_COUNTS.refusal, 1);
  assert.equal(COMPOUND_EQUATIONS.find((item) => item.id === 'wisdom-duo.W')?.source, 'W=(T·E)/(P+C)');
  assert.equal(COMPOUND_EQUATIONS.find((item) => item.id === 'wisdom-duo.W')?.expression, '(T*E)/(P+C)');
});

test('all algebraic and identity entries have an executable expression', () => {
  for (const equation of COMPOUND_EQUATIONS) {
    if (equation.kind === 'algebraic' || equation.kind === 'identity') {
      assert.ok(equation.executableExpression, equation.id);
    } else {
      assert.equal(equation.executableExpression, undefined, equation.id);
    }
  }
});

test('arithmetic evaluator respects precedence, grouping, unary signs, and decimals', () => {
  assert.equal(evaluateRealExpression('2 + 3 * 4', {}), 14);
  assert.equal(evaluateRealExpression('(2 + 3) * 4', {}), 20);
  assert.equal(evaluateRealExpression('-2 + 0.5 * 8', {}), 2);
  assert.equal(evaluateRealExpression('m * v', { m: 3, v: 7 }), 21);
});

test('Wisdom Duo equations produce exact expected values from explicit bindings', () => {
  assert.equal(evaluateCompoundEquation('wisdom-duo.W', { T: 2, E: 3, P: 4, C: 2 }), 1);
  assert.equal(evaluateCompoundEquation('wisdom-duo.I', { C: 2, A: 3, D: 1 }), 3);
});

test('Ptah momentum identity evaluates as a numeric product', () => {
  assert.equal(evaluateCompoundEquation('ptah.p', { m: 4, v: 6 }), 24);
  assert.equal(evaluateCompoundEquation('ptah.I', { M: 0.75 }), 0.75);
});

test('agent-level evaluation only computes that agent own executable equations', () => {
  const result = evaluateAgentEquations('Wisdom Duo', {
    T: 2, E: 3, P: 4, C: 2, A: 3, D: 1,
  });
  assert.deepEqual(result, { W: 1, I: 3 });
});

test('missing variables, zero denominators, non-finite bindings, and overflow fail closed', () => {
  assert.throws(() => evaluateRealExpression('A + B', { A: 1 }), /Missing binding: B/);
  assert.throws(() => evaluateRealExpression('A / B', { A: 1, B: 0 }), /Division by zero/);
  assert.throws(() => evaluateRealExpression('A', { A: Number.NaN }), /finite number/);
  assert.throws(() => evaluateRealExpression('A * A', { A: Number.MAX_VALUE }), /not finite/);
});

test('unsupported symbolic formulas and refusals cannot be silently evaluated', () => {
  assert.throws(
    () => evaluateCompoundEquation('quantum-thinkers.Q', {}),
    /symbolic/
  );
  assert.throws(
    () => evaluateCompoundEquation('solarguard.refusal', {}),
    /refusal/
  );
  assert.throws(
    () => evaluateCompoundEquation('not-a-real-equation', {}),
    /Unknown equation ID/
  );
});

test('unsupported operators and trailing tokens are rejected rather than executed', () => {
  assert.throws(() => evaluateRealExpression('sin(A)', { A: 1 }), /Unsupported function call/);
  assert.throws(() => evaluateRealExpression('A ** 2', { A: 2 }), /Expected a number|Unexpected trailing input/);
});
