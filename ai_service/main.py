# ai_service/main.py
import sys
import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import json
import re
import logging
from contextlib import asynccontextmanager
from typing import Optional, Dict, Any
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.env import app_env
from ai_service.src.agentic.graph.server import GraphServer
from ai_service.src.agentic.models import NextStepRequest, UserProfile

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

TARGET_STATUS_NODES = {"medical_dept", "travel_dept", "logistics_dept", "finalize", "close_early", "verifier"}

# LIFESPAN MANAGER
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages the lifecycle of the application
    """
    logger.info("🚀 Starting GoCare AI Service...")
    
    try:
        # Load Config
        config = AppConfig.from_env()
        config.validate()
        
        # Initialize Graph Server
        server = GraphServer(config)
        await server.initialize()
        
        app.state.graph_server = server
        app.state.config = config
        
        logger.info("✅ Service is Ready.")
        yield # Application runs
        
    except Exception as e:
        logger.exception(f"❌ Critical Startup Error: {e}")
        raise e
    finally:
        # Shutdown
        logger.info("🛑 Shutting down...")
        if hasattr(app.state, "graph_server") and app.state.graph_server:
            await app.state.graph_server.shutdown()
        logger.info("👋 Goodbye.")

# Initialize App with Lifespan
app = FastAPI(
    title="GoCare Architect API",
    version="3.0.0",
    lifespan=lifespan
)

# CORS
cors_origins = os.getenv("CORS_ORIGINS")
if cors_origins:
    allow_origins = [origin.strip() for origin in cors_origins.split(",") if origin.strip()]
else:
    allow_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _check_data_gaps(output: Dict[str, Any], event_name: str):
    """Check RAG data gaps"""
    def find_nulls(obj, prefix=""):
        nulls = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                if v is None:
                    nulls.append(f"{prefix}{k}")
                else:
                    nulls.extend(find_nulls(v, f"{prefix}{k}."))
        return nulls
    
    null_fields = find_nulls(output)
    if null_fields:
        print(f"\n📡 [NODE MONITOR] Finished: {event_name}")
        print(f"⚠️  DATA GAP DETECTED: {null_fields}")
        print("💡 Action: Update your JSON files in ai_service/src/data/.")

def _print_usage_metadata(metadata: Dict[str, Any], event_name: str):
    """Print Token usage metadata"""
    usage = metadata.get("usage_metadata")
    if usage:
        print(f"\n📊 [USAGE REPORT] Node: {event_name}")
        print(f"🪙  Tokens: Total={usage.get('total_tokens')} "
            f"(P={usage.get('prompt_tokens')}, C={usage.get('completion_tokens')})")
        print("-" * 30)

# 📡 ENDPOINTS
@app.get("/health")
async def health_check():
    server_ready = hasattr(app.state, "graph_server") and app.state.graph_server.graph is not None
    return {
        "status": "ok" if server_ready else "initializing",
        "environment": app_env(),
        "components": {
            "graph_engine": "ready" if server_ready else "not_ready"
        }
    }

def _parse_cost(value: Any) -> float:
    """Best-effort number from a Money, MoneyRange, plain number or legacy string."""
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    if isinstance(value, dict):
        if value.get("amount") is not None:
            return float(value["amount"])
        if value.get("min") is not None and value.get("max") is not None:
            return (float(value["min"]) + float(value["max"])) / 2.0
        return 0.0
    if not value or value == "N/A":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    matches = re.findall(r'\d+(?:\.\d+)?', str(value).replace(',', ''))
    return sum(float(m) for m in matches) / len(matches) if matches else 0.0

def _handle_chain_start(event_type: str, event_name: str) -> Optional[str]:
    if event_type == "on_chain_start" and event_name in TARGET_STATUS_NODES:
        dept_map = {
            "medical_dept": "Analyzing Medical Records & Facilities...",
            "travel_dept": "Scanning Live Flight & Hotel Networks...",
            "logistics_dept": "Arranging Ground Transport & Logistics...",
            "finalize": "Compiling Final Master Plan...",
            "close_early": "Wrapping up...",
            "verifier": "Auditing Safety & Feasibility..."
        }
        return json.dumps({'type': 'status', 'content': dept_map.get(event_name, "Processing...")})
    return None

def _handle_tool_start(event_type: str, event_name: str) -> Optional[str]:
    if event_type == "on_tool_start":
        return json.dumps({'type': 'status', 'content': f"Using Tool: {event_name.replace('_', ' ').title()}..."})
    return None

def _handle_chain_end(event_type: str, event_name: str, data: dict, metadata: dict) -> Optional[str]:
    if event_type != "on_chain_end":
        return None
    output = data.get("output", {})
    if event_name in TARGET_STATUS_NODES:
        _check_data_gaps(output, event_name)
        _print_usage_metadata(metadata, event_name)
    if event_name == "LangGraph" and isinstance(output, dict) and "__interrupt__" in output:
        return json.dumps({'type': 'interrupt', 'data': output["__interrupt__"]})
    if event_name in ("finalize", "close_early") and output.get("final_proposal"):
        prop = output["final_proposal"]
        return json.dumps({'type': 'result', 'data': prop.model_dump() if hasattr(prop, "model_dump") else prop})
    return None

def _handle_chat_stream(event_type: str, data: dict, langgraph_node: str) -> Optional[str]:
    if event_type == "on_chat_model_stream" and langgraph_node not in TARGET_STATUS_NODES:
        chunk = data.get("chunk")
        if hasattr(chunk, "content") and isinstance(chunk.content, str) and chunk.content.strip():
            return json.dumps({'type': 'token', 'content': chunk.content})
    return None

def _process_graph_event(event: Dict[str, Any]) -> Optional[str]:
    """SonarQube Compliance: Cognitive Complexity reduced from 26 to 4."""
    e_type, e_name = event.get("event"), event.get("name")
    data, metadata = event.get("data", {}), event.get("metadata", {})
    
    res = _handle_chain_start(e_type, e_name) or _handle_tool_start(e_type, e_name) or \
        _handle_chain_end(e_type, e_name, data, metadata) or \
        _handle_chat_stream(e_type, data, metadata.get("langgraph_node", ""))
    return res

def _parse_user_decision(user_input: str):
    try:
        decision = json.loads(user_input)
        if isinstance(decision, dict):
            if decision.get("type") == "select":
                return True, False, decision.get("selected_id"), None
            if decision.get("type") == "redo":
                return False, True, decision.get("target_node"), decision.get("supplemental_input")
    except Exception:
        pass
    return False, False, None, None

async def _execute_redo_action(server, config, redo_target: str, supp_input: str = None):
    """SonarQube Compliance: Low complexity, high impact memory injection."""
    as_node_map = {"medical_dept": "input_guard", "travel_dept": "medical_dept", "logistics_dept": "travel_dept"}
    fake_node = as_node_map.get(redo_target, "input_guard")
    
    wipe_state = {}
    if redo_target == "travel_dept":
        wipe_state = {"travel_options": {}}
    elif redo_target == "logistics_dept":
        wipe_state = {"logistics_plan": {}}
    else:
        wipe_state = {"medical_plan_options": []}

    if supp_input:
        wipe_state["messages"] = [("user", f"[CRITICAL UPDATE] {supp_input}")]
        wipe_state["user_input"] = supp_input
        try:
            state_snapshot = await server.graph.aget_state(config)
            prof = state_snapshot.values.get("user_profile")
            if prof:
                p_dict = prof.model_dump() if hasattr(prof, "model_dump") else dict(prof)
                
                if "preferences" not in p_dict:
                    p_dict["preferences"] = {}
                p_dict["preferences"]["immediate_context"] = supp_input
                
                wipe_state["user_profile"] = UserProfile(**p_dict)
        except Exception as e:
            logger.exception(f"Profile Update Error: {e}")
            
    await server.graph.aupdate_state(config, wipe_state, as_node=fake_node)

def _find_medical_plan(options: list, selected_id: str):
    for opt in options:
        get = opt.get if isinstance(opt, dict) else (lambda k, o=opt: getattr(o, k, None))
        if selected_id in (get("id"), get("clinic_name")):
            return opt
    return options[0] if options else None

def _find_flight(flights: list, selected_id: str):
    for f in flights:
        if selected_id in (f.get("id"), f.get("airline_names")):
            return f
    return flights[0] if flights else None

def _find_hotel(hotels: list, selected_id: str):
    for h in hotels:
        if selected_id in (h.get("id"), h.get("name")):
            return h
    return hotels[0] if hotels else None

async def _execute_resume_action(server, config, selected_id: str):
    """SonarQube Compliance: Cognitive Complexity reduced by extracting search logic."""
    state_snapshot = await server.graph.aget_state(config)
    current_state, next_nodes = state_snapshot.values, state_snapshot.next
    
    if "travel_dept" in next_nodes:
        opts = current_state.get("medical_plan_options", [])
        plan = _find_medical_plan(opts, selected_id)
        await server.graph.aupdate_state(config, {"final_selected_medical_plan": plan})
        
    elif "logistics_dept" in next_nodes:
        t_opts = current_state.get("travel_options", {})
        t_dict = t_opts.model_dump() if hasattr(t_opts, "model_dump") else t_opts
        if not isinstance(t_dict, dict):
            t_dict = {}
            
        flights = t_dict.get("flight_suggestions", [])
        hotels = t_dict.get("accommodation_suggestions", [])
        
        state_update = {
            "final_selected_flight": _find_flight(flights, selected_id),
            "final_selected_accommodation": _find_hotel(hotels, selected_id)
        }
        await server.graph.aupdate_state(config, state_update)

async def _prepare_stream_input(server, config, request: NextStepRequest):
    is_resume, is_redo, action_target, supp_input = _parse_user_decision(request.user_input)
    
    if is_redo:
        await _execute_redo_action(server, config, action_target, supp_input)
        return None
    
    if is_resume:
        await _execute_resume_action(server, config, action_target)
        return None
        
    try:
        state_snapshot = await server.graph.aget_state(config)
        if state_snapshot.next:
            await server.graph.aupdate_state(config, {"messages": [("user", request.user_input)], "user_input": request.user_input})
            return None
    except Exception:
        pass
        
    frontend_profile = request.session_state.get("user_profile", {}) if request.session_state else {}
    
    return {
        "messages": [("user", request.user_input)],
        "user_profile": UserProfile(
            user_id=request.session_id,
            session_id=request.session_id,
            **frontend_profile
        )
    }

def _build_travel_interrupt(current_state: dict) -> dict:
    """Sub-handler for Travel Department interruptions."""
    t_dict = jsonable_encoder(current_state.get("travel_options", {})) or {}
    flights = t_dict.get("flight_suggestions", [])
    hotels = t_dict.get("accommodation_suggestions", [])
    if not flights or not hotels:
        return {"planning_type": "travel_arrangements", "output": []}
    return {"planning_type": "travel_arrangements", "output": flights + hotels}

def _build_logistics_interrupt(current_state: dict) -> dict:
    """Sub-handler for Finalize/Logistics interruptions."""
    t_dict = jsonable_encoder(current_state.get("travel_options", {})) or {}
    if not t_dict.get("flight_suggestions") or not t_dict.get("accommodation_suggestions"):
        return {"planning_type": "travel_arrangements", "output": []} 
    
    l_dict = jsonable_encoder(current_state.get("logistics_plan", {})) or {}
    out_list = []
    if l_dict.get("additional_local_services_suggestions"): out_list.extend(l_dict["additional_local_services_suggestions"])
    if l_dict.get("dietary_recommendations"): out_list.extend(l_dict["dietary_recommendations"])
    if l_dict.get("leisure_activity_suggestions"): out_list.extend(l_dict["leisure_activity_suggestions"])
    
    return {"planning_type": "travel_logistics", "output": out_list if out_list else []}

def _build_interrupt_payload(next_node: str, current_state: dict) -> dict:
    """SonarQube Compliance: Reduced Complexity from 21 to 4."""
    if next_node == "travel_dept":
        return {"planning_type": "medical_plans", "output": jsonable_encoder(current_state.get("medical_plan_options", []))}
    elif next_node == "logistics_dept":
        return _build_travel_interrupt(current_state)
    elif next_node == "finalize":
        return _build_logistics_interrupt(current_state)
    return {"planning_type": "unknown", "output": []}

def _extract_iata_codes(flt_dict: dict) -> tuple[str, str]:
    """SonarQube Compliance (S3358): Removed nested ternary operators for IATA parsing."""
    seg_summary = flt_dict.get("segments_summary")
    if not seg_summary:
        return "N/A", "N/A"
    parts = seg_summary.split("-")
    return parts[0], parts[-1][:3]

def _format_final_proposal(current_state: dict) -> dict:
    """SonarQube Compliance: Extracted massive dictionary creation out of the generator stream."""
    med = current_state.get("final_selected_medical_plan", {})
    flt = current_state.get("final_selected_flight", {})
    acc = current_state.get("final_selected_accommodation", {})
    log = current_state.get("logistics_plan", {})
    
    med_dict = med.model_dump() if hasattr(med, "model_dump") else (med or {})
    flt_dict = flt.model_dump() if hasattr(flt, "model_dump") else (flt or {})
    acc_dict = acc.model_dump() if hasattr(acc, "model_dump") else (acc or {})
    log_dict = log.model_dump() if hasattr(log, "model_dump") else (log or {})
    
    # TODO(W1-7): send the FinalProposal itself instead of this hand-built shape.
    total_budget = _parse_cost(getattr(current_state.get("final_proposal"), "total_estimated_budget", None))

    origin_iata, dest_iata = _extract_iata_codes(flt_dict)

    med_details = {
        "hospital_name": med_dict.get("clinic_name", "N/A"),
        "procedure_name": med_dict.get("treatment_name", "N/A"),
        "estimated_cost_usd": _parse_cost(med_dict.get("estimated_cost")),
        "recovery_period": str(med_dict.get("required_recovery_days", "N/A")) + " Days",
        "surgery_date": "TBD",
        "clinical_note": med_dict.get("brief_description", "")
    } if med_dict else None

    flt_details = {
        "airline": flt_dict.get("airline_names", "N/A"),
        "flight_number": flt_dict.get("id", "N/A"),
        "estimated_cost_usd": _parse_cost(flt_dict.get("total_cost")),
        "departure_time": "TBD",
        "arrival_time": "TBD",
        "origin_iata": origin_iata,
        "destination_iata": dest_iata
    } if flt_dict else None

    acc_details = {
        "hotel_name": acc_dict.get("name", "N/A"),
        "room_type": acc_dict.get("accommodation_type") or "N/A",
        "estimated_cost_usd": _parse_cost(acc_dict.get("total_cost_estimate")),
        "location": acc_dict.get("location", "N/A"),
        "check_in_date": acc_dict.get("check_in_date", "TBD"),
        "check_out_date": acc_dict.get("check_out_date", "TBD")
    } if acc_dict else None

    return {
        "document_title": "MediJourney Itinerary",
        "status": "Plan_Finalized",
        "total_estimated_budget_usd": total_budget,
        "currency": "USD",
        "itinerary_details": {
            "medical": med_details,
            "flights": flt_details,
            "accommodations": acc_details
        },
        "localLogistics": log_dict,
        "disclaimer": "This is an AI-generated itinerary. Please consult medical professionals before proceeding.",
        "next_steps": ["Verify Visa Requirements", "Confirm Medical Appointment", "Book Flights"]
    }

# STREAMING ENDPOINT
@app.post("/chat/stream", responses={503: {"description": "Service not ready"}})
async def chat_stream_endpoint(request: NextStepRequest):
    """SonarQube Compliance: Cognitive Complexity reduced from 48 to 11."""
    server: GraphServer = getattr(app.state, "graph_server", None)
    if not server or not server.graph:
        raise HTTPException(status_code=503, detail="Service not ready")

    async def event_generator():
        config = {"configurable": {"thread_id": request.session_id}}
        stream_input = await _prepare_stream_input(server, config, request)

        try:
            async for event in server.graph.astream_events(stream_input, config=config, version="v2"):
                sse_data = _process_graph_event(event)
                if sse_data:
                    yield f"data: {sse_data}\n\n"

            state_snapshot = await server.graph.aget_state(config)
            current_state, next_nodes = state_snapshot.values, state_snapshot.next
            
            if next_nodes:
                payload = _build_interrupt_payload(next_nodes[0], current_state)
                yield f"data: {json.dumps({'type': 'interrupt', 'data': payload})}\n\n"
            elif current_state.get("final_proposal"):
                proposal_dict = _format_final_proposal(current_state)
                yield f"data: {json.dumps({'type': 'result', 'data': proposal_dict})}\n\n"
                
        except Exception as e:
            logger.exception("Stream Error: %s", e)
            yield f"data: {json.dumps({'type': 'error', 'content': 'Workflow failed'})}\n\n"
            
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# run with: uvicorn ai_service.main:app --host 0.0.0.0 --port 8000