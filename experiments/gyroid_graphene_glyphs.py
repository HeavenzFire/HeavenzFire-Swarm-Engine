"""Gyroidial graphene glyphs: normal surface, fractal zoom layers, book codebook.
Measured capacity only. Quantum advantage: ABSTAIN (no derived CI vs classical bound here).
Gyroid G(x,y,z)=sin x cos y+sin y cos z+sin z cos x. Graphene a1=a(3/2,sqrt3/2), a2=a(3/2,-sqrt3/2).
LOD: layer l visible iff pixels_per_cell >= 2**l (sampling geometry, caller-supplied scale).
"""
import math, hashlib
from collections import Counter

def gyroid(x,y,z):
    return math.sin(x)*math.cos(y)+math.sin(y)*math.cos(z)+math.sin(z)*math.cos(x)

def graphene_basis(a=1.0):
    s=math.sqrt(3)/2
    return ((1.5*a,s*a),(1.5*a,-s*a))

def visible_layers(pixels_per_cell, max_layer):
    if pixels_per_cell<=0 or max_layer<0: raise ValueError('positive scale, nonnegative layer')
    return [l for l in range(max_layer+1) if pixels_per_cell>=2**l]

def glyph_state(symbol, layer, x=0.0, y=0.0, z=0.0):
    if not 0<=symbol<64: raise ValueError('symbol in [0,64)')
    # 6 bits split across 3 fractal layers, 2 bits each; gyroid sign is display phase only.
    bits=[(symbol>>(2*l))&3 for l in range(3)]
    scale=2**layer
    return {'symbol':symbol,'layer':layer,'bits':bits,'gyroid':gyroid(scale*x,scale*y,scale*z),'normal_until_zoom':layer>0}

def encode_book(data: bytes):
    # Whole-book codebook: 3 bytes -> 4 glyphs (6 bits each), length+sha256 header for exact decode.
    payload=len(data).to_bytes(8,'big')+hashlib.sha256(data).digest()+data
    pad=(-len(payload))%3
    payload+=b'\x00'*pad
    glyphs=[]
    for i in range(0,len(payload),3):
        n=int.from_bytes(payload[i:i+3],'big')
        glyphs += [(n>>18)&63,(n>>12)&63,(n>>6)&63,n&63]
    return glyphs

def decode_book(glyphs):
    if len(glyphs)%4: raise ValueError('glyph count multiple of 4')
    out=bytearray()
    for i in range(0,len(glyphs),4):
        n=0
        for g in glyphs[i:i+4]:
            if not 0<=g<64: raise ValueError('symbol in [0,64)')
            n=(n<<6)|g
        out+=n.to_bytes(3,'big')
    length=int.from_bytes(out[:8],'big'); digest=bytes(out[8:40]); data=bytes(out[40:40+length])
    if hashlib.sha256(data).digest()!=digest: raise ValueError('sha256 mismatch')
    return data

def measured_capacity(glyphs):
    if not glyphs: return {'glyphs':0,'alphabet':64,'max_bits_per_glyph':6.0,'empirical_entropy_bits_per_glyph':0.0,'quantum_advantage':'ABSTAIN'}
    c=Counter(glyphs); n=len(glyphs)
    h=-sum((v/n)*math.log2(v/n) for v in c.values())
    return {'glyphs':n,'alphabet':64,'max_bits_per_glyph':math.log2(64),'empirical_entropy_bits_per_glyph':h,'distinct':len(c),'quantum_advantage':'ABSTAIN'}
