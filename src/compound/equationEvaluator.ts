import { COMPOUND_EQUATIONS } from './equationRegistry.ts';

export type NumericBindings = Readonly<Record<string, number>>;

export class EquationEvaluationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'EquationEvaluationError';
  }
}

type Token =
  | { kind: 'number'; value: number }
  | { kind: 'identifier'; value: string }
  | { kind: 'operator'; value: '+' | '-' | '*' | '/' | '(' | ')' }
  | { kind: 'eof' };

function tokenize(source: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  while (i < source.length) {
    const ch = source[i];
    if (/\s/.test(ch)) { i++; continue; }
    if ('+-*/()'.includes(ch)) {
      tokens.push({ kind: 'operator', value: ch as '+' | '-' | '*' | '/' | '(' | ')' });
      i++;
      continue;
    }
    const rest = source.slice(i);
    const number = rest.match(/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/);
    if (number) {
      const value = Number(number[0]);
      if (!Number.isFinite(value)) throw new EquationEvaluationError('Numeric literal is not finite.');
      tokens.push({ kind: 'number', value });
      i += number[0].length;
      continue;
    }
    const identifier = rest.match(/^[A-Za-z_][A-Za-z0-9_]*/);
    if (identifier) {
      tokens.push({ kind: 'identifier', value: identifier[0] });
      i += identifier[0].length;
      continue;
    }
    throw new EquationEvaluationError(`Unsupported token at character ${i}: ${JSON.stringify(ch)}`);
  }
  tokens.push({ kind: 'eof' });
  return tokens;
}

/** Safe recursive-descent evaluator. No eval(), Function(), or implicit coercion. */
export function evaluateRealExpression(source: string, bindings: NumericBindings): number {
  if (!source.trim()) throw new EquationEvaluationError('Expression is empty.');
  const tokens = tokenize(source);
  let cursor = 0;
  const peek = () => tokens[cursor];
  const consume = () => tokens[cursor++];

  function parsePrimary(): number {
    const token = consume();
    if (token.kind === 'number') return token.value;
    if (token.kind === 'identifier') {
      if (peek().kind === 'operator' && peek().value === '(') {
        throw new EquationEvaluationError(`Unsupported function call: ${token.value}`);
      }
      if (!Object.prototype.hasOwnProperty.call(bindings, token.value)) {
        throw new EquationEvaluationError(`Missing binding: ${token.value}`);
      }
      const value = bindings[token.value];
      if (typeof value !== 'number' || !Number.isFinite(value)) {
        throw new EquationEvaluationError(`Binding ${token.value} must be a finite number.`);
      }
      return value;
    }
    if (token.kind === 'operator' && (token.value === '+' || token.value === '-')) {
      const value = parsePrimary();
      return token.value === '-' ? -value : value;
    }
    if (token.kind === 'operator' && token.value === '(') {
      const value = parseSum();
      const close = consume();
      if (close.kind !== 'operator' || close.value !== ')') {
        throw new EquationEvaluationError('Expected closing parenthesis.');
      }
      return value;
    }
    throw new EquationEvaluationError('Expected a number, variable, unary sign, or parenthesized expression.');
  }

  function parseProduct(): number {
    let value = parsePrimary();
    while (peek().kind === 'operator' && peek().value !== '+' && peek().value !== '-' && peek().value !== ')') {
      const op = consume();
      if (op.kind !== 'operator' || (op.value !== '*' && op.value !== '/')) {
        throw new EquationEvaluationError('Unexpected operator.');
      }
      const rhs = parsePrimary();
      if (op.value === '/' && rhs === 0) throw new EquationEvaluationError('Division by zero.');
      value = op.value === '*' ? value * rhs : value / rhs;
      if (!Number.isFinite(value)) throw new EquationEvaluationError('Expression result is not finite.');
    }
    return value;
  }

  function parseSum(): number {
    let value = parseProduct();
    while (peek().kind === 'operator' && (peek().value === '+' || peek().value === '-')) {
      const op = consume();
      if (op.kind !== 'operator') throw new EquationEvaluationError('Unexpected operator.');
      const rhs = parseProduct();
      value = op.value === '+' ? value + rhs : value - rhs;
      if (!Number.isFinite(value)) throw new EquationEvaluationError('Expression result is not finite.');
    }
    return value;
  }

  const result = parseSum();
  if (peek().kind !== 'eof') throw new EquationEvaluationError('Unexpected trailing input.');
  if (!Number.isFinite(result)) throw new EquationEvaluationError('Expression result is not finite.');
  return result;
}

export function evaluateCompoundEquation(id: string, bindings: NumericBindings): number {
  const equation = COMPOUND_EQUATIONS.find((item) => item.id === id);
  if (!equation) throw new EquationEvaluationError(`Unknown equation ID: ${id}`);
  if (!equation.executableExpression) {
    throw new EquationEvaluationError(`Equation ${id} is ${equation.kind} and is not supported by the real-arithmetic evaluator.`);
  }
  return evaluateRealExpression(equation.executableExpression, bindings);
}

export function evaluateAgentEquations(agent: string, bindings: NumericBindings): Record<string, number> {
  const equations = COMPOUND_EQUATIONS.filter((item) => item.agent === agent);
  if (equations.length === 0) throw new EquationEvaluationError(`Unknown agent: ${agent}`);
  const results: Record<string, number> = {};
  for (const equation of equations) {
    if (equation.lhs && equation.executableExpression) {
      results[equation.lhs] = evaluateRealExpression(equation.executableExpression, bindings);
    }
  }
  return results;
}
