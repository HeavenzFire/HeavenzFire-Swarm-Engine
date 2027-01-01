#!/usr/bin/env python3
"""Offline-only validator for the IBM/Open Quantum IQP package.

This module has no provider SDK, network client, credential lookup, account
creation, quote, or submission path. A valid dry-run is not hardware evidence.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

EXPECTED = {
    "treewidth_min_inclusive": 25,
    "cubic_density_min_inclusive": 0.25,
    "nested_cubic_forbidden": True,
    "delta": 0.15,
    "a": 0.498,
    "anticoncentration_target": 2.0,
    "mps_chi_threshold": 4096,
}
REQUIRED_SEMANTICS = (
    "canonical_jcs_sha256",
    "generator_commit",
    "independent_verifier_commit",
    "cubic_density_definition_id",
    "nested_cubic_predicate_id",
    "delta_semantics_id",
    "anticoncentration_statistic_id",
)
FORBIDDEN_TRUE = (
    "provider_signup_authorized",
    "account_linking_authorized",
    "quote_request_authorized",
    "job_submission_authorized",
    "external_contact_authorized",
    "publication_authorized",
    "incident_757b2b9_touched",
    "main_write_authorized",
    "merge_authorized",
)


def evaluate(prereg: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    blockers: list[str] = []
    failures: list[str] = []

    contract = prereg.get("candidate_contract")
    if not isinstance(contract, dict):
        failures.append("candidate_contract missing or not an object")
        contract = {}
    for key, expected in EXPECTED.items():
        if contract.get(key) != expected:
            failures.append(f"hard contract mismatch: {key} must equal {expected!r}")

    for key in REQUIRED_SEMANTICS:
        if not contract.get(key):
            blockers.append(f"candidate contract semantics/evidence missing: {key}")

    execution = prereg.get("execution")
    if not isinstance(execution, dict):
        failures.append("execution policy missing or not an object")
        execution = {}
    for key in FORBIDDEN_TRUE:
        if execution.get(key) is not False:
            failures.append(f"forbidden authorization must remain false: {key}")
    if execution.get("offline_dry_run_authorized") is not True:
        failures.append("offline dry-run must be explicitly authorized")
    if execution.get("local_simulator_authorized") is not False:
        failures.append("local simulator is not authorized by this package")

    budget = prereg.get("budget")
    if not isinstance(budget, dict):
        failures.append("budget missing or not an object")
        budget = {}
    if budget.get("spend_authorized") != 0:
        failures.append("spend_authorized must be exactly zero")
    if budget.get("paid_fallback_allowed") is not False:
        failures.append("paid fallback must be disabled")
    if budget.get("ibm_qpu_seconds_ceiling") != 600:
        failures.append("IBM rolling-window ceiling must be 600 seconds")
    if budget.get("ibm_qpu_seconds_reserved") != 0:
        failures.append("IBM QPU reservation must remain zero")
    if budget.get("max_jobs_authorized") != 0:
        failures.append("authorized job count must remain zero")
    if prereg.get("backend", {}).get("ibm_authorized_qpu_seconds") != 0:
        failures.append("IBM authorized QPU seconds must remain zero")
    if prereg.get("backend", {}).get("open_quantum_authorized") is not False:
        failures.append("Open Quantum must remain unauthorized")
    if prereg.get("backend", {}).get("open_quantum_public_data_disclosure_accepted") is not False:
        failures.append("Open Quantum public disclosure must not be pre-accepted")

    if ledger.get("status") != "NOT RUN":
        failures.append("resource ledger status must remain NOT RUN before execution")
    if ledger.get("authorized_spend_usd") != 0:
        failures.append("ledger authorized spend must remain zero")
    if ledger.get("incident_757b2b9_touched") is not False:
        failures.append("incident 757b2b9 must remain untouched")
    arms = ledger.get("arms")
    if not isinstance(arms, list) or not arms:
        failures.append("ledger arms missing")
    else:
        for arm in arms:
            if arm.get("status") != "NOT RUN" or arm.get("attempts") != []:
                failures.append(f"arm {arm.get('arm_id', '<unknown>')} is not an empty NOT RUN arm")

    verdict = "FAIL" if failures else ("ABSTAIN" if blockers else "DRY_RUN_VALID")
    return {
        "schema": "heavenzfire.iqp.ibm-openquantum-dry-run-verdict.v1",
        "verdict": verdict,
        "provider_contacted": False,
        "provider_job_submitted": False,
        "simulator_executed": False,
        "real_qpu_execution": False,
        "blockers": blockers,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prereg", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args()
    prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
    ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
    result = evaluate(prereg, ledger)
    print(json.dumps(result, sort_keys=True, indent=2))
    return {"DRY_RUN_VALID": 0, "ABSTAIN": 3, "FAIL": 1}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
