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
from pathlib import Path

import pytest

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
