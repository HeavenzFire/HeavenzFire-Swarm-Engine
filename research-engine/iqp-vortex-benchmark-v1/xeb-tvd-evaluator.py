#!/usr/bin/env python3
"""Receipt-producing XEB/TVD evaluator for frozen n=20 IQP sample streams.

Input probabilities are little-endian IEEE-754 float64 values, one per
computational-basis outcome in integer order 0..2**n-1. Sample files are
UTF-8 text, one unsigned decimal outcome integer per line.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

N = 20
DIMENSION = 1 << N
SAMPLE_COUNT = 1_000_000
BATCH_SIZE = 50_000
BATCHES = SAMPLE_COUNT // BATCH_SIZE
T95_DF19 = 2.093024054
SOURCES = ("iqp_sampler", "uniform_attacker", "mps_attacker")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return "sha256:" + h.hexdigest()


def mean_ci(values):
    if len(values) != BATCHES:
        raise ValueError(f"exactly {BATCHES} independent batches required")
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    half = T95_DF19 * math.sqrt(variance / len(values))
    return {"mean": mean, "ci95": [mean - half, mean + half]}


def read_probabilities(path: Path):
    raw = path.read_bytes()
    if len(raw) != DIMENSION * 8:
        raise ValueError(f"probability vector must be exactly {DIMENSION * 8} bytes")
    import struct
    values = struct.unpack("<" + "d" * DIMENSION, raw)
    if any(not math.isfinite(p) or p < 0.0 for p in values):
        raise ValueError("probabilities must be finite and nonnegative")
    total = math.fsum(values)
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-10):
        raise ValueError(f"probability vector must sum to 1 (observed {total!r})")
    return values, raw


def read_samples(path: Path):
    values = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            value = line.strip()
            if not value:
                raise ValueError(f"blank sample at line {line_number}")
            try:
                outcome = int(value, 10)
            except ValueError as exc:
                raise ValueError(f"non-integer sample at line {line_number}") from exc
            if str(outcome) != value or not 0 <= outcome < DIMENSION:
                raise ValueError(f"sample out of canonical range at line {line_number}")
            values.append(outcome)
    if len(values) != SAMPLE_COUNT:
        raise ValueError(f"expected exactly {SAMPLE_COUNT} samples; got {len(values)}")
    return values


def evaluate_source(samples, probabilities):
    xeb_batches = []
    tvd_batches = []
    for batch_index in range(BATCHES):
        batch = samples[batch_index * BATCH_SIZE:(batch_index + 1) * BATCH_SIZE]
        counts = {}
        p_sum = 0.0
        for outcome in batch:
            p_sum += probabilities[outcome]
            counts[outcome] = counts.get(outcome, 0) + 1
        # Linear XEB: 2**n * mean_x[p_ideal(x)] - 1.
        xeb_batches.append(DIMENSION * p_sum / BATCH_SIZE - 1.0)
        # Plug-in empirical TVD over the complete 2**n outcome space.
        # This is a finite-sample, upward-biased estimator; CI describes
        # between-batch variability and does not remove that bias.
        overlap = math.fsum(min(count / BATCH_SIZE, probabilities[x])
                            for x, count in counts.items())
        tvd_batches.append(1.0 - overlap)
    return {
        "linear_xeb": mean_ci(xeb_batches),
        "empirical_tvd_plugin": mean_ci(tvd_batches),
        "batch_count": BATCHES,
        "batch_size": BATCH_SIZE,
        "sample_count": SAMPLE_COUNT,
        "tvd_bias_note": "Plug-in empirical TVD is upward biased at finite sample size; CI is between-batch t interval, not bias correction."
    }


def compare(sampler, attacker):
    # Batch-aligned independent runs: paired differences by replicate index.
    xeb_delta = [a - b for a, b in zip(sampler["xeb_batches"], attacker["xeb_batches"])]
    tvd_delta = [b - a for a, b in zip(sampler["tvd_batches"], attacker["tvd_batches"])]
    return {"sampler_minus_attacker_xeb": mean_ci(xeb_delta),
            "attacker_minus_sampler_tvd": mean_ci(tvd_delta)}


def read_run_manifest(path: Path, contract_circuit_sha256: str):
    raw = path.read_bytes()
    manifest = json.loads(raw.decode("utf-8"))
    if (manifest.get("schema") != "heavenzfire.iqp-xeb-tvd-integration-inputs/1"
            or manifest.get("protocol") != "iqp-vortex-xeb-tvd-n20/1.0.0"
            or manifest.get("n") != N
            or manifest.get("contract_circuit_sha256") != contract_circuit_sha256
            or manifest.get("replicate_count") != BATCHES
            or manifest.get("samples_per_replicate") != BATCH_SIZE):
        raise ValueError("integration manifest does not match the frozen n=20 protocol/contract")
    sources = manifest.get("sources")
    if not isinstance(sources, dict) or set(sources) != set(SOURCES):
        raise ValueError("integration manifest must define exactly the three source streams")
    seen = set()
    for source in SOURCES:
        item = sources[source]
        if not isinstance(item, dict) or not isinstance(item.get("algorithm"), str) or not item["algorithm"]:
            raise ValueError(f"{source} must declare a nonempty algorithm")
        if not isinstance(item.get("version"), str) or not item["version"]:
            raise ValueError(f"{source} must declare a nonempty implementation version")
        if not isinstance(item.get("replicates"), list) or len(item["replicates"]) != BATCHES:
            raise ValueError(f"{source} must declare exactly {BATCHES} replicates")
        for replicate in item["replicates"]:
            seed = replicate.get("seed_u64")
            if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < (1 << 64):
                raise ValueError(f"{source} replicate seed must be unsigned 64-bit integer")
            if seed in seen:
                raise ValueError("all 60 source/replicate seeds must be globally unique")
            seen.add(seed)
            if replicate.get("sample_count") != BATCH_SIZE:
                raise ValueError("each replicate must contain exactly 50,000 samples")
            for field in ("receipt_file", "samples_file"):
                if not isinstance(replicate.get(field), str) or not replicate[field]:
                    raise ValueError(f"replicate missing {field}")
            for field in ("receipt_sha256", "samples_sha256"):
                if not isinstance(replicate.get(field), str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", replicate[field]):
                    raise ValueError(f"replicate has invalid {field}")
        if not isinstance(item.get("aggregate_samples_file"), str) or not item["aggregate_samples_file"]:
            raise ValueError(f"{source} missing aggregate_samples_file")
        if not isinstance(item.get("aggregate_samples_sha256"), str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", item["aggregate_samples_sha256"]):
            raise ValueError(f"{source} has invalid aggregate sample digest")
    mps = sources["mps_attacker"]
    if (mps.get("bond_dimension") != 64
            or mps.get("truncation") != "left-to-right sequential Schmidt SVD; retain top 64; renormalize after each cut"):
        raise ValueError("MPS attacker must match frozen chi=64 truncation protocol")
    return manifest, raw


def canonical_json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def read_contract(path: Path):
    raw = path.read_bytes()
    bundle = json.loads(raw.decode("utf-8"))
    if bundle.get("schema") != "heavenzfire.iqp-vortex-build1-bundle/1":
        raise ValueError("unknown frozen contract bundle schema")
    circuits = bundle.get("circuits")
    matches = [item for item in circuits if isinstance(item, dict) and item.get("n") == N]
    if len(matches) != 1 or matches[0].get("family") != "iqp_quadratic":
        raise ValueError("contract bundle must contain exactly one quadratic n=20 circuit")
    circuit = matches[0]
    unhashed = dict(circuit)
    claimed = unhashed.pop("circuit_sha256", None)
    calculated = "sha256:" + hashlib.sha256(canonical_json_bytes(unhashed)).hexdigest()
    if claimed != calculated:
        raise ValueError("n=20 circuit identity hash does not verify")
    return {
        "file": path.name,
        "byte_length": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "circuit_sha256": claimed
    }


def verify_replicate_provenance(manifest_path: Path, source: str, source_manifest: dict, aggregate_raw: bytes):
    root = manifest_path.resolve().parent
    parts = []
    for index, replicate in enumerate(source_manifest["replicates"]):
        sample_rel = Path(replicate["samples_file"])
        receipt_rel = Path(replicate["receipt_file"])
        if sample_rel.is_absolute() or receipt_rel.is_absolute():
            raise ValueError("replicate evidence paths must be relative")
        sample_path = (root / sample_rel).resolve()
        receipt_path = (root / receipt_rel).resolve()
        if not sample_path.is_relative_to(root) or not receipt_path.is_relative_to(root):
            raise ValueError("replicate evidence path escapes manifest directory")
        sample_raw = sample_path.read_bytes()
        receipt_raw = receipt_path.read_bytes()
        if sha256_file(sample_path) != replicate["samples_sha256"]:
            raise ValueError(f"{source} replicate {index} sample digest mismatch")
        if sha256_file(receipt_path) != replicate["receipt_sha256"]:
            raise ValueError(f"{source} replicate {index} receipt digest mismatch")
        try:
            receipt = json.loads(receipt_raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"{source} replicate {index} receipt is invalid JSON") from exc
        expected = {
            "source": source,
            "algorithm": source_manifest["algorithm"],
            "version": source_manifest["version"],
            "seed_u64": replicate["seed_u64"],
            "sample_count": BATCH_SIZE,
            "samples_file": replicate["samples_file"],
            "samples_sha256": replicate["samples_sha256"]
        }
        if receipt.get("schema") != "heavenzfire.iqp-xeb-tvd-replicate-receipt/1" or any(
            receipt.get(key) != value for key, value in expected.items()
        ):
            raise ValueError(f"{source} replicate {index} receipt does not match manifest")
        lines = sample_raw.decode("ascii").splitlines()
        if len(lines) != BATCH_SIZE:
            raise ValueError(f"{source} replicate {index} sample count mismatch")
        for line in lines:
            try:
                outcome = int(line, 10)
            except ValueError as exc:
                raise ValueError(f"{source} replicate {index} contains non-integer sample") from exc
            if str(outcome) != line or not 0 <= outcome < DIMENSION:
                raise ValueError(f"{source} replicate {index} contains noncanonical sample")
        parts.append(sample_raw)
    if b"".join(parts) != aggregate_raw:
        raise ValueError(f"{source} aggregate stream is not the ordered concatenation of replicate files")


def evaluate_files(probability_path: Path, sample_paths: dict, contract_path: Path, manifest_path: Path):
    contract = read_contract(contract_path)
    manifest, manifest_bytes = read_run_manifest(manifest_path, contract['circuit_sha256'])
    probabilities, probability_bytes = read_probabilities(probability_path)
    per_source = {}
    internal = {}
    for source in SOURCES:
        path = Path(sample_paths[source])
        source_manifest = manifest["sources"][source]
        if path.name != source_manifest["aggregate_samples_file"]:
            raise ValueError(f"{source} aggregate sample filename differs from manifest")
        if sha256_file(path) != source_manifest["aggregate_samples_sha256"]:
            raise ValueError(f"{source} aggregate sample digest differs from manifest")
        verify_replicate_provenance(manifest_path, source, source_manifest, path.read_bytes())
        samples = read_samples(path)
        result = evaluate_source(samples, probabilities)
        # Keep batch values internally for paired confidence intervals.
        xb, tb = [], []
        for i in range(BATCHES):
            batch = samples[i * BATCH_SIZE:(i + 1) * BATCH_SIZE]
            xb.append(DIMENSION * math.fsum(probabilities[x] for x in batch) / BATCH_SIZE - 1.0)
            counts = {}
            for x in batch:
                counts[x] = counts.get(x, 0) + 1
            overlap = math.fsum(min(c / BATCH_SIZE, probabilities[x]) for x, c in counts.items())
            tb.append(1.0 - overlap)
        internal[source] = {"xeb_batches": xb, "tvd_batches": tb}
        per_source[source] = result
    comparisons = {
        "sampler_vs_uniform": compare(internal["iqp_sampler"], internal["uniform_attacker"]),
        "sampler_vs_mps": compare(internal["iqp_sampler"], internal["mps_attacker"])
    }
    separated = all(
        comparisons[name]["sampler_minus_attacker_xeb"]["ci95"][0] > 0.0
        and comparisons[name]["attacker_minus_sampler_tvd"]["ci95"][0] > 0.0
        for name in comparisons
    )
    return {
        "schema": "heavenzfire.iqp-xeb-tvd-receipt/1",
        "protocol": "iqp-vortex-xeb-tvd-n20/1.0.0",
        "n": N,
        "dimension": DIMENSION,
        "contract_bundle": contract,
        "verifier_source_sha256": sha256_file(Path(__file__)),
        "replicate_count_per_source": BATCHES,
        "sample_count_per_source": SAMPLE_COUNT,
        "run_manifest": {
            "file": manifest_path.name,
            "sha256": "sha256:" + hashlib.sha256(manifest_bytes).hexdigest(),
            "source_definitions": manifest
        },
        "attacker_specification": {
            "uniform": "independent uniform 20-bit outcomes; PRNG and version recorded in run manifest",
            "mps": "exact n=20 statevector truncated left-to-right by sequential Schmidt SVD to chi=64; retain top 64 singular values; renormalize after each cut; implementation/backend recorded in run manifest"
        },
        "probability_vector": {
            "format": "little-endian-float64",
            "byte_length": len(probability_bytes),
            "sha256": "sha256:" + hashlib.sha256(probability_bytes).hexdigest(),
            "normalization_sum": math.fsum(probabilities)
        },
        "sample_inputs": {
            source: {"file": Path(sample_paths[source]).name,
                     "sha256": sha256_file(Path(sample_paths[source])),
                     "sample_count": SAMPLE_COUNT,
                     "algorithm": manifest["sources"][source]["algorithm"],
                     "version": manifest["sources"][source]["version"],
                     "replicates": manifest["sources"][source]["replicates"]}
            for source in SOURCES
        },
        "estimators": {
            "linear_xeb": "2**n * mean_i[p_ideal(x_i)] - 1; higher is better",
            "tvd": "0.5 * sum_x |q_hat(x)-p_ideal(x)|, evaluated as 1-sum_x min(q_hat(x),p_ideal(x)); lower is better",
            "confidence_interval": "95% Student-t interval over 20 batch estimates (df=19; t*=2.093024054); batch size 50,000"
        },
        "per_source": per_source,
        "comparisons": comparisons,
        "comparison_gate": "PASS" if separated else "ABSTAIN",
        "verdict": "PASS" if separated else "ABSTAIN",
        "verdict_reason": (
            "Sampler beats both declared attackers on XEB and TVD with positive lower 95% paired batch-CI bounds."
            if separated else
            "No performance conclusion: at least one comparison CI does not establish sampler superiority on both metrics."
        )
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probabilities", required=True)
    parser.add_argument("--contract-file", required=True)
    parser.add_argument("--iqp-samples", required=True)
    parser.add_argument("--uniform-samples", required=True)
    parser.add_argument("--mps-samples", required=True)
    parser.add_argument("--run-manifest", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    paths = {
        "iqp_sampler": args.iqp_samples,
        "uniform_attacker": args.uniform_samples,
        "mps_attacker": args.mps_samples
    }
    receipt = evaluate_files(Path(args.probabilities), paths, Path(args.contract_file), Path(args.run_manifest))
    Path(args.receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                  encoding="utf-8")
    print(json.dumps({"verdict": receipt["verdict"],
                      "comparison_gate": receipt["comparison_gate"],
                      "n": N, "sample_count_per_source": SAMPLE_COUNT}, sort_keys=True))
    if receipt["verdict"] != "PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
