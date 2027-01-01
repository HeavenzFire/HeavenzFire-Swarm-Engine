#!/usr/bin/env python3
"""Fail-closed structural validator for the Cycle6 XEB/TVD preregistration.

This validator never executes an experiment and never upgrades an experiment
verdict. A structurally valid preregistration remains ABSTAIN until evidence
and thresholds are independently supplied and reviewed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

EXPECTED_SCHEMA = "heavenzfire.iqp-cycle6-xeb-tvd-preregistration/1"
EXPECTED_REPO = "HeavenzFire/HeavenzFire-Swarm-Engine"
EXPECTED_BRANCH = "feat/iqp-cycle6-xeb-tvd-prereg-20270101"
EXPECTED_BASE = "82dea451a8e9daefa926b9110cb6dedc6bbea1f6"
EXPECTED_ARMS = {"MPS", "TN", "Pauli"}
EXPECTED_ABSTAIN = "ABSTAIN"


def validate(document: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["top-level JSON value must be an object"]

    exact = {
        "schema": EXPECTED_SCHEMA,
        "repository": EXPECTED_REPO,
        "branch": EXPECTED_BRANCH,
        "base_commit": EXPECTED_BASE,
        "verdict": EXPECTED_ABSTAIN,
    }
    for key, value in exact.items():
        if document.get(key) != value:
            errors.append(f"{key} must equal the preregistered value")

    protocol = document.get("protocol")
    if not isinstance(protocol, dict):
        errors.append("protocol must be an object")
        protocol = {}
    if protocol.get("n") is not None:
        errors.append("n must remain null until explicitly frozen")
    if protocol.get("dimension") != "2^n":
        errors.append("dimension must be exactly '2^n'")

    oracle = protocol.get("oracle")
    if not isinstance(oracle, dict):
        errors.append("oracle must be an object")
        oracle = {}
    if oracle.get("required_probability_entries") != "2^n":
        errors.append("oracle must require exactly 2^n entries")
    if oracle.get("complete_oracle_required") is not True:
        errors.append("complete oracle requirement must be true")
    if oracle.get("tolerance") != 1e-10:
        errors.append("oracle tolerance must be exactly 1e-10")
    for key in ("oracle_file", "oracle_sha256", "producer",
                "independent_verifier", "encoding"):
        if oracle.get(key) is not None:
            errors.append(f"oracle.{key} must remain null until evidenced")

    estimators = protocol.get("estimators")
    if not isinstance(estimators, dict):
        errors.append("estimators must be an object")
        estimators = {}
    expected_estimators = {
        "xeb": "2^n * mean_i(p_oracle(x_i)) - 1",
        "tvd": "0.5 * sum_x(abs(empirical_p(x) - oracle_p(x)))",
        "xeb_variance": "(A3 - A2^2) / m",
    }
    for key, value in expected_estimators.items():
        if estimators.get(key) != value:
            errors.append(f"estimators.{key} formula mismatch")
    for key in ("A2_definition", "A3_definition"):
        if estimators.get(key) is not None:
            errors.append(f"estimators.{key} must remain null until defined")
    if "BIAS" not in str(estimators.get("tvd_finite_sample_bias", "")):
        errors.append("TVD finite-sample bias warning is required")

    if protocol.get("thresholds") is not None:
        errors.append("thresholds must remain null; no threshold was supplied")
    small_n = protocol.get("small_n_validation")
    if not isinstance(small_n, dict) or small_n.get("status") != "MISSING":
        errors.append("small-n validation must remain explicitly MISSING")

    caps = document.get("resource_caps")
    if not isinstance(caps, dict):
        errors.append("resource_caps must be an object")
        caps = {}
    for key, value in (("wall_clock_seconds", 3600),
                       ("memory_gib", 32), ("chi_max", 4096)):
        if caps.get(key) != value:
            errors.append(f"resource_caps.{key} mismatch")
    opaque = caps.get("unresolved_numeric_caps")
    if not isinstance(opaque, list) or [item.get("value") for item in opaque
                                        if isinstance(item, dict)] != [10000, 3]:
        errors.append("unresolved numeric caps must preserve [10000, 3]")
    elif any(item.get("meaning") is not None or item.get("unit") is not None
             for item in opaque if isinstance(item, dict)):
        errors.append("meanings/units for 10000 and 3 must remain null")

    arms = document.get("arms")
    if not isinstance(arms, dict) or set(arms) != EXPECTED_ARMS:
        errors.append("arms must be exactly MPS, TN, and Pauli")
    elif any(arms[name] != "NOT_RUN" for name in EXPECTED_ARMS):
        errors.append("every arm must remain NOT_RUN")

    spoofing = document.get("spoofing")
    if not isinstance(spoofing, dict):
        errors.append("spoofing must be an object")
    else:
        if spoofing.get("scope") != "RECEIPT_TAMPER_ONLY":
            errors.append("spoofing scope must be RECEIPT_TAMPER_ONLY")
        if spoofing.get("status") != "NOT_RUN":
            errors.append("spoofing test must remain NOT_RUN")
        if spoofing.get("other_spoofing_tests_authorized") is not False:
            errors.append("no other spoofing tests may be authorized")

    execution = document.get("execution")
    if not isinstance(execution, dict):
        errors.append("execution must be an object")
    else:
        if execution.get("status") != "NOT_RUN":
            errors.append("execution status must remain NOT_RUN")
        if execution.get("run_authorized") is not False:
            errors.append("run_authorized must be false")
        for key in ("result_artifacts", "measured_metrics", "receipt"):
            if execution.get(key) is not None:
                errors.append(f"execution.{key} must remain null")

    authorization = document.get("authorization")
    if authorization != {"run": False, "merge": False, "publish": False}:
        errors.append("run/merge/publish authorization must all remain false")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("preregistration", nargs="?",
                        default=str(Path(__file__).with_name(
                            "cycle6-xeb-tvd-preregistration.json")))
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.preregistration).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"structural_status": "FAIL",
                          "error": f"{type(exc).__name__}: {exc}"}))
        return 2

    errors = validate(document)
    result = {
        "structural_status": "FAIL" if errors else "PASS",
        "experiment_verdict": "ABSTAIN",
        "execution_status": "NOT_RUN",
        "errors": errors,
    }
    print(json.dumps(result, sort_keys=True))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
