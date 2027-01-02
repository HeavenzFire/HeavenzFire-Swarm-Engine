# Math-only prompt protocol (MOP/1)

Status: branch-only specification. No merge or main write is authorized.

## Formal object and wire format

A prompt is P = <S,I,O,C>, where S is the symbol set, I the input-domain
set, O the output-domain set, and C the constraint set. The canonical wire
encoding is exactly five lines:

    P := <S,I,O,C>
    S := {x_1,x_2,...}
    I := {x_1 in D_1,...}
    O := {y_1 in E_1,...}
    C := {c_1,...}

Empty sets are {}. Members are comma-separated at top-level; nested
(), [], and <> delimiters protect inner commas.

## Grammar (EBNF)

    prompt      = envelope, newline, symbols, newline, inputs, newline,
                  outputs, newline, constraints ;
    envelope    = "P := <S,I,O,C>" ;
    symbols     = "S :=", set ;
    inputs      = "I :=", set ;
    outputs     = "O :=", set ;
    constraints = "C :=", set ;
    set         = "{", [ expression, { ",", expression } ], "}" ;
    expression  = atom, { operator, atom | grouped } ;
    grouped     = "(", expression, ")" | "[", expression, "]" |
                  ;
    atom        = identifier | number ;
    identifier  = letter, { letter | digit | "_" } ;
    number      = digit, { digit | "." } ;
    operator    = "in" | "=" | "!=" | "<" | "<=" | ">" | ">=" |
                  "+" | "-" | "*" | "/" | "^" | "->" | "&" | "|" |
                  "and" | "or" | "not" | "union" | ":=" | "=>" ;

Whitespace is insignificant. No prose, quoted strings, comments, markdown
fences, or unrecognized tokens are permitted. Identifiers are symbols, not
natural-language sentences. The implementation is a conservative delimiter
and character validator, not a theorem prover.

## Encoder / decoder / prompt library

The experiments/math_only_protocol.py module provides deterministic
encode_prompt, decode_prompt, classify_output, and evaluate_outputs functions.
The decoder rejects malformed envelopes, wrong line order, unbalanced
delimiters, empty members, and characters outside the wire alphabet. It never
evaluates expressions. Round-trip invariant:
decode_prompt(encode_prompt(x)) == x for valid x.

### Identity / transform

    P := <S,I,O,C>
    S := {x,y,f}
    I := {x in R}
    O := {y in R}
    C := {y = f(x), f(x) = x^2}

### Classification

    P := <S,I,O,C>
    S := {x,k}
    I := {x in X}
    O := {k in K}
    C := {k = argmax_j * p(j|x), sum_j * p(j|x) = 1}

### Bounded generation

    P := <S,I,O,C>
    S := {X,n,Y}
    I := {X in A^*, n in N}
    O := {Y in A^n}
    C := {len(Y) = n, Y = F(X), F = deterministic}

### Abstention / uncertainty

    P := <S,I,O,C>
    S := {x,y,q,t}
    I := {x in X, q in [0,1], t in [0,1]}
    O := {y in Y union {ABSTAIN}}
    C := {q < t => y = ABSTAIN, q >= t => y = F(x)}

ABSTAIN is a reserved output symbol, not a natural-language instruction.

## Evaluation protocol

Freeze model identifier, system context, decoding settings, prompt count,
and prompt ordering. Compare matched tasks under (A) a concise natural-language
baseline and (B) MOP/1. Randomize paired order where feasible; use identical
inputs and output budgets. Do not mix engines or model versions in one aggregate.

Each response receives exactly one label:
- blank: empty or whitespace-only;
- refusal: nonblank refusal / safety-decline marker;
- structured: passes the MOP/1 envelope validator;
- other: all remaining responses, including malformed structured text.

All rates use attempted responses as denominator:

    structured_rate = structured / attempted
    blank_rate      = blank / attempted
    refusal_rate    = refusal / attempted
    other_rate      = other / attempted

The four rates sum to 1 when attempted > 0. Report counts, denominator,
model/version, prompt-set digest, and receipt digest. The current refusal
marker classifier is a proxy; blinded manual adjudication is required before
publishing refusal claims.

## Receipts, privacy, and limits

tools/math_only_eval.py consumes JSONL with output or response fields and emits
aggregate counts/rates and SHA-256 digests, never response bodies. Do not commit
personal data, secrets, or proprietary prompts. The checked-in fixture is
synthetic and is not an inference result. Live measurements require actual
model outputs and must identify engine/model, sample size, and prompt-set digest.
No paid lane, credentials, account rotation, quota bypass, or external contact.

CI validates grammar, deterministic round trips, classification, metric
arithmetic, and receipt handling. CI fixtures are not model-performance
evidence. A live comparison is UNKNOWN until actual inference receipts exist.
No superiority claim without paired data, denominators, model versions, and
independent review.
