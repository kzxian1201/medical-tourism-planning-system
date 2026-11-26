# ai_service/test/agentic/test_p01_legacy_checkpoints.py
"""P0-1 (group D): verdicts and checkpoints written by pre-P0-1 code.

The fixtures in p01_legacy_fixtures/ were produced by the code of commit 045948d
(see generate_p01_legacy_fixtures.py and the "meta" block in each file): the
serializer's exact bytes are stored and decoded here with the current code, as
after an upgrade.

Confirmed rules (project owner, 2026-11-08):
- Old checkpoints must load.
- An old PASS is not a PASS accepted by the new rules: a verdict without
  accepted_decision must be verified again. is_pass_for() is not relaxed for old data.
- Missing new fields must not crash anything.
- Q1 (2026-11-11): free text never triggers re-verification, on old sessions too.
  It returns HOLD with an explanation; select/redo are the supported paths.

Tests of approved behaviour that is not implemented yet are strict xfail (Q7).
"""
import base64
import json
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_service.main import HOLD, HOLD_NOTE, _closing_event, _prepare_stream_input
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import make_serializer, memory_checkpointer
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models.api import NextStepRequest
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict, is_pass_for

from p01_support import field, plain
from test_graph_flow import agents  # noqa: F401  (fixture)

FIXTURES = Path(__file__).parent / "p01_legacy_fixtures"
BASELINE_COMMIT = "045948d58f3f1e7f8ed00691c3f33bd38402a20e"
BASELINE_AI_SERVICE_TREE = "5389b3a931f7c85139fd061190df6a077e9421fa"


def _load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


VERDICTS = _load("legacy_verdicts.json")
CHECKPOINTS = _load("legacy_checkpoints.json")


def decode(value):
    if isinstance(value, dict):
        if "__bytes__" in value:
            return base64.b64decode(value["__bytes__"])
        if "__tuple__" in value:
            return tuple(decode(v) for v in value["__tuple__"])
        if "__dict__" in value:
            return {decode(k): decode(v) for k, v in value["__dict__"]}
    if isinstance(value, list):
        return [decode(v) for v in value]
    return value


def legacy_verdict(name):
    item = VERDICTS["verdicts"][name]
    return make_serializer().loads_typed((item["type"], base64.b64decode(item["data_b64"])))


def legacy_saver():
    """An in-memory checkpointer holding exactly the bytes the old code wrote."""
    saver = memory_checkpointer()
    raw = decode(CHECKPOINTS["saver"])
    for thread, namespaces in raw["storage"].items():
        for ns, checkpoints in namespaces.items():
            saver.storage[thread][ns].update(checkpoints)
    for key, writes in raw["writes"].items():
        saver.writes[key].update(writes)
    saver.blobs.update(raw["blobs"])
    return saver


def thread_config(key):
    return {"configurable": {"thread_id": CHECKPOINTS["threads"][key]["thread_id"], "max_retries": 1}}


def restored_app():
    return graph_module.create_main_graph(AppConfig.from_env(), checkpointer=legacy_saver(), enable_interrupts=True)


async def resume(app, key):
    nodes = []
    async for chunk in app.astream(None, thread_config(key), stream_mode="updates"):
        nodes.extend(node for node in chunk if node != "__interrupt__")
    return nodes, await app.aget_state(thread_config(key))


# ---------------------------------------------------------------------------
# Provenance of the fixtures
# ---------------------------------------------------------------------------

def test_D0_fixtures_come_from_the_pre_p01_baseline():
    for data in (VERDICTS, CHECKPOINTS):
        meta = data["meta"]
        assert meta["baseline_commit"] == BASELINE_COMMIT
        assert meta["baseline_ai_service_tree"] == BASELINE_AI_SERVICE_TREE
        assert meta["langgraph_checkpoint"] == version("langgraph-checkpoint"), \
            "environment: the installed checkpoint library differs from the one that wrote the fixtures"
    assert set(VERDICTS["verdicts"]) == {"pass_with_pair", "revise", "incomplete", "block"}
    assert {k: v["next"] for k, v in CHECKPOINTS["threads"].items()} == {
        "at_logistics": ["logistics_dept"], "at_finalize": ["finalize"], "r7_error": ["finalize"]}


# ---------------------------------------------------------------------------
# Old verdicts
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name,decision", [("pass_with_pair", "pass"), ("revise", "revise"),
                                           ("incomplete", "incomplete"), ("block", "block")])
