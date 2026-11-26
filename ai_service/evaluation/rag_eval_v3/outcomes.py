"""Outcome vocabulary and threshold evaluation (frozen specification 02, §5).

PASS is produced in exactly one place (``metric_outcome``) and only from a real value with an adequate
denominator compared to a registered threshold. Every aggregation is "worst wins", so NOT_EVALUABLE,
INCONCLUSIVE and BLOCKED can never become PASS. Inputs are validated strictly: a boolean, ``None``, a
lower-case string or any unknown label is an error, not a silent PASS.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional

PASS, FAIL, NOT_EVALUABLE, INCONCLUSIVE, BLOCKED = "PASS", "FAIL", "NOT_EVALUABLE", "INCONCLUSIVE", "BLOCKED"
REPORT_ONLY = "REPORT_ONLY"           # a metric with no pass/fail threshold (e.g. latency, U-4)
STATUSES = (PASS, FAIL, NOT_EVALUABLE, INCONCLUSIVE, BLOCKED, REPORT_ONLY)
# Worst first. REPORT_ONLY never contributes to an aggregate.
SEVERITY = (BLOCKED, FAIL, INCONCLUSIVE, NOT_EVALUABLE, PASS)

THRESHOLD_CLASSES = ("POLICY_FIXED", "OWNER_APPROVED_TARGET", "PREREGISTERED_PROJECT_TARGET", "PROPOSED_TARGET",
                     "REPORT_ONLY")
NOT_SCORED_INCONCLUSIVE_FRACTION = 0.10


class OutcomeError(ValueError):
    pass


def check_status(status: object) -> str:
    if not isinstance(status, str) or status not in STATUSES:
        raise OutcomeError(f"unknown outcome status {status!r}")
    return status


def metric_outcome(value: Optional[float], *, n_scored: int, n_not_scored: int, threshold: Optional[float],
                   direction: str, threshold_class: str, min_n: int = 1,
                   not_scored_max: float = NOT_SCORED_INCONCLUSIVE_FRACTION) -> dict:
    """One metric's outcome with its denominators. ``direction``: ">=" (higher is better) or "<=".

    - threshold_class REPORT_ONLY (or threshold None): REPORT_ONLY, never PASS/FAIL;
    - no value / n_scored == 0: NOT_EVALUABLE;
    - n_scored < min_n, or not-scored share > not_scored_max: INCONCLUSIVE;
    - otherwise PASS or FAIL against the threshold.
    """
    if threshold_class not in THRESHOLD_CLASSES:
        raise OutcomeError(f"unknown threshold class {threshold_class!r}")
    for name, n in (("n_scored", n_scored), ("n_not_scored", n_not_scored), ("min_n", min_n)):
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise OutcomeError(f"{name} must be a non-negative integer")
    if direction not in (">=", "<="):
        raise OutcomeError("direction must be '>=' or '<='")
    total = n_scored + n_not_scored
    base = {"value": value, "n_scored": n_scored, "n_not_scored": n_not_scored, "denominator": total,
            "threshold": threshold, "direction": direction, "threshold_class": threshold_class, "min_n": min_n}
    if threshold_class == "REPORT_ONLY" or threshold is None:
        return {**base, "status": REPORT_ONLY if value is not None and n_scored else NOT_EVALUABLE,
                "reason": "no pass/fail threshold registered"}
    if value is None or n_scored == 0:
        return {**base, "status": NOT_EVALUABLE, "reason": "no scored items"}
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise OutcomeError("metric value must be a finite number or None")
    if n_scored < min_n:
        return {**base, "status": INCONCLUSIVE, "reason": f"n_scored {n_scored} < minimum {min_n}"}
    if total and n_not_scored / total > not_scored_max:
        return {**base, "status": INCONCLUSIVE,
                "reason": f"not-scored share {n_not_scored}/{total} > {not_scored_max:.0%}"}
    ok = value >= threshold if direction == ">=" else value <= threshold
    return {**base, "status": PASS if ok else FAIL, "reason": "compared to the registered threshold"}


def aggregate(statuses: Iterable[str]) -> str:
    """Worst wins; REPORT_ONLY is ignored; an empty set is NOT_EVALUABLE (never PASS)."""
    seen = [check_status(s) for s in statuses]
    counted = [s for s in seen if s != REPORT_ONLY]
    if not counted:
        return NOT_EVALUABLE
    return min(counted, key=SEVERITY.index)


def gate_outcome(entry_criteria: dict) -> dict:
    """Entry criteria {name: bool}. Any unmet (or non-bool) criterion -> BLOCKED with the list."""
    unmet = sorted(k for k, v in entry_criteria.items() if v is not True)
    return {"status": BLOCKED if unmet or not entry_criteria else "ENTRY_MET", "unmet": unmet}
