# ai_service/test/agentic/p01_legacy_fixtures/generate_p01_legacy_fixtures.py
"""Generate the P0-1 legacy fixtures: verdicts and checkpoints written by pre-P0-1 code.

Run from the repository root, only on the pre-P0-1 baseline:

    python ai_service/test/agentic/p01_legacy_fixtures/generate_p01_legacy_fixtures.py

It refuses to run unless `ai_service/` is exactly the tree of commit
045948d58f3f1e7f8ed00691c3f33bd38402a20e with no local changes, so the fixtures
always hold what that code serialized. Nothing here talks to a database or a
model: the graph runs on scripted fake agents and an in-memory checkpointer.

Output (next to this script):
  legacy_verdicts.json     four VerificationVerdict objects as serialized bytes
  legacy_checkpoints.json  the raw contents of an in-memory checkpointer holding
                           three sessions paused at different points
Bytes are stored base64-encoded exactly as the serializer produced them, so the
tests decode them with the current code, as after an upgrade.
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASELINE_COMMIT = "045948d58f3f1e7f8ed00691c3f33bd38402a20e"
BASELINE_AI_SERVICE_TREE = "5389b3a931f7c85139fd061190df6a077e9421fa"

THREADS = {
    "at_logistics": "p01-legacy-at-logistics",   # PASS stored, paused before logistics_dept
    "at_finalize": "p01-legacy-at-finalize",     # logistics succeeded, paused before finalize
    "r7_error": "p01-legacy-r7-error",           # logistics raised; old R7 behaviour: ERROR, paused before finalize
}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def check_baseline():
    tree = _git("rev-parse", "HEAD:ai_service")
    if tree != BASELINE_AI_SERVICE_TREE:
        sys.exit(f"refusing: HEAD:ai_service is {tree}, not the 045948d tree {BASELINE_AI_SERVICE_TREE}")
    changed = _git("status", "--porcelain", "--", "ai_service/src", "ai_service/main.py")
    if changed:
        sys.exit(f"refusing: local changes under ai_service/src or main.py:\n{changed}")
    return _git("rev-parse", "HEAD")


def encode(value):
    """JSON form of the checkpointer's containers: tuples, bytes and tuple-keyed dicts kept exact."""
    if isinstance(value, bytes):
        return {"__bytes__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, tuple):
        return {"__tuple__": [encode(v) for v in value]}
    if isinstance(value, list):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {"__dict__": [[encode(k), encode(v)] for k, v in value.items()]}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unexpected {type(value).__name__} in checkpointer storage")


async def drive(app, thread_id, steps):
    config = {"configurable": {"thread_id": thread_id, "max_retries": 1}}
    for graph_input in steps:
        async for _ in app.astream(graph_input, config, stream_mode="updates"):
            pass
    return await app.aget_state(config)


async def build_checkpoints():
    from types import SimpleNamespace

    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph, travel_subgraph
    from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
    from ai_service.src.agentic.models.medical import MedicalPlanningOutput
    from test_graph_flow import FakeAgent, FakeVerifier, medical_option, travel_output
    from test_r2b_verified_selection import start_with_needs

    saver = memory_checkpointer()
    summaries = {}
    for key, thread_id in THREADS.items():
        fakes = SimpleNamespace(
            medical=FakeAgent(MedicalPlanningOutput(medical_plan_options=[medical_option()])),
            travel=FakeAgent(travel_output()),
            logistics=FakeAgent(TravelLogisticsOutput(),
                                error=RuntimeError("logistics provider down") if key == "r7_error" else None),
            verifier=FakeVerifier(),
        )
        medical_subgraph.create_medical_agent = lambda config, f=fakes: f.medical
        travel_subgraph.create_travel_agent = lambda config, f=fakes: f.travel
        travel_subgraph.VerificationAgent = lambda config, f=fakes: f.verifier
        logistics_subgraph.create_logistics_agent = lambda config, f=fakes: f.logistics
        app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=saver, enable_interrupts=True)

        steps = [start_with_needs(), None] + ([None] if key in ("at_finalize", "r7_error") else [])
        snap = await drive(app, thread_id, steps)
        verdict = snap.values.get("travel_verification")
        workflow = snap.values.get("workflow")
        summaries[key] = {
            "thread_id": thread_id,
            "next": list(snap.next),
            "travel_verification": {
                "decision": getattr(getattr(verdict, "decision", None), "value", None),
                "verified_flight_id": getattr(verdict, "verified_flight_id", None),
                "verified_accommodation_id": getattr(verdict, "verified_accommodation_id", None),
            },
            "workflow_status": getattr(getattr(workflow, "status", None), "value", None),
            "workflow_errors": [e.message for e in getattr(workflow, "errors", [])],
            "logistics_agent_calls": fakes.logistics.calls,
            "verifier_calls": fakes.verifier.calls,
        }

    storage = {
        "storage": {t: {ns: dict(cps) for ns, cps in nss.items()} for t, nss in saver.storage.items()},
        "writes": dict(saver.writes),
        "blobs": dict(saver.blobs),
    }
    return encode(storage), summaries