def test_D1_control_old_verdicts_load_as_verdicts(name, decision):
    verdict = legacy_verdict(name)
    assert isinstance(verdict, VerificationVerdict)
    assert isinstance(verdict.decision, VerificationDecision) and verdict.decision.value == decision
    assert (verdict.verified_flight_id, verdict.verified_accommodation_id) == ("fl-1", "h-1")


@pytest.mark.parametrize("name", ["pass_with_pair", "revise", "incomplete", "block"])
def test_D2_old_verdicts_get_empty_new_fields(name):
    verdict = legacy_verdict(name)
    assert {
        "proposed_decision": plain(field(verdict, "proposed_decision")),
        "accepted_decision": plain(field(verdict, "accepted_decision")),
        "reason_category": plain(field(verdict, "reason_category")),
        "triggered_rules": field(verdict, "triggered_rules"),
    } == {"proposed_decision": None, "accepted_decision": None, "reason_category": None, "triggered_rules": []}


def test_D3_old_pass_is_not_an_accepted_pass():
    verdict = legacy_verdict("pass_with_pair")
    flight, hotel = SimpleNamespace(id="fl-1"), SimpleNamespace(id="h-1")
    assert verdict.decision == VerificationDecision.PASS            # what the old code stored
    assert is_pass_for(verdict, flight, hotel) is False             # not accepted by the new rules


# ---------------------------------------------------------------------------
# Old checkpoints
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["at_logistics", "at_finalize", "r7_error"])
@pytest.mark.asyncio
async def test_D4_control_old_checkpoints_load(agents, key, caplog):
    app = restored_app()
    with caplog.at_level("WARNING"):
        snapshot = await app.aget_state(thread_config(key))
    assert list(snapshot.next) == CHECKPOINTS["threads"][key]["next"]
    assert isinstance(snapshot.values["travel_verification"], VerificationVerdict)
    assert not [r for r in caplog.records if "unregistered" in r.getMessage().lower()
                or "deserializ" in r.getMessage().lower()]


@pytest.mark.asyncio
async def test_D5_old_pass_paused_before_logistics_does_not_run_logistics_on_resume(agents):
    app = restored_app()
    nodes, snapshot = await resume(app, "at_logistics")

    assert agents.logistics.calls == 0, "the old PASS let the logistics agent run"
    assert "close_early" in nodes
    assert snapshot.next == ()
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_REVIEW


@pytest.mark.asyncio
async def test_D6_free_text_on_an_old_pause_before_logistics_holds(agents):
    # Q1: free text is not a choice and never re-verifies, even where the stored PASS is
    # one the new rules do not accept. Passes today (the old PASS still counts, so the
    # API holds); once is_pass_for() is strict it guards against main.py's free-text
    # re-verification branch, which the implementation has to remove.
    app = restored_app()
    server = SimpleNamespace(graph=app)
    config = thread_config("at_logistics")
    before = await app.aget_state(config)
    request = NextStepRequest(user_input="looks good", session_id=config["configurable"]["thread_id"])

    graph_input = await _prepare_stream_input(server, config, request)
    after = await app.aget_state(config)
    closing = await _closing_event(server, config, note=HOLD_NOTE)

    assert graph_input is HOLD, "free text was taken as a choice or as a request to re-verify"
    assert agents.verifier.calls == 0 and agents.logistics.calls == 0
    assert after.next == ("logistics_dept",)                       # still at the same approval step
    assert after.config["configurable"]["checkpoint_id"] == before.config["configurable"]["checkpoint_id"]
    assert closing.data.message == HOLD_NOTE                       # the user is told why nothing ran


@pytest.mark.asyncio
async def test_D7_old_pass_paused_before_finalize_is_not_finalized_on_resume(agents):
    # How the re-check happens at this step (approval path or finalize gate) is not designed yet;
    # what is required is that an old PASS alone never yields a finalized plan.
    app = restored_app()
    _, snapshot = await resume(app, "at_finalize")
    proposal = snapshot.values.get("final_proposal")
    assert proposal is not None
    assert proposal.status != ProposalStatus.PLAN_FINALIZED, "finalized on a PASS the new rules never accepted"


@pytest.mark.asyncio
async def test_D8_control_old_r7_error_session_resumes_without_crashing(agents):
    app = restored_app()
    _, snapshot = await resume(app, "r7_error")
    proposal = snapshot.values.get("final_proposal")
    errors = [e.message for e in snapshot.values["workflow"].errors]

    assert proposal is not None
    assert proposal.status != ProposalStatus.PLAN_FINALIZED
    assert "Logistics planning failed: logistics provider down" in errors
