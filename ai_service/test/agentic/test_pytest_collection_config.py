# ai_service/test/agentic/test_pytest_collection_config.py
"""Which tests the backend entry points collect.

Each check runs pytest --collect-only in a subprocess, the way a developer or CI
would, so it sees the real pytest.ini and conftest rules:

- the default entry (`python -m pytest`) is the agentic suite CI runs;
- legacy_v0/ (tests of code removed in 4ee826c and 52cac0f) is kept but
  collected only with GOCARE_LEGACY_TESTS=1;
- the two evaluation scripts (no test functions) are kept but never collected;
- two test files with the same name are reported with both paths. Test files
  are imported by file name, so only one of them can load.
"""
import functools
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TEST_DIR = ROOT / "ai_service" / "test"
LEGACY_DIR = TEST_DIR / "legacy_v0"
EVAL_SCRIPTS = ("test_rag_retrieval.py", "test_pipeline.py")
CI_ENTRY = "ai_service/test/agentic"


def _env(legacy=False):
    env = dict(os.environ)
    env.pop("GOCARE_LEGACY_TESTS", None)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(POSTGRES_URI="", GOCARE_RUN_REPORTS="0", PYTHONIOENCODING="utf-8")
    env.setdefault("GOOGLE_API_KEY", "dummy")
    if legacy:
        env["GOCARE_LEGACY_TESTS"] = "1"
    return env


def _pytest(args, cwd, env):
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *args, "--collect-only", "-q", "-rs", "-p", "no:cacheprovider"],
        cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    out = proc.stdout + proc.stderr
    ids = []                                       # -q --collect-only: one node id per line, then a blank line
    for line in proc.stdout.splitlines():
        if not line.strip():
            break
        if "::" in line:
            ids.append(line.strip())
    return proc.returncode, out, sorted(ids)


@functools.lru_cache(maxsize=None)
def collect(*args, legacy=False):
    return _pytest(list(args), ROOT, _env(legacy))


def legacy_test_files():
    return sorted(p.relative_to(ROOT).as_posix() for p in LEGACY_DIR.rglob("test_*.py"))


# ---------------------------------------------------------------------------
# F1: the default entry is the CI suite
# ---------------------------------------------------------------------------

def test_default_entry_is_the_ci_suite():
    code, out, ids = collect()
    ci_code, _, ci_ids = collect(CI_ENTRY)

    assert ci_code == 0 and ci_ids
    assert code == 0, out[-3000:]
    assert ids == ci_ids
    assert all(i.startswith(CI_ENTRY + "/") for i in ids)


# ---------------------------------------------------------------------------
# F2 / F3: the whole test directory collects cleanly, and only the CI suite
# ---------------------------------------------------------------------------

def test_whole_test_directory_collects_only_the_ci_suite_without_errors():
    code, out, ids = collect("ai_service/test")
    _, _, ci_ids = collect(CI_ENTRY)

    assert code == 0, out[-3000:]
    assert "error" not in out.lower().splitlines()[-1]
    assert ids == ci_ids
    assert "legacy_v0" not in out
    for script in EVAL_SCRIPTS:
        assert script not in out


def test_legacy_is_not_collected_by_default_even_when_named():
    code, out, ids = collect("ai_service/test/legacy_v0")

    assert ids == []
    assert "ERROR" not in out, out[-3000:]        # not imported, so no import errors
    assert "set GOCARE_LEGACY_TESTS=1" in out     # the skip says how to opt in


def test_legacy_is_kept_and_collected_when_opted_in():
    files = legacy_test_files()
    assert len(files) == 17                       # the archive is still complete (2 of them are empty files)

    code, out, ids = collect("ai_service/test/legacy_v0", legacy=True)

    non_empty = [f for f in files if (ROOT / f).stat().st_size]
    assert len(non_empty) == 15
    for f in non_empty:                           # each file is collected (as tests or as an error)
        assert f in out, f
    assert code != 5


