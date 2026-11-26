# ai_service/test/agentic/test_testing_credential_isolation.py
"""Testing-credential isolation (owner instruction 2026-11-25), offline with FAKE values only.

These tests never resolve the real environment: every call passes an explicit
fake mapping, so no real key value is read, compared or printed.
"""
import inspect
import logging
import traceback

import pytest

from ai_service.evaluation.live_bounded_v1 import credentials
from ai_service.evaluation.live_bounded_v1.credentials import (
    PROVIDER_KEY_ENV, TEST_KEY_ENV, TestCredentialError, apply_to_process, resolve_test_credential,
)

FAKE_TEST = "fake-test-credential-AAAAAAAAAAAAAAAA"
FAKE_PROD = "fake-production-credential-BBBBBBBBBBBB"


class Recording(dict):
    """A mapping that records which keys were read."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.read = []

    def get(self, key, default=None):
        self.read.append(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.read.append(key)
        return super().__getitem__(key)


def _refused(env):
    with pytest.raises(TestCredentialError) as info:
        resolve_test_credential(env)
    text = "".join(traceback.format_exception(info.value))
    for secret in (FAKE_TEST, FAKE_PROD):
        assert secret not in text                       # never in the message or traceback
    # No chained exception that could carry data: no cause, and any context is suppressed.
    assert info.value.__cause__ is None
    assert info.value.__context__ is None or info.value.__suppress_context__
    return str(info.value)


def test_C1_the_dedicated_variable_is_recognised():
    assert resolve_test_credential({TEST_KEY_ENV: FAKE_TEST}) == FAKE_TEST
    assert resolve_test_credential({TEST_KEY_ENV: f"  {FAKE_TEST}\n"}) == FAKE_TEST


def test_C2_missing_testing_variable_is_refused():
    assert TEST_KEY_ENV in _refused({})


def test_C3_the_production_variable_alone_cannot_initialise_testing():
    msg = _refused({PROVIDER_KEY_ENV: FAKE_PROD})
    assert "no fallback" in msg


def test_C4_with_both_present_only_the_testing_variable_is_used_and_the_other_is_never_read():
    env = Recording({TEST_KEY_ENV: FAKE_TEST, PROVIDER_KEY_ENV: FAKE_PROD})
    assert resolve_test_credential(env) == FAKE_TEST
    assert env.read == [TEST_KEY_ENV]                   # GOOGLE_API_KEY never read, so never compared


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_C5_empty_or_whitespace_is_refused(value):
    assert "empty" in _refused({TEST_KEY_ENV: value, PROVIDER_KEY_ENV: FAKE_PROD})


@pytest.mark.parametrize("value", ["short", "has inner space AAAAAAAAAAAA", "ctrl\x07AAAAAAAAAAAAAAAA",
                                   "non-ascii-é-AAAAAAAAAAAAAAAA", "A" * 600])
def test_C6_malformed_is_refused_never_falls_back(value):
    env = Recording({TEST_KEY_ENV: value, PROVIDER_KEY_ENV: FAKE_PROD})
    msg = _refused(env)
    assert "malformed" in msg and value not in msg and env.read == [TEST_KEY_ENV]


def test_C7_an_unreadable_environment_is_refused():
    class Broken(dict):
        def get(self, *a, **k):
            raise OSError("environment unavailable")
    assert "could not be read" in _refused(Broken())


def test_C8_there_is_no_fallback_path_in_the_source():
    src = inspect.getsource(credentials)
    code = credentials.resolve_test_credential.__code__
    # The resolver's bytecode references neither the production variable's name constant
    # nor PROVIDER_KEY_ENV (docstrings may mention it; code may not use it).
    assert "PROVIDER_KEY_ENV" not in code.co_names
    assert "GOOGLE_API_KEY" not in code.co_consts and "TEST_KEY_ENV" in code.co_names
    # The production variable name appears only as the in-process target of apply_to_process.
    assert src.count("PROVIDER_KEY_ENV") == 2                       # its definition and the one setenv call
    assert "setenv(PROVIDER_KEY_ENV, value)" in src
    assert "environ.get(PROVIDER_KEY_ENV" not in src and 'environ.get("GOOGLE_API_KEY"' not in src


def test_C9_apply_sets_the_app_variable_in_process_only_and_never_on_refusal():
    calls = []
    apply_to_process(lambda k, v: calls.append((k, v)), {TEST_KEY_ENV: FAKE_TEST, PROVIDER_KEY_ENV: FAKE_PROD})
    # The app's key variable, then the testing-mode marker that makes the factory enforce the path.
    assert calls == [(PROVIDER_KEY_ENV, FAKE_TEST), (credentials.TESTING_MODE_ENV, "1")]
    calls.clear()
    with pytest.raises(TestCredentialError):
        apply_to_process(lambda k, v: calls.append((k, v)), {PROVIDER_KEY_ENV: FAKE_PROD})
    assert calls == []                                              # nothing set, so the app can't start with it


def test_C10_no_credential_value_is_logged(caplog):
    caplog.set_level(logging.DEBUG)
    resolve_test_credential({TEST_KEY_ENV: FAKE_TEST})
    for env in ({}, {PROVIDER_KEY_ENV: FAKE_PROD}, {TEST_KEY_ENV: " "}):
        with pytest.raises(TestCredentialError):
            resolve_test_credential(env)
    assert FAKE_TEST not in caplog.text and FAKE_PROD not in caplog.text


def test_C11_production_configuration_is_unchanged():
    from ai_service.src.agentic.config import APIKeysConfig
    alias = APIKeysConfig.model_fields["google_api_key"].alias
    assert alias == "GOOGLE_API_KEY" and APIKeysConfig.model_fields["google_api_key"].repr is False
    env = {TEST_KEY_ENV: FAKE_TEST, PROVIDER_KEY_ENV: FAKE_PROD}
    resolve_test_credential(env)
    assert env == {TEST_KEY_ENV: FAKE_TEST, PROVIDER_KEY_ENV: FAKE_PROD}      # the input is never modified


def test_C12_the_live_pass_resolves_the_testing_credential_before_anything_else():
    import test_live_bounded_v1_harness as runner
    assert "_prepare_live_process(monkeypatch, harness.live_environment(auth))" in inspect.getsource(runner.test_H3_live_pass)
    body = inspect.getsource(runner._prepare_live_process)
    assert body.index("credentials.apply_to_process") < body.index("for name, value in settings")
    assert body.index("credentials.apply_to_process") < body.index("from ai_service.main import app")


def test_C13_the_live_pass_keeps_its_skip_guard_and_its_in_body_refusal():
    """Regression (2026-11-25): a helper inserted under the decorator once moved the skip mark."""
    import test_live_bounded_v1_harness as runner
    marks = [m for m in getattr(runner.test_H3_live_pass, "pytestmark", []) if m.name == "skipif"]
    assert marks and "NOT AUTHORISED" in marks[0].kwargs.get("reason", "")
    assert not getattr(runner._prepare_live_process, "pytestmark", [])        # the helper carries no marks
    body = inspect.getsource(runner.test_H3_live_pass)
    assert body.index("if auth is None") < body.index("_prepare_live_process(")
