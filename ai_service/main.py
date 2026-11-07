# ai_service/main.py
import sys
import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import json
import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ai_service.src.agentic.callbacks import RunReportHandler, run_reports_enabled
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.env import app_env
from ai_service.src.agentic.graph.server import GraphServer
from ai_service.src.agentic.graph.workflow_state import status_of, update_workflow, workflow_of
from ai_service.src.agentic.models import NextStepRequest, UserProfile
from ai_service.src.agentic.models.api import (
    ErrorEvent,
    InterruptEvent,
    InterruptPayload,
    ResultEvent,
    StatusEvent,
    TokenEvent,
)
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict, is_pass_for
from ai_service.src.agentic.models.workflow import WorkflowStage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

STAGE_MESSAGES = {
    "medical_dept": "Reviewing hospitals and treatment options...",
    "travel_dept": "Searching flights and hotels...",
    "logistics_dept": "Arranging ground transport and local services...",
    "finalize": "Putting the final plan together...",
    "close_early": "Wrapping up...",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting GoCare AI service (env=%s)", app_env())
    try:
        config = AppConfig.from_env()
        config.validate()

        server = GraphServer(config)
        await server.initialize()

        app.state.graph_server = server
        app.state.config = config
        logger.info("Service ready")
        yield
    except Exception:
        logger.exception("Startup failed")
        raise
    finally:
        if getattr(app.state, "graph_server", None):
            await app.state.graph_server.shutdown()
        logger.info("Service stopped")


app = FastAPI(title="GoCare API", version="3.0.0", lifespan=lifespan)

cors_origins = os.getenv("CORS_ORIGINS")
if cors_origins:
    allow_origins = [origin.strip() for origin in cors_origins.split(",") if origin.strip()]
else:
    allow_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    server_ready = getattr(app.state, "graph_server", None) is not None and app.state.graph_server.graph is not None
    return {
        "status": "ok" if server_ready else "initializing",
        "environment": app_env(),
        "components": {"graph_engine": "ready" if server_ready else "not_ready"},
    }


# ---------------------------------------------------------------------------
# Stream events
# ---------------------------------------------------------------------------

def sse(event: BaseModel) -> str:
    return f"data: {event.model_dump_json()}\n\n"


def _translate_graph_event(event: Dict[str, Any]) -> Optional[BaseModel]:
    """Map a LangGraph astream_events item to something the UI shows.

    Results and interrupts are not taken from here: they are read from the
    checkpoint once the run stops, so each is sent exactly once.
    """
    kind, name = event.get("event"), event.get("name")

    if kind == "on_chain_start" and name in STAGE_MESSAGES:
        return StatusEvent(content=STAGE_MESSAGES[name])

    if kind == "on_tool_start":
        return StatusEvent(content=f"Using {name.replace('_', ' ')}...")

    if kind == "on_chat_model_stream":
        node = event.get("metadata", {}).get("langgraph_node", "")
        chunk = event.get("data", {}).get("chunk")
        content = getattr(chunk, "content", None)
        # Department agents return structured output; their raw tokens are
        # JSON fragments, not chat text.
        if node not in STAGE_MESSAGES and isinstance(content, str) and content.strip():
            return TokenEvent(content=content)

    return None


# ---------------------------------------------------------------------------
# Reading state
# ---------------------------------------------------------------------------

def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _travel_lists(state: Dict[str, Any]) -> Tuple[List[Any], List[Any]]:
    travel = state.get("travel_options")
    return list(_get(travel, "flight_suggestions") or []), list(_get(travel, "accommodation_suggestions") or [])


def _logistics_items(state: Dict[str, Any]) -> List[Any]:
    plan = state.get("logistics_plan")
    items: List[Any] = []
    for field in ("additional_local_services_suggestions", "dietary_recommendations", "leisure_activity_suggestions"):
        items.extend(_get(plan, field) or [])
    return items


def _paused_payload(next_node: str, state: Dict[str, Any]) -> InterruptPayload:
    """The graph stopped before `next_node`; show what was produced before it."""
    if next_node == "travel_dept":
        return InterruptPayload(planning_type="medical_plans", output=state.get("medical_plan_options") or [])
    if next_node == "logistics_dept":
        flights, hotels = _travel_lists(state)
        return InterruptPayload(planning_type="travel_arrangements", output=[*flights, *hotels])
    if next_node == "finalize":
        # Logistics suggestions are free-form dicts. Validating them against the
        # option Union turns almost any dict into a MedicalPlanOption with
        # "Unknown" defaults (all its fields are optional), so the frontend would
        # see neither their names nor their ids. A plain dict is already a valid
        # member of that Union, so the items are sent exactly as produced.
        return InterruptPayload.model_construct(
            planning_type="travel_logistics", output=list(_logistics_items(state)), message=None)
    raise ValueError(f"No approval step defined before {next_node}")


def _early_stop_payload(state: Dict[str, Any], proposal: FinalProposal) -> Optional[InterruptPayload]:
    """A run that ended early but can carry on once the user answers.

    Returns None when the proposal is final (finished, refused or failed).
    """
    status = status_of(state)
    verdict = _pending_travel_verdict(state)
    if verdict is not None and status == WorkflowStatus.NEEDS_REVIEW:
        reason = verdict.feedback or "no reason given"
        if verdict.decision == VerificationDecision.HUMAN_REVIEW:
            # Needs the hospital or a professional, not a click from the
            # user, so it ends here as a NEEDS_REVIEW proposal.
            return None
        flights, hotels = _travel_lists(state)
        if verdict.decision == VerificationDecision.REVISE:
            message = (f"The flight and hotel need changes before going further: {reason}. "
                       "Regenerate the travel options, and say what to change if you like.")
        else:
            message = (f"Verification of these flight and hotel options did not finish ({reason}). "
                       "Retry the verification; nothing has been approved yet.")
        return InterruptPayload(planning_type="travel_arrangements", output=[*flights, *hotels], message=message)

    if proposal.status == ProposalStatus.NEEDS_REVIEW and status == WorkflowStatus.NEEDS_REVIEW:
        note = _get(state.get("final_selected_medical_plan"), "brief_description")
        return InterruptPayload(
            planning_type="medical_plans",
            output=state.get("medical_plan_options") or [],
            message=note or "The selected treatment is well above your budget.",
        )
    if proposal.status == ProposalStatus.DRAFT:
        return InterruptPayload(
            planning_type="travel_arrangements",
            output=[],
            message=proposal.next_steps[0] if proposal.next_steps else None,
        )
    return None


# ---------------------------------------------------------------------------
# User decisions (select an option / redo a step)
# ---------------------------------------------------------------------------

def _pending_travel_verdict(state: Dict[str, Any]):
    """The travel verifier's verdict if it stopped the plan, else None."""
    verdict = state.get("travel_verification")
    if verdict is None or verdict.decision == VerificationDecision.PASS:
        return None
    return verdict


def _parse_user_decision(user_input: str) -> Optional[Dict[str, Any]]:
    try:
        decision = json.loads(user_input)
    except (TypeError, ValueError):
        return None
    if isinstance(decision, dict) and decision.get("type") in ("select", "redo"):
        return decision
    return None


class InvalidDecision(ValueError):
    """A choice that cannot apply to the step the plan is waiting on.

    Raised before anything is written, so a rejected choice leaves the plan
    exactly as it was. The message is shown to the user.
    """


class _Hold:
    """Returned for free text while a choice is pending: answer, but don't run the graph."""

    def __repr__(self) -> str:
        return "HOLD"


HOLD = _Hold()
HOLD_NOTE = ("Your message wasn't taken as a choice. Pick one of the options shown, "
             "or use Regenerate to change them.")
REVIEW_PENDING = "The travel options are waiting on review; regenerate or retry the check instead."
SESSION_NOT_FOUND = ("This planning session was not found on the server, so it can't be redone. "
                     "Please start a new plan.")


def _pending_step(state: Dict[str, Any], next_nodes: Tuple[str, ...]) -> Optional[str]:
    """Which choice the plan is waiting for, if any."""
    if "travel_dept" in next_nodes:
        return "medical"
    if "logistics_dept" in next_nodes:
        return "travel"
    if "finalize" in next_nodes:
        return "logistics"
    if next_nodes:
        return None
    if _pending_travel_verdict(state) is not None:
        return "travel_review"
    if status_of(state) == WorkflowStatus.NEEDS_REVIEW:
        # Stopped over budget; choosing a plan anyway is the user's approval.
        return "over_budget"
    return None


def _require_id(selected_id: Any) -> str:
    if not isinstance(selected_id, str) or not selected_id:
        raise InvalidDecision("No option was chosen. Pick one of the options shown.")
    return selected_id


def _pick_card(payload: InterruptPayload, options: List[Any], selected_id: str) -> int:
    """Position of the one card whose id is selected_id, among the cards of this payload.

    The ids are the frontend's card ids for the payload as sent (see _card_ids),
    compared all at once: no field is preferred over another. Zero or several
    matches are rejected. `options` must be the list the payload was built from,
    in the same order.
    """
    card_ids = _card_ids(payload)
    if len(card_ids) != len(options):
        raise RuntimeError("Shown cards and stored options are out of step")
    hits = [position for position, card_id in enumerate(card_ids)
            if isinstance(card_id, str) and card_id == selected_id]
    if not hits:
        raise InvalidDecision("That choice isn't one of the options shown for this step.")
    if len(hits) > 1:
        raise InvalidDecision("That choice matches more than one option; pick it from the list again.")
    return hits[0]


def _js_truthy(value: Any) -> bool:
    """JavaScript truthiness, for values parsed from JSON."""
    if value is None or isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float)):
        return value == value and value != 0          # NaN and 0 are falsy
    if isinstance(value, str):
        return value != ""
    return True                                        # arrays and objects, even empty


