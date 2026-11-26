# ai_service/test/agentic/test_c10_check_models_safe.py
"""C10 (2026-11-26): scripts/check_models.py (moved from ai_service/ 2026-11-26) no longer leaks the key or calls out by default.

Offline: the module is imported (never executed as a script), the client is a
fake, and socket creation is made to fail so any network attempt is visible.
"""
import ast
import importlib
import importlib.util
import socket
import sys
from pathlib import Path

import pytest

SECRET = "dummy-key-c10-should-never-print"
SOURCE = Path(__file__).resolve().parents[3] / "scripts" / "check_models.py"


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network attempted")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def fresh_import():
    # scripts/ is not a package: load the file itself, fresh each time.
    sys.modules.pop("gowell_check_models", None)
    spec = importlib.util.spec_from_file_location("gowell_check_models", SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules["gowell_check_models"] = module
    spec.loader.exec_module(module)
    return module


def test_C10_1_import_has_no_side_effects(no_network, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", SECRET)
    import google.genai as genai
    built = []
    monkeypatch.setattr(genai, "Client", lambda *a, **k: built.append(1))
    fresh_import()
    assert built == []


def test_C10_2_source_has_no_url_key_request_path():
    text = SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(text)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "requests" not in imported and "dotenv" not in imported
    # Executable string constants only: the module docstring describes the removed path.
    docstring = ast.get_docstring(tree, clean=False)
    code_strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                    and n.value != docstring]
    assert not any("?key=" in s or "generativelanguage.googleapis.com" in s for s in code_strings)
    # GOOGLE_API_KEY may be named in messages, but is never read as a variable name.
    assert "GOOGLE_API_KEY" not in code_strings


@pytest.mark.parametrize("argv,env", [
    ([], {"GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_TEST_GOOGLE_API_KEY": SECRET}),
    (["--live"], {"GOWELL_TEST_GOOGLE_API_KEY": SECRET}),
    (["--live"], {"GOWELL_ISOLATED_TEST_ENV": "true", "GOWELL_TEST_GOOGLE_API_KEY": SECRET}),
    (["--live"], {"GOWELL_ISOLATED_TEST_ENV": "1"}),
    (["--live"], {"GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_TEST_GOOGLE_API_KEY": "  "}),
    (["--live"], {"GOWELL_ISOLATED_TEST_ENV": "1", "GOOGLE_API_KEY": SECRET}),     # no fallback to prod key
])
def test_C10_3_refuses_without_live_flag_isolation_and_test_key(no_network, argv, env):
    mod = fresh_import()
    built, lines = [], []
    code = mod.main(argv, environ=env, make_client=lambda k: built.append(k), out=lines.append)
    assert code == mod.REFUSED_EXIT and built == []
    assert all(SECRET not in line for line in lines)


class FakeModel:
    def __init__(self, name, actions):
        self.name, self.supported_actions = name, actions


class FakeClient:
    def __init__(self, models=None, error=None):
        self._models, self._error = models or [], error
        self.models = self

    def list(self):
        if self._error:
            raise self._error
        return self._models


def test_C10_4_lists_models_through_the_sdk_client_with_the_test_key_only(no_network):
    mod = fresh_import()
    keys, lines = [], []
    client = FakeClient([FakeModel("models/a", ["generateContent"]), FakeModel("models/e", ["embedContent"]),
                         FakeModel("models/x", None)])
    code = mod.main(["--live"], environ={"GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_TEST_GOOGLE_API_KEY": SECRET,
                                         "GOOGLE_API_KEY": "prod-should-not-be-used"},
                    make_client=lambda k: keys.append(k) or client, out=lines.append)
    assert code == 0 and keys == [SECRET]
    assert lines == ["GENERATE: models/a", "EMBED:    models/e"]


@pytest.mark.parametrize("stage", ["client", "list"])
def test_C10_5_errors_print_the_type_name_only(no_network, stage):
    mod = fresh_import()
    leak = RuntimeError(f"GET https://host/v1beta/models?key={SECRET} failed")
    lines = []

    def make(k):
        if stage == "client":
            raise leak
        return FakeClient(error=leak)

    code = mod.main(["--live"], environ={"GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_TEST_GOOGLE_API_KEY": SECRET},
                    make_client=make, out=lines.append)
    assert code == 1 and lines and all(SECRET not in l and "key=" not in l for l in lines)
    assert lines[-1].endswith("RuntimeError")


def test_C10_6_installed_sdk_sends_the_key_as_a_header_not_a_query():
    # Static check of the installed google-genai client source (no client is built, no call made).
    import google.genai._api_client as api_client
    text = Path(api_client.__file__).read_text(encoding="utf-8")
    assert "x-goog-api-key" in text
