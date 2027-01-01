# Verification and receipt protocol

## Separation of duties

The target engine and verifier must be independently implemented for the numerical operation under test. The verifier may share input fixtures and published mathematical definitions, but it must not call the target engine's numerical implementation or reuse its intermediate numerical outputs as its own calculation.

Inference engines (including Qwen, Llama and Gemma) are advisory reviewers only. They may identify assumptions, edge cases, derivation gaps, or candidate counterexamples. They cannot vote a numerical result into correctness, replace a failed check, or resolve a disagreement by consensus.

## Verdict semantics

- `pass`: all required checks ran, raw evidence is present, the independent verifier reproduced the required numerical result within the predeclared tolerance, and provenance checks passed.
- `fail`: a required check ran and contradicted its acceptance criterion, or evidence integrity was violated.
- `abstain`: required execution or evidence is missing, a verifier is unavailable, an input is ambiguous, or a discrepancy remains unresolved.

A workflow status of queued, pending, skipped, cancelled, or timed out is never a pass. A registered model is not a live inference engine. A synthetic fixture validates plumbing, not live inference.

## Canonical receipt hashing

1. Serialize JSON as UTF-8 using RFC 8785 JSON Canonicalization Scheme (JCS).
2. Compute SHA-256 over the canonical receipt payload with the `receipt_hash` property omitted.
3. Store the lowercase hexadecimal digest in `receipt_hash`.
4. For chained receipts, set `previous_receipt_hash` to the preceding receipt's digest. The first receipt uses `null`.
5. Verify the chain from its declared genesis; reject missing links, duplicate experiment IDs where uniqueness is required, invalid hashes, or non-canonical payloads.

The raw output is stored separately and its SHA-256 is recorded as `raw_output_hash`. The instance bytes are stored separately and hashed as `instance_hash`; `input_hash` covers the complete serialized execution input, including parameters that affect the result.

## Reproducibility requirements

Every run records:
- repository, branch, exact commit SHA, and engine/verifier versions;
- immutable instance and input hashes;
- random seed and all algorithm parameters;
- raw output hash and retrievable artifact reference;
- wall time in seconds, machine/runner identity and relevant hardware/software details;
- units and numerical tolerances;
- claim classification and baseline definition;
- independent verifier identity/version, result, and discrepancy artifact when applicable.

No output is silently rounded, smoothed, filtered, or summarized before the raw artifact is retained. Any derived table must be regenerable from raw records.

## Numerical comparison policy

Tolerance is part of the experiment specification, not selected after observing the result. Report both absolute and relative error where meaningful. For exact integer/rational outputs, require exact equality. For floating-point outputs, document precision, algorithm, deterministic settings, and the predeclared comparison rule.

## Module-specific rules

### TL evaluator
- Pin the braid word, generator convention, root-of-unity parameter, closure convention, normalization, strand-count convention and precision.
- Cross-check small cases against an independently written exact/reference implementation.
- Report signal values and runtime separately; an extrapolated runtime is not measured runtime.
- A target of n=26 is a target, not a completed capability until a real run and independent check are recorded.

### Tait graph
For a planar graph with V vertices, E edges, C connected components and F faces (including the outer face), validate:
`V - E + F = 1 + C`.
If `m` is defined as `E - V`, this is equivalently `F = m + C + 1`. State the embedding and multigraph conventions. Do not use the abbreviated expression without defining m.

### Treewidth and contraction
- Label exact treewidth as exact only when an exact algorithm has completed.
- Label min-fill results as heuristic upper bounds, not exact treewidth.
- Compare contraction orders on byte-identical instances and identical factor scopes.
- Validate that every elimination order is a complete permutation of the expected variables.
- Report merged width and modeled cost separately from measured wall time and peak memory.

### HF-STJ and HFI
- Store formula version, inputs, units, uncertainty method and all intermediate values.
- Mark outputs as calculated unless the metric itself is directly measured.
- Do not label a calculated ratio as a measured speedup, quantum advantage, or demonstrated practical crossover.

### Inference fabric
- A fabric entry becomes VERIFIED only after a real inference request succeeds and the request, provider, model, response, timing, token accounting (when available), and raw-output hash are recorded.
- Preserve provider identity. Different model names behind one provider do not establish independent providers.
- Record errors and abstentions; do not silently retry until a favorable output appears.
