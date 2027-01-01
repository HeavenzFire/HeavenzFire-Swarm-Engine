#!/usr/bin/env python3
"""Exact spin-variable to monomial-phase adapter for the Build-1 MPS implementation."""
from __future__ import annotations
import math


def spin_to_monomial_terms(contract):
    """Represent exp(i f(z)) as a global phase times z-monomial diagonal gates.

    For s_j=(-1)^z_j=1-2z_j:
      s_j = 1 - 2 z_j
      s_j s_k = 1 - 2 z_j - 2 z_k + 4 z_j z_k.
    The returned phase coefficients are exact residues modulo 9. The global
    phase is retained in metadata; it does not affect probabilities or fidelity.
    """
    if not isinstance(contract, dict) or contract.get("family") != "iqp_quadratic":
        raise ValueError("Build-1 adapter requires an iqp_quadratic contract")
    if {"cubic_terms", "T", "triple_phase_k", "cubic_density"} & set(contract):
        raise ValueError("Build-1 adapter rejects cubic-family fields")
    n = contract.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError("n must be a positive integer")
    one = contract.get("one_body_phase_k")
    two = contract.get("two_body_phase_k")
    if not isinstance(one, list) or len(one) != n or not isinstance(two, list):
        raise ValueError("invalid coefficient tables")
    global_phase = 0
    monomials = {}

    def add(support, coefficient):
        key = tuple(sorted(support))
        monomials[key] = (monomials.get(key, 0) + coefficient) % 9

    seen_one = set()
    for term in one:
        if not isinstance(term, dict):
            raise ValueError("one-body entries must be objects")
        q, k = term.get("index"), term.get("phase_k")
        if isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n or q in seen_one:
            raise ValueError("invalid or duplicate one-body index")
        if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k <= 8:
            raise ValueError("one-body phase_k must be in [0,8]")
        seen_one.add(q)
        global_phase = (global_phase + k) % 9
        add((q,), -2 * k)
    if seen_one != set(range(n)):
        raise ValueError("one-body indices are incomplete")

    seen_edges = set()
    for term in two:
        if not isinstance(term, dict):
            raise ValueError("two-body entries must be objects")
        edge, k = term.get("edge"), term.get("phase_k")
        if not isinstance(edge, list) or len(edge) != 2:
            raise ValueError("two-body edge must contain two indices")
        left, right = edge
        if (isinstance(left, bool) or isinstance(right, bool) or
                not isinstance(left, int) or not isinstance(right, int) or
                not 0 <= left < right < n or (left, right) in seen_edges):
            raise ValueError("invalid or duplicate two-body edge")
        if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k <= 8:
            raise ValueError("two-body phase_k must be in [0,8]")
        seen_edges.add((left, right))
        global_phase = (global_phase + k) % 9
        add((left,), -2 * k)
        add((right,), -2 * k)
        add((left, right), 4 * k)

    terms = [
        {"support": list(support), "phase_k": coefficient}
        for support, coefficient in sorted(monomials.items(), key=lambda item: (len(item[0]), item[0]))
        if coefficient != 0
    ]
    return {
        "schema": "heavenzfire.iqp-spin-to-monomial-adapter/1",
        "n": n,
        "source_circuit_sha256": contract.get("circuit_sha256"),
        "global_phase_k": global_phase,
        "global_phase_radians": (2.0 * math.pi * global_phase / 9.0),
        "monomial_terms": terms,
        "equivalence": "exp(i*f_spin(z)) = exp(i*global_phase) * product_support exp(i*theta_support*product(z_j))"
    }


def monomial_gates(contract):
    converted = spin_to_monomial_terms(contract)
    return [
        (tuple(term["support"]), 2.0 * math.pi * term["phase_k"] / 9.0)
        for term in converted["monomial_terms"]
    ]
