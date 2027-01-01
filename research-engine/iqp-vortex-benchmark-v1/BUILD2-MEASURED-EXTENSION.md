# Build 2 measured chi-density extension — segregated record

This file is deliberately outside every Build 1 circuit contract, canonical byte stream,
hash, generator-verification receipt, and verdict. Build 2 remains the separate cubic
family `iqp_cubic` / `iqp-vortex-cubic-v2`.

## Recorded measurement summary

The following values were supplied as measured results for the cubic extension and are
recorded without importing them into Build 1:

- Density spacing: `delta = 0.15`.
- Nested cubic densities: `1`, `1/3`, and `1/10`.
- At density `1/10`: `a_(1/10) = 0.498`, reported status `PASS`.
- Anticoncentration metric: `2.000`.
- `n=30, chi=4096`: `ABSTAIN`.

## Evidence boundary

These are owner-supplied measured values captured for continuity. Raw run identifiers,
per-seed observations, confidence intervals, resource ledgers, and source artifact hashes
were not included in this Build 1 implementation slice; therefore this file does not
independently certify the measurements. The stated PASS/ABSTAIN labels are preserved as
reported and are not Build 1 verdicts.

No cubic term, density, chi result, or Build 2 metric is accepted by the Build 1 schema.