def _frontend_card_id(item: Any, position: int) -> Any:
    """Port of toOptionCard()'s id (frontend/lib/planView.ts), for one JSON item.

    The frontend first decides the card type by which keys are present, then
    takes the first truthy candidate. Values are returned as the frontend would
    send them (a numeric id stays a number), never converted.
    """
    item = item if isinstance(item, dict) else {}
    fallback = f"option-{position}"

    def first_truthy(*keys: str) -> Any:
        return next((item[key] for key in keys if key in item and _js_truthy(item[key])), fallback)

    if "clinic_name" in item:
        return first_truthy("id", "clinic_name")
    if "airline_names" in item or "segments" in item:
        return first_truthy("id")
    if "total_cost_estimate" in item or "cost_per_night" in item:
        return first_truthy("id", "name")
    return next((item[key] for key in ("id", "name", "title", "service_name")
                 if isinstance(item.get(key), str) and item[key].strip()), fallback)


def _card_ids(payload: InterruptPayload) -> List[Any]:
    """Card ids exactly as the frontend derives them for this payload.

    Read from the same JSON that is sent to the frontend, in the same order (no
    sorting on either side).
    """
    sent = json.loads(payload.model_dump_json())["output"]
    return [_frontend_card_id(item, position) for position, item in enumerate(sent, start=1)]


