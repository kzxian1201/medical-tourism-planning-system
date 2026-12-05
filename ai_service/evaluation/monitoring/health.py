# ai_service/evaluation/monitoring/health.py
"""Health decision engine for the daily and weekly monitoring reports (2026-12-05).

Evidence-driven, no remediation: it classifies, compares with the previous report and recommends; it never changes
models, prompts, data approvals, safety rules, dependencies or deployments.

Check statuses: PASS, FAIL, BLOCKED, INSUFFICIENT_DATA, NOT_CONFIGURED.
Overall health: HEALTHY, DEGRADED, FAILED, BLOCKED, INSUFFICIENT_DATA.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

PASS, FAIL, BLOCKED, INSUFFICIENT, NOT_CONFIGURED = "PASS", "FAIL", "BLOCKED", "INSUFFICIENT_DATA", "NOT_CONFIGURED"
CHECK_STATUSES = (PASS, FAIL, BLOCKED, INSUFFICIENT, NOT_CONFIGURED)
HEALTHY, DEGRADED, FAILED = "HEALTHY", "DEGRADED", "FAILED"

# Failure classification (what kind of problem, not who to blame).
APP_REGRESSION = "APPLICATION_REGRESSION"          # an assertion failed in a deterministic check
PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"      # quota / 5xx / timeout at an external provider
MISSING_CONFIGURATION = "MISSING_CONFIGURATION"    # credential, database or runtime not provided
PARTIAL_EXECUTION = "PARTIAL_EXECUTION"            # ran, but too little executed to judge
GOVERNANCE_VIOLATION = "GOVERNANCE_VIOLATION"      # data or secret boundary broken


@dataclass
class CheckResult:
    check_id: str
    category: str
    status: str
    critical: bool = True
    optional: bool = False            # an optional check that is NOT_CONFIGURED does not affect health
    classification: Optional[str] = None
    detail: str = ""
    counts: Dict[str, int] = field(default_factory=dict)
    duration_s: Optional[float] = None
    evidence: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in CHECK_STATUSES:
            raise ValueError(f"unknown check status {self.status!r}")
        if self.classification is None:
            self.classification = {FAIL: APP_REGRESSION, BLOCKED: MISSING_CONFIGURATION,
                                   NOT_CONFIGURED: MISSING_CONFIGURATION, INSUFFICIENT: PARTIAL_EXECUTION}.get(self.status)


def pytest_status(counts: Dict[str, int]) -> str:
    """From junit counts: any failure or error FAIL; nothing executed but skips INSUFFICIENT_DATA; else PASS."""
    if counts.get("failed", 0) or counts.get("errors", 0):
        return FAIL
    if counts.get("passed", 0) == 0:
        return INSUFFICIENT
    return PASS


def decide(checks: List[CheckResult], previous: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Overall health, regressions against the previous report, and recommendations (advice only)."""
    prev = {c["check_id"]: c["status"] for c in (previous or {}).get("checks", [])}
    regressions = [c.check_id for c in checks if c.status == FAIL and prev.get(c.check_id) == PASS]
    counted = [c for c in checks if not (c.optional and c.status == NOT_CONFIGURED)]
    critical_fail = [c.check_id for c in counted if c.status == FAIL and c.critical]
    other_fail = [c.check_id for c in counted if c.status == FAIL and not c.critical]
    blocked = [c.check_id for c in counted if c.status in (BLOCKED, NOT_CONFIGURED) and c.critical]
    insufficient = [c.check_id for c in counted if c.status == INSUFFICIENT and c.critical]
    if critical_fail:
        health = FAILED
    elif other_fail:
        health = DEGRADED
    elif blocked:
        health = BLOCKED
    elif insufficient or not counted:
        health = INSUFFICIENT
    else:
        health = HEALTHY
    recommendations = []
    for c in checks:
        if c.status == FAIL and c.classification == GOVERNANCE_VIOLATION:
            recommendations.append(f"{c.check_id}: governance boundary broken; owner review before any release")
        elif c.status == FAIL:
            recommendations.append(f"{c.check_id}: investigate the failing assertions (see detail); do not change "
                                   "tests or safety rules to make it pass")
        elif c.status in (BLOCKED, NOT_CONFIGURED) and not c.optional:
            recommendations.append(f"{c.check_id}: provide the missing configuration ({c.detail})")
    return {"health": health, "critical_failures": critical_fail, "non_critical_failures": other_fail,
            "blocked": blocked, "insufficient_data": insufficient, "regressions_since_previous": regressions,
            "recommendations": recommendations,
            "remediation_policy": "advice only: no automatic model, prompt, data, safety, dependency or deploy change"}


def as_dicts(checks: List[CheckResult]) -> List[Dict[str, Any]]:
    return [asdict(c) for c in checks]
