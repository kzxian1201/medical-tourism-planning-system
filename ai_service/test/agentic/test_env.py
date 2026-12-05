# ai_service/test/agentic/test_env.py
import importlib

import pytest

from ai_service.src.agentic import env


@pytest.fixture
def fresh_env(monkeypatch, tmp_path):
    # Point the bootstrap at an empty project so the real .env is not read.
    monkeypatch.setattr(env, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(env, "_loaded", False)
    for name in ("GOCARE_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "GOCARE_ENV", "ENV"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_tracing_is_disabled_by_default(fresh_env):
    fresh_env.setenv("LANGCHAIN_TRACING_V2", "true")
    env.load_environment()
    import os
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_tracing_can_be_opted_in(fresh_env):
    fresh_env.setenv("GOCARE_TRACING", "true")
    fresh_env.setenv("LANGCHAIN_TRACING_V2", "true")
    env.load_environment()
    import os
    assert os.environ["LANGCHAIN_TRACING_V2"] == "true"


def test_dotenv_values_do_not_override_process_env(fresh_env, tmp_path):
    (tmp_path / ".env").write_text("GOCARE_ENV=prod\r\nSOME_KEY=from_file\r\n", encoding="utf-8")
    fresh_env.setenv("GOCARE_ENV", "dev")
    env.load_environment()
    import os
    assert os.environ["GOCARE_ENV"] == "dev"
    assert os.environ["SOME_KEY"] == "from_file"


@pytest.mark.parametrize(
    "gocare_env, legacy_env, expected",
    [
        (None, None, "dev"),
        ("prod", None, "prod"),
        ("production", None, "prod"),
        (None, "dev", "dev"),
        (None, "production", "prod"),
        ("dev", "production", "dev"),
        ("staging", None, "staging"),      # explicit staging environment (2026-12-05); was silently "dev"
        (None, "staging", "staging"),
    ],
)
def test_app_env(fresh_env, gocare_env, legacy_env, expected):
    if gocare_env:
        fresh_env.setenv("GOCARE_ENV", gocare_env)
    if legacy_env:
        fresh_env.setenv("ENV", legacy_env)
    assert env.app_env() == expected


def test_log_dir_is_inside_project():
    logger = importlib.import_module("ai_service.src.agentic.logger")
    assert logger.LOG_DIR_PATH == env.PROJECT_ROOT / "log"


@pytest.mark.parametrize("gocare_env, legacy_env", [("stage", None), ("Prodution", None), (None, "prd"), (" ", None)])
def test_unknown_environment_is_an_error_not_development(fresh_env, gocare_env, legacy_env):
    """Fail closed (2026-12-05): a misspelt name never silently becomes development."""
    if gocare_env:
        fresh_env.setenv("GOCARE_ENV", gocare_env)
    if legacy_env:
        fresh_env.setenv("ENV", legacy_env)
    with pytest.raises(env.UnknownEnvironmentError):
        env.app_env()


def test_production_is_never_inferred_from_an_api_key(fresh_env):
    fresh_env.setenv("GOOGLE_API_KEY", "x")
    fresh_env.setenv("GROQ_API_KEY", "x")
    assert env.app_env() == "dev" and not env.is_production() and not env.is_staging()