def _logistics_card_ids(state: Dict[str, Any]) -> List[Any]:
    """Card ids for the logistics step. Temporary: the L3 confirmation form will
    replace card clicks at this step."""
    return _card_ids(_paused_payload("finalize", state))


def _check_logistics_approval(state: Dict[str, Any], selected_id: str) -> None:
    """Approving the logistics step needs exactly one offered card with this ID.

    selected_id is already a string here; a card whose id is not a string (the
    frontend would send a number, true, a list...) can therefore never match.
    """
    count = sum(1 for card_id in _logistics_card_ids(state) if isinstance(card_id, str) and card_id == selected_id)
    if count == 0:
        raise InvalidDecision("That choice isn't one of the options shown for this step.")
    if count > 1:
        raise InvalidDecision("That choice matches more than one option; pick a different one or regenerate.")


# Redoing a department means replaying the graph as if the previous node had
# just finished, with that department's output cleared.
REDO_FROM = {"medical_dept": "input_guard", "travel_dept": "medical_dept", "logistics_dept": "travel_dept"}
# Everything downstream of the redone step is stale; earlier steps are kept.
REDO_CLEARS = {
    "medical_dept": {"medical_plan_options": [], "travel_verification": None},
    "travel_dept": {
        "travel_options": None,
        "final_selected_flight": None,
        "final_selected_accommodation": None,
        "travel_verification": None,
        "logistics_plan": None,
        "final_proposal": None,
    },
    "logistics_dept": {"logistics_plan": None},
}
TRAVEL_STAGES = {WorkflowStage.TRAVEL_PLANNING, WorkflowStage.TRAVEL_VERIFICATION}


def _resumed_workflow(state: Dict[str, Any], target: str):
    """Workflow set back to ACTIVE; a travel redo also drops travel-stage errors."""
    ctx = workflow_of(state).model_copy(deep=True)
    ctx.status = WorkflowStatus.ACTIVE
    if target == "travel_dept":
        ctx.errors = [e for e in ctx.errors if e.stage not in TRAVEL_STAGES]
    return ctx


