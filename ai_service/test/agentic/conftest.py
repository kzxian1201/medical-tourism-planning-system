# ai_service/test/agentic/conftest.py
import os

import pytest

from test_tools_common import make_config

# Synthetic project for every test in this folder; never a real one. The other
# names would stop start-up, and the developer's environment must not decide that.
os.environ["GOCARE_FIREBASE_PROJECT_ID"] = "demo-gowell"
for _name in ("FIREBASE_AUTH_EMULATOR_HOST", "FIREBASE_CONFIG", "GOOGLE_APPLICATION_CREDENTIALS",
              "GOOGLE_CLOUD_PROJECT", "GCLOUD_PROJECT"):
    os.environ.pop(_name, None)


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "real_auth: the real verifier, dependency and session registry are used (authentication tests)")


@pytest.fixture(scope="session", autouse=True)
def recovery_evidence_for_tests():
    """Strict Q6 (P7-RM-23): install the synthetic test-only recovery evidence
    registry, never the production file, so results do not depend on it. Only
    plans bound to its synthetic treatment id can pass the recovery check."""
    from ai_service.src.agentic.models import recovery_evidence
    from recovery_evidence_support import evidence_registry_for_tests

    recovery_evidence.set_registry(evidence_registry_for_tests())
    yield
    recovery_evidence.set_registry(None)


@pytest.fixture
def app_config(tmp_path):
    return make_config(tmp_path)


@pytest.fixture(scope="module", autouse=True)
def existing_suite_identity(request):
    """Lets suites written before authentication keep their requests and assertions.

    They send no token and choose their own session ids, which the real gate
    refuses. Only those two things are replaced: the caller is a synthetic user,
    and a session id is accepted as it is, with the same value as thread id.
    Modules marked real_auth get none of this.
    """
    marks = getattr(request.module, "pytestmark", [])
    if any(mark.name == "real_auth" for mark in (marks if isinstance(marks, list) else [marks])):
        yield
        return
    from ai_service import main
    from ai_service.src.agentic.graph import server
    from ai_service.src.auth import current_identity
    from auth_support import CompatibilityRegistry, compatibility_identity

    original = server.MemorySessionRegistry
    server.MemorySessionRegistry = CompatibilityRegistry
    main.app.dependency_overrides[current_identity] = compatibility_identity
    yield
    main.app.dependency_overrides.pop(current_identity, None)
    server.MemorySessionRegistry = original


@pytest.fixture
def kb_rights_gate_neutral(monkeypatch):
    """Retrieval-MECHANICS tests only (2026-12-04 record-level data governance).

    Since 2026-12-04 every runtime seed record is quarantined (fail-closed: no record establishes usage rights), so
    tests of ranking, dates, schema compatibility, catalogue matching or IC-1/IC-2 logic would see an empty KB. This
    fixture neutralises ONLY the fail-closed rights rule (`runtime_eligibility_reason` and the register's
    RIGHTS_NOT_ESTABLISHED entries). The doctor-category, KPJ (PROHIBITED) and Gleneagles (EXCLUDED_PENDING_RIGHTS_
    CLEARANCE) rules stay active. The real policy is proven without this fixture in
    test_data_governance_exclusion.py and test_record_level_governance_20261204.py.
    """
    from ai_service.src.agentic.policies import data_governance as dg

    monkeypatch.setattr(dg, "runtime_eligibility_reason", lambda provenance: None)
    monkeypatch.setattr(dg, "REGISTER_EXCLUSIONS", {k: v for k, v in dg.REGISTER_EXCLUSIONS.items()
                                                    if v != dg.RIGHTS_NOT_ESTABLISHED})
    yield
