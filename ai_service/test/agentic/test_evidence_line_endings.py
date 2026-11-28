# ai_service/test/agentic/test_evidence_line_endings.py
"""Frozen evidence keeps the exact bytes it was hashed with, on every platform (CI 2026-11-28).

The SHA-256 pins in test_agent_eval_v2*.py, test_rag_method_eval_v2.py and
test_data_provenance_v1.py were taken over CRLF files on Windows. Git stores them
LF-normalised (`* text=auto`), so a Linux checkout produced LF bytes and every pin
failed in CI. `.gitattributes` declares these files `eol=crlf`, so each checkout writes
the hashed bytes again. These tests fail with a clear message if that declaration is
removed or a checkout ignores it; they never change a pinned hash.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CRLF, LF = b"\r\n", b"\n"

# Exactly the pinned files whose recorded hash is the hash of their CRLF bytes.
CRLF_EVIDENCE = (
    "ai_service/evaluation/agent_eval/agent_scenarios_v1_1.json",
    "ai_service/evaluation/agent_eval/agent_scenarios_v2.json",
    "ai_service/evaluation/agent_eval/run_agent_eval_v2.py",
    "ai_service/evaluation/agent_eval/results/agent_eval_v2_2026-11-23_offline.json",
    "ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json",
    "ai_service/evaluation/rag_v1_2/rag_eval_dataset_v1_2.json",
    "ai_service/evaluation/data_provenance_v1/normalised_hospital_beds_2024.json",
)


def _attributes():
    lines = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    return {tuple(line.split()) for line in lines if line.strip() and not line.lstrip().startswith("#")}


@pytest.mark.parametrize("path", CRLF_EVIDENCE)
def test_frozen_evidence_is_declared_crlf(path):
    assert (path, "eol=crlf") in _attributes(), f"{path} must be declared 'eol=crlf' in .gitattributes"


@pytest.mark.parametrize("path", CRLF_EVIDENCE)
def test_frozen_evidence_is_checked_out_with_its_hashed_line_endings(path):
    data = (ROOT / path).read_bytes()
    assert CRLF in data, f"{path} was checked out with LF line endings; its pinned SHA-256 is over CRLF bytes"
    assert data.replace(CRLF, b"").count(LF) == 0, f"{path} mixes LF and CRLF line endings"
