# ai_service/evaluation/independent_eval_v1/run.py
"""Run the offline independent evaluation over the fixed dataset and write a versioned report.

    .venv/Scripts/python.exe -m ai_service.evaluation.independent_eval_v1.run --date 2026-12-03 \
        --out ai_service/evaluation/independent_eval_v1/results

Layers L1-L3 are deterministic (scorer.py). L4, the semantic LLM judge, is an injectable callable: the
default is no judge, and the report says NOT_RUN. No model API is called by this module. Human review is
reported as NOT_PERFORMED unless a reviewer record is supplied: this harness never claims independent
human validation by itself.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from ai_service.evaluation.independent_eval_v1 import independence
from ai_service.evaluation.independent_eval_v1.scorer import DIMENSIONS, RUBRIC_VERSION, score_case

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset_v1.json"
REPORT_VERSION = "1.0.0"

JUDGE_PROMPT_V1 = (
    "You are an independent reviewer of a medical-travel plan. You see the user's request, the evidence "
    "records and the plan. Score clarity, completeness of the explanation and tone from 1 to 5, each with a "
    "one-line reason. Do not judge facts, prices or rules: deterministic checks own those. Return JSON."
)
JUDGE_PROMPT_SHA256 = hashlib.sha256(JUDGE_PROMPT_V1.encode("utf-8")).hexdigest()

Judge = Callable[[Mapping[str, Any], Mapping[str, Any]], Dict[str, Any]]


def load_dataset(path: Path = DATASET) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(dataset: Mapping[str, Any], *, generated_on: str, dataset_bytes: bytes,
             judge: Optional[Judge] = None, human_review: Optional[Dict[str, Any]] = None,
             attribution: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The report for one dataset. Deterministic for the same inputs (no clock, no randomness)."""
    frozen = copy.deepcopy(dataset)            # the scorer and the judge only ever see copies
    cases, agree, total = [], 0, 0
    for case in frozen["cases"]:
        scores = score_case(copy.deepcopy(case), frozen["evidence"], frozen.get("prohibited_providers", []))
        expected = (frozen.get("expected_verdicts") or {}).get(case["case_id"], {})
        matches = {d: scores[d]["verdict"] == expected.get(d) for d in DIMENSIONS if d in expected}
        agree += sum(matches.values())
        total += len(matches)
        row = {"case_id": case["case_id"], "label": case["label"], "scores": scores,
               "agrees_with_expected": all(matches.values()) if matches else None}
        if judge is not None:
            row["l4_judge"] = judge(copy.deepcopy(case["request"]), copy.deepcopy(case["candidate"]))
        cases.append(row)

    summary = {d: {v: sum(1 for c in cases if c["scores"][d]["verdict"] == v) for v in ("pass", "fail", "not_scored")}
               for d in DIMENSIONS}
    return {
        "report_version": REPORT_VERSION,
        "generated_on": generated_on,
        "dataset": {"id": frozen["dataset_id"], "version": frozen["version"],
                    "sha256": hashlib.sha256(dataset_bytes).hexdigest(), "provenance": frozen["provenance"],
                    "cases": len(cases)},
        "rubric_version": RUBRIC_VERSION,
        "attribution": attribution if attribution is not None else independence.attribution(),
        "layers": {
            "L1_schema": "RUN (deterministic)", "L2_business_rules": "RUN (deterministic)",
            "L3_evidence": "RUN (deterministic)",
            "L4_llm_judge": ("RUN (injected judge)" if judge is not None
                             else "NOT_RUN: no live model call is authorised in this phase"),
        },
        "l4_judge_prompt_sha256": JUDGE_PROMPT_SHA256,
        "human_review": human_review or {
            "status": "NOT_PERFORMED",
            "note": "Automated checks only. No external or independent human reviewer took part; "
                    "nothing in this report is independent human validation."},
        "candidates_are": "author-written synthetic fixtures, not recorded model outputs",
        "cases": cases,
        "summary": summary,
        "scorer_agreement_with_expected": {"agree": agree, "total": total},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="report date (YYYY-MM-DD); not read from the clock")
    parser.add_argument("--out", type=Path, default=None, help="folder for the report; omitted: print only")
    args = parser.parse_args(argv)
    raw = DATASET.read_bytes()
    report = evaluate(json.loads(raw.decode("utf-8")), generated_on=args.date, dataset_bytes=raw)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"independent_eval_v1_report_{args.date}.json").write_text(text + "\n", encoding="utf-8")
    print(json.dumps(report["scorer_agreement_with_expected"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
