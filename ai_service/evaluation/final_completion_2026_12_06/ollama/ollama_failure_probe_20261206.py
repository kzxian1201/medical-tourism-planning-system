"""Real failure modes and throughput of the local Ollama lane through GoWell MY's own code (2026-12-06).

Loopback only; no cloud credential is read. Uses the project's Ollama loader, ollama_status, the planner's
output schema and the retry classifier. Run from the repository root:
  .venv/Scripts/python.exe <this file> <out.json>
"""
import asyncio, json, os, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.getcwd())
for k in ("GOOGLE_API_KEY", "GROQ_API_KEY"):
    os.environ[k] = ""
import httpx
from ai_service.src.agentic.utils import models_factory as mf
from ai_service.src.agentic.local_models import ollama_status
from ai_service.src.agentic.graph.retry_classification import classify
from ai_service.src.agentic.models.medical import MedicalPlanningOutput

BASE, MODEL = "http://127.0.0.1:11434/v1", "llama3.2:1b"
rows = []


def cls(exc):
    c = classify(exc)
    return {"exception": type(exc).__name__, "reason": getattr(c.reason, "value", str(c.reason)),
            "kind": getattr(c.kind, "value", str(c.kind)), "message": str(exc)[:160]}


async def attempt(case, model, prompt="Reply with the single word OK."):
    t = time.perf_counter()
    try:
        out = await model.ainvoke(prompt)
        rows.append({"case": case, "outcome": "returned", "ms": round((time.perf_counter() - t) * 1000),
                     "text": str(out.content)[:80]})
    except Exception as e:
        rows.append({"case": case, "outcome": "raised", "ms": round((time.perf_counter() - t) * 1000), **cls(e)})


async def main(out):
    rows.append({"case": "O0_status_ok", **ollama_status(BASE)})
    rows.append({"case": "O1_status_unreachable", **ollama_status("http://127.0.0.1:1/v1")})
    try:
        mf._load_ollama(MODEL, "http://example.com/v1", max_output_tokens=64)
        rows.append({"case": "O2_non_loopback_refused", "outcome": "BUILT (unexpected)"})
    except Exception as e:
        rows.append({"case": "O2_non_loopback_refused", "outcome": "refused", "exception": type(e).__name__,
                     "message": str(e)[:160]})
    await attempt("O3_model_not_installed", mf._load_ollama("llama3.2:not-installed-probe", BASE, max_output_tokens=16))
    await attempt("O4_service_unreachable", mf._load_ollama(MODEL, "http://127.0.0.1:1/v1", max_output_tokens=16))
    await attempt("O5_warm_ok", mf._load_ollama(MODEL, BASE, max_output_tokens=16))
    await attempt("O6_real_timeout_0_2s", mf._load_ollama(MODEL, BASE, max_output_tokens=256, timeout_seconds=0.2),
                  prompt="Write three paragraphs about Kuala Lumpur.")
    # O7 malformed structured output: a non-JSON reply validated against the planner's real schema.
    m = mf._load_ollama(MODEL, BASE, max_output_tokens=120)
    reply = (await m.ainvoke("In one sentence, describe knee replacement. Do not use JSON.")).content
    try:
        MedicalPlanningOutput.model_validate_json(reply)
        rows.append({"case": "O7_malformed_output_vs_planner_schema", "outcome": "VALIDATED (unexpected)"})
    except Exception as e:
        rows.append({"case": "O7_malformed_output_vs_planner_schema", "outcome": "rejected", **cls(e),
                     "reply_chars": len(reply)})
    # O8 throughput: Ollama native API reports token counts and durations (the OpenAI-compatible stream did not).
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post("http://127.0.0.1:11434/api/generate", json={
            "model": MODEL, "prompt": "List five facts about Malaysia in plain text.", "stream": False,
            "options": {"temperature": 0.1, "seed": 7, "num_predict": 200}})
        j = r.json()
    rows.append({"case": "O8_throughput_native_api", "prompt_tokens": j.get("prompt_eval_count"),
                 "output_tokens": j.get("eval_count"),
                 "output_tokens_per_s": round(j["eval_count"] / (j["eval_duration"] / 1e9), 2) if j.get("eval_duration") else None,
                 "prompt_tokens_per_s": round(j["prompt_eval_count"] / (j["prompt_eval_duration"] / 1e9), 2) if j.get("prompt_eval_duration") else None,
                 "total_ms": round(j.get("total_duration", 0) / 1e6), "load_ms": round(j.get("load_duration", 0) / 1e6)})
    async with httpx.AsyncClient(timeout=10) as c:
        ps = (await c.get("http://127.0.0.1:11434/api/ps")).json()
        ver = (await c.get("http://127.0.0.1:11434/api/version")).json()
    meta = {"date_utc": datetime.now(timezone.utc).isoformat(), "ollama_version": ver.get("version"),
            "loaded": [{k: m.get(k) for k in ("name", "digest", "size", "size_vram", "context_length")} for m in ps.get("models", [])],
            "loader_settings": "ChatOpenAI(base_url loopback, temperature 0.1, max_retries per GROQ_SDK_RETRIES)"}
    json.dump({"_meta": meta, "cases": rows}, open(out, "w", encoding="utf-8", newline="\n"), indent=1, default=str)
    print(json.dumps({"_meta": meta, "cases": rows}, indent=1, default=str))


asyncio.run(main(sys.argv[1]))
