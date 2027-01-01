#!/usr/bin/env python3
"""Offline-only IQP noise/resource budget gate. Never starts a sampler or hardware job.

Schema: heavenzfire.iqp.noise-hardware-ledger.v1
Verdicts: PASS (all evidence verified), FAIL (hard cap/quality violation),
ABSTAIN (missing evidence or unfair comparison), NOT RUN (no ledger supplied).
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any

SCHEMA = "heavenzfire.iqp.noise-hardware-ledger.v1"
GIB = 1024 ** 3
CAPS = {"wall_seconds": 3600, "host_ram_limit_bytes": 32 * GIB,
        "accelerator_count": 1, "retained_samples": 10_000, "attempts": 3}
XEB_THRESHOLD = 0.01
TVD_THRESHOLD = 0.05


def evaluate(ledger: dict[str, Any] | None) -> dict[str, Any]:
    if ledger is None:
        return {"schema": "heavenzfire.iqp.budget-gate-result.v1", "verdict": "NOT RUN",
                "blockers": ["No resource/noise ledger supplied."], "failures": [], "checks": []}
    failures: list[str] = []
    blockers: list[str] = []
    checks: list[str] = []
    if not isinstance(ledger, dict) or ledger.get("schema") != SCHEMA:
        return {"schema": "heavenzfire.iqp.budget-gate-result.v1", "verdict": "FAIL",
                "blockers": [], "failures": ["Invalid or unsupported ledger schema."], "checks": []}
    for key in ("experiment_id", "comparison_group"):
        if not ledger.get(key):
            blockers.append(f"{key} is required.")
    if ledger.get("budget_transfer") is not False:
        blockers.append("budget_transfer must be explicitly false; no budget transfer is permitted.")
    arms = ledger.get("arms")
    if not isinstance(arms, list) or not arms:
        blockers.append("No comparison arms supplied.")
        arms = []

    runner_classes: set[str] = set()
    cpu_profiles: set[tuple[str, int]] = set()
    for index, arm in enumerate(arms):
        label = arm.get("name", f"arm[{index}]") if isinstance(arm, dict) else f"arm[{index}]"
        if not isinstance(arm, dict):
            failures.append(f"{label}: arm must be an object.")
            continue
        applicability = arm.get("applicability", "required")
        if applicability == "not_applicable":
            if arm.get("predicate_proven") is True:
                checks.append(f"{label}: NOT_APPLICABLE predicate supplied.")
                continue
            blockers.append(f"{label}: NOT_APPLICABLE lacks a machine-checkable predicate.")
            continue
        if applicability != "required":
            failures.append(f"{label}: invalid applicability value.")
            continue

        hardware = arm.get("hardware")
        if not isinstance(hardware, dict):
            blockers.append(f"{label}: hardware identity missing.")
        else:
            runner = hardware.get("runner_class")
            cpu = hardware.get("cpu_model")
            threads = hardware.get("cpu_threads")
            ram = hardware.get("ram_bytes")
            accel = hardware.get("accelerator_count")
            if not runner or not cpu or not isinstance(threads, int) or isinstance(threads, bool) or threads < 1:
                blockers.append(f"{label}: runner_class, cpu_model and positive cpu_threads are required.")
            else:
                runner_classes.add(str(runner))
                cpu_profiles.add((str(cpu), threads))
            if not isinstance(ram, int) or isinstance(ram, bool) or ram <= 0:
                blockers.append(f"{label}: physical ram_bytes identity is missing.")
            if not isinstance(accel, int) or isinstance(accel, bool) or accel < 0:
                blockers.append(f"{label}: accelerator_count missing/invalid.")
            elif accel > CAPS["accelerator_count"]:
                failures.append(f"{label}: accelerator count exceeds cap 1.")
            elif accel == 0:
                if hardware.get("accelerator_model") not in (None, "") or hardware.get("vram_bytes") not in (None, 0):
                    failures.append(f"{label}: accelerator model/VRAM declared with zero accelerators.")
            elif not hardware.get("accelerator_model") or not isinstance(hardware.get("vram_bytes"), int) or hardware["vram_bytes"] <= 0:
                blockers.append(f"{label}: accelerator_model and positive vram_bytes are required.")
            if hardware.get("equivalence_verified") is not True:
                blockers.append(f"{label}: hardware equivalence is not independently verified.")
            if hardware.get("energy_joules") is None:
                if not hardware.get("energy_unavailable_reason"):
                    blockers.append(f"{label}: null energy requires an explicit unavailable reason.")
            elif (not isinstance(hardware.get("energy_joules"), (int, float))
                  or isinstance(hardware["energy_joules"], bool) or hardware["energy_joules"] < 0
                  or not hardware.get("energy_meter_id")
                  or hardware.get("energy_meter_validated") is not True):
                blockers.append(f"{label}: energy requires a validated named meter/counter.")

        attempts = arm.get("attempts")
        if not isinstance(attempts, list) or not attempts:
            blockers.append(f"{label}: attempt ledger missing.")
            attempts = []
        elif len(attempts) > CAPS["attempts"]:
            failures.append(f"{label}: {len(attempts)} attempts exceeds cap 3.")
        retained_total = 0
        completed = False
        for attempt_index, attempt in enumerate(attempts):
            tag = f"{label} attempt[{attempt_index}]"
            if not isinstance(attempt, dict):
                failures.append(f"{tag}: attempt must be an object.")
                continue
            status = attempt.get("status")
            if status not in ("complete", "failed"):
                blockers.append(f"{tag}: status must be complete or failed; unrun work is NOT RUN.")
                continue
            completed = completed or status == "complete"
            required_numbers = ("wall_seconds", "peak_host_ram_bytes", "host_ram_limit_bytes",
                                "cpu_threads", "accelerator_count", "peak_accelerator_memory_bytes",
                                "accelerator_memory_limit_bytes", "requested_samples", "emitted_samples",
                                "retained_samples", "rejected_samples")
            values: dict[str, int | float] = {}
            for field in required_numbers:
                value = attempt.get(field)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                    blockers.append(f"{tag}: {field} missing or invalid.")
                else:
                    values[field] = value
            if "wall_seconds" in values and values["wall_seconds"] > CAPS["wall_seconds"]:
                failures.append(f"{tag}: wall_seconds exceeds 3600.")
            if "host_ram_limit_bytes" in values and values["host_ram_limit_bytes"] > CAPS["host_ram_limit_bytes"]:
                failures.append(f"{tag}: host RAM limit exceeds 32 GiB.")
            if "peak_host_ram_bytes" in values and values["peak_host_ram_bytes"] > CAPS["host_ram_limit_bytes"]:
                failures.append(f"{tag}: peak host RAM exceeds 32 GiB.")
            if "peak_host_ram_bytes" in values and "host_ram_limit_bytes" in values and values["peak_host_ram_bytes"] > values["host_ram_limit_bytes"]:
                failures.append(f"{tag}: peak host RAM exceeds its declared per-attempt limit.")
            if "accelerator_count" in values and values["accelerator_count"] > CAPS["accelerator_count"]:
                failures.append(f"{tag}: per-attempt accelerator count exceeds 1.")
            if "cpu_threads" in values and isinstance(hardware, dict) and isinstance(hardware.get("cpu_threads"), int) and values["cpu_threads"] > hardware["cpu_threads"]:
                failures.append(f"{tag}: CPU threads exceed the declared hardware allocation.")
            if "accelerator_count" in values and values["accelerator_count"] == 0:
                if values.get("peak_accelerator_memory_bytes") != 0 or values.get("accelerator_memory_limit_bytes") != 0:
                    failures.append(f"{tag}: accelerator memory must be zero when no accelerator is used.")
            if "peak_accelerator_memory_bytes" in values and "accelerator_memory_limit_bytes" in values and values["peak_accelerator_memory_bytes"] > values["accelerator_memory_limit_bytes"]:
                failures.append(f"{tag}: accelerator memory exceeds its declared limit.")
            if all(k in values for k in ("requested_samples", "emitted_samples", "retained_samples", "rejected_samples")):
                if values["emitted_samples"] > values["requested_samples"]:
                    failures.append(f"{tag}: emitted samples exceed requested samples.")
                if values["retained_samples"] + values["rejected_samples"] != values["emitted_samples"]:
                    blockers.append(f"{tag}: emitted/retained/rejected sample counts do not reconcile.")
                retained_total += int(values["retained_samples"])
            for optional in ("cpu_seconds", "accelerator_seconds"):
                value = attempt.get(optional)
                if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0):
                    failures.append(f"{tag}: {optional} must be null or a nonnegative number.")
        target = arm.get("target_samples", CAPS["retained_samples"])
        if not isinstance(target, int) or isinstance(target, bool) or target <= 0:
            failures.append(f"{label}: target_samples must be a positive integer.")
        elif retained_total < target or not completed:
            blockers.append(f"{label}: retained sample target incomplete ({retained_total}/{target}) or no completed attempt.")
        elif retained_total > target:
            failures.append(f"{label}: retained samples exceed the declared target ({retained_total}>{target}).")

        quality = arm.get("quality", {})
        if arm.get("role") == "sampler":
            xeb = quality.get("xeb") if isinstance(quality, dict) else None
            if not isinstance(xeb, dict):
                blockers.append(f"{label}: independent XEB evidence missing.")
            elif xeb.get("independent_oracle_verified") is not True:
                blockers.append(f"{label}: XEB oracle is not independently verified.")
            else:
                point, lower = xeb.get("point"), xeb.get("ci95_lower")
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (point, lower)):
                    blockers.append(f"{label}: XEB point estimate/95% lower bound missing.")
                elif point <= XEB_THRESHOLD or lower <= XEB_THRESHOLD:
                    failures.append(f"{label}: XEB quality gate failed; point and 95% lower bound must exceed 0.01.")
                else:
                    checks.append(f"{label}: XEB point and 95% lower bound exceed 0.01.")
        if arm.get("fixture_tvd_required") is True:
            tvd = quality.get("fixture_tvd") if isinstance(quality, dict) else None
            if not isinstance(tvd, dict) or tvd.get("independent_reference_verified") is not True:
                blockers.append(f"{label}: independently verified fixture TVD missing.")
            else:
                value = tvd.get("max")
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    blockers.append(f"{label}: fixture TVD value missing.")
                elif value > TVD_THRESHOLD:
                    failures.append(f"{label}: fixture TVD {value} exceeds 0.05.")
                else:
                    checks.append(f"{label}: fixture TVD is at or below 0.05.")

    if len(runner_classes) > 1 or len(cpu_profiles) > 1:
        blockers.append("Comparison arms do not share a verified runner/CPU profile.")
    if not runner_classes:
        blockers.append("No verified runner class is available for comparison.")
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
