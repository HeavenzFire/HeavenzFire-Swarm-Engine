import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
from gyroid_graphene_glyphs import (
    decode_book, encode_book, graphene_basis, graphene_invariants,
    glyph_state, gyroid, measured_capacity, visible_layers,
)


def test_gyroid_origin_periodicity_and_bound():
    assert gyroid(0, 0, 0) == 0
    point = (0.37, 1.21, 2.03)
    assert math.isclose(gyroid(*point), gyroid(*(v + 2 * math.pi for v in point)), abs_tol=1e-12)
    for i in range(100):
        assert abs(gyroid(i / 13, i / 17, i / 19)) <= 3


def test_gyroid_rejects_non_finite_coordinates():
    for point in ((float("nan"), 0, 0), (0, float("inf"), 0), (0, 0, True)):
        try:
            gyroid(*point)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid coordinate: {point}")


def test_graphene_basis_scale_and_symmetry():
    a1, a2 = graphene_basis(2.0)
    assert math.isclose(a1[0], 3.0)
    assert math.isclose(a1[1], -a2[1])
    assert math.isclose(math.hypot(*a1), math.sqrt(3) * 2)
    assert math.isclose(math.hypot(*a2), math.sqrt(3) * 2)


def test_graphene_60_degree_and_primitive_area_invariants():
    a = 1.7
    metrics = graphene_invariants(a)
    assert math.isclose(metrics["bond_length_1"], math.sqrt(3) * a)
    assert math.isclose(metrics["bond_length_2"], math.sqrt(3) * a)
    assert math.isclose(metrics["angle_cosine"], 0.5, abs_tol=1e-12)
    assert math.isclose(metrics["primitive_cell_area"], 3 * math.sqrt(3) * a * a / 2)


def test_graphene_rejects_non_positive_or_non_finite_scale():
    for scale in (0, -1, float("nan"), float("inf"), True):
        try:
            graphene_basis(scale)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid lattice constant: {scale}")


def test_lod_exact_thresholds_and_monotonicity():
    assert visible_layers(1, 3) == [0]
    assert visible_layers(8, 3) == [0, 1, 2, 3]
    previous = []
    for pixels in (0.5, 1, 1.99, 2, 3.99, 4, 7.99, 8, 16):
        current = visible_layers(pixels, 4) if pixels > 0 else []
        assert set(previous).issubset(current)
        previous = current
    for layer in range(5):
        assert visible_layers(2 ** layer, 5) == list(range(layer + 1))


def test_lod_rejects_invalid_scale_and_layer():
    for pixels, maximum in ((0, 2), (-1, 2), (float("nan"), 2), (1, -1), (1, 1.5), (True, 2)):
        try:
            visible_layers(pixels, maximum)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid LOD input: {(pixels, maximum)}")


def test_glyph_state_roundtrip_and_layer_validation():
    for symbol in range(64):
        state = glyph_state(symbol, 0)
        reconstructed = sum(bits << (2 * i) for i, bits in enumerate(state["bits"]))
        assert reconstructed == symbol
    assert glyph_state(63, 2)["normal_until_zoom"] is True
    for symbol, layer in ((-1, 0), (64, 0), (1.5, 0), (1, -1), (1, 0.5), (True, 0)):
        try:
            glyph_state(symbol, layer)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid glyph state: {(symbol, layer)}")


def test_book_roundtrip_and_corruption_rejection():
    for data in (b"", b"a", b"whole book glyph codebook" * 20, bytes(range(256))):
        assert decode_book(encode_book(data)) == data
    glyphs = encode_book(b"integrity")
    corrupted = list(glyphs)
    corrupted[-1] ^= 1
    try:
        decode_book(corrupted)
    except ValueError:
        pass
    else:
        raise AssertionError("corrupted book was accepted")


def test_capacity_bound_and_quantum_abstention():
    capacity = measured_capacity(encode_book(b"abc" * 100))
    assert capacity["max_bits_per_glyph"] == 6.0
    assert capacity["empirical_entropy_bits_per_glyph"] <= 6.0
    assert capacity["quantum_advantage"] == "ABSTAIN"


def test_capacity_rejects_out_of_alphabet_symbols():
    for symbols in ([64], [-1], [True]):
        try:
            measured_capacity(symbols)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid symbols: {symbols}")


def test_100_deterministic_geometry_and_codec_gates():
    # Deterministic property sweep, not a statistical/quantum-advantage claim.
    for seed in range(100):
        data = bytes((seed * 37 + index * 17) % 256 for index in range(seed))
        glyphs = encode_book(data)
        assert decode_book(glyphs) == data
        assert measured_capacity(glyphs)["empirical_entropy_bits_per_glyph"] <= 6.0 + 1e-12
        assert visible_layers(2 ** (seed % 5), 4) == list(range(seed % 5 + 1))
        metrics = graphene_invariants(0.5 + seed / 10)
        assert math.isclose(metrics["angle_cosine"], 0.5, abs_tol=1e-12)
        assert abs(gyroid(seed / 10, seed / 7, seed / 5)) <= 3
