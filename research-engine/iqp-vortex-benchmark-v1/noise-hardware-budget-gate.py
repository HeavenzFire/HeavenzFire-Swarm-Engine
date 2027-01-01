#!/usr/bin/env python3
"""Offline-only IQP noise/resource budget gate. This module never starts a sampler or hardware job.

Input schema: heavenzfire.iqp.noise-hardware-ledger.v1
Verdicts: PASS (all required evidence verified), FAIL (hard cap/quality violation),
ABSTAIN (evidence missing or comparison not equivalent), NOT RUN (no ledger).
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any

SCHEMA = "heavenzfire.iqp.noise-hardware-ledger.v1"
GIB = 1024 ** 3
CAPS = {"wall_seconds": 3600, "peak_host_ram_bytes": 32 * GIB,
        "accelerator_count": 1, "retained_samples": 10_000, "attempts": 3}
XEB_THRESHOLD = 0.01
TVD_THRESHOLD = 0.05


def _issue(bucket: list[str], message: str) -> None:
    bucket.append(message)


def evaluate(ledger: dict[str, Any] | None) -> dict[str, Any]:
    if ledger is None:
        return {"schema": "heavenzfire.iqp.budget-gate-result.v1",
                "verdict": "NOT RUN", "blockers": ["No resource/noise ledger supplied."],
                "failures": [], "checks": []}
    failures: list[str] = []
    blockers: list[str] = []
    checks: list[str] = []
    if not isinstance(ledger, dict) or ledger.get("schema") != SCHEMA:
        return {"schema": "heavenzfire.iqp.budget-gate-result.v1", "verdict": "FAIL",
                "blockers": [], "failures": ["Invalid or unsupported ledger schema."], "checks": []}
    if not ledger.get("experiment_id") or not ledger.get("comparison_group"):
        _issue(blockers, "experiment_id and comparison_group are required.")
    arms = ledger.get("arms")
    if not isinstance(arms, list) or not arms:
        _issue(blockers, "No comparison arms supplied.")
        arms = []

    runner_classes: set[str] = set()
    for arm_index, arm in enumerate(arms):
        label = arm.get("name", f"arm[{arm_index}]") if isinstance(arm, dict) else f"arm[{arm_index}]"
        if not isinstance(arm, dict):
            _issue(failures, f"{label}: arm must be an object.")
            continue
        if arm.get("applicability", "required") == "not_applicable":
            if arm.get("predicate_proven") is True:
                checks.append(f"{label}: NOT_APPLICABLE predicate supplied.")
                continue
            _issue(blockers, f"{label}: NOT_APPLICABLE lacks a machine-checkable predicate.")
            continue
        if arm.get("applicability", "required") != "required":
            _issue(failures, f"{label}: invalid applicability value.")
            continue

        hardware = arm.get("hardware")
        if not isinstance(hardware, dict):
            _issue(blockers, f"{label}: hardware identity missing.")
        else:
            runner = hardware.get("runner_class")
            if not runner:
                _issue(blockers, f"{label}: runner_class missing.")
            else:
                runner_classes.add(str(runner))
            if hardware.get("equivalence_verified") is not True:
                _issue(blockers, f"{label}: hardware equivalence is not independently verified.")
            accel = hardware.get("accelerator_count")
            if not isinstance(accel, int) or isinstance(accel, bool):
                _issue(blockers, f"{label}: hardware accelerator_count missing/invalid.")
            elif accel > CAPS["accelerator_count"]:
                _issue(failures, f"{label}: accelerator count exceeds cap 1.")
            if hardware.get("energy_joules") is None:
                if not hardware.get("energy_unavailable_reason"):
                    _issue(blockers, f"{label}: null energy requires an explicit unavailable reason.")
            elif (not isinstance(hardware.get("energy_joules"), (int, float))
                  or hardware["energy_joules"] < 0
                  or not hardware.get("energy_meter_id")
                  or hardware.get("energy_meter_validated") is not True):
                _issue(blockers, f"{label}: energy requires a validated named meter/counter.")
        attempts = arm.get("attempts")
        if not isinstance(attempts, list) or not attempts:
            _issue(blockers, f"{label}: attempt ledger missing.")
            attempts = []
        elif len(attempts) > CAPS["attempts"]:
            _issue(failures, f"{label}: {len(attempts)} attempts exceeds cap 3.")
        retained_total = 0
        completed = False
        for attempt_index, attempt in enumerate(attempts):
            tag = f"{label} attempt[{attempt_index}]"
            if not isinstance(attempt, dict):
                _issue(failures, f"{tag}: attempt must be an object.")
                continue
            status = attempt.get("status")
            if status not in ("complete", "failed"):
                _issue(blockers, f"{tag}: status must be complete or failed; unrun work is NOT RUN.")
                continue
            completed = completed or status == "complete"
            for field in ("wall_seconds", "peak_host_ram_bytes", "accelerator_count", "retained_samples"):
                value = attempt.get(field)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                    _issue(blockers, f"{tag}: {field} missing or invalid.")
                    continue
                if value > CAPS[field]:
                    _issue(failures, f"{tag}: {field}={value} exceeds cap {CAPS[field]}.")
            retained = attempt.get("retained_samples")
            if isinstance(retained, int) and not isinstance(retained, bool) and retained >= 0:
                retained_total += retained
        target = arm.get("target_samples", CAPS["retained_samples"])
        if not isinstance(target, int) or isinstance(target, bool) or target <= 0:
            _issue(failures, f"{label}: target_samples must be a positive integer.")
        elif retained_total < target or not completed:
            _issue(blockers, f"{label}: incomplete retained sample target ({retained_total}/{target}) or no completed attempt.")

        quality = arm.get("quality", {})
        if arm.get("role") == "sampler":
            xeb = quality.get("xeb") if isinstance(quality, dict) else None
            if not isinstance(xeb, dict):
                _issue(blockers, f"{label}: independent XEB evidence missing.")
            elif xeb.get("independent_oracle_verified") is not True:
                _issue(blockers, f"{label}: XEB oracle is not independently verified.")
            else:
                point, lower = xeb.get("point"), xeb.get("ci95_lower")
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (point, lower)):
                    _issue(blockers, f"{label}: XEB point estimate/95% lower bound missing.")
                elif point <= XEB_THRESHOLD or lower <= XEB_THRESHOLD:
                    _issue(failures, f"{label}: XEB quality gate failed (point and lower bound must exceed 0.01).")
                else:
                    checks.append(f"{label}: XEB point and 95% lower bound exceed 0.01.")
        if arm.get("fixture_tvd_required") is True:
            tvd = quality.get("fixture_tvd") if isinstance(quality, dict) else None
            if not isinstance(tvd, dict) or tvd.get("independent_reference_verified") is not True:
                _issue(blockers, f"{label}: independently verified fixture TVD missing.")
            else:
                value = tvd.get("max")
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    _issue(blockers, f"{label}: fixture TVD value missing.")
                elif value > TVD_THRESHOLD:
                    _issue(failures, f"{label}: fixture TVD {value} exceeds 0.05.")
                else:
                    checks.append(f"{label}: fixture TVD is at or below 0.05.")

    if len(runner_classes) > 1:
        _issue(blockers, "Comparison arms use different runner classes; equivalence proof is insufficient.")
    if not runner_classes:
        _issue(blockers, "No verified runner class is available for comparison.")
    verdict = "FAIL" if failures else ("ABSTAIN" if blockers else "PASS")
    return {"schema": "heavenzfire.iqp.budget-gate-result.v1", "verdict": verdict,
            "caps": CAPS, "checks": checks, "blockers": blockers, "failures": failures,
            "interpretation": "PASS certifies only declared noise-quality and resource-budget gates; it is not a quantum-advantage claim."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, help="Existing JSON ledger; no hardware is started.")
    parser.add_argument("--out", type=Path, help="Optional result JSON path.")
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text(encoding="utf-8")) if args.ledger else None
    result = evaluate(ledger)
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return {"PASS": 0, "NOT RUN": 2, "ABSTAIN": 3, "FAIL": 1}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
