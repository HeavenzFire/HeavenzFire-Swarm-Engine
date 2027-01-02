# Gyroidial graphene glyphs + continuous swarm

Branch-only prototype. No invented thresholds/advantage. Quantum advantage: ABSTAIN until derived CI excludes a stated classical bound.

## Equations
- Gyroid: G=sin x cos y+sin y cos z+sin z cos x. Normal surface at layer 0; fractal layers reveal on zoom.
- Graphene: a1=a(3/2,sqrt3/2), a2=a(3/2,-sqrt3/2).
- LOD: layer l visible iff pixels_per_cell >= 2^l (caller scale, sampling geometry).
- Codebook: 64 glyphs=6 bits/glyph max; 3 bytes->4 glyphs; header length+sha256; whole-book exact roundtrip.
- Measured capacity: empirical entropy H=-sum p log2 p <=6 bits/glyph. Message C_enc=B log2 V bits, I(M;X)<=C_enc; no universal layer count, L=ceil(log_b(N/B)) only for defined branching b.
- IQP: p(x)=|2^-n sum_z e^{if(z)}(-1)^<x,z>|^2, A=2^n sum p^2 (Porter-Thomas 2 conditional).
- Jones normalized: <D>=sum_S A^{a-b}delta^{|S|-1}, delta=-A^2-A^-2, V=(-A)^-3w<D>, t=A^-4; no extra /d; plat amplitude linear.

## Swarm
- tools/swarm_verifier.py: 100 deterministic seeds (glyph/IQP/Jones/gyroid/capacity), JSON receipts, stop first failure, exit 1.
- .github/workflows/swarm-continuous.yml: weekly cron 17 3 * * 1 (schedule activates only on default branch), workflow_dispatch, branch push; contents:read, timeout 5m, concurrency cancel, receipt artifact 7d. Zero paid/Gemma/secrets.
- Gate: 100_GATE_PERFECT required before trusting schedule/merge. Merge only exact-head green authorized.

## Open gates (ABSTAIN)
- PR19/20: green checks but unresolved review/invented A2 thresholds per assignment; do not merge until constants removed, CI-vs-bound or ABSTAIN, exact head re-green.
- PR16: MPS crash/non-required failures unresolved; reproduce dtype/device/shape/bond first.
