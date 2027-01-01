"""Fail-closed IQP anticoncentration estimators.

The second-moment anticoncentration statistic is
    A = 2**n * sum_x p(x)**2.
For samples X_i drawn from p, mean(2**n * p(X_i)) is an unbiased estimator.

The project label a_{1/10} is deliberately NOT assigned a formula here:
its mathematical definition and the role of delta=0.15 were not present
in the frozen protocol evidence. Guessing either would make a receipt
scientifically non-reproducible.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import math
import random
from typing import Iterable, Sequence


@dataclass(frozen=True)
class Estimate:
    metric: str
    value: float
    ci95_low: float | None
    ci95_high: float | None
    n_qubits: int
    sample_count: int
    method: str

    def to_dict(self) -> dict:
        return asdict(self)


class InputError(ValueError):
    """Invalid or internally inconsistent estimator input."""


class DefinitionUnavailable(RuntimeError):
    """A requested metric has no frozen mathematical definition."""


def _is_sha256_hex(value: object) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(ch in "0123456789abcdef" for ch in value))


def _validate_distribution(probabilities: Sequence[float]) -> tuple[float, ...]:
    if not probabilities:
        raise InputError("probability vector must not be empty")
    values = tuple(float(p) for p in probabilities)
    if any(not math.isfinite(p) or p < 0.0 for p in values):
        raise InputError("probabilities must be finite and nonnegative")
    total = math.fsum(values)
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=5e-12):
        raise InputError(f"probabilities must sum to 1 (observed {total:.17g})")
    return values


def exact_anticoncentration(probabilities: Sequence[float]) -> Estimate:
    """Compute 2**n * sum(p**2) from a complete 2**n distribution."""
    p = _validate_distribution(probabilities)
    size = len(p)
    if size & (size - 1):
        raise InputError("complete distribution length must be a power of two")
    n = size.bit_length() - 1
    value = size * math.fsum(x * x for x in p)
    return Estimate("anticoncentration_second_moment", value, value, value,
                    n, size, "exact_full_distribution")


def collision_anticoncentration(
    n_qubits: int,
    samples: Iterable[str],
    *,
    iid_attested: bool = False,
) -> Estimate:
    """Compute the SPEC's unbiased IID collision estimator.

    A2_hat = 2**n * 2*K/(N*(N-1)), where K is the number
    of unordered equal-output pairs in the retained sample multiset.
    The caller/receipt must establish IID provenance independently.
    No confidence interval or tolerance is invented by this estimator.
    """
    if iid_attested is not True:
        raise InputError("IID provenance must be independently attested")
    if isinstance(n_qubits, bool) or not isinstance(n_qubits, int) or n_qubits < 1:
        raise InputError("n_qubits must be a positive integer")
    values = tuple(samples)
    if len(values) < 2:
        raise InputError("at least two retained samples are required")
    if any(not isinstance(x, str) or len(x) != n_qubits or any(bit not in "01" for bit in x)
           for x in values):
        raise InputError("each sample must be an n-bit binary string")
    from collections import Counter
    counts = Counter(values)
    collisions = sum(count * (count - 1) // 2 for count in counts.values())
    total_pairs = len(values) * (len(values) - 1) // 2
    value = float(1 << n_qubits) * collisions / total_pairs
    return Estimate("anticoncentration_second_moment", value, None, None,
                    n_qubits, len(values), "iid_unordered_collision_pairs")


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        raise InputError("cannot compute percentile of empty data")
    position = (len(sorted_values) - 1) * q
    lo = int(math.floor(position))
    hi = int(math.ceil(position))
    if lo == hi:
        return sorted_values[lo]
    weight = position - lo
    return sorted_values[lo] * (1.0 - weight) + sorted_values[hi] * weight


def sampled_anticoncentration(
    n_qubits: int,
    sampled_probabilities: Iterable[float],
    *,
    bootstrap_replicates: int = 2000,
    seed: int = 0,
) -> Estimate:
    """Estimate A from p(x_i) for IID samples x_i~p and percentile bootstrap CI.

    The probability values must come from an independent, versioned oracle.
    This function does not produce or validate that oracle.
    """
    if isinstance(n_qubits, bool) or not isinstance(n_qubits, int) or n_qubits < 1:
        raise InputError("n_qubits must be a positive integer")
    if isinstance(bootstrap_replicates, bool) or not isinstance(bootstrap_replicates, int) or bootstrap_replicates < 200:
        raise InputError("bootstrap_replicates must be an integer >= 200")
    raw = tuple(float(p) for p in sampled_probabilities)
    if not raw:
        raise InputError("at least one sampled oracle probability is required")
    if any(not math.isfinite(p) or p <= 0.0 or p > 1.0 for p in raw):
        raise InputError("sampled probabilities must be finite and in (0, 1]")
    scale = float(1 << n_qubits)
    observations = tuple(scale * p for p in raw)
    estimate = math.fsum(observations) / len(observations)

    rng = random.Random(seed)
    count = len(observations)
    boot = []
    for _ in range(bootstrap_replicates):
        boot.append(math.fsum(observations[rng.randrange(count)] for _ in range(count)) / count)
    boot.sort()
    return Estimate("anticoncentration_second_moment", estimate,
                    _percentile(boot, 0.025), _percentile(boot, 0.975),
                    n_qubits, count, "iid_p_samples_percentile_bootstrap")


def estimate_a_1_10(*_args, **_kwargs) -> Estimate:
    """Fail closed until the frozen a_{1/10} formula is supplied."""
    raise DefinitionUnavailable(
        "a_{1/10} formula, sampling measure, and delta=0.15 semantics are not frozen"
    )


def evaluate_receipt(receipt: dict | None) -> dict:
    """PASS only with all measured gates and frozen definitions; otherwise ABSTAIN."""
    blockers: list[str] = []
    failures: list[str] = []
    if receipt is None:
        return {"schema": "heavenzfire.iqp.anticoncentration-verdict.v1",
                "verdict": "NOT RUN", "blockers": ["No measurement receipt supplied."],
                "failures": [],
                "gate_verdicts": {
                    "a_1_10": "ABSTAIN",
                    "delta": "ABSTAIN",
                    "anticoncentration_A2_measurement": "NOT RUN",
                    "anticoncentration_A2_target_acceptance": "ABSTAIN",
                    "mps_chi4096": "NOT RUN"
                }}
    if not isinstance(receipt, dict) or receipt.get("schema") != "heavenzfire.iqp.anticoncentration-receipt.v1":
        return {"schema": "heavenzfire.iqp.anticoncentration-verdict.v1",
                "verdict": "FAIL", "blockers": [],
                "failures": ["Invalid receipt schema."],
                "gate_verdicts": {
                    "a_1_10": "ABSTAIN",
                    "delta": "ABSTAIN",
                    "anticoncentration_A2_measurement": "UNVERIFIABLE",
                    "anticoncentration_A2_target_acceptance": "ABSTAIN",
                    "mps_chi4096": "UNVERIFIABLE"
                }}

    graph = receipt.get("graph", {})
    if not isinstance(graph, dict):
        blockers.append("Graph evidence missing.")
    else:
        tw = graph.get("treewidth_lower_bound")
        density = graph.get("cubic_density")
        if not isinstance(tw, int) or isinstance(tw, bool) or tw < 25:
            blockers.append("Independently verified treewidth lower bound >=25 is missing.")
        if (not isinstance(density, (int, float)) or isinstance(density, bool)
                or not math.isfinite(float(density)) or density < 0.25):
            blockers.append("Measured cubic density >=0.25 is missing.")
        if graph.get("nested_cubic") is not False:
            blockers.append("Independent nested-cubic exclusion is missing or failed.")

    # These definitions are intentionally unresolved in the frozen contract.
    blockers.append("a_{1/10} estimator is blocked: frozen mathematical definition is unavailable.")
    blockers.append("delta=0.15 semantics are blocked: no observable/coefficient map or acceptance rule is frozen.")

    metrics = receipt.get("metrics", {})
    if not isinstance(metrics, dict):
        blockers.append("Metric evidence missing.")
    else:
        anti = metrics.get("anticoncentration")
        if not isinstance(anti, dict) or anti.get("measured") is not True:
            blockers.append("Anticoncentration collision measurement is NOT RUN.")
        elif (not isinstance(anti.get("value"), (int, float)) or isinstance(anti.get("value"), bool)
              or not math.isfinite(float(anti.get("value")))):
            blockers.append("Anticoncentration numeric result missing.")
        elif (not isinstance(anti.get("sample_count"), int) or isinstance(anti.get("sample_count"), bool)
              or anti.get("sample_count", 0) < 2):
            blockers.append("Anticoncentration retained sample count/provenance missing.")
        # The frozen SPEC records target 2.000 but defines no acceptance
        # tolerance or confidence gate. Report measurements; do not invent one.
        blockers.append("Anticoncentration target 2.000 has no frozen acceptance interval/confidence gate.")
        if not _is_sha256_hex(metrics.get("iid_provenance_sha256")):
            blockers.append("Independent IID sample-provenance evidence/hash missing.")

    mps = receipt.get("mps_screening", {})
    if not isinstance(mps, dict) or mps.get("measured") is not True:
        blockers.append("MPS chi sweep through 4096 is NOT RUN.")
    else:
        if mps.get("chi_max") != 4096 or not _is_sha256_hex(mps.get("receipt_sha256")):
            blockers.append("MPS screening ceiling or evidence hash missing.")
        if mps.get("budget_equivalence_verified") is not True:
            blockers.append("MPS equal-budget/hardware evidence is missing.")
        if mps.get("complete_sweep") is not True:
            blockers.append("MPS chi sweep is incomplete.")
        if not _is_sha256_hex(mps.get("target_quality_definition_sha256")):
            blockers.append("Build2 MPS target-quality definition is not frozen; screening outcome cannot be adjudicated.")
        elif mps.get("reached_target_quality") is True:
            failures.append("MPS reached the preregistered target quality at or below chi=4096; declared hardness screen fails.")
        elif mps.get("reached_target_quality") is not False:
            blockers.append("MPS target-quality outcome is missing.")

    if receipt.get("n") not in (30, 40, 50):
        blockers.append("Primary n must be one of 30, 40, or 50; n=20 is calibration only.")
    if not _is_sha256_hex(receipt.get("independent_verifier_sha256")):
        blockers.append("Independent verifier identity/hash missing.")

    verdict = "FAIL" if failures else ("ABSTAIN" if blockers else "PASS")
    anti = metrics.get("anticoncentration") if isinstance(metrics, dict) else None
    iid_hash_valid = _is_sha256_hex(metrics.get("iid_provenance_sha256")) if isinstance(metrics, dict) else False
    anti_record_valid = (
        isinstance(anti, dict) and anti.get("measured") is True
        and isinstance(anti.get("value"), (int, float)) and not isinstance(anti.get("value"), bool)
        and math.isfinite(float(anti.get("value")))
        and isinstance(anti.get("sample_count"), int) and not isinstance(anti.get("sample_count"), bool)
        and anti.get("sample_count", 0) >= 2 and iid_hash_valid
    )
    anti_measurement_status = (
        "NOT RUN" if not isinstance(anti, dict) or anti.get("measured") is not True
        else ("RECORDED_UNVERIFIED" if anti_record_valid else "ABSTAIN")
    )
    mps_record = receipt.get("mps_screening", {})
    mps_status = (
        "NOT RUN" if not isinstance(mps_record, dict) or mps_record.get("measured") is not True
        else ("FAIL" if any("MPS reached" in item for item in failures) else "ABSTAIN")
    )
    gate_verdicts = {
        "a_1_10": "ABSTAIN",
        "delta": "ABSTAIN",
        "anticoncentration_A2_measurement": anti_measurement_status,
        "anticoncentration_A2_target_acceptance": "ABSTAIN",
        "mps_chi4096": mps_status
    }
    return {"schema": "heavenzfire.iqp.anticoncentration-verdict.v1",
            "verdict": verdict, "blockers": blockers, "failures": failures,
            "gate_verdicts": gate_verdicts,
            "interpretation": "Independent gate statuses are reported separately; overall verdict is not a quantum-advantage claim."}
