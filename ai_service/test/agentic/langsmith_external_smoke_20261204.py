"""LangSmith EXTERNAL smoke test (L-C), final architecture sprint 2026-12-04.

One demo-mode journey (GOCARE_DEMO_MODE=1: scripted agents, **0 LLM calls**) through the real FastAPI app with the
five-condition tracing gate satisfied, so the app installs the RedactingClient. A synthetic request carrying invented
marker strings (e-mail, passport-style id, phone, condition) is sent. Two independent checks:

  1. Transmitted payloads: a recording transport adapter is mounted on the redacting client's own `requests` session
     (it records every request body, decompressing zstd if present, then really sends it). Every marker must be absent
     from every body; the trace structure fields must be present.
  2. Server read-back: after flush, `list_runs` on the dedicated project returns the runs; the trace id must match the
     transmitted one, and markers must be absent from the stored inputs/outputs/metadata/names/tags/errors.

Only the redacted run tree of a synthetic request is uploaded: no seed record, no real conversation, no credential.
The API key is read by the SDK from the environment (presence only; never printed). Project: ``gowell-smoke``.

Lives in the test tree (not collected: no ``test_`` prefix) because it boots the app with the suite's synthetic
identity; AT-47 keeps that compatibility layer out of every non-test module under ai_service. Moved here 2026-12-04.

Usage (repository root):
  PYTHONPATH=".;ai_service/test/agentic" .venv/Scripts/python.exe ai_service/test/agentic/langsmith_external_smoke_20261204.py
  (writes to evaluation/final_architecture_closure_2026_12/live/)
"""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

OUT = (Path(__file__).resolve().parents[2] / "evaluation" / "final_architecture_closure_2026_12" / "live"
       / "langsmith_smoke_2026-12-04.json")
PROJECT = "gowell-smoke"
MARKERS = ["smoke.marker.7731@example.invalid", "ZZ7731004", "+60-3-7731-0042", "gowellmarker-condition-7731"]


def main() -> dict:
    os.environ.update({
        "GOCARE_DEMO_MODE": "1", "POSTGRES_URI": "", "GOCARE_RUN_REPORTS": "1", "GOCARE_ENV": "dev",
        "GOCARE_TRACING": "1", "GOWELL_EXTERNAL_TRACING_AUTHORIZED": "1",
        "LANGSMITH_PROJECT": PROJECT, "LANGCHAIN_PROJECT": PROJECT, "EXTERNAL_TOOLS": "stub",
        # Synthetic auth project, as the test suite uses; no Firebase is contacted (identity override below).
        "GOCARE_FIREBASE_PROJECT_ID": "demo-gowell"})
    os.environ.pop("GOWELL_TRACING_REDACTION", None)
    from ai_service.src.agentic import tracing_config
    status = tracing_config.external_tracing_status()
    result = {"_meta": {"date": datetime.now(timezone.utc).isoformat(), "project": PROJECT,
                        "evidence_class": "LIVE external LangSmith upload (redacted); demo mode, 0 LLM calls",
                        "gate": {k: status[k] for k in ("external_allowed", "blockers", "langsmith_version")}}}
    if not status["external_allowed"]:
        result["status"] = "BLOCKED"
        OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result

    import requests
    import zstandard
    captured = []

    class Recording(requests.adapters.HTTPAdapter):
        def send(self, request, **kw):
            body = request.body or b""
            body = body.encode() if isinstance(body, str) else bytes(body) if not hasattr(body, "read") else b""
            if request.headers.get("Content-Encoding") == "zstd":
                body = zstandard.ZstdDecompressor().decompressobj().decompress(body)
            captured.append({"method": request.method, "url": request.url.split("?")[0], "body": body})
            return super().send(request, **kw)

    made = []
    real_factory = tracing_config.redacting_client

    def recording_factory(**kw):
        client = real_factory(**kw)
        client.session.mount("https://", Recording())
        made.append(client)
        return client

    tracing_config.redacting_client = recording_factory
    from fastapi.testclient import TestClient
    from ai_service.main import app
    from ai_service.src.agentic.demo import scenario
    from ai_service.src.agentic.graph import server
    from ai_service.src.auth import current_identity
    from auth_support import CompatibilityRegistry, compatibility_identity   # synthetic test identity
    server.MemorySessionRegistry = CompatibilityRegistry
    app.dependency_overrides[current_identity] = compatibility_identity

    session = f"smoke-{uuid.uuid4().hex[:8]}"
    request = (f"{scenario.DEMO_REQUEST} Contact {MARKERS[0]}, passport {MARKERS[1]}, phone {MARKERS[2]}, "
               f"history {MARKERS[3]}.")
    t0 = time.perf_counter()
    events = []
    with TestClient(app) as client:
        body = {"session_id": session, "user_input": request,
                "session_state": {"user_profile": scenario.DEMO_PROFILE}}
        with client.stream("POST", "/chat/stream", json=body) as resp:
            events = [json.loads(l[6:]) for l in resp.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        journey_ms = round((time.perf_counter() - t0) * 1000, 1)
        for c in made:
            c.flush()
    time.sleep(3)
    for c in made:
        c.flush()
    bodies = b"\n".join(x["body"] for x in captured).decode("utf-8", "replace")
    result["transmitted"] = {
        "requests": len(captured), "endpoints": sorted({f'{x["method"]} {x["url"]}' for x in captured}),
        "bytes": len(bodies), "markers_found": [m for m in MARKERS if m in bodies],
        "structure_present": {k: k in bodies for k in ("trace_id", "dotted_order", "run_type", "inputs", "outputs")},
    }
    trace_ids = sorted(set(__import__("re").findall(r'"trace_id"\s*:\s*"([0-9a-f-]{36})"', bodies)))
    result["journey"] = {"session": session, "events": len(events), "last_event": events[-1]["type"] if events else None,
                         "latency_ms": journey_ms, "llm_calls": 0}
    # Server read-back (the same client: the stored, server-side view of what was uploaded).
    from langsmith import Client
    reader = Client()
    stored = []
    for attempt in range(6):
        time.sleep(5)
        try:
            stored = list(reader.list_runs(project_name=PROJECT, trace_id=trace_ids[0], limit=100)) if trace_ids else []
        except Exception as e:                                   # noqa: BLE001 - recorded
            result["read_back_error"] = type(e).__name__
            stored = []
        if stored:
            break
    dump = json.dumps([{"name": r.name, "inputs": r.inputs, "outputs": r.outputs, "error": r.error,
                        "tags": r.tags, "extra": r.extra} for r in stored], default=str)
    result["server_read_back"] = {"trace_ids_transmitted": trace_ids, "runs_stored": len(stored),
                                  "trace_id_matches": bool(stored) and all(str(r.trace_id) == trace_ids[0] for r in stored),
                                  "markers_found": [m for m in MARKERS if m in dump],
                                  "run_names": sorted({r.name for r in stored})[:30]}
    ok = (not result["transmitted"]["markers_found"] and not result["server_read_back"]["markers_found"]
          and result["server_read_back"]["runs_stored"] > 0 and result["server_read_back"]["trace_id_matches"])
    result["status"] = "EXTERNAL_VERIFIED" if ok else "FAILED"
    OUT.write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    r = main()
    print(json.dumps({k: r.get(k) for k in ("status", "transmitted", "server_read_back", "journey")}, indent=1,
                     default=str)[:3000])