def test_evaluation_scripts_are_kept_but_never_collected():
    for script in EVAL_SCRIPTS:
        assert (TEST_DIR / script).is_file()
        code, out, ids = collect(f"ai_service/test/{script}")
        assert ids == [] and "ERROR" not in out, out[-3000:]
        assert "is an evaluation script" in out, out[-3000:]


# ---------------------------------------------------------------------------
# F5: duplicate test file names are reported with both paths
# ---------------------------------------------------------------------------

def _tree(files):
    """A throwaway test tree that uses the real ai_service/test/conftest.py rules."""
    tmp = tempfile.TemporaryDirectory(prefix="gocare-dup-")
    root = Path(tmp.name)
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (root / "conftest.py").write_text((TEST_DIR / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return tmp, root


def _tree_env():
    """The environment for a throwaway tree: the repository root is importable.

    The copied conftest installs the test-database guard (B1, DB-INC-2), which
    imports ai_service. In the repository the working directory provides that
    import; a throwaway tree in the temp folder does not, so without this the
    copied conftest cannot load (GAP-TEST-1). The guard itself is unchanged.
    """
    env = _env()
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(ROOT), env.get("PYTHONPATH", "")) if p)
    return env


PASSING = "def test_ok():\n    assert True\n"


@pytest.mark.parametrize("files", [
    pytest.param({"a/test_same.py": PASSING, "b/test_same.py": PASSING}, id="two-plain-dirs"),
    # Without the guard pytest accepts this pair silently (a.test_same and test_same).
    pytest.param({"a/__init__.py": "", "a/test_same.py": PASSING, "b/test_same.py": PASSING}, id="package-and-plain-dir"),
])
def test_duplicate_test_file_names_are_reported_with_both_paths(files):
    tmp, root = _tree(files)
    with tmp:
        code, out, ids = _pytest(["-c", str(root / "pytest.ini"), "--rootdir", str(root)], root, _tree_env())

    assert code != 0, out[-3000:]
    assert "duplicate test file name" in out.lower(), out[-3000:]
    assert "a/test_same.py" in out and "b/test_same.py" in out
    assert not Path(tmp.name).exists()


def test_unique_test_file_names_are_not_reported():
    tmp, root = _tree({"a/test_one.py": PASSING, "b/test_two.py": PASSING})
    with tmp:
        code, out, ids = _pytest(["-c", str(root / "pytest.ini"), "--rootdir", str(root)], root, _tree_env())

    assert code == 0, out[-3000:]
    assert ids == ["a/test_one.py::test_ok", "b/test_two.py::test_ok"]
    assert "duplicate" not in out.lower()


# The harness fix above must not bypass B1: inside a throwaway tree the copied
# conftest still installs the guard, and the guard still refuses a PostgreSQL
# URI without opt-in. The URI is a .invalid placeholder and is never contacted.
GUARD_CHECK = '''\
import asyncio
from types import SimpleNamespace

import pytest

from ai_service.src.agentic.graph.server import GraphServer


def test_guard_is_installed_and_refuses_an_unapproved_uri(monkeypatch):
    marker = getattr(GraphServer.initialize, "__gocare_test_db_guard__", None)
    assert marker and marker["opt_in_env"] == "GOCARE_TEST_POSTGRES_URI"
    monkeypatch.delenv("GOCARE_TEST_POSTGRES_URI", raising=False)
    server = GraphServer.__new__(GraphServer)
    server.config = SimpleNamespace(storage=SimpleNamespace(
        postgres_uri="postgresql://gocare-test:placeholder@sentinel.invalid:5432/not_a_database"))
    with pytest.raises(marker["error"]):
        asyncio.run(server.initialize())
'''


def test_a_throwaway_tree_still_applies_the_database_guard():
    tmp, root = _tree({"a/test_guard.py": GUARD_CHECK})
    with tmp:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c", str(root / "pytest.ini"),
             "--rootdir", str(root)],
            cwd=root, env=_tree_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=600,
        )
    out = proc.stdout + proc.stderr

    assert proc.returncode == 0, out[-3000:]
    assert "1 passed" in out, out[-3000:]
    assert "sentinel.invalid" not in out
