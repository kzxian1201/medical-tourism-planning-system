# ai_service/evaluation/final_data_governance_closure_2026_12/cross_encoder/run_ablation_with_ce.py
"""Run the frozen 2026-12-04 RAG ablation (unchanged, hash-pinned) with the cross-encoder pair scores.

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
        ai_service.evaluation.final_data_governance_closure_2026_12.cross_encoder.run_ablation_with_ce

Why a wrapper: KW_R0 measures the production keyword tool on the final_eval_v1 corpus (EVALUATION_ONLY; CC BY 4.0 /
CC BY-SA 4.0 open-licence documents). Since the record-level runtime gate (data_governance 2.0, 2026-12-04), that tool
withholds every record that lacks runtime rights provenance, so it would score 0 because of the gate, not because of
its matching rule. The gate is a runtime data-governance control, not part of the retrieval method under test; it is
neutralised here, for this offline process only, exactly as in conftest.kb_rights_gate_neutral. KPJ, Gleneagles and
doctor rules stay active (no corpus chunk is affected by them). The runner itself is not modified.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation import run_ablation
from ai_service.src.agentic.policies import data_governance as dg

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RUNNER_SHA256 = "47078461e6eb9dd275e8b0740691bb41959fac872534c8e228d984348e8e936a"   # previous MANIFEST.sha256


def main() -> int:
    assert hashlib.sha256(Path(run_ablation.__file__).read_bytes()).hexdigest() == RUNNER_SHA256, "runner changed"
    dg.runtime_eligibility_reason = lambda provenance: None
    dg.REGISTER_EXCLUSIONS = {k: v for k, v in dg.REGISTER_EXCLUSIONS.items() if v != dg.RIGHTS_NOT_ESTABLISHED}
    return run_ablation.main(["--date", "2026-12-04-ce", "--rerank-scores", str(RESULTS / "ce_scores.json"),
                              "--out", str(RESULTS)])


if __name__ == "__main__":
    sys.exit(main())
