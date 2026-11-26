# ai_service/test/agentic/test_db01_postgres_process_restart.py
"""DB-01: a plan survives a real process restart on PostgreSQL.

Runs only when GOCARE_TEST_POSTGRES_URI points at a throwaway database (the B1
opt-in; ordinary runs skip). Each step runs in a separate Python process using
the production path: FastAPI lifespan, GraphServer with AsyncPostgresSaver, the
SSE endpoint, and demo mode (scripted agents, synthetic scenario, no provider
call). Process 1 pauses at the medical choice and exits; process 2 reads the
checkpoint, checks the restored types, makes the choice and pauses at travel;
process 3 checks that pause. Nothing is shared between processes except the
database.
"""
import json
import os
import subprocess
import sys
import textwrap
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")
needs_postgres = pytest.mark.skipif(not PG_URI, reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database")

STEP = textwrap.dedent('''
    import json, sys
    from fastapi.testclient import TestClient
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from ai_service.main import app, _card_ids
    from ai_service.src.agentic.demo.scenario import DEMO_REQUEST, demo_profile
    from ai_service.src.agentic.models.medical import MedicalPlanOption

    session, action = sys.argv[1], sys.argv[2]
    out = {}
    with TestClient(app) as client:
        server = client.app.state.graph_server
        out["postgres"] = isinstance(server._checkpointer, AsyncPostgresSaver)
        cfg = {"configurable": {"thread_id": session}}
        before = client.portal.call(server.graph.aget_state, cfg)
        out["next_before"] = list(before.next)
        plans = before.values.get("medical_plan_options") or []
        out["restored_types"] = sorted({type(p).__name__ for p in plans})
        out["restored_mock"] = [bool(p.provenance and p.provenance.is_mock_data) for p in plans
                                if isinstance(p, MedicalPlanOption)]
        if action != "inspect":
            text = DEMO_REQUEST if action == "start" else json.dumps({"type": "select", "selected_id": action})
            body = {"session_id": session, "user_input": text, "session_state": {"user_profile": demo_profile()}}
            with client.stream("POST", "/chat/stream", json=body) as response:
                lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
            last = json.loads(lines[-1])
            out["closing_type"] = last["type"]
            if last["type"] == "interrupt":
                from ai_service.src.agentic.models.api import InterruptPayload
                payload = InterruptPayload.model_validate(last["data"])
                out["planning_type"] = payload.planning_type
                out["card_ids"] = _card_ids(payload)
        after = client.portal.call(server.graph.aget_state, cfg)
        out["next_after"] = list(after.next)
    print("RESULT " + json.dumps(out))
''')


def _step(session, action):
    env = {**os.environ, "POSTGRES_URI": PG_URI, "GOCARE_DEMO_MODE": "on", "GOCARE_RUN_REPORTS": "0",
           "PYTHONPATH": os.pathsep.join(p for p in (str(ROOT), os.environ.get("PYTHONPATH", "")) if p)}
    proc = subprocess.run([sys.executable, "-c", STEP, session, action], cwd=ROOT, env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    lines = [l for l in proc.stdout.splitlines() if l.startswith("RESULT ")]
    assert proc.returncode == 0 and lines, (proc.stdout[-2000:], proc.stderr[-3000:])
    return json.loads(lines[-1][len("RESULT "):])


@needs_postgres
def test_a_paused_plan_resumes_after_a_real_process_restart():
    session = f"db01-{uuid.uuid4().hex[:10]}"

    first = _step(session, "start")                       # process 1
    assert first["postgres"] is True
    assert first["next_before"] == []
    assert first["closing_type"] == "interrupt" and first["planning_type"] == "medical_plans"
    assert first["next_after"] == ["travel_dept"]
    chosen = first["card_ids"][0]

    second = _step(session, chosen)                       # process 2: new interpreter, same database
    assert second["postgres"] is True
    assert second["next_before"] == ["travel_dept"]       # the pause was read back from PostgreSQL
    assert second["restored_types"] == ["MedicalPlanOption"]   # serializer round trip keeps the domain type
    assert second["restored_mock"] and all(second["restored_mock"])  # synthetic flag survives
    assert second["closing_type"] == "interrupt" and second["planning_type"] == "travel_arrangements"
    assert second["next_after"] == ["logistics_dept"]

    third = _step(session, "inspect")                     # process 3: only reads
    assert third["next_before"] == ["logistics_dept"]


@needs_postgres
def test_an_unknown_session_is_empty_after_restart():
    result = _step(f"db01-none-{uuid.uuid4().hex[:10]}", "inspect")
    assert result["postgres"] is True and result["next_before"] == [] and result["restored_types"] == []
