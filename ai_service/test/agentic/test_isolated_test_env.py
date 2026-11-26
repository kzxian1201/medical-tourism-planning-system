# ai_service/test/agentic/test_isolated_test_env.py
"""WS-10 (2026-11-25): isolated testing mode never parses the production credential.

Only FAKE env files in temporary folders are used. The real project .env is never
opened by these tests (the subprocess is pointed at a fake file, and its working
directory is a temporary folder). No assertion compares or prints a real value.
"""
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai_service.src.agentic import env as agentic_env

ROOT = Path(__file__).resolve().parents[3]
FAKE_TEST = "fake-isolated-test-key-AAAAAAAAAAAA"
FAKE_PROD = "fake-isolated-prod-key-BBBBBBBBBBBB"
FAKE_ENV = (f"# comment\nGOOGLE_API_KEY={FAKE_PROD}\nGEMINI_API_KEY=fake-gemini-CCCC\nOTHER_SETTING=value\n"
            f"GOWELL_TEST_GOOGLE_API_KEY_OLD=not-this-one\nexport GOWELL_TEST_GOOGLE_API_KEY=\"{FAKE_TEST}\"\n")


def test_I1_the_loader_takes_only_the_testing_credential(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(FAKE_ENV, encoding="utf-8")
    monkeypatch.delenv(agentic_env.TEST_CREDENTIAL_ENV, raising=False)
    before = dict(os.environ)
    agentic_env._load_test_credential_only(path)
    added = {k for k in os.environ if k not in before}
    assert added == {agentic_env.TEST_CREDENTIAL_ENV}
    assert os.environ[agentic_env.TEST_CREDENTIAL_ENV] == FAKE_TEST          # quotes and "export" handled
    assert all(os.environ.get(k) == v for k, v in before.items())            # nothing else changed
    assert FAKE_PROD not in os.environ.values()


def test_I2_a_missing_file_sets_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv(agentic_env.TEST_CREDENTIAL_ENV, raising=False)
    agentic_env._load_test_credential_only(tmp_path / "absent.env")
    assert agentic_env.TEST_CREDENTIAL_ENV not in os.environ


PROBE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import ai_service.src.agentic as pkg                       # runs the environment bootstrap
from ai_service.src.agentic import env
from ai_service.src.agentic.config import AppConfig
cfg = AppConfig.from_env()
print(json.dumps({
    "isolated": env.isolated_mode_active(),
    "dotenv_loaded": env.dotenv_loaded,
    "production_key_in_environment": "GOOGLE_API_KEY" in os.environ,
    "gemini_key_in_environment": "GEMINI_API_KEY" in os.environ,
    "other_setting_in_environment": "OTHER_SETTING" in os.environ,
    "testing_key_is_the_fake": os.environ.get("GOWELL_TEST_GOOGLE_API_KEY") == sys.argv[2],
    "config_key_empty": cfg.api.google_api_key == "",
}))
"""


def test_I3_a_fresh_isolated_process_never_parses_the_production_key(tmp_path):
    (tmp_path / ".env").write_text(FAKE_ENV, encoding="utf-8")              # also where pydantic would look
    keep = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE",
                                                                  "HOMEDRIVE", "HOMEPATH", "WINDIR", "COMSPEC"}}
    child_env = {**keep, "GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_ISOLATED_ENV_FILE": str(tmp_path / ".env"),
                 "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, "-c", PROBE, str(ROOT), FAKE_TEST], cwd=tmp_path, env=child_env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, "probe failed"
    result = json.loads(out.stdout.strip().splitlines()[-1])
    assert result == {"isolated": True, "dotenv_loaded": False, "production_key_in_environment": False,
                      "gemini_key_in_environment": False, "other_setting_in_environment": False,
                      "testing_key_is_the_fake": True, "config_key_empty": True}
    assert FAKE_PROD not in out.stdout + out.stderr and FAKE_TEST not in out.stdout + out.stderr


def test_I4_isolated_config_ignores_the_env_file_and_normal_config_still_reads_it(tmp_path, monkeypatch):
    from ai_service.src.agentic.config import AppConfig
    (tmp_path / ".env").write_text(f"GOOGLE_API_KEY={FAKE_PROD}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GOWELL_ISOLATED_TEST_ENV", "1")
    assert AppConfig.from_env().api.google_api_key == ""                     # .env not parsed
    monkeypatch.delenv("GOWELL_ISOLATED_TEST_ENV")
    assert AppConfig.from_env().api.google_api_key == FAKE_PROD              # unchanged production behaviour


def test_I5_the_live_pass_refuses_unless_started_isolated_and_the_command_sets_it():
    import test_live_bounded_v1_harness as runner
    from ai_service.evaluation.live_bounded_v1 import harness
    body = inspect.getsource(runner.test_H3_live_pass)
    assert body.index("isolated_mode_active()") < body.index("_prepare_live_process(")
    assert harness.live_command().startswith("GOWELL_ISOLATED_TEST_ENV=1 ")


def test_I6_isolated_from_env_never_constructs_an_env_file_reading_credentials_object(tmp_path, monkeypatch):
    """Consolidated WS-02 (2026-11-26): I3/I4 only checked the FINAL config. AppConfig.from_env()
    used to call cls() first, whose dataclass default_factory built APIKeysConfig() with
    env_file=".env" - parsing the working-directory .env (production key included) before the
    isolated branch replaced it. Every construction during from_env() is now checked."""
    from ai_service.src.agentic import config as config_module
    (tmp_path / ".env").write_text(f"GOOGLE_API_KEY={FAKE_PROD}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    original = config_module.APIKeysConfig.__init__
    loaded = []

    def spy(self, *args, **kwargs):
        original(self, *args, **kwargs)
        loaded.append(bool(self.google_api_key))

    monkeypatch.setattr(config_module.APIKeysConfig, "__init__", spy)
    monkeypatch.setenv("GOWELL_ISOLATED_TEST_ENV", "1")
    assert config_module.AppConfig.from_env().api.google_api_key == ""
    assert loaded and not any(loaded), "an APIKeysConfig built during isolated from_env() parsed the env file"
    loaded.clear()
    monkeypatch.delenv("GOWELL_ISOLATED_TEST_ENV")
    assert config_module.AppConfig.from_env().api.google_api_key == FAKE_PROD   # production path unchanged
    assert loaded == [True]                                                      # built once, from .env
