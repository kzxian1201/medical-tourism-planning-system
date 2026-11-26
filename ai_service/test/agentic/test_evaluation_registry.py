# ai_service/test/agentic/test_evaluation_registry.py
"""Evaluation Registry v1 stays consistent with the real tests and datasets.

Every reference in ai_service/evaluation/registry_v1.json must point to an
existing file, and a `file::function` reference to a test function defined in
that file. This keeps the registry from citing evidence that does not exist.
It does not run the referenced tests.
"""
import ast
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = ROOT / "ai_service" / "evaluation" / "registry_v1.json"
KB_CASES = ROOT / "ai_service" / "evaluation" / "kb_lookup_cases.json"

CATEGORIES = {
    "deterministic_business_correctness", "agent_workflow_correctness", "knowledge_base_lookup_quality",
    "groundedness_and_provenance", "reliability_and_failure_handling", "security_and_permissions",
    "performance_and_cost",
}
MODES = {"deterministic", "scripted", "mocked", "live_model"}
STATUSES = {"PASS", "PASS_OWNER_REPORTED", "KNOWN_GAP", "BLOCKED"}
FIELDS = {"id", "category", "execution_mode", "scenario", "expected", "forbidden", "refs", "status", "limitations"}

registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
cases = registry["cases"]


def _functions(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_case_ids_are_unique_and_every_category_is_covered():
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    assert {c["category"] for c in cases} == CATEGORIES


@pytest.mark.parametrize("case", cases, ids=[c["id"] for c in cases])
def test_case_shape(case):
    assert FIELDS <= set(case), FIELDS - set(case)
    assert case["category"] in CATEGORIES
    assert case["execution_mode"] in MODES
    assert case["status"] in STATUSES
    assert case["expected"].strip() and case["forbidden"].strip()
    # A pass must cite evidence; only a gap or a blocked case may have none.
    if case["status"].startswith("PASS"):
        assert case["refs"], "a passing case needs at least one reference"


@pytest.mark.parametrize("case", cases, ids=[c["id"] for c in cases])
def test_every_reference_exists(case):
    for ref in case["refs"]:
        file_part, _, function = ref.partition("::")
        path = ROOT / file_part
        assert path.is_file(), f"{case['id']}: {file_part} does not exist"
        if function:
            assert function in _functions(path), f"{case['id']}: {function} is not defined in {file_part}"


def test_no_live_model_result_is_claimed():
    # E-1 has not been run: a live-model case can only be blocked or a gap.
    for case in cases:
        if case["execution_mode"] == "live_model":
            assert case["status"] in {"BLOCKED", "KNOWN_GAP"}, case["id"]


def test_kb_dataset_is_well_formed():
    spec = json.loads(KB_CASES.read_text(encoding="utf-8"))
    ids = [c["id"] for c in spec["cases"]]
    assert len(ids) == len(set(ids))
    for c in spec["cases"]:
        assert c["type"] in spec["case_types"], c["id"]
        if c["type"] == "ambiguous":
            assert len(c["acceptable"]) > 1, c["id"]
        elif c["type"] == "not_in_kb":
            assert "expected" not in c and "acceptable" not in c, c["id"]
        else:
            assert c["expected"], c["id"]
