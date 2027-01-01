#!/usr/bin/env python3
"""Fail-closed integration receipt validator. No sampler, attacker, or hardware is launched."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "heavenzfire.iqp.integration-receipt.v1"
SPEC_SHA = "32203d78f979c6e2ff38eb01d624568b95c0a483"
ROOT = Path(__file__).resolve().parent
REQUIRED_ARMS = ("uniform", "mps_chi64", "mps_chi128", "mps_chi256",
                 "tensor_network", "pauli_path")
XEB_MIN = 0.01
TVD_MAX = 0.05


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_evidence(base: Path, rel: Any, digest: Any, label: str,
                   blockers: list[str], failures: list[str]) -> bool:
    if not isinstance(rel, str) or not rel or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        blockers.append(f"{label}: path or SHA-256 missing.")
        return False
    path = (base / rel).resolve()
    try:
        path.relative_to(base.resolve())
    except ValueError:
        failures.append(f"{label}: evidence path escapes receipt directory.")
        return False
    if not path.is_file():
        blockers.append(f"{label}: evidence file not present: {rel}.")
        return False
    actual = sha256(path)
    if actual != digest:
        failures.append(f"{label}: SHA-256 mismatch (declared {digest}, actual {actual}).")
        return False
    return True


def _check_subreceipt(item: Any, label: str, base: Path, blockers: list[str],
                      failures: list[str], require_raw: bool = False,
                      require_xeb: bool = False, require_tvd: bool = False) -> bool:
    if not isinstance(item, dict):
        blockers.append(f"{label}: subreceipt missing; NOT RUN.")
        return False
    status = item.get("status")
    if status == "FAIL":
        failures.append(f"{label}: subreceipt reports FAIL.")
    elif status != "PASS":
        blockers.append(f"{label}: subreceipt status is {status or 'missing'}, not PASS.")
    ok = status == "PASS"
    ok &= _file_evidence(base, item.get("receipt_path"), item.get("receipt_sha256"),
                         f"{label} receipt", blockers, failures)
    if item.get("independent_verification") is not True:
        blockers.append(f"{label}: independent verification not established.")
        ok = False
    if require_raw:
        if item.get("raw_samples_path"):
            ok &= _file_evidence(base, item.get("raw_samples_path"), item.get("raw_samples_sha256"),
                                 f"{label} raw samples", blockers, failures)
        else:
            provenance = item.get("provenance")
            raw_member = item.get("raw_samples_artifact_member")
            raw_hash = item.get("raw_samples_sha256")
            verified = item.get("artifact_digest_verified") is True and isinstance(raw_member, str) and bool(raw_member) and isinstance(raw_hash, str) and re.fullmatch(r"[0-9a-f]{64}", raw_hash) and isinstance(provenance, list) and any(
                isinstance(p, dict) and p.get("metadata_verified") is True
                and p.get("artifact_digest_verified") is True
                and p.get("conclusion") == "success"
                and isinstance(p.get("artifact_id"), int)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", str(p.get("artifact_digest", "")))
                for p in provenance
            )
            if not verified:
                blockers.append(f"{label}: raw samples are not locally hashed or bound to a rehashed successful GitHub artifact.")
                ok = False
    if require_xeb:
        point, lower = item.get("xeb_point"), item.get("xeb_ci95_lower")
        if item.get("xeb_oracle_independent") is not True or not isinstance(point, (int, float)) or isinstance(point, bool) or not isinstance(lower, (int, float)) or isinstance(lower, bool):
            blockers.append(f"{label}: independent XEB point/95% interval missing.")
            ok = False
        elif point <= XEB_MIN or lower <= XEB_MIN:
            failures.append(f"{label}: XEB point and 95% lower bound must both exceed 0.01.")
            ok = False
    if require_tvd:
        value = item.get("fixture_tvd_max")
        if item.get("fixture_tvd_reference_independent") is not True or not isinstance(value, (int, float)) or isinstance(value, bool):
            blockers.append(f"{label}: independent exact-fixture TVD evidence missing.")
            ok = False
        elif value > TVD_MAX:
            failures.append(f"{label}: fixture TVD {value} exceeds 0.05.")
            ok = False
    if item.get("artifact_archive_path") or item.get("artifact_archive_sha256"):
        ok &= _file_evidence(base, item.get("artifact_archive_path"), item.get("artifact_archive_sha256"),
                             f"{label} artifact archive", blockers, failures)
    return bool(ok)


def _budget_verdict(ledger_path: Path, base: Path, blockers: list[str], failures: list[str]) -> str:
    if not ledger_path.is_file():
        blockers.append("Resource ledger file missing; budget gate NOT RUN.")
        return "NOT RUN"
    module_path = ROOT / "noise-hardware-budget-gate.py"
    spec = importlib.util.spec_from_file_location("noise_hardware_budget_gate", module_path)
    if spec is None or spec.loader is None:
        blockers.append("Noise/hardware budget validator unavailable.")
        return "NOT RUN"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        result = module.evaluate(ledger)
    except Exception as exc:
        failures.append(f"Resource ledger parse/evaluation error: {type(exc).__name__}: {exc}")
        return "FAIL"
    for item in result.get("blockers", []):
        blockers.append(f"Resource ledger: {item}")
    for item in result.get("failures", []):
        failures.append(f"Resource ledger: {item}")
    return result.get("verdict", "ABSTAIN")


def evaluate(receipt: dict[str, Any] | None, base_dir: str | Path = ".") -> dict[str, Any]:
    base = Path(base_dir).resolve()
    blockers: list[str] = []
    failures: list[str] = []
    checks: list[str] = []
    if receipt is None:
        return {"schema": "heavenzfire.iqp.integration-verdict.v1", "verdict": "NOT RUN",
                "blockers": ["No integration receipt supplied."], "failures": [], "checks": []}
    if not isinstance(receipt, dict) or receipt.get("schema") != SCHEMA:
        return {"schema": "heavenzfire.iqp.integration-verdict.v1", "verdict": "FAIL",
                "blockers": [], "failures": ["Invalid integration receipt schema."], "checks": []}
    spec = receipt.get("frozen_spec", {})
    if spec.get("repository") != "HeavenzFire/HeavenzFire-Swarm-Engine" or spec.get("commit") != SPEC_SHA or spec.get("family") != "iqp_quadratic":
        failures.append("Frozen SPEC identity mismatch or Build 2 family supplied to Build 1 integration.")
    else:
        checks.append("Frozen Build 1 SPEC identity matches.")

    build1 = receipt.get("build1_generator")
    _check_subreceipt(build1, "Build1 generator/verifier", base, blockers, failures)
    if isinstance(build1, dict):
        if build1.get("github_run_id") is None or build1.get("github_artifact_id") is None:
            blockers.append("Build1 GitHub run/artifact provenance missing.")
        provenance = build1.get("provenance")
        if not isinstance(provenance, list) or not provenance or any(
            not isinstance(p, dict) or p.get("metadata_verified") is not True
            or not isinstance(p.get("run_id"), int)
            or not re.fullmatch(r"[0-9a-f]{40}", str(p.get("head_sha", "")))
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(p.get("artifact_digest", "")))
            or not isinstance(p.get("artifact_id"), int) or p.get("conclusion") != "success"
            for p in provenance
        ):
            blockers.append("Build1 provenance list is incomplete or lacks verified successful GitHub run/artifact metadata.")
        if build1.get("artifact_digest_verified") is not True:
            blockers.append("Build1 artifact archive digest has not been independently rehashed against GitHub metadata.")

    sampler = receipt.get("sampler")
    if not isinstance(sampler, dict):
        blockers.append("Sampler receipt and dependency manifest missing; sampler NOT RUN.")
    else:
        req_path = sampler.get("requirements_file")
        req_sha = sampler.get("requirements_sha256")
        req_ok = _file_evidence(base, req_path, req_sha, "Sampler requirements", blockers, failures)
        if req_ok:
            content = (base / req_path).read_text(encoding="utf-8")
            lines = [line.strip() for line in content.splitlines() if line.strip() and not line.lstrip().startswith("#")]
            if not lines or any(not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+", line) for line in lines):
                blockers.append("Sampler requirements must contain nonempty, exactly pinned package entries.")
                req_ok = False
        if sampler.get("requirements_verified") is not True or not req_ok:
            blockers.append("Sampler dependency installation/lock verification is not established.")
        if (not isinstance(sampler.get("source_commit"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", sampler.get("source_commit", ""))
            or not isinstance(sampler.get("source_parent"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", sampler.get("source_parent", ""))
            or not isinstance(sampler.get("github_run_id"), int)
            or not isinstance(sampler.get("github_artifact_id"), int)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(sampler.get("artifact_digest", "")))
            or sampler.get("artifact_digest_verified") is not True):
            blockers.append("Sampler branch/run/artifact provenance is incomplete or its archive digest was not rehashed.")
        n20 = sampler.get("n20")
        if isinstance(n20, dict):
            provenance = n20.get("provenance")
            if not isinstance(provenance, list) or not any(
                isinstance(p, dict) and p.get("run_id") == sampler.get("github_run_id")
                and p.get("head_sha") == sampler.get("source_commit")
                and p.get("artifact_id") == sampler.get("github_artifact_id")
                and p.get("artifact_digest") == sampler.get("artifact_digest")
                and p.get("metadata_verified") is True and p.get("artifact_digest_verified") is True
                and p.get("conclusion") == "success" for p in provenance):
                blockers.append("Sampler subreceipt provenance does not bind the exact audited run, commit and rehashed artifact.")
        _check_subreceipt(n20, "Sampler n=20", base, blockers, failures,
                          require_raw=True, require_xeb=True, require_tvd=True)

    arms = receipt.get("arms", {})
    if not isinstance(arms, dict):
        blockers.append("Classical attacker arm map missing.")
        arms = {}
    for arm in REQUIRED_ARMS:
        _check_subreceipt(arms.get(arm), f"Attacker {arm}", base, blockers, failures,
                          require_raw=True, require_xeb=True, require_tvd=True)
    stabilizer = arms.get("stabilizer")
    if not isinstance(stabilizer, dict) or stabilizer.get("status") != "NOT_APPLICABLE" or stabilizer.get("predicate_proven") is not True or not stabilizer.get("predicate_id"):
        blockers.append("Stabilizer arm must be NOT_APPLICABLE with a proven machine-checkable predicate, or supply an executed receipt.")

    ledger_ref = receipt.get("resource_ledger", {})
    if not isinstance(ledger_ref, dict):
        blockers.append("Resource ledger reference missing.")
    else:
        ledger_path = ledger_ref.get("path")
        ledger_sha = ledger_ref.get("sha256")
        if _file_evidence(base, ledger_path, ledger_sha, "Resource ledger", blockers, failures):
            budget_verdict = _budget_verdict((base / ledger_path).resolve(), base, blockers, failures)
            if budget_verdict != "PASS":
                blockers.append(f"Resource budget gate verdict is {budget_verdict}, not PASS.")
            else:
                checks.append("Resource ledger independently passes the noise/hardware budget gate.")

    b2 = receipt.get("build2_mps_audit", {})
    if not isinstance(b2, dict) or b2.get("status") != "PASS" or b2.get("raw_inputs_present") is not True:
        blockers.append("Separate Build 2 MPS audit is not PASS; missing reproducible cubic inputs/raw observations remain segregated.")
    elif b2.get("audit_branch") != "audit/iqp-vortex-chi-density-mps-20270101":
        blockers.append("Build 2 MPS audit branch identity mismatch.")

    verdict = "FAIL" if failures else ("ABSTAIN" if blockers else "PASS")
    return {"schema": "heavenzfire.iqp.integration-verdict.v1", "verdict": verdict,
            "checks": checks, "blockers": blockers, "failures": failures,
            "interpretation": "PASS certifies only the frozen benchmark protocol, independent score validation, and resource comparability. It is not a quantum-advantage claim."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding="utf-8")) if args.receipt else None
    result = evaluate(receipt, Path.cwd())
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return {"PASS": 0, "NOT RUN": 2, "ABSTAIN": 3, "FAIL": 1}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
