# ai_service/test/conftest.py
"""Collection rules for the backend tests.

The default entry (pytest.ini) is ai_service/test/agentic, the suite CI runs.

- legacy_v0/ tests the code removed in 4ee826c and 52cac0f, so most of it no
  longer imports. It is kept as an archive and collected only with
  GOCARE_LEGACY_TESTS=1.
- test_rag_retrieval.py and test_pipeline.py are evaluation scripts with no
  test functions (run them with python). They are never collected.
- Test files outside packages are imported by file name, so two test files
  with the same name cannot both load. Pytest reports that as an "import file
  mismatch", or says nothing when one of them is inside a package. The guard
  below reports both paths instead.
"""
import os
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Test database isolation (DB-INC-2)
# ---------------------------------------------------------------------------
# Layer 1. Ordinary tests never inherit the developer's .env database. This runs
# when pytest loads this conftest, which is before any test module imports the
# package: the package loads .env with override=False, so a key that is already
# set (even to "") is never replaced. Subprocesses inherit the empty value.
# PostgreSQL integration tests opt in with GOCARE_TEST_POSTGRES_URI and set
# POSTGRES_URI to that value themselves (test_r2b_persistence_and_api.postgres_env).
TEST_POSTGRES_ENV = "GOCARE_TEST_POSTGRES_URI"
_PACKAGE_LOADED_BEFORE_ISOLATION = "ai_service.src.agentic" in sys.modules
os.environ["POSTGRES_URI"] = ""


class UnisolatedDatabaseAccess(RuntimeError):
    """A test tried to use a PostgreSQL checkpointer without GOCARE_TEST_POSTGRES_URI opt-in."""


_GUARD_MARKER = "__gocare_test_db_guard__"


def _install_db_guard():
    """Layer 2. Wrap GraphServer.initialize, the only app path to a PostgreSQL checkpointer.

    The check runs before the original method, outside its development fallback
    (which catches Exception and quietly falls back to memory), so a refused
    URI fails the test instead of being hidden. The URI is never in the message.
    """
    from ai_service.src.agentic.graph.server import GraphServer

    original = GraphServer.initialize
    if getattr(original, _GUARD_MARKER, None):
        return

    async def guarded_initialize(self):
        uri = self.config.storage.postgres_uri
        opt_in = os.environ.get(TEST_POSTGRES_ENV, "")
        if uri and not (opt_in and uri == opt_in):
            raise UnisolatedDatabaseAccess(
                "A test tried to use a PostgreSQL checkpointer without "
                f"{TEST_POSTGRES_ENV} opt-in; ordinary tests use in-memory checkpoints.")
        return await original(self)

    guarded_initialize.__wrapped__ = original
    setattr(guarded_initialize, _GUARD_MARKER, {
        "error": UnisolatedDatabaseAccess,
        "opt_in_env": TEST_POSTGRES_ENV,
        "package_loaded_before_isolation": _PACKAGE_LOADED_BEFORE_ISOLATION,
    })
    GraphServer.initialize = guarded_initialize


def pytest_configure(config):
    _install_db_guard()


def pytest_unconfigure(config):
    from ai_service.src.agentic.graph.server import GraphServer

    current = GraphServer.initialize
    # Restore only if what is installed is still this conftest's wrapper.
    if getattr(current, _GUARD_MARKER, None) and hasattr(current, "__wrapped__"):
        GraphServer.initialize = current.__wrapped__


LEGACY_ENV = "GOCARE_LEGACY_TESTS"
TEST_DIR = Path(__file__).resolve().parent
EVALUATION_SCRIPTS = ("test_rag_retrieval.py", "test_pipeline.py")


def _legacy_enabled():
    return os.environ.get(LEGACY_ENV) == "1"


# Directory runs skip these quietly. A path named on the command line is never
# ignored by pytest, so pytest_pycollect_makemodule below skips it with a reason.
collect_ignore = list(EVALUATION_SCRIPTS)
if not _legacy_enabled():
    collect_ignore.append("legacy_v0")


def _exclusion_reason(path):
    path = Path(path).resolve()
    if path.parent == TEST_DIR and path.name in EVALUATION_SCRIPTS:
        return f"{path.name} is an evaluation script, not a test; run it with python"
    if not _legacy_enabled() and (TEST_DIR / "legacy_v0") in path.parents:
        return f"legacy_v0 tests are archived; set {LEGACY_ENV}=1 to collect them"
    return None


def pytest_report_header(config):
    if not _legacy_enabled():
        return f"ai_service/test/legacy_v0 is not collected (set {LEGACY_ENV}=1 to include it)"
    return None


_SEEN_TEST_FILES = pytest.StashKey[dict]()


def _shown(path, config):
    try:
        return Path(path).relative_to(config.rootpath).as_posix()
    except ValueError:
        return Path(path).as_posix()


class DuplicateTestFile(pytest.File):
    """Stands in for a test file whose name is already taken; collecting it fails."""

    def __init__(self, *, first, **kwargs):
        super().__init__(**kwargs)
        self.first = first

    def collect(self):
        raise self.CollectError(
            f"Duplicate test file name {self.path.name!r}: {_shown(self.path, self.config)} "
            f"and {_shown(self.first, self.config)}. Test files are imported by file name, "
            f"so only one of them can load; rename one of them."
        )


class ExcludedTestFile(pytest.File):
    """Stands in for an excluded file named on the command line; it is not imported."""

    def __init__(self, *, reason, **kwargs):
        super().__init__(**kwargs)
        self.reason = reason

    def collect(self):
        pytest.skip(self.reason)


def pytest_pycollect_makemodule(module_path, parent):
    reason = _exclusion_reason(module_path)
    if reason:
        return ExcludedTestFile.from_parent(parent, path=module_path, reason=reason)
    seen = parent.config.stash.setdefault(_SEEN_TEST_FILES, {})
    first = seen.setdefault(module_path.name, module_path)
    if first != module_path:
        return DuplicateTestFile.from_parent(parent, path=module_path, first=first)
    return None
