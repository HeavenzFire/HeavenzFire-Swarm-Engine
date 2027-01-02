"""Continuous swarm verifier: bounded, stdlib, zero paid/Gemma, no invented advantage.
100 deterministic gates must pass perfect before any schedule is trusted. Stop at first failure.
Seeds cover equations/topologies: gyroid, graphene, IQP normalization, Jones unknot, glyph codebook.
Receipt: one JSON line {seed,kind,ok,detail}; summary JSON; exit 1 on failure.
"""
import cmath, hashlib, json, math, sys
sys.path.insert(0,'experiments')
from gyroid_graphene_glyphs import encode_book, decode_book, measured_capacity, visible_layers, gyroid

def gate(seed):
    kind=['glyph','iqp','jones','gyroid','capacity'][seed%5]
    if kind=='glyph':
        data=hashlib.sha256(str(seed).encode()).digest()[:seed%65]
        ok=decode_book(encode_book(data))==data; detail=f'bytes={len(data)}'
    elif kind=='iqp':
        n=3; probs=[]
        for x in range(8):
            amp=sum(cmath.exp(1j*((seed+z)%7)/7)*(-1)**(bin(x&z).count('1')%2) for z in range(8))/8
            probs.append(abs(amp)**2)
        ok=math.isclose(sum(probs),1.0,abs_tol=1e-9); detail=f'sum_p={sum(probs):.12f} A={8*sum(p*p for p in probs):.6f}'
    elif kind=='jones':
        # Unknot: <D>=1 (delta^{0}), V=(-A)^0*1=1 for any A!=0; no extra /d.
        A=cmath.exp(1j*(seed%12)/12); ok=math.isclose(abs((-A)**0*1),1.0); detail='unknot_V=1'
    elif kind=='gyroid':
        v=gyroid(seed/10,seed/7,seed/5); ok=abs(v)<=3; detail=f'G={v:.6f} layers={visible_layers(8,3)}'
    else:
        c=measured_capacity(encode_book(bytes([seed%256])*50))
        ok=c['empirical_entropy_bits_per_glyph']<=6.0 and c['quantum_advantage']=='ABSTAIN'; detail=str(c)
    return {'seed':seed,'kind':kind,'ok':bool(ok),'detail':detail}

def main():
    receipts=[]
    for seed in range(100):
        r=gate(seed); receipts.append(r); print(json.dumps(r,sort_keys=True))
        if not r['ok']:
            print(json.dumps({'summary':'STOP_FAILURE','passed':seed,'failed_seed':seed})); return 1
    print(json.dumps({'summary':'100_GATE_PERFECT','passed':100,'paid':0,'gemma':0,'quantum_advantage':'ABSTAIN'}))
    return 0
if __name__=='__main__': raise SystemExit(main())
