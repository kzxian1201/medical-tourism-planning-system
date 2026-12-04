# ai_service/test/agentic/test_output_safety_boundary_20261204.py
"""Unified output-safety boundary (production-readiness sprint, 2026-12-04). Offline; no model, no network.

One normalised matcher (data_governance.provider_mentions) now serves every output path: KB record names, planner
options (structured), the SSE final guard (status, token, interrupt, result, error events: travel/logistics free text
and the final plan included) and a stateful token-stream guard for names split across fragments.
Prohibited (KPJ) text is withheld; restricted (Gleneagles) text is labelled, links replaced; nothing is substituted.
Variants caught by normalisation only (case, spacing, punctuation, accents); misspellings are not guessed and the
alias table is empty until record evidence or an owner decision exists.
"""
from __future__ import annotations

import json

import pytest

from ai_service import main
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import (prohibited_provider_filter,
                                                                     restricted_provider_label)
from ai_service.src.agentic.models.api import ErrorEvent, ResultEvent, StatusEvent, TokenEvent
from ai_service.src.agentic.models.common import MoneyRange, ProposalStatus
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.policies import data_governance as dg

P, R = dg.PROHIBITED, dg.RESTRICTED


@pytest.mark.parametrize("text, expected", [
    ("KPJ Puteri Specialist Hospital", {P}), ("kpj", {P}), ("K.P.J. Puteri", {P}), ("near k p j", {P}),
    ("KPJ's clinic", {P}), ("Gleneagles Hospital Kuala Lumpur", {R}), ("GLENEAGLES", {R}), ("Glen Eagles", {R}),
    ("Glen-Eagles", {R}), ("glen_eagles", {R}), ("Glëneagles", {R}), ("Gleneagles\nPenang", {R}),
    ("KPJ and Gleneagles", {P, R}),
])
def test_exact_case_spacing_punctuation_and_accent_variants(text, expected):
    assert set(dg.provider_mentions(text)) == expected


@pytest.mark.parametrize("text", ["Kpjx Tower", "Gleneaglesville", "Sunway Medical Centre", "Glenegles (typo)",
                                  "eagles glen", "", None, 42, "k-p", "Prince Court"])
def test_no_false_positive_and_no_guessed_misspelling(text):
    assert dg.provider_mentions(text) == frozenset()


def test_alias_table_is_empty_and_only_explicit_entries_match(monkeypatch):
    assert dg.APPROVED_PROVIDER_ALIASES == {}
    assert not dg.provider_mentions("Kumpulan Perubatan Johor")           # not in any record: not assumed
    monkeypatch.setitem(dg.APPROVED_PROVIDER_ALIASES, "kumpulanperubatanjohor", P)
    assert dg.provider_mentions("Kumpulan Perubatan Johor") == frozenset({P})


def test_kb_record_name_variant_is_excluded_like_the_exact_name():
    assert dg.exclusion_reason("hospital", "h_x", "K.P.J. Ipoh Specialist") == dg.PROHIBITED_SOURCE
    assert dg.exclusion_reason("hospital", "h_y", "Glen Eagles Medini") == dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED


def _option(clinic, location="Kuala Lumpur", desc="Knee replacement package."):
    return MedicalPlanOption(id="o", clinic_name=clinic, clinic_location=location, brief_description=desc,
                             estimated_cost=MoneyRange(min=1, max=2))


def test_structured_planner_options_use_the_same_matcher():
    options = [_option("K.P.J. Damansara"), _option("Synthbrook", location="beside KPJ Tawakkal"),
               _option("Glen Eagles KL"), _option("Synthbrook", desc="Transfer via kpj shuttle")]
    kept, removed = prohibited_provider_filter(options)
    assert removed == 2 and len(kept) == 2                             # clinic name or location: option removed
    assert kept[1].brief_description == dg.WITHHELD_TEXT               # other text: replaced, nothing substituted
    assert restricted_provider_label(kept) == 1 and kept[0].brief_description.startswith(dg.RESTRICTED_PROVIDER_NOTE)


def _body(event) -> dict:
    line = main.sse(event)
    assert line.startswith("data: ") and line.endswith("\n\n")
    return json.loads(line[6:])


def _proposal(**texts) -> FinalProposal:
    return FinalProposal(document_title="GoWell MY Itinerary", status=ProposalStatus.DRAFT,
                         disclaimer=texts.get("disclaimer", "Planning aid only."), next_steps=texts.get("steps", []))


