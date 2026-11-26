# ai_service/test/agentic/p01_legacy_fixtures/generate_p01_reapproval_fixture.py
"""Generate the P0-1 re-approval fixture: an old session paused before finalize WITH a logistics card.

Why a second fixture: in legacy_checkpoints.json the session paused before finalize
has an empty logistics plan, so the API offers no card and the user cannot approve
it at all (a known gap, outside P0-1). Tests N4/N4b need the real approval path
(`_select` step "logistics"), which needs at least one logistics card.

Run from the repository root, only on the pre-P0-1 baseline (same guard as
generate_p01_legacy_fixtures.py, whose helpers are reused):

    python ai_service/test/agentic/p01_legacy_fixtures/generate_p01_reapproval_fixture.py

Output (next to this script): legacy_reapproval_checkpoints.json. It does not touch
legacy_verdicts.json or legacy_checkpoints.json.
"""
import asyncio
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("p01_legacy_generator", HERE / "generate_p01_legacy_fixtures.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

THREAD_KEY = "at_finalize_with_card"
THREAD_ID = "p01-legacy-at-finalize-with-card"
CARD_ID = "diet-1"


async def build():
    from types import SimpleNamespace

    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph, travel_subgraph
    from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
    from ai_service.src.agentic.models.medical import MedicalPlanningOutput
    from test_graph_flow import FakeAgent, FakeVerifier, medical_option, travel_output
    from test_r2b_verified_selection import start_with_needs

    fakes = SimpleNamespace(
        medical=FakeAgent(MedicalPlanningOutput(medical_plan_options=[medical_option()])),
        travel=FakeAgent(travel_output()),
        logistics=FakeAgent(TravelLogisticsOutput(
            dietary_recommendations=[{"id": CARD_ID, "name": "Halal restaurants near the hospital"}])),
        verifier=FakeVerifier(),
    )
    medical_subgraph.create_medical_agent = lambda config: fakes.medical
    travel_subgraph.create_travel_agent = lambda config: fakes.travel
    travel_subgraph.VerificationAgent = lambda config: fakes.verifier
    logistics_subgraph.create_logistics_agent = lambda config: fakes.logistics

    saver = memory_checkpointer()
    app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=saver, enable_interrupts=True)
    snap = await base.drive(app, THREAD_ID, [start_with_needs(), None, None])
    verdict = snap.values.get("travel_verification")
    workflow = snap.values.get("workflow")
    summary = {
        "thread_id": THREAD_ID,
        "next": list(snap.next),
        "card_id": CARD_ID,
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
    return base.encode(storage), summary


def main():
    os.environ["POSTGRES_URI"] = ""                 # never touch a real database
    os.environ.setdefault("GOOGLE_API_KEY", "dummy")
    os.environ["GOCARE_RUN_REPORTS"] = "0"
    sys.path.insert(0, str(base.ROOT))
    sys.path.insert(0, str(HERE.parent))
    head = base.check_baseline()
    meta = {
        "baseline_commit": base.BASELINE_COMMIT,
        "baseline_ai_service_tree": base.BASELINE_AI_SERVICE_TREE,
        "generated_from_head": head,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "checkpointer": "langgraph InMemorySaver (raw storage/writes/blobs)",
        "langgraph_checkpoint": version("langgraph-checkpoint"),
        "langgraph": version("langgraph"),
        "pydantic": version("pydantic"),
        "python": sys.version.split()[0],
    }
    storage, summary = asyncio.run(build())
    (HERE / "legacy_reapproval_checkpoints.json").write_text(
        json.dumps({"meta": meta, "threads": {THREAD_KEY: summary}, "saver": storage}, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    print(json.dumps({"meta": meta, "threads": {THREAD_KEY: summary}}, indent=1))


if __name__ == "__main__":
    main()
