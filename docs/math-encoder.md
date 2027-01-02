# Math-only encoder protocol

## Contract

Let a Unicode string be (x = (u_1,\ldots,u_n)), where each (u_i) is a Unicode scalar value. The encoder is

\[
f(x)=\langle u_1,u_2,\ldots,u_n\rangle
\]

and the decoder maps each valid scalar tuple back to its string:

\[
g(\langle u_1,\ldots,u_n\rangle)=(u_1,\ldots,u_n).
\]

Therefore (g\circ f = \mathrm{id}) for every JavaScript string composed of valid Unicode scalar values. The empty string maps to (\langle\rangle).

## Grammar

```ebnf
tuple       = "⟨", [integer, {",", integer}], "⟩" ;
integer     = "0" | nonzero, {digit} ;
nonzero     = "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" ;
digit       = "0" | nonzero ;
```

Semantic constraints: every integer must be a safe integer in [0, 1114111], excluding the surrogate interval [55296, 57343]. Leading zeroes, whitespace, decimals, signs, and malformed tuples are rejected.

## Important scope boundary

This is a lossless mathematical *transport encoding*, not a natural-language semantic parser. It guarantees round-trip identity by representing Unicode scalar values as an integer tuple; it does not claim that the tuple is a concise semantic equation or that an arbitrary model will understand it. A semantic/propositional encoder would require a separately specified ontology and an abstention policy for unsupported language.

## Outcome labels

- `blank`: empty or whitespace-only observed output.
- `refusal`: output matches the explicit refusal phrase detector.
- `structured`: output is a valid canonical integer tuple.
- `partial`: nonblank output that is neither a detected refusal nor a valid tuple.

These are syntactic outcome labels, not quality or safety judgments. Refusal detection is heuristic and should be independently reviewed for production use.

## Receipts

The runner reads JSONL records `{"taskId":"…","text":"…"}` from stdin and appends one JSON receipt per input record to the requested output path. Receipts contain SHA-256 hashes of input, encoded, and decoded strings, classification, exact round-trip status, timestamp, and a digest over the receipt body. No network access, paid API, or external inference provider is used.

## Run

```sh
node --test tests/math-encoder.test.mjs
node math-encoder/runner.mjs receipts/math-encoder.jsonl < tasks.jsonl
```
