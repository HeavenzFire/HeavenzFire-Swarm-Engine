#!/usr/bin/env python3
"""Recompute n=20 sampler/MPS/uniform comparisons from pinned CI artifacts."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import platform
import resource
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

REPO = "HeavenzFire/HeavenzFire-Swarm-Engine"
SAMPLER_ARTIFACT_ID = 18386709487
ATTACK_ARTIFACT_ID = 18386844394
SAMPLER_DIGEST = "39e7078552b63df54b288ea37355acebd1a72944ef32d33ed3272fdf35f1eafa"
ATTACK_DIGEST = "3b7dbb7a5548dd824e4f9fd1882e61aaa0c221c57ae75f7d4db6ab77bb29527b"
PROBABILITY_SHA256 = "82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e"
N = 20
BOOTSTRAPS = 5000


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download_artifact(artifact_id: int, expected_digest: str, token: str) -> tuple[bytes, dict]:
    url = f"https://api.github.com/repos/{REPO}/actions/artifacts/{artifact_id}/zip"
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "iqp-vortex-comparative-audit",
    })
    with urllib.request.urlopen(request, timeout=90) as response:
        archive = response.read()
    actual = sha256(archive)
    if actual != expected_digest:
        raise ValueError(f"artifact {artifact_id} digest mismatch: {actual}")
    return archive, {"artifact_id": artifact_id, "sha256": actual, "bytes": len(archive)}


def json_documents(archive: bytes) -> list[tuple[str, dict]]:
    result = []
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        for name in bundle.namelist():
            if name.lower().endswith(".json"):
                value = json.loads(bundle.read(name).decode("utf-8"))
                if isinstance(value, dict):
                    result.append((name, value))
    if not result:
        raise ValueError("artifact contains no JSON receipts")
    return result


def walk(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, path + (str(key),))
    elif isinstance(value, list):
        yield path, value
        for index, child in enumerate(value):
            yield from walk(child, path + (str(index),))


def extract_sampler_indices(documents: list[tuple[str, dict]]) -> tuple[list[int], dict]:
    candidates = []
    metadata = {}
    for name, doc in documents:
        for path, value in walk(doc):
            key = path[-1].lower() if path else ""
            if key in {"probability_vector_sha256", "probabilities_sha256", "probability_sha256"}:
                metadata["reported_probability_sha256"] = str(value).removeprefix("sha256:")
            if key in {"circuit_sha256", "contract_sha256"}:
                metadata["reported_circuit_sha256"] = str(value).removeprefix("sha256:")
            if len(value) != 1024:
                continue
            if all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x < (1 << N) for x in value):
                if "index" in key or key in {"indices", "samples"}:
                    candidates.append((name, path, [int(x) for x in value]))
            elif all(isinstance(x, str) and len(x) == N and set(x) <= {"0", "1"} for x in value):
                if "sample" in key or "bitstring" in key:
                    candidates.append((name, path, [int(x, 2) for x in value]))
    if len(candidates) != 1:
        raise ValueError(f"sampler sample stream must resolve uniquely; found {len(candidates)} candidates")
    name, path, indices = candidates[0]
    metadata["sample_source"] = name
    metadata["sample_path"] = ".".join(path)
    return indices, metadata


def find_attacker_receipt(documents):
    matches = [(name, doc) for name, doc in documents
               if doc.get("schema") == "heavenzfire.iqp-vortex-n20-attack-receipt/1"]
    if len(matches) != 1:
        raise ValueError(f"expected one attacker receipt, found {len(matches)}")
    return matches[0]


def find_independent_receipt(documents):
    matches = [(name, doc) for name, doc in documents
               if doc.get("schema") == "heavenzfire.iqp-vortex-n20-independent-receipt/1"]
    if len(matches) != 1:
        raise ValueError(f"expected one independent attacker receipt, found {len(matches)}")
    return matches[0]


def probability_hash_candidates(probabilities: np.ndarray) -> dict[str, str]:
    values = np.asarray(probabilities, dtype=np.float64)
    return {
        "float64_le": sha256(values.astype("<f8", copy=False).tobytes(order="C")),
        "float64_be": sha256(values.astype(">f8", copy=False).tobytes(order="C")),
        "json_compact": sha256(json.dumps(values.tolist(), separators=(",", ":"), allow_nan=False).encode()),
    }


def score(indices: list[int], ideal: np.ndarray) -> dict:
    idx = np.asarray(indices, dtype=np.int64)
    if idx.size == 0 or np.any(idx < 0) or np.any(idx >= ideal.size):
        raise ValueError("invalid sample indices")
    p = ideal[idx]
    xeb_values = (ideal.size * p) - 1.0
    rng = np.random.default_rng(20270101 + len(indices))
    boot = np.empty(BOOTSTRAPS, dtype=np.float64)
    for start in range(0, BOOTSTRAPS, 128):
        stop = min(start + 128, BOOTSTRAPS)
        draws = rng.integers(0, len(xeb_values), size=(stop - start, len(xeb_values)))
        boot[start:stop] = xeb_values[draws].mean(axis=1)
    counts = np.bincount(idx, minlength=ideal.size)
    return {
        "sample_count": int(idx.size),
        "linear_xeb": float(xeb_values.mean()),
        "linear_xeb_95_bootstrap": [float(x) for x in np.quantile(boot, [0.025, 0.975])],
        "tvd_empirical_vs_ideal": float(0.5 * np.abs(counts / idx.size - ideal).sum(dtype=np.float64)),
        "unique_samples": int(np.count_nonzero(counts)),
        "duplicate_fraction": float(1.0 - np.count_nonzero(counts) / idx.size),
        "_counts": counts,
    }


def pairwise_tvd(left: np.ndarray, left_n: int, right: np.ndarray, right_n: int) -> float:
    return float(0.5 * np.abs(left / left_n - right / right_n).sum(dtype=np.float64))


def xeb_difference_interval(left_indices: list[int], right_indices: list[int],
                            ideal: np.ndarray, seed: int) -> list[float]:
    left = ideal[np.asarray(left_indices, dtype=np.int64)] * ideal.size - 1.0
    right = ideal[np.asarray(right_indices, dtype=np.int64)] * ideal.size - 1.0
    rng = np.random.default_rng(seed)
    draws = np.empty(BOOTSTRAPS, dtype=np.float64)
    for start in range(0, BOOTSTRAPS, 64):
        stop = min(start + 64, BOOTSTRAPS)
        li = rng.integers(0, len(left), size=(stop - start, len(left)))
        ri = rng.integers(0, len(right), size=(stop - start, len(right)))
        draws[start:stop] = left[li].mean(axis=1) - right[ri].mean(axis=1)
    return [float(x) for x in np.quantile(draws, [0.025, 0.975])]


def main():
    started = time.monotonic()
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN missing; workflow requires actions:read")
    sampler_zip, sampler_meta = download_artifact(SAMPLER_ARTIFACT_ID, SAMPLER_DIGEST, token)
    attack_zip, attack_meta = download_artifact(ATTACK_ARTIFACT_ID, ATTACK_DIGEST, token)
    sampler_docs = json_documents(sampler_zip)
    attack_docs = json_documents(attack_zip)
    sampler_indices, sampler_meta_fields = extract_sampler_indices(sampler_docs)
    _, attack = find_attacker_receipt(attack_docs)
    _, independent = find_independent_receipt(attack_docs)

    if independent.get("contract_independent_verifier") != "PASS":
        raise ValueError("attacker independent contract verifier did not PASS")
    if independent.get("sample_hash_xeb_tvd_recomputation") != "PASS":
        raise ValueError("attacker independent sample/XEB/TVD verifier did not PASS")
    if independent.get("mps_tensor_convergence_recomputed") != "PASS_TENSOR_RECONSTRUCTION_AND_DISCARDED_WEIGHT_RECONCILED":
        raise ValueError("attacker independent MPS tensor verifier did not PASS")

    if attack.get("n") != N or attack.get("experiment_family") != "iqp_quadratic":
        raise ValueError("attacker receipt is not the frozen n=20 quadratic experiment")
    if attack.get("contract_sha256") != attack.get("contract", {}).get("circuit_sha256"):
        raise ValueError("attacker contract identity mismatch")
    if sampler_meta_fields.get("reported_circuit_sha256") != attack.get("contract_sha256"):
        raise ValueError("sampler and attacker circuit hashes do not match")

    package = Path(__file__).resolve().parent
    generator_path = package / "attack_n20.py"
    spec = importlib.util.spec_from_file_location("attack_n20_comparison", generator_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load pinned exact probability evaluator")
    attack_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(attack_module)
    ideal = attack_module.exact_ideal_probabilities(attack["contract"])
    if ideal.size != 1 << N or not np.isfinite(ideal).all():
        raise ValueError("exact probability vector invalid")
    if abs(float(ideal.sum(dtype=np.float64)) - 1.0) > 2e-10:
        raise ValueError("exact probability vector normalization failed")

    candidates = probability_hash_candidates(ideal)
    matched_hash = [name for name, value in candidates.items() if value == PROBABILITY_SHA256]
    if not matched_hash:
        raise ValueError(f"independently reconstructed probability vector does not match pinned SHA-256: {candidates}")
    reported_hash = sampler_meta_fields.get("reported_probability_sha256")
    if reported_hash != PROBABILITY_SHA256:
        raise ValueError("sampler receipt's reported probability hash is absent or does not match pinned hash")

    results = {"sampler": score(sampler_indices, ideal)}
    attacker_sets = {}
    uniform = attack["uniform_arm"]
    attacker_sets["uniform"] = [int(s, 2) for s in uniform["samples"]]
    results["uniform"] = score(attacker_sets["uniform"], ideal)
    if abs(results["uniform"]["linear_xeb"] - uniform["score"]["linear_xeb"]) > 1e-12:
        raise ValueError("uniform XEB does not independently reconcile")
    if abs(results["uniform"]["tvd_empirical_vs_ideal"] - uniform["score"]["tvd_empirical_vs_ideal"]) > 1e-12:
        raise ValueError("uniform TVD does not independently reconcile")

    for arm in attack["mps_arms"]:
        name = f"mps_chi_{int(arm['chi'])}"
        attacker_sets[name] = [int(s, 2) for s in arm["samples"]]
        results[name] = score(attacker_sets[name], ideal)
        if abs(results[name]["linear_xeb"] - arm["score"]["linear_xeb"]) > 1e-12:
            raise ValueError(f"{name} XEB does not independently reconcile")
        if abs(results[name]["tvd_empirical_vs_ideal"] - arm["score"]["tvd_empirical_vs_ideal"]) > 1e-12:
            raise ValueError(f"{name} TVD does not independently reconcile")

    sampler_counts = results["sampler"].pop("_counts")
    comparisons = {}
    for name, result in results.items():
        result.pop("_counts", None)
        if name == "sampler":
            continue
        comparisons[name] = {
            "sampler_minus_classical_xeb": results["sampler"]["linear_xeb"] - result["linear_xeb"],
            "sampler_minus_classical_xeb_95_bootstrap": xeb_difference_interval(
                sampler_indices, attacker_sets[name], ideal, 20270101 + len(name)
            ),
            "empirical_tvd_sampler_vs_classical": pairwise_tvd(
                sampler_counts, results["sampler"]["sample_count"],
                np.bincount(np.asarray(attacker_sets[name], dtype=np.int64), minlength=ideal.size),
                len(attacker_sets[name]),
            ),
        }

    elapsed = time.monotonic() - started
    peak_rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    receipt = {
        "schema": "heavenzfire.iqp-vortex-n20-comparative-receipt/1",
        "experiment_family": "iqp_quadratic",
        "n": N,
        "circuit_sha256": attack["contract_sha256"],
        "probability_vector_sha256": PROBABILITY_SHA256,
        "probability_hash_encoding": matched_hash,
        "source_artifacts": {"sampler": sampler_meta, "attackers": attack_meta},
        "sampler_receipt_metadata": sampler_meta_fields,
        "independently_recomputed_scores": results,
        "sampler_vs_classical_comparisons": comparisons,
        "resource_ledger": {
            "wall_seconds": elapsed,
            "peak_rss_bytes": peak_rss,
            "cpu_count_logical": os.cpu_count(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
            "energy_joules": None,
            "energy_reason": "GitHub-hosted runner exposes no validated energy meter in this workflow",
        },
        "gates": {
            "sampler_artifact_digest": "PASS",
            "attacker_artifact_digest": "PASS",
            "attacker_independent_verifier": "PASS",
            "circuit_identity": "PASS",
            "probability_vector_reconstruction": "PASS",
            "sampler_sample_stream_integrity": "PASS",
            "uniform_score_independent_recomputation": "PASS",
            "mps_scores_independent_recomputation": "PASS",
            "pairwise_sampler_classical_tvd": "PASS",
            "resource_ledger": "PARTIAL_ENERGY_UNMEASURED",
            "quantum_advantage": "ABSTAIN_NO_DEVICE_DATA",
        },
        "comparison_execution_verdict": "PASS",
        "advantage_verdict": "ABSTAIN",
        "advantage_reason": "This compares a classical exact sampler with classical attackers. No physical-device run or matched hardware/resource protocol is present.",
    }
    out = Path("artifacts/n20-comparative-receipt.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"comparison_execution_verdict": receipt["comparison_execution_verdict"],
                      "advantage_verdict": receipt["advantage_verdict"],
                      "arms": list(results), "probability_hash_encoding": matched_hash}, sort_keys=True))


if __name__ == "__main__":
    main()
