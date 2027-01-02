import math, sys
sys.path.insert(0,'experiments')
from gyroid_graphene_glyphs import *

def test_gyroid_zero(): assert gyroid(0,0,0)==0
def test_graphene():
    a1,a2=graphene_basis(2.0); assert math.isclose(a1[0],3.0) and math.isclose(a1[1],-a2[1])
def test_zoom_layers():
    assert visible_layers(1,3)==[0]; assert visible_layers(8,3)==[0,1,2,3]
def test_book_roundtrip():
    for data in [b'',b'a',b'whole book glyph codebook'*20,bytes(range(256))]:
        assert decode_book(encode_book(data))==data
def test_capacity_abstain():
    c=measured_capacity(encode_book(b'abc'*100))
    assert c['max_bits_per_glyph']==6.0 and c['empirical_entropy_bits_per_glyph']<=6.0
    assert c['quantum_advantage']=='ABSTAIN'
def test_100_gate():
    # 100 deterministic seeds: roundtrip + capacity bound + LOD monotonicity. All must pass.
    for seed in range(100):
        data=bytes((seed*37+i*17)%256 for i in range(seed))
        glyphs=encode_book(data)
        assert decode_book(glyphs)==data
        assert measured_capacity(glyphs)['empirical_entropy_bits_per_glyph']<=6.0+1e-12
        assert visible_layers(2**(seed%5),4)==list(range(seed%5+1))
