# Paired math/prose invariant-drift protocol

Both arms receive the same invariant contract:
\[
I=(\Psi,\chi,Q,L,S),\quad L=D-A,\quad S=-\operatorname{Tr}(\rho\log\rho)
\]
Only prompt encoding changes between `math` and `words`. Q is validated as an integer. The full expected invariant object must match exactly across both arms for each task ID.

For each output, extract invariant identifiers, numeric literals, and math
operators. Report Jaccard distance:
\[
\Delta_{drift}=1-\frac{|E\cap O|}{|E\cup O|}
=\frac{|E\triangle O|}{|E\cup O|}
\]
The paired delta is mean(math drift - words drift). Negative favors math;
positive favors words. Grouping delimiters are part of the signature; prose fixtures must preserve the trace argument grouping (for example, “trace (rho log rho)”). This is a lexical invariant-preservation proxy, **not**
proof of semantic equivalence or mathematical correctness. Independent review
remains necessary.

Each arm reports blank, refusal, structured, and partial rates. Structured
requires valid JSON with an `invariants` object containing all five fields.
Blank/refusal are never structured successes. Unpaired tasks are reported and
excluded from the paired delta.

JSONL rows contain `task_id`, `arm` (`math` or `words`), `expected`, and `output`.
Use one task ID for both arms. Keep model, sampling, system instructions,
decoding budget and evaluation contract fixed. Randomize arm order when live
inference is separately authorized.

Run:
```sh
python3 -m unittest discover -s tests -p 'test_math_drift.py' -v
python3 tools/math_drift.py input.jsonl --report report.json --receipts receipts.jsonl
```

Each input row yields a SHA-256 chained receipt. The first previous hash is 64
zeroes; each next receipt hashes its canonical payload including the previous
hash. A valid chain proves recorded-sequence integrity, not output truth.

Acceptance: exact math signature drift is zero; changing an invariant constant
increases drift; classes are disjoint; both arms share expected values; every
row yields a receipt; tampering fails verification. Do not declare a winner
without adequate paired samples and uncertainty intervals.