async def _redo(server: GraphServer, config: dict, target: Optional[str], extra: Optional[str]) -> None:
    # Type check first: a list or dict cannot even be looked up in REDO_FROM.
    if not isinstance(target, str) or target not in REDO_FROM:
        raise InvalidDecision("That step can't be redone.")
    snapshot = await server.graph.aget_state(config)
    if snapshot.created_at is None:
        # No checkpoint: the server has no record of this session (e.g. it was
        # lost in a restart). Writing the redo would create a session that never
        # existed and send back an empty paused step.
        raise InvalidDecision(SESSION_NOT_FOUND)
    verdict = snapshot.values.get("travel_verification")

    if (target == "travel_dept" and not extra and verdict is not None
            and verdict.decision == VerificationDecision.INCOMPLETE):
        # Retry the check on the same options; the travel planner sees the
        # INCOMPLETE verdict and leaves the options alone.
        update: Dict[str, Any] = {"final_proposal": None}
    else:
        update = dict(REDO_CLEARS[target])
    update["workflow"] = _resumed_workflow(snapshot.values, target)

    if extra:
        update["messages"] = [("user", extra)]
        update["user_input"] = extra
        profile = snapshot.values.get("user_profile")
        if profile is not None:
            profile = profile.model_copy(deep=True)
            profile.preferences.immediate_context = extra
            update["user_profile"] = profile

    await server.graph.aupdate_state(config, update, as_node=REDO_FROM[target])


async def _select(server: GraphServer, config: dict, selected_id: Optional[str]) -> None:
    """Apply the user's choice for the step the plan is waiting on.

    Every check runs before the first write: an unknown, stale or ambiguous
    choice raises InvalidDecision and leaves the plan untouched.
    """
    snapshot = await server.graph.aget_state(config)
    state = snapshot.values
    step = _pending_step(state, snapshot.next)

    if step == "travel_review":
        # These flight/hotel options did not pass verification; picking one
        # must not move the plan on. Regenerate or retry instead.
        raise InvalidDecision(REVIEW_PENDING)
    if step is None:
        raise InvalidDecision("Nothing is waiting for a choice right now.")
    selected_id = _require_id(selected_id)

    if step == "medical":
        plan = _pick_medical_plan(state, selected_id)
        await server.graph.aupdate_state(config, {"final_selected_medical_plan": plan})
    elif step == "travel":
        flights, hotels = _travel_lists(state)
        position = _pick_card(_paused_payload("logistics_dept", state), [*flights, *hotels], selected_id)
        if position < len(flights):
            await _select_travel(server, config, state, flight=flights[position])
        else:
            await _select_travel(server, config, state, hotel=hotels[position - len(flights)])
    elif step == "logistics":
        # Approving the logistics suggestions: nothing to store, the run
        # simply goes on to finalize.
        _check_logistics_approval(state, selected_id)
    elif step == "over_budget":
        # The run stopped over budget. Picking a plan anyway is the user's
        # approval to continue, so pick up again right after medical.
        plan = _pick_medical_plan(state, selected_id)
        update = {"final_selected_medical_plan": plan}
        update.update(update_workflow(state, status=WorkflowStatus.ACTIVE))
        await server.graph.aupdate_state(config, update, as_node="medical_dept")


def _pick_medical_plan(state: Dict[str, Any], selected_id: str) -> Any:
    plans = state.get("medical_plan_options") or []
    return plans[_pick_card(_paused_payload("travel_dept", state), plans, selected_id)]


async def _select_travel(server: GraphServer, config: dict, state: Dict[str, Any],
                         flight: Any = None, hotel: Any = None) -> None:
    """Apply a flight or hotel choice at the travel approval step.

    Choosing a flight keeps the current hotel and vice versa. The stored PASS
    only covers the pair it checked, so if the resulting pair is different it
    is checked again before the plan can go on; the options already found are
    kept and travel is not re-planned.
    """
    flight = flight if flight is not None else state.get("final_selected_flight")
    hotel = hotel if hotel is not None else state.get("final_selected_accommodation")
    update: Dict[str, Any] = {"final_selected_flight": flight, "final_selected_accommodation": hotel}

    if is_pass_for(state.get("travel_verification"), flight, hotel):
        await server.graph.aupdate_state(config, update)
        return
    await _reverify_travel(server, config, update)


