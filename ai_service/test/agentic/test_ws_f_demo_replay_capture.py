# ai_service/test/agentic/test_ws_f_demo_replay_capture.py
"""Demo replay capture: the real API, offline demo mode, recorded for the browser walkthrough.

Each scenario drives the real FastAPI app (graph, pauses, gates, resume) with
the scripted models, network blocked and no real model path, exactly like
test_ws_f_e2e_acceptance.py. Every step records what was sent, the closing SSE
event the frontend would receive, and the decision trace of that run.

Without GOWELL_DEMO_REPLAY_OUT this only checks that capture works. With it, the
recording is written there as JSON and frontend/scripts/build_demo_replay.mjs
renders it with the real frontend components. A replay is a recorded offline
demo-mode run: not live interaction, not a real model, not medical validation.
"""
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo.scripted_agents import invocations

from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, assert_isolated, demo_env, guards, new_session, no_network, real_model_paths, send, choose,
)
from test_ws_f_e2e_acceptance import demo_registry, load_reports, production_registry, reports  # noqa: F401


class Recorder:
    def __init__(self, client, folder: Path, title: str, summary: str, evidence: str):
        self.client, self.folder = client, folder
        self.session = new_session()
        self.data = {"title": title, "summary": summary, "evidence": evidence, "steps": []}
        self._seen = len(load_reports(folder))           # reports of earlier scenarios in this folder

    def _step(self, label: str, request: dict, events: list):
        before = self._seen
        found = load_reports(self.folder)
        new = found[before:]
        self._seen = len(found)
        self.data["steps"].append({
            "label": label, "request": request, "event": events[-1],
            "run": ({"outcome": new[-1].get("outcome"), "duration_ms": new[-1].get("duration_ms"),
                     "decisions": new[-1].get("decisions")} if new else None),
            "model_calls_so_far": dict(invocations),
        })
        return events[-1]

    def say(self, label, text, profile=None):
        return self._step(label, {"user_input": text}, send(self.client, self.session, text, profile))

    def pick(self, label, card_id, profile=None):
        return self._step(label, {"select": card_id}, choose(self.client, self.session, card_id, profile))


def _scenarios(api, folder):
    out = []
    with TestClient(api) as client:
        r = Recorder(client, folder, "1 · Normal journey (synthetic demo evidence)",
                     "Request → intent check → medical options (budget-gated) → user picks a plan → travel "
                     "options → recovery check + travel verifier → user picks a hotel → logistics → user picks "
                     "→ final plan.",
                     "Recovery passes only on the demo's SYNTHETIC evidence (labelled in the plan). The budget "
                     "stays incomplete because the return flight is never priced (D-14).")
        r.say("User request", scenario.DEMO_REQUEST)
        r.pick("User picks medical plan", "demo-med-1")
        r.pick("User picks hotel", "demo-htl-1")
        r.pick("User picks logistics", "demo-diet-1")
        out.append(r.data)
    return out


def _strict(api, folder):
    with TestClient(api) as client:
        r = Recorder(client, folder, "2 · Live-mode rule: no reviewed recovery evidence",
                     "Same request with the shipped (production) evidence registry, which approves nothing.",
                     "Recovery is INCOMPLETE; the planner's own 14-day estimate is not used; the travel verifier "
                     "is not called; approving a flight anyway is refused.")
        r.say("User request", scenario.DEMO_REQUEST)
        r.pick("User picks medical plan", "demo-med-1")
        r.pick("User tries to approve a flight anyway", "demo-fl-1")
        return r.data


def _failures(api, folder):
    out = []
    with TestClient(api) as client:
        profile = scenario.demo_profile(estimatedBudget={"amount": 5000, "currency": "USD"})
        r = Recorder(client, folder, "3 · Over budget → human approval → resume",
                     "Budget 5,000 USD; plan 1 costs ~10,000 USD (more than 20% over).",
                     "Choosing it stops for review (no travel planning). Choosing it again is the explicit "
                     "approval, recorded on the review, and the run resumes.")
        r.say("User request", scenario.DEMO_REQUEST, profile)
        r.pick("User picks the over-budget plan", "demo-med-1", profile)
        r.pick("User confirms that plan (approval)", "demo-med-1", profile)
        out.append(r.data)

        profile = scenario.demo_profile(estimatedBudget={"amount": 50000, "currency": "MYR"})
        r = Recorder(client, folder, "4 · Budget in another currency",
                     "Budget in MYR, plan 1 priced in USD.",
                     "Nothing is converted or compared; the plan carries its own note and choosing it is refused.")
        r.say("User request", scenario.DEMO_REQUEST, profile)
        r.pick("User picks the USD-priced plan", "demo-med-1", profile)
        out.append(r.data)

        r = Recorder(client, folder, "5 · Unrecognised request",
                     "A message and profile that name no treatment.",
                     "The intent check asks the user what to plan; no model is called.")
        r.say("User message", "asdf qwerty zzz", scenario.demo_profile(medicalPurpose=None))
        out.append(r.data)

        r = Recorder(client, folder, "6 · Free text at a pause",
                     "The user types instead of choosing a card.",
                     "Nothing resumes and nothing is approved; the same choice is still waiting.")
        r.say("User request", scenario.DEMO_REQUEST)
        r.say("User types 'yes go ahead'", "yes go ahead")
        out.append(r.data)
    return out


def _write(name, data):
    target = os.environ.get("GOWELL_DEMO_REPLAY_OUT")
    if target:
        Path(target).mkdir(parents=True, exist_ok=True)
        (Path(target) / name).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def test_capture_normal_journey(api, guards, reports, demo_registry):
    data = _scenarios(api, reports)
    assert data[0]["steps"][-1]["event"]["data"]["status"] == "plan_finalized"
    assert data[0]["steps"][-1]["run"]["decisions"]["recovery"]["evidence_synthetic"] is True
    _write("01_normal.json", data)
    assert_isolated(guards)


def test_capture_strict_recovery(api, guards, reports, production_registry):
    data = _strict(api, reports)
    assert data["steps"][1]["event"]["data"].get("recovery_stop") == "incomplete"
    assert data["steps"][2]["event"]["type"] == "error"
    _write("02_strict.json", [data])
    assert_isolated(guards)


def test_capture_failure_and_hitl_scenarios(api, guards, reports, demo_registry):
    data = _failures(api, reports)
    assert data[0]["steps"][2]["event"]["data"]["planning_type"] == "travel_arrangements"
    assert data[1]["steps"][1]["event"]["type"] == "error"
    assert data[2]["steps"][0]["run"]["decisions"]["workflow"]["last_error_code"] == "intent_unrecognised"
    _write("03_failures.json", data)
    assert_isolated(guards)