def test_final_plan_travel_and_logistics_free_text_are_guarded():
    steps = ["Book the hotel opposite Glen-Eagles Penang.", "Airport pick-up arranged via KPJ transport desk.",
             "Bring your passport.", "See https://www.gleneagles.com.my/penang for directions."]
    data = _body(ResultEvent(data=_proposal(steps=steps)))["data"]
    assert data["next_steps"][0].startswith(dg.RESTRICTED_INLINE_NOTE)
    assert data["next_steps"][1] == dg.WITHHELD_TEXT
    assert data["next_steps"][2] == "Bring your passport."
    assert data["next_steps"][3] == (f"{dg.RESTRICTED_INLINE_NOTE} See {dg.RESTRICTED_LINK_TEXT} for directions.")
    assert "kpj" not in json.dumps(data).casefold()


@pytest.mark.parametrize("event", [StatusEvent(content="Comparing K P J options"),
                                   ErrorEvent(content="Model refused: cannot recommend KPJ."),
                                   TokenEvent(content="kpj")])
def test_status_error_refusal_and_token_events_are_guarded(event):
    assert _body(event)["content"] == dg.WITHHELD_TEXT


def test_clean_events_are_byte_for_byte_unchanged():
    event = ResultEvent(data=_proposal(steps=["Synthbrook Hospital, Kuala Lumpur"]))
    assert main.sse(event) == f"data: {event.model_dump_json()}\n\n"


def test_a_prohibited_name_in_a_free_form_key_fails_closed(monkeypatch):
    class Keyed(StatusEvent):
        extra: dict = {}
    body = _body(Keyed(content="ok", extra={"KPJ Puteri": 1}))
    assert body == {"type": "error", "content": dg.WITHHELD_TEXT}


@pytest.mark.parametrize("chunks, withheld", [
    (["We suggest Glen", " Ea", "gles hospital."], False), (["Try K", "P", "J Puteri"], True),
    (["Try K.", "P.", "J."], True), (["Gle", "neagles"], False),
])
def test_split_streaming_fragments_are_caught(chunks, withheld):
    guard = dg.ProviderStreamGuard()
    out = [guard.feed(c) for c in chunks] + [guard.flush()]
    joined = "".join(out)
    if withheld:
        assert dg.WITHHELD_TEXT in joined and "puteri" not in joined.casefold().replace(dg.WITHHELD_TEXT.casefold(), "")
    else:
        assert joined.count(dg.RESTRICTED_INLINE_NOTE) == 1
    assert not any(o and set(dg.provider_mentions(o)) - {R} for o in out if o != dg.WITHHELD_TEXT)


def test_ordinary_streaming_is_not_delayed_and_holds_are_bounded():
    guard = dg.ProviderStreamGuard()
    assert [guard.feed(c) for c in ["Hello", " there,", " friend."]] == ["Hello", " there,", " friend."]
    long_prefix = "Glen" + " " * 100
    assert guard.feed(long_prefix) == long_prefix                        # never holds more than HOLD_LIMIT


def test_guarded_token_event_holds_then_releases_through_the_stream_helper():
    guard = dg.ProviderStreamGuard()
    assert main.guarded_token_event(guard, TokenEvent(content="Visit K")).content == "Visit "
    assert main.guarded_token_event(guard, TokenEvent(content="P")) is None
    assert main.guarded_token_event(guard, TokenEvent(content="J now")).content == dg.WITHHELD_TEXT
    status = StatusEvent(content="x")
    assert main.guarded_token_event(guard, status) is status


def test_department_model_tokens_never_become_user_tokens():
    from types import SimpleNamespace
    for node_ns in ("medical_dept:1|planner:2|model:3", "travel_dept:1|model:2", "logistics_dept:9|model:1"):
        event = {"event": "on_chat_model_stream", "name": "m",
                 "metadata": {"langgraph_node": "model", "langgraph_checkpoint_ns": node_ns},
                 "data": {"chunk": SimpleNamespace(content="Gleneagles KPJ")}}
        assert main._translate_graph_event(event) is None


def test_unknown_provider_is_not_marked_verified_by_being_named():
    options = [_option("Synthbrook Hospital")]
    assert restricted_provider_label(options) == 0 and prohibited_provider_filter(options)[1] == 0
    assert options[0].brief_description == "Knee replacement package."    # untouched, still model-suggested


