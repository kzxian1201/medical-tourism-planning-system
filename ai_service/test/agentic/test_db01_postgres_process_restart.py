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

Final closure (2026-12-04): ported to the authenticated API contract. The session
is issued by the server (POST /sessions) into the durable PostgreSQL registry
(the operator migration is applied to a fresh schema first), requests carry the
owner's identity (the suite's compatibility identity replaces only the Firebase
token check), and checkpoints are read by the server-side thread id. Every
original checkpoint assertion is kept.
"""
import json
import os
import subprocess
import sys
import textwrap
import uuid
from pathlib import Path

import pytest

from postgres_support import PG_URI, migrated_schema

ROOT = Path(__file__).resolve().parents[3]
needs_postgres = pytest.mark.skipif(not PG_URI, reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database")
UID = "db01-owner"

STEP = textwrap.dedent('''
    import json, sys
    from fastapi.testclient import TestClient
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from ai_service.main import app, _card_ids
    from ai_service.src.agentic.demo.scenario import DEMO_REQUEST, demo_profile
    from ai_service.src.agentic.models.medical import MedicalPlanOption
    from ai_service.src.agentic.session_registry import SessionNotFound
    from ai_service.src.auth import current_identity
    from auth_support import compatibility_identity       # the token check only; the registry is the real one
    from postgres_support import suite_identity
    app.dependency_overrides[current_identity] = compatibility_identity

    session, action, uid = sys.argv[1], sys.argv[2], sys.argv[3]
    out = {}
    with TestClient(app) as client:
        server = client.app.state.graph_server
        out["postgres"] = isinstance(server._checkpointer, AsyncPostgresSaver)
        if action == "start":
            r = client.post("/sessions", json={"user_id": uid})
            out["create_status"], session = r.status_code, r.json().get("session_id")
        out["session_id"] = session
        try:
            thread = client.app.state.session_registry.resolve(suite_identity(uid), session).thread_id
            out["registry_found"] = True
        except SessionNotFound:
            thread, out["registry_found"] = sys.argv[4] if len(sys.argv) > 4 else session, False
        cfg = {"configurable": {"thread_id": thread}}
        before = client.portal.call(server.graph.aget_state, cfg)
        out["next_before"] = list(before.next)
        plans = before.values.get("medical_plan_options") or []
        out["restored_types"] = sorted({type(p).__name__ for p in plans})
        out["restored_mock"] = [bool(p.provenance and p.provenance.is_mock_data) for p in plans
                                if isinstance(p, MedicalPlanOption)]
        if action != "inspect":
            text = DEMO_REQUEST if action == "start" else json.dumps({"type": "select", "selected_id": action})
            body = {"session_id": session, "user_id": uid, "user_input": text,
                    "session_state": {"user_profile": demo_profile()}}
            with client.stream("POST", "/chat/stream", json=body) as response:
                out["stream_status"] = response.status_code
                lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
            last = json.loads(lines[-1]) if lines else {"type": None}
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


def _step(uri, session, action, *extra, uid=UID):
    env = {**os.environ, "POSTGRES_URI": uri, "GOCARE_DEMO_MODE": "on", "GOCARE_RUN_REPORTS": "0",
           "GOCARE_FIREBASE_PROJECT_ID": "demo-gowell",
           "PYTHONPATH": os.pathsep.join(p for p in (str(ROOT), str(Path(__file__).parent),
                                                     os.environ.get("PYTHONPATH", "")) if p)}
    proc = subprocess.run([sys.executable, "-c", STEP, session, action, uid, *extra], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    lines = [l for l in proc.stdout.splitlines() if l.startswith("RESULT ")]
    assert proc.returncode == 0 and lines, (proc.stdout[-2000:], proc.stderr[-3000:])
    return json.loads(lines[-1][len("RESULT "):])


@needs_postgres
def test_a_paused_plan_resumes_after_a_real_process_restart():
    with migrated_schema("db01") as uri:
        first = _step(uri, "-", "start")                      # process 1
        assert first["postgres"] is True and first["create_status"] == 201 and first["registry_found"] is True
        assert first["next_before"] == []
        assert first["closing_type"] == "interrupt" and first["planning_type"] == "medical_plans"
        assert first["next_after"] == ["travel_dept"]
        session, chosen = first["session_id"], first["card_ids"][0]

        second = _step(uri, session, chosen)                  # process 2: new interpreter, same database
        assert second["postgres"] is True and second["registry_found"] is True
        assert second["next_before"] == ["travel_dept"]       # the pause was read back from PostgreSQL
        assert second["restored_types"] == ["MedicalPlanOption"]   # serializer round trip keeps the domain type
        assert second["restored_mock"] and all(second["restored_mock"])  # synthetic flag survives
        assert second["closing_type"] == "interrupt" and second["planning_type"] == "travel_arrangements"
        assert second["next_after"] == ["logistics_dept"]

        third = _step(uri, session, "inspect")                # process 3: only reads
        assert third["next_before"] == ["logistics_dept"]


@needs_postgres
def test_an_unknown_session_is_empty_after_restart():
    with migrated_schema("db01") as uri:
        never_issued = str(uuid.uuid4())
        result = _step(uri, never_issued, "inspect", f"db01-none-{uuid.uuid4().hex[:10]}")
        assert result["postgres"] is True and result["registry_found"] is False
        assert result["next_before"] == [] and result["restored_types"] == []
        refused = _step(uri, never_issued, json.dumps("x"), f"db01-none-{uuid.uuid4().hex[:10]}")
        assert refused["stream_status"] == 404 and refused["closing_type"] is None   # one 404, no events
        assert refused["next_after"] == []
