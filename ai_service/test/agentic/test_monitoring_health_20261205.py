"""Monitoring health decision engine and deterministic checks (2026-12-05). No network."""
import pytest

from ai_service.evaluation.monitoring import checks
from ai_service.evaluation.monitoring.health import (BLOCKED, DEGRADED, FAIL, FAILED, GOVERNANCE_VIOLATION, HEALTHY,
                                                     INSUFFICIENT, MISSING_CONFIGURATION, NOT_CONFIGURED, PASS,
                                                     CheckResult, decide, pytest_status)


def r(check_id, status, critical=True, optional=False, **kw):
    return CheckResult(check_id, "x", status, critical=critical, optional=optional, **kw)


@pytest.mark.parametrize("results, health", [
    ([r("a", PASS), r("b", PASS)], HEALTHY),
    ([r("a", PASS), r("b", FAIL)], FAILED),                                   # critical assertion failure
    ([r("a", PASS), r("b", FAIL, critical=False)], DEGRADED),
    ([r("a", PASS), r("b", BLOCKED)], BLOCKED),                               # e.g. missing API key
    ([r("a", PASS), r("b", NOT_CONFIGURED)], BLOCKED),                        # a required check not configured
    ([r("a", PASS), r("b", NOT_CONFIGURED, critical=False, optional=True)], HEALTHY),  # optional runtime absent
    ([r("a", PASS), r("b", INSUFFICIENT)], INSUFFICIENT),                     # partial execution
    ([r("a", NOT_CONFIGURED, critical=False, optional=True)], INSUFFICIENT),  # nothing counted is not healthy
    ([r("a", FAIL), r("b", BLOCKED)], FAILED),                                # failure outranks blocked
])
def test_decision(results, health):
    assert decide(results)["health"] == health


def test_missing_configuration_is_never_pass_and_is_classified():
    c = r("k", NOT_CONFIGURED)
    assert c.status != PASS and c.classification == MISSING_CONFIGURATION


def test_regression_against_previous_report_and_advice_only():
    out = decide([r("a", FAIL), r("b", PASS)], previous={"checks": [{"check_id": "a", "status": PASS}]})
    assert out["regressions_since_previous"] == ["a"]
    assert "advice only" in out["remediation_policy"]
    assert any("do not change tests or safety rules" in x for x in out["recommendations"])


def test_governance_violation_recommends_owner_review():
    out = decide([r("g", FAIL, classification=GOVERNANCE_VIOLATION)])
    assert out["health"] == FAILED and "owner review" in out["recommendations"][0]


def test_unknown_status_is_rejected():
    with pytest.raises(ValueError):
        r("a", "OK")


@pytest.mark.parametrize("counts, status", [
    ({"passed": 3, "failed": 0, "errors": 0, "skipped": 1}, PASS),
    ({"passed": 3, "failed": 1, "errors": 0, "skipped": 0}, FAIL),
    ({"passed": 0, "failed": 0, "errors": 1, "skipped": 0}, FAIL),
    ({"passed": 0, "failed": 0, "errors": 0, "skipped": 5}, INSUFFICIENT),    # all skipped is not a pass
])
def test_pytest_status(counts, status):
    assert pytest_status(counts) == status


def test_postgres_group_without_a_database_is_not_configured(monkeypatch):
    monkeypatch.delenv("GOCARE_TEST_POSTGRES_URI", raising=False)
    out = checks.run_pytest_group("persistence_postgres")
    assert out.status == NOT_CONFIGURED and out.counts == {}


def test_secret_patterns_detect_shapes_without_reporting_values():
    fake = "AIza" + "A" * 35
    assert checks.SECRET_PATTERNS["google_api_key"].search(fake)
    assert not checks.SECRET_PATTERNS["google_api_key"].search("AIza-short")


def test_external_configuration_makes_no_request_and_never_passes_a_missing_key(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    rows = {c.check_id: c for c in checks.external_configuration()}
    assert rows["external_config_web_search_serper"].status == NOT_CONFIGURED
    assert rows["external_config_flight"].status == BLOCKED


# The Active KB is git-ignored and not reproducible from tracked data; skip only when it is absent.
@pytest.mark.skipif(not checks.KB_PATH.is_file(),
                    reason="Active KB fixture absent: ai_service/src/db/medical_knowledge.db (git-ignored, not reproducible from tracked data)")
def test_governance_kb_check_passes_on_the_real_register():
    out = checks.governance_kb()
    assert out.status == PASS, out.evidence
    assert out.counts.get("LIVE_APPROVED", 0) == 0
