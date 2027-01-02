"""Gyroid/graphene glyph geometry with explicit, testable invariants.

Gyroid G(x,y,z)=sin(x)cos(y)+sin(y)cos(z)+sin(z)cos(x).
Graphene primitive vectors use a 60-degree triangular Bravais lattice.
LOD exposes layer l only when pixels_per_cell >= 2**l.
Quantum advantage remains ABSTAIN absent a derived CI against a classical bound.
"""
import hashlib
import math
from collections import Counter


def _finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")


def gyroid(x, y, z):
    for value, name in ((x, "x"), (y, "y"), (z, "z")):
        _finite_number(value, name)
    return (
        math.sin(x) * math.cos(y)
        + math.sin(y) * math.cos(z)
        + math.sin(z) * math.cos(x)
    )


def graphene_basis(a=1.0):
    """Return the two primitive vectors for lattice constant a > 0."""
    _finite_number(a, "lattice constant")
    if a <= 0:
        raise ValueError("lattice constant must be positive")
    half_sqrt3 = math.sqrt(3) / 2
    return ((1.5 * a, half_sqrt3 * a), (1.5 * a, -half_sqrt3 * a))


def graphene_invariants(a=1.0):
    """Return geometric invariants implied by the primitive basis."""
    a1, a2 = graphene_basis(a)
    dot = a1[0] * a2[0] + a1[1] * a2[1]
    norm1 = math.hypot(*a1)
    norm2 = math.hypot(*a2)
    area = abs(a1[0] * a2[1] - a1[1] * a2[0])
    return {
        "bond_length_1": norm1,
        "bond_length_2": norm2,
        "angle_cosine": dot / (norm1 * norm2),
        "primitive_cell_area": area,
    }


def visible_layers(pixels_per_cell, max_layer):
    """Visible LOD layers under the explicit 2**layer sampling rule."""
    _finite_number(pixels_per_cell, "pixels_per_cell")
    if pixels_per_cell <= 0:
        raise ValueError("pixels_per_cell must be positive")
    if isinstance(max_layer, bool) or not isinstance(max_layer, int) or max_layer < 0:
        raise ValueError("max_layer must be a nonnegative integer")
    return [layer for layer in range(max_layer + 1) if pixels_per_cell >= 2 ** layer]


def glyph_state(symbol, layer, x=0.0, y=0.0, z=0.0):
    """Split a six-bit symbol into three two-bit zoom layers."""
    if isinstance(symbol, bool) or not isinstance(symbol, int) or not 0 <= symbol < 64:
        raise ValueError("symbol must be an integer in [0, 64)")
    if isinstance(layer, bool) or not isinstance(layer, int) or layer < 0:
        raise ValueError("layer must be a nonnegative integer")
    scale = 2 ** layer
    return {
        "symbol": symbol,
        "layer": layer,
        "bits": [(symbol >> (2 * index)) & 3 for index in range(3)],
        "gyroid": gyroid(scale * x, scale * y, scale * z),
        "normal_until_zoom": layer > 0,
    }


def encode_book(data: bytes):
    """Encode bytes as six-bit glyphs with length and SHA-256 integrity header."""
    if not isinstance(data, bytes):
        raise TypeError("book data must be bytes")
    payload = len(data).to_bytes(8, "big") + hashlib.sha256(data).digest() + data
    payload += b"\\x00" * ((-len(payload)) % 3)
    glyphs = []
    for offset in range(0, len(payload), 3):
        value = int.from_bytes(payload[offset:offset + 3], "big")
        glyphs.extend(((value >> 18) & 63, (value >> 12) & 63, (value >> 6) & 63, value & 63))
    return glyphs


def decode_book(glyphs):
    """Decode a complete glyph stream; reject malformed length, alphabet or digest."""
    if not isinstance(glyphs, (list, tuple)) or len(glyphs) % 4:
        raise ValueError("glyph stream must contain groups of four")
    output = bytearray()
    for offset in range(0, len(glyphs), 4):
        value = 0
        for glyph in glyphs[offset:offset + 4]:
            if isinstance(glyph, bool) or not isinstance(glyph, int) or not 0 <= glyph < 64:
                raise ValueError("glyph symbols must be integers in [0, 64)")
            value = (value << 6) | glyph
        output.extend(value.to_bytes(3, "big"))
    if len(output) < 40:
        raise ValueError("glyph stream is shorter than the 40-byte header")
    length = int.from_bytes(output[:8], "big")
    end = 40 + length
    if end > len(output) or any(output[end:]):
        raise ValueError("declared book length or padding is invalid")
    data = bytes(output[40:end])
    if hashlib.sha256(data).digest() != bytes(output[8:40]):
        raise ValueError("sha256 mismatch")
    return data


def measured_capacity(glyphs):
    """Report empirical symbol entropy; the alphabet's hard maximum is six bits."""
    if not glyphs:
        return {
            "glyphs": 0,
            "alphabet": 64,
            "max_bits_per_glyph": 6.0,
            "empirical_entropy_bits_per_glyph": 0.0,
            "quantum_advantage": "ABSTAIN",
        }
    if any(isinstance(g, bool) or not isinstance(g, int) or not 0 <= g < 64 for g in glyphs):
        raise ValueError("glyph symbols must be integers in [0, 64)")
    counts = Counter(glyphs)
    count = len(glyphs)
    entropy = -sum((n / count) * math.log2(n / count) for n in counts.values())
    return {
        "glyphs": count,
        "alphabet": 64,
        "max_bits_per_glyph": 6.0,
        "empirical_entropy_bits_per_glyph": entropy,
        "distinct": len(counts),
        "quantum_advantage": "ABSTAIN",
    }