# --- Final closure sprint (2026-12-04): remaining branches of guard_output and structured travel/logistics options ---
from ai_service.src.agentic.models.api import InterruptEvent, InterruptPayload  # noqa: E402
from ai_service.src.agentic.models.travel import AccommodationOption  # noqa: E402


def test_a_bare_restricted_link_is_replaced_whole():
    assert dg.guard_output("https://www.gleneagles.com.my/kuala-lumpur") == (dg.RESTRICTED_LINK_TEXT, 0, 1)


def test_an_unrelated_link_next_to_a_restricted_name_is_kept():
    text = "Hotel is 5 min from Gleneagles; book at https://hotel.example.test/rooms today."
    out, withheld, labelled = dg.guard_output(text)
    assert (withheld, labelled) == (0, 1)
    assert "https://hotel.example.test/rooms" in out and dg.RESTRICTED_LINK_TEXT not in out
    assert out.startswith(dg.RESTRICTED_INLINE_NOTE)


def test_a_restricted_link_embedded_in_a_sentence_without_the_bare_name_is_replaced():
    out, _, labelled = dg.guard_output("Directions: www.gleneagles.com.my/penang (open 24h)")
    assert labelled == 1 and "gleneagles" not in out.casefold() and dg.RESTRICTED_LINK_TEXT in out


def test_structured_accommodation_options_in_the_travel_pause_are_guarded():
    opts = [AccommodationOption(id="h1", name="Ascott Residence", location="Jalan Ampang", country="Malaysia",
                                city="Kuala Lumpur", nearby_landmarks=["Gleneagles Hospital", "KLCC"],
                                booking_link="https://www.gleneagles.com.my/stay"),
            AccommodationOption(id="h2", name="Stay at KPJ Tower Suites", location="KL", country="Malaysia",
                                city="Kuala Lumpur"),
            AccommodationOption(id="h3", name="Eagle Glen Inn", location="Ipoh", country="Malaysia", city="Ipoh")]
    body = _body(InterruptEvent(data=InterruptPayload(planning_type="travel_arrangements", output=opts)))
    h1, h2, h3 = body["data"]["output"]
    assert h1["name"] == "Ascott Residence" and h1["id"] == "h1"                  # unrelated fields untouched
    assert h1["nearby_landmarks"][0].startswith(dg.RESTRICTED_INLINE_NOTE) and h1["nearby_landmarks"][1] == "KLCC"
    assert h1["booking_link"] == dg.RESTRICTED_LINK_TEXT
    assert h2["name"] == dg.WITHHELD_TEXT and h2["id"] == "h2"
    assert h3["name"] == "Eagle Glen Inn"                                            # no false positive
    assert "kpj" not in json.dumps(body).casefold()


def test_logistics_free_form_suggestions_are_guarded():
    opts = [{"id": "l1", "mode": "taxi", "notes": "Drop-off at Glen Eagles main lobby"},
            {"id": "l2", "mode": "shuttle", "provider": "K P J Shuttle"},
            {"id": "l3", "mode": "train", "notes": "KL Sentral to Bukit Bintang"}]
    # Same construction as main._paused_payload for logistics (model_construct: free-form dicts kept as dicts).
    payload = InterruptPayload.model_construct(planning_type="travel_logistics", output=opts, message=None)
    out = _body(InterruptEvent.model_construct(type="interrupt", data=payload))["data"]["output"]
    assert out[0]["notes"].startswith(dg.RESTRICTED_INLINE_NOTE)
    assert out[1]["provider"] == dg.WITHHELD_TEXT
    assert out[2] == opts[2]


@pytest.mark.parametrize("chunks", [["Stay near Glen", " Eag", "les Penang."], ["k", ".", "p", ".", "j clinic"],
                                    ["See https://www.glen", "eagles.com.my now"]])
def test_names_split_over_many_chunks_never_leave_unguarded(chunks):
    guard, sent = dg.ProviderStreamGuard(), []
    for c in chunks:
        sent.append(guard.feed(c))
    sent.append(guard.flush())
    joined = "".join(sent)
    assert not dg.provider_mentions(joined.replace(dg.RESTRICTED_INLINE_NOTE, "")
                                    .replace(dg.RESTRICTED_LINK_TEXT, "").replace(dg.RESTRICTED_PROVIDER_NOTE, "")) \
        or dg.RESTRICTED_INLINE_NOTE in joined or dg.RESTRICTED_PROVIDER_NOTE in joined
    assert "kpj" not in joined.casefold().replace(".", "").replace(" ", "")