async def _reverify_travel(server: GraphServer, config: dict, update: Dict[str, Any]) -> None:
    """Check the selected flight and hotel again without re-planning travel.

    Drops the old verdict and re-runs the travel department in verify-only
    mode (an INCOMPLETE verdict with options present skips planning and goes
    straight to the verifier).
    """
    update = {
        **update,
        "travel_verification": VerificationVerdict(
            decision=VerificationDecision.INCOMPLETE,
            feedback="the selected flight or hotel has not been checked yet",
        ),
        "final_proposal": None,
    }
    await server.graph.aupdate_state(config, update, as_node=REDO_FROM["travel_dept"])


def _profile_from_request(request: NextStepRequest) -> UserProfile:
    raw = (request.session_state or {}).get("user_profile") or {}
    return UserProfile.from_legacy({
        **raw,
        "user_id": request.user_id or raw.get("user_id") or request.session_id,
        "session_id": request.session_id,
    })


async def _prepare_stream_input(server: GraphServer, config: dict, request: NextStepRequest) -> Any:
    """Graph input for a new run, None to resume the paused one, or HOLD to run nothing.

    Raises InvalidDecision for a choice that does not fit the pending step.
    """
    decision = _parse_user_decision(request.user_input)
    if decision and decision["type"] == "redo":
        await _redo(server, config, decision.get("target_node"), decision.get("supplemental_input"))
        return None
    if decision and decision["type"] == "select":
        await _select(server, config, decision.get("selected_id"))
        return None

    snapshot = await server.graph.aget_state(config)
    if snapshot.next:
        # Free text while a choice is pending is not a choice: it never
        # approves a step and is not written into the plan (it would replace
        # the original request in later prompts).
        state = snapshot.values
        if "logistics_dept" in snapshot.next and not is_pass_for(
                state.get("travel_verification"),
                state.get("final_selected_flight"), state.get("final_selected_accommodation")):
            # Paused on a flight and hotel without a matching PASS (e.g. a
            # session saved before verdicts recorded their pair): check them
            # again. The run stops at the same approval step afterwards.
            await _reverify_travel(server, config, {})
            return None
        return HOLD

    return {
        "messages": [("user", request.user_input)],
        "user_input": request.user_input,
        "user_profile": _profile_from_request(request),
    }


async def _closing_event(server: GraphServer, config: dict, note: Optional[str] = None) -> BaseModel:
    snapshot = await server.graph.aget_state(config)
    state, next_nodes = snapshot.values, snapshot.next

    if next_nodes:
        payload = _paused_payload(next_nodes[0], state)
        if note:
            payload = payload.model_copy(update={"message": note})
        return InterruptEvent(data=payload)

    proposal = state.get("final_proposal")
    if proposal is None:
        return ErrorEvent(content="The planner stopped without producing a plan.")
    proposal = FinalProposal.model_validate(proposal)

    paused = _early_stop_payload(state, proposal)
    if paused is not None:
        return InterruptEvent(data=paused)
    return ResultEvent(data=proposal)


def _describe(event: BaseModel) -> str:
    if isinstance(event, InterruptEvent):
        return f"interrupt:{event.data.planning_type}"
    if isinstance(event, ResultEvent):
        return f"result:{event.data.status.value}"
    return event.type


@app.post("/chat/stream", responses={503: {"description": "Service not ready"}})
async def chat_stream_endpoint(request: NextStepRequest):
    server: GraphServer = getattr(app.state, "graph_server", None)
    if not server or not server.graph:
        raise HTTPException(status_code=503, detail="Service not ready")

    async def event_generator():
        config = {"configurable": {"thread_id": request.session_id}}
        report = RunReportHandler(request.session_id) if run_reports_enabled() else None
        if report is not None:
            config["callbacks"] = [report]
        try:
            stream_input = await _prepare_stream_input(server, config, request)
            if stream_input is HOLD:
                closing = await _closing_event(server, config, note=HOLD_NOTE)
            else:
                async for event in server.graph.astream_events(stream_input, config=config, version="v2"):
                    translated = _translate_graph_event(event)
                    if translated is not None:
                        yield sse(translated)
                closing = await _closing_event(server, config)
        except InvalidDecision as exc:
            closing = ErrorEvent(content=str(exc))
        except Exception:
            logger.exception("Stream failed for session %s", request.session_id)
            closing = ErrorEvent(content="Something went wrong while planning. Please try again.")

        if report is not None:
            report.record_outcome(_describe(closing))
        yield sse(closing)

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# run with: uvicorn ai_service.main:app --host 0.0.0.0 --port 8000
