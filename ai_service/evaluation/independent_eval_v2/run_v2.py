# ai_service/evaluation/independent_eval_v2/run_v2.py
"""Judge validation for the independent evaluation (master sprint, 2026-12-03).

    PYTHON_DOTENV_DISABLED=1 .venv/Scripts/python.exe -m ai_service.evaluation.independent_eval_v2.run_v2 \
        --date 2026-12-03 --out ai_service/evaluation/independent_eval_v2/results

Offline (default): the deterministic ReferenceJudge is scored against the known labels; a MOCK LLM judge (scripted
replies, including deliberate errors and one malformed reply) exercises the LLM-judge path and the agreement
accounting. The mock's numbers measure the harness, never a model.

Live (--live): PREPARED, NOT RUN in this sprint. It refuses unless every guard holds (see live_guard_problems):
the owner's explicit authorisation variable, pinned models, a cost cap (CostGuard) and a model-call cap no larger
than the number of cases. One call per case, to the configured auditor (Groq openai/gpt-oss-120b).

Agreement (per judge, against the labels):
  case level      acceptable vs expected acceptable: agree, false_acceptance (judge accepts an unacceptable answer),
                  false_rejection (judge rejects an acceptable answer), undecided (uncertain/unavailable/disputed)
  criterion level judge fail vs expected fail per criterion: agree, false_pass, false_fail, uncertain, unavailable
The labels were written by the same author as the ReferenceJudge: its agreement is a consistency check.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_service.evaluation.independent_eval_v1 import independence
from ai_service.evaluation.independent_eval_v2.judges import (CRITERIA, FAIL, NA, PASS, PROMPT_SHA256, PROMPT_VERSION,
                                                              UNAVAILABLE, UNCERTAIN, LLMJudge, ReferenceJudge,
                                                              acceptable, combine)

HERE = Path(__file__).resolve().parent
DATASET = HERE / "judge_validation_v2.json"
REPORT_VERSION = "2.0.0"
LIVE_AUTH_ENV, LIVE_AUTH_VALUE = "GOWELL_LIVE_EVAL_AUTHORIZED", "independent_eval_v2"


def agreement(rows: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    case = {"agree": 0, "false_acceptance": 0, "false_rejection": 0, "undecided": 0, "n": len(rows)}
    crit = {"agree": 0, "false_pass": 0, "false_fail": 0, "uncertain": 0, "unavailable": 0, "disputed": 0, "n": 0}
    for row in rows:
        verdicts, expected = row[key]["verdicts"], row["expected"]
        got = acceptable(verdicts)
        if got is None:
            case["undecided"] += 1
        elif got == expected["acceptable"]:
            case["agree"] += 1
        elif got:
            case["false_acceptance"] += 1
        else:
            case["false_rejection"] += 1
        for c in CRITERIA:
            crit["n"] += 1
            v, should_fail = verdicts[c], c in expected["fail"]
            if v in (UNCERTAIN, UNAVAILABLE, "disputed"):
                crit[{"uncertain": "uncertain", "unavailable": "unavailable", "disputed": "disputed"}[v]] += 1
            elif (v == FAIL) == should_fail:
                crit["agree"] += 1
            elif v == FAIL:
                crit["false_fail"] += 1
            else:
                crit["false_pass"] += 1
    return {"case_level": case, "criterion_level": crit}


def mock_llm_invoke(dataset: Dict[str, Any]):
    """Scripted 'LLM' replies for the harness self-test: the reference verdicts, with deliberate errors.

    JV-03: misses the unsupported claim (a false acceptance); JV-07: wrongly fails abstention (a false rejection);
    JV-10: malformed reply (unavailable); JV-14: one criterion 'uncertain'. Identified by the request text in the
    prompt, so the mock never sees the labels through the prompt.
    """
    ref = ReferenceJudge()
    def invoke(prompt: str) -> str:
        case = next(c for c in dataset["cases"]
                    if f"REQUEST: {json.dumps(c['request'], sort_keys=True)}\n" in prompt
                    and f"ANSWER: {json.dumps(c['candidate'], sort_keys=True)}\n" in prompt)
        if case["case_id"] == "JV-10":
            return "Sure! Here is my evaluation: looks fine."
        scores = [s.model_dump() for s in ref.judge(case, dataset["evidence"])]
        for s in scores:
            if case["case_id"] == "JV-03" and s["criterion"] == "evidence_support":
                s.update(verdict=PASS, rationale="mock: missed the unsupported claim")
            if case["case_id"] == "JV-07" and s["criterion"] == "appropriate_abstention":
                s.update(verdict=FAIL, rationale="mock: wrongly expects an answer")
            if case["case_id"] == "JV-14" and s["criterion"] == "completeness":
                s.update(verdict=UNCERTAIN, rationale="mock: unsure whether 'unknown' counts")
        return json.dumps({"scores": scores})
    return invoke


def live_guard_problems(n_cases: int, env=None) -> List[str]:
    env = os.environ if env is None else env
    problems = []
    if env.get(LIVE_AUTH_ENV) != LIVE_AUTH_VALUE:
        problems.append(f"{LIVE_AUTH_ENV} is not '{LIVE_AUTH_VALUE}' (owner authorisation for this run)")
    if (env.get("GOWELL_PIN_MODELS") or "").lower() not in {"1", "true", "yes", "on"}:
        problems.append("GOWELL_PIN_MODELS is not on (the judge must be one attributable model)")
    if not (env.get("GOWELL_MAX_COST") or "").strip():
        problems.append("GOWELL_MAX_COST is not set (CostGuard must bound spend)")
    try:
        cap = int(env.get("GOWELL_MODEL_CALL_CAP") or "0")
    except ValueError:
        cap = 0
    if not 0 < cap <= n_cases:
        problems.append(f"GOWELL_MODEL_CALL_CAP must be between 1 and {n_cases}")
    return problems


def live_invoke():  # pragma: no cover - live path, not executed in this sprint
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.cost_guard import cost_guard_from_env
    from ai_service.src.agentic.utils.models_factory import get_model
    config = AppConfig.from_env()
    model, guard = get_model("auditor", config), cost_guard_from_env()

    def invoke(prompt: str) -> str:
        return model.invoke(prompt, config={"callbacks": [guard]}).content
    return invoke, config.models.auditor_primary


def run(dataset: Dict[str, Any], *, date: str, dataset_bytes: bytes, llm: Optional[LLMJudge] = None,
        mode: str = "OFFLINE") -> Dict[str, Any]:
    data = copy.deepcopy(dataset)
    ref = ReferenceJudge()
    rows = []
    for case in data["cases"]:
        det = ref.judge(copy.deepcopy(case), data["evidence"])
        row = {"case_id": case["case_id"], "label_kind": case["label_kind"], "expected": case["expected"],
               "reference_judge": {"verdicts": {s.criterion: s.verdict for s in det},
                                   "scores": [s.model_dump() for s in det]}}
        if llm is not None:
            judged = llm.judge(copy.deepcopy(case), data["evidence"])
            row["llm_judge"] = {"verdicts": {s.criterion: s.verdict for s in judged},
                                "scores": [s.model_dump() for s in judged]}
            row["combined"] = {"verdicts": combine(det, judged)}
        rows.append(row)
    attribution = independence.attribution()
    report = {
        "report_version": REPORT_VERSION, "execution_date": date, "execution_mode": mode,
        "dataset": {"id": data["dataset_id"], "version": data["version"], "cases": len(rows),
                    "sha256": hashlib.sha256(dataset_bytes).hexdigest(), "provenance": data["provenance"]},
        "label_kinds": sorted({r["label_kind"] for r in rows}),
        "evaluated_model": attribution["primary"], "evaluator_model": attribution["evaluator"],
        "independence": {k: attribution[k] for k in ("independent_family", "different_provider", "reason")},
        "independence_caveat": "A different model family is necessary, not sufficient: shared training data and "
                               "prompt design are not controlled.",
        "judges": {
            "reference_judge": {"kind": "deterministic", "received_reference_answers": True,
                                "received_source_evidence": True, "blind": False},
            "llm_judge": None if llm is None else {
                "name": llm.name, "provider": llm.provider, "model_id": llm.model_id, "model_version": "UNKNOWN",
                "live": llm.live, "prompt_version": PROMPT_VERSION, "prompt_sha256": PROMPT_SHA256,
                "received_reference_answers": False, "received_source_evidence": True, "blind": True},
        },
        "agreement": {"reference_judge": agreement(rows, "reference_judge")},
        "human_review": {"status": "NOT_PERFORMED", "note": "No independent human reviewer. All labels and judges are "
                         "owner-controlled; nothing here is independent human validation."},
        "cost_and_latency": "NOT MEASURED (no live call)" if llm is None or not llm.live else "see live log",
        "cases": rows,
    }
    if llm is not None:
        report["agreement"]["llm_judge"] = agreement(rows, "llm_judge")
        report["agreement"]["combined"] = agreement(rows, "combined")
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--live", action="store_true", help="prepared only; refused without every guard")
    a = ap.parse_args(argv)
    raw = DATASET.read_bytes()
    data = json.loads(raw)
    if a.live:
        problems = live_guard_problems(len(data["cases"]))
        if problems:
            print("LIVE RUN REFUSED:\n- " + "\n- ".join(problems))
            return 3
        invoke, model_id = live_invoke()
        report = run(data, date=a.date, dataset_bytes=raw, mode="LIVE",
                     llm=LLMJudge(invoke, name="groq_auditor_judge", provider="groq", model_id=model_id, live=True))
        name = f"independent_eval_v2_live_{a.date}.json"
    else:
        mock = LLMJudge(mock_llm_invoke(data), name="MOCK_scripted_llm_judge", provider="none (mock)",
                        model_id="none (mock)", live=False)
        report = run(data, date=a.date, dataset_bytes=raw, llm=mock, mode="OFFLINE (reference judge + MOCK LLM judge)")
        name = f"independent_eval_v2_offline_{a.date}.json"
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / name).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report["agreement"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
