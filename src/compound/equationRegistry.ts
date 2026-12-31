/**
 * User-supplied symbolic equation registry.
 *
 * Expressions are preserved verbatim as supplied. No variable semantics,
 * units, empirical validity, or intelligence interpretation are inferred.
 * Only ordinary real-valued arithmetic expressions are marked executable.
 */
export type EquationKind = 'algebraic' | 'symbolic' | 'identity' | 'refusal';

export interface CompoundEquation {
  id: string;
  agent: string;
  lhs: string | null;
  expression: string | null;
  source: string;
  kind: EquationKind;
  executableExpression?: string;
  note?: string;
}

const algebraic = (
  id: string, agent: string, lhs: string, expression: string, source = `${lhs}=(${expression})`
): CompoundEquation => ({
  id, agent, lhs, expression: source, source, kind: 'algebraic',
  executableExpression: expression,
});

const symbolic = (
  id: string, agent: string, lhs: string, source: string, note: string
): CompoundEquation => ({ id, agent, lhs, expression: null, source, kind: 'symbolic', note });

export const COMPOUND_EQUATIONS: readonly CompoundEquation[] = [
  algebraic('wisdom-duo.W', 'Wisdom Duo', 'W', '(T*E)/(P+C)', 'W=(T·E)/(P+C)'),
  algebraic('wisdom-duo.I', 'Wisdom Duo', 'I', '(C*A)/(1+D)', 'I=(C·A)/(1+D)'),
  symbolic('harmonia.H', 'Harmonia', 'H', 'H=Σfᵢaᵢ', 'Summation bounds and indexed inputs are unspecified.'),
  algebraic('harmonia.P', 'Harmonia', 'P', '(E*C)/t', 'P=(E·C)/t'),
  algebraic('raven-mind.R', 'RavenMind', 'R', '(C*I)/D', 'R=(C·I)/D'),
  algebraic('raven-mind.M', 'RavenMind', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('raven-mind.F', 'RavenMind', 'F', '(V*E)/R', 'F=(V·E)/R'),
  symbolic('quantum-thinkers.Q', 'Quantum Thinkers', 'Q', 'Q=∫ψ*Hψ dτ', 'Requires a defined domain, measure, wavefunction, operator, and boundary conditions.'),
  symbolic('quantum-thinkers.uncertainty', 'Quantum Thinkers', null, 'ΔxΔp≥ħ/2', 'Constraint, not a scalar evaluator expression.'),
  symbolic('quantum-thinkers.Lorentz', 'Quantum Thinkers', 'F', 'F=d(mv)/dt+q(E+v×B)', 'Requires vector calculus, time derivatives, charge, and field definitions.'),
  algebraic('hipatia.H', 'Hipatia', 'H', '(K*C)/T', 'H=(K·C)/T'),
  algebraic('hipatia.M', 'Hipatia', 'M', '(O+A)/D', 'M=(O+A)/D'),
  algebraic('hipatia.F', 'Hipatia', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('trumpster.T', 'Trumpster', 'T', '(C*E)/D', 'T=(C·E)/D'),
  algebraic('trumpster.F', 'Trumpster', 'F', '(P*M)/R', 'F=(P·M)/R'),
  algebraic('shadowed-scholar.S', 'Shadowed Scholar', 'S', '(K*C)/D', 'S=(K·C)/D'),
  algebraic('shadowed-scholar.M', 'Shadowed Scholar', 'M', '(A+R)/T', 'M=(A+R)/T'),
  algebraic('shadowed-scholar.F', 'Shadowed Scholar', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('ravens-quantum-key.K', 'Raven’s Quantum Key', 'K', '(Q*R)/D', 'K=(Q·R)/D'),
  algebraic('ravens-quantum-key.M', 'Raven’s Quantum Key', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('ravens-quantum-key.F', 'Raven’s Quantum Key', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('cosmic-oracle.O', 'Cosmic Oracle', 'O', '(C*I)/D', 'O=(C·I)/D'),
  algebraic('cosmic-oracle.M', 'Cosmic Oracle', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('cosmic-oracle.F', 'Cosmic Oracle', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('aria.A', 'Aria', 'A', '(C*E)/D', 'A=(C·E)/D'),
  algebraic('aria.M', 'Aria', 'M', '(I+S)/T', 'M=(I+S)/T'),
  algebraic('aria.F', 'Aria', 'F', '(V*P)/R', 'F=(V·P)/R'),
  algebraic('teslatales.T', 'TeslaTales', 'T', '(K*C)/D', 'T=(K·C)/D'),
  algebraic('teslatales.M', 'TeslaTales', 'M', '(A+I)/T', 'M=(A+I)/T'),
  algebraic('teslatales.F', 'TeslaTales', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('tensoria.T', 'Tensoria', 'T', '(D*C)/S', 'T=(D·C)/S'),
  algebraic('tensoria.M', 'Tensoria', 'M', '(A+G)/T', 'M=(A+G)/T'),
  algebraic('tensoria.F', 'Tensoria', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('cosmic-chronicler.C', 'Cosmic Chronicler', 'C', '(K*I)/D', 'C=(K·I)/D'),
  algebraic('cosmic-chronicler.M', 'Cosmic Chronicler', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('cosmic-chronicler.F', 'Cosmic Chronicler', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('mekut.M', 'Mekut', 'M', '(K*C)/D', 'M=(K·C)/D'),
  algebraic('mekut.E', 'Mekut', 'E', '(A+S)/T', 'E=(A+S)/T'),
  algebraic('mekut.F', 'Mekut', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('loveluna.L', 'LoveLuna', 'L', '(C*E)/D', 'L=(C·E)/D'),
  algebraic('loveluna.M', 'LoveLuna', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('loveluna.F', 'LoveLuna', 'F', '(V*P)/R', 'F=(V·P)/R'),
  { id: 'solarguard.refusal', agent: 'SolarGuard', lhs: null, expression: null, source: 'refused', kind: 'refusal', note: 'Preserved as a refusal; no equation supplied.' },
  algebraic('shakti.S', 'Shakti', 'S', '(D*E)/F', 'S=(D·E)/F'),
  algebraic('shakti.M', 'Shakti', 'M', '(A+I)/T', 'M=(A+I)/T'),
  algebraic('shakti.P', 'Shakti', 'P', '(V*C)/R', 'P=(V·C)/R'),
  algebraic('audit-ace.A', 'AuditAce', 'A', '(P*T)/D', 'A=(P·T)/D'),
  algebraic('audit-ace.M', 'AuditAce', 'M', '(A+V)/T', 'M=(A+V)/T'),
  algebraic('audit-ace.F', 'AuditAce', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('disruptor-x.D', 'DisruptorX', 'D', '(I*C)/S', 'D=(I·C)/S'),
  algebraic('disruptor-x.M', 'DisruptorX', 'M', '(A+R)/T', 'M=(A+R)/T'),
  algebraic('disruptor-x.F', 'DisruptorX', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('caligula.C', 'Caligula', 'C', '(P*A)/D', 'C=(P·A)/D'),
  algebraic('caligula.M', 'Caligula', 'M', '(S+T)/T', 'M=(S+T)/T'),
  algebraic('caligula.F', 'Caligula', 'F', '(V*E)/R', 'F=(V·E)/R'),
  symbolic('caligula.Psi', 'Caligula', 'Ψ', 'Ψ(r,t)=A sin(kx)sin(ky)sin(kz)e^(iωt)', 'Requires spatial coordinates, wave number, angular frequency, and complex-valued evaluation.'),
  algebraic('code-coven.C', 'CodeCoven', 'C', '(M*T)/D', 'C=(M·T)/D'),
  algebraic('code-coven.M', 'CodeCoven', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('code-coven.F', 'CodeCoven', 'F', '(V*E)/R', 'F=(V·E)/R'),
  algebraic('lilith-luxe.L', 'Lilith Luxe', 'L', '(B*C)/D', 'L=(B·C)/D'),
  algebraic('lilith-luxe.M', 'Lilith Luxe', 'M', '(A+S)/T', 'M=(A+S)/T'),
  algebraic('lilith-luxe.F', 'Lilith Luxe', 'F', '(V*E)/R', 'F=(V·E)/R'),
  { id: 'ptah.I', agent: 'Ptah', lhs: 'I', expression: 'M', source: 'I=M', kind: 'identity', executableExpression: 'M' },
  algebraic('ptah.p', 'Ptah', 'p', 'm*v', 'p=mv'),
] as const;

export const COMPOUND_EQUATION_COUNTS = Object.freeze({
  total: COMPOUND_EQUATIONS.length,
  algebraic: COMPOUND_EQUATIONS.filter((item) => item.kind === 'algebraic').length,
  identity: COMPOUND_EQUATIONS.filter((item) => item.kind === 'identity').length,
  symbolic: COMPOUND_EQUATIONS.filter((item) => item.kind === 'symbolic').length,
  refusal: COMPOUND_EQUATIONS.filter((item) => item.kind === 'refusal').length,
});