def build_verdicts():
    from ai_service.src.agentic.graph.checkpointing import make_serializer
    from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict

    serde = make_serializer()
    verdicts = {
        "pass_with_pair": VerificationVerdict(decision=VerificationDecision.PASS, feedback="ok",
                                              verified_flight_id="fl-1", verified_accommodation_id="h-1"),
        "revise": VerificationVerdict(decision=VerificationDecision.REVISE, feedback="hotel is 40 km away",
                                      verified_flight_id="fl-1", verified_accommodation_id="h-1"),
        "incomplete": VerificationVerdict(decision=VerificationDecision.INCOMPLETE,
                                          feedback="the check did not finish (RuntimeError)",
                                          verified_flight_id="fl-1", verified_accommodation_id="h-1"),
        "block": VerificationVerdict(decision=VerificationDecision.BLOCK, feedback="no flight reaches the clinic city",
                                     verified_flight_id="fl-1", verified_accommodation_id="h-1"),
    }
    out = {}
    for name, verdict in verdicts.items():
        type_tag, data = serde.dumps_typed(verdict)
        out[name] = {"type": type_tag, "data_b64": base64.b64encode(data).decode("ascii"),
                     "summary": verdict.model_dump(mode="json")}
    return out


def main():
    os.environ["POSTGRES_URI"] = ""                 # never touch a real database
    os.environ.setdefault("GOOGLE_API_KEY", "dummy")
    os.environ["GOCARE_RUN_REPORTS"] = "0"
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(HERE.parent))           # the agentic test dir (test helpers)
    head = check_baseline()

    meta = {
        "baseline_commit": BASELINE_COMMIT,
        "baseline_ai_service_tree": BASELINE_AI_SERVICE_TREE,
        "generated_from_head": head,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "serializer": "ai_service.src.agentic.graph.checkpointing.make_serializer() "
                      "(langgraph JsonPlusSerializer, msgpack, domain models allow-listed)",
        "langgraph_checkpoint": version("langgraph-checkpoint"),
        "langgraph": version("langgraph"),
        "pydantic": version("pydantic"),
        "python": sys.version.split()[0],
    }
    verdicts = build_verdicts()
    storage, summaries = asyncio.run(build_checkpoints())

    (HERE / "legacy_verdicts.json").write_text(
        json.dumps({"meta": meta, "verdicts": verdicts}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (HERE / "legacy_checkpoints.json").write_text(
        json.dumps({"meta": {**meta, "checkpointer": "langgraph InMemorySaver (raw storage/writes/blobs)"},
                    "threads": summaries, "saver": storage}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"meta": meta, "threads": summaries}, indent=1))


if __name__ == "__main__":
    main()
