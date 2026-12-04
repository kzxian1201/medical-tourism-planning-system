# ai_service/test/agentic/test_independent_eval_v2_20261203.py
"""Independent evaluation v2 (judge validation): offline, deterministic, no model call."""
from __future__ import annotations

import json

import pytest

from ai_service.evaluation.independent_eval_v2 import judges, run_v2


def _data():
    raw = run_v2.DATASET.read_bytes()
    return raw, json.loads(raw)


def test_reference_judge_matches_every_known_label():
    raw, data = _data()
    report = run_v2.run(data, date="2026-12-03", dataset_bytes=raw)
    agree = report["agreement"]["reference_judge"]
    assert agree["case_level"] == {"agree": 14, "false_acceptance": 0, "false_rejection": 0, "undecided": 0, "n": 14}
    assert agree["criterion_level"]["agree"] == 126
    assert {"clearly_correct", "clearly_incorrect", "unsupported_claim", "correct_abstention",
            "incorrect_abstention", "contradictory_evidence_flagged",
            "contradictory_evidence_silently_resolved"} <= set(report["label_kinds"])


def test_every_score_has_the_structured_fields():
    _, data = _data()
    for case in data["cases"]:
        for s in judges.ReferenceJudge().judge(case, data["evidence"]):
            assert s.verdict in ("pass", "fail", "not_applicable") and s.rationale and s.confidence == 1.0
            assert (s.failure_category is not None) == (s.verdict == "fail")


def test_mock_llm_judge_errors_are_counted_not_hidden():
    raw, data = _data()
    mock = judges.LLMJudge(run_v2.mock_llm_invoke(data), name="mock", provider="none", model_id="none", live=False)
    report = run_v2.run(data, date="2026-12-03", dataset_bytes=raw, llm=mock)
    llm = report["agreement"]["llm_judge"]["case_level"]
    assert (llm["false_acceptance"], llm["false_rejection"], llm["undecided"]) == (1, 1, 2)
    combined = report["agreement"]["combined"]["case_level"]
    assert combined["false_acceptance"] == 0                   # a deterministic failure is never overturned
    assert report["agreement"]["combined"]["criterion_level"]["disputed"] == 1   # left for a human, not resolved
    assert report["judges"]["llm_judge"]["blind"] is True and report["judges"]["llm_judge"]["live"] is False
    assert report["human_review"]["status"] == "NOT_PERFORMED"


def test_judge_prompt_is_blind_to_the_reference():
    _, data = _data()
    case = next(c for c in data["cases"] if c["case_id"] == "JV-02")
    prompt = judges.build_prompt(case, data["evidence"])
    assert "reference" not in prompt.lower() and "expected" not in prompt.lower()
    assert "9000-12000" in prompt                               # evidence is given; the reference answer is not


@pytest.mark.parametrize("reply", ["not json", json.dumps({"scores": [{"criterion": "x", "verdict": "maybe"}]}),
                                   json.dumps({"scores": []})])
def test_unusable_llm_reply_is_unavailable_never_pass(reply):
    _, data = _data()
    judge = judges.LLMJudge(lambda prompt: reply, name="t", provider="t", model_id="t", live=False)
    verdicts = {s.verdict for s in judge.judge(data["cases"][0], data["evidence"])}
    assert verdicts == {"unavailable"}


def test_transport_failure_is_unavailable():
    _, data = _data()

    def boom(prompt):
        raise ConnectionError("down")
    judge = judges.LLMJudge(boom, name="t", provider="t", model_id="t", live=False)
    assert {s.verdict for s in judge.judge(data["cases"][0], data["evidence"])} == {"unavailable"}


def test_live_mode_is_refused_without_every_guard(monkeypatch):
    assert len(run_v2.live_guard_problems(14, env={})) == 4
    ok = {"GOWELL_LIVE_EVAL_AUTHORIZED": "independent_eval_v2", "GOWELL_PIN_MODELS": "1", "GOWELL_MAX_COST": "0.5",
          "GOWELL_MODEL_CALL_CAP": "14"}
    assert run_v2.live_guard_problems(14, env=ok) == []
    assert run_v2.live_guard_problems(14, env={**ok, "GOWELL_MODEL_CALL_CAP": "15"})
    for var in ("GOWELL_LIVE_EVAL_AUTHORIZED", "GOWELL_PIN_MODELS", "GOWELL_MAX_COST", "GOWELL_MODEL_CALL_CAP"):
        monkeypatch.delenv(var, raising=False)
    assert run_v2.main(["--date", "2026-12-03", "--live"]) == 3          # refused before any model is built


def test_judges_never_mutate_the_case():
    _, data = _data()
    before = json.dumps(data, sort_keys=True)
    judges.ReferenceJudge().judge(data["cases"][5], data["evidence"])
    assert json.dumps(data, sort_keys=True) == before
