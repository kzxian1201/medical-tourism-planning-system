"""Real local-model agent -> MCP probe (2026-12-06).

The real travel-logistics agent (create_agent, project tool list) runs on the local Ollama model (staging, no cloud
key). MCP fetch is enabled with the official server in an isolated venv. The model decides whether to call
fetch_webpage. At most 2 prompts, each bounded by the agent's own model and tool call limits. Writes a JSON summary
(no page text beyond 200 characters, no secrets).

Usage: python probe.py <mcp-venv python> <out.json>
"""
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone

MCP_PY, OUT = sys.argv[1], sys.argv[2]
os.environ.update({
    "GOCARE_ENV": "staging", "GOCARE_DEMO_MODE": "0", "PLANNER_PROVIDER": "ollama", "PLANNER_MODEL": "llama3.2:1b",
    "VERIFIER_PROVIDER": "ollama", "VERIFIER_MODEL": "llama3.2:1b", "CURATOR_PROVIDER": "ollama",
    "CURATOR_MODEL": "llama3.2:1b", "GOWELL_PIN_MODELS": "1", "ENABLE_MODEL_SUMMARIZATION": "0",
    "POSTGRES_URI": "", "GOOGLE_API_KEY": "", "GROQ_API_KEY": "", "SERPER_API_KEY": "",
    "EXTERNAL_TOOLS": "live", "EXTERNAL_TOOLS_ALLOW": "www.example.com,en.wikipedia.org",
    "GOWELL_MCP_FETCH_PYTHON": MCP_PY, "PYTHON_DOTENV_DISABLED": "1"})

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402

from ai_service.src.agentic.agents.travel_logistics_agent import create_logistics_agent  # noqa: E402
from ai_service.src.agentic.config import AppConfig  # noqa: E402

PROMPTS = [
    "Before planning, call the fetch_webpage tool with url https://www.example.com/ and tell me what the page says. "
    "Then return the logistics plan.",
    "Use fetch_webpage on https://en.wikipedia.org/wiki/Kuala_Lumpur_International_Airport to read about KLIA "
    "transport, then plan an airport transfer for a wheelchair user arriving at KLIA.",
]


async def one(prompt):
    config = AppConfig.from_env()
    config.demo_mode = False
    agent = create_logistics_agent(config)
    t = time.perf_counter()
    row = {"prompt": prompt}
    try:
        result = await agent.ainvoke({"messages": [HumanMessage(content=prompt)]})
        msgs = result["messages"]
        calls = [c for m in msgs if isinstance(m, AIMessage) for c in (m.tool_calls or [])]
        row["tool_calls"] = [{"name": c["name"], "args": c["args"]} for c in calls]
        row["tool_results"] = []
        for m in msgs:
            if isinstance(m, ToolMessage):
                entry = {"name": m.name, "status": m.status}
                if m.name == "fetch_webpage":
                    try:
                        p = json.loads(m.content)
                        entry.update({"result_status": p["result"]["status"],
                                      "verification_status": p["result"]["verification_status"],
                                      "failure_source": p.get("failure_source"), "attempts": p.get("attempts"),
                                      "discovered_tools": p["mcp"].get("discovered_tools"),
                                      "content_excerpt": (p.get("content") or "")[:200]})
                    except Exception as exc:  # noqa: BLE001
                        entry["parse_error"] = type(exc).__name__
                row["tool_results"].append(entry)
        sr = result.get("structured_response")
        row["structured_response_status"] = getattr(getattr(sr, "status", None), "value", None)
        row["outcome"] = "completed"
    except Exception as exc:  # noqa: BLE001 - recorded
        row["outcome"] = f"error: {type(exc).__name__}: {str(exc)[:200]}"
    row["seconds"] = round(time.perf_counter() - t, 1)
    return row


async def main():
    rows = [await one(p) for p in PROMPTS]
    out = {"_meta": {"date": datetime.now(timezone.utc).isoformat(), "model": "ollama llama3.2:1b (local, staging)",
                     "agent": "travel_logistics (real create_logistics_agent)", "mcp": "official mcp-server-fetch",
                     "cloud_keys": "empty"}, "runs": rows}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps([{k: r.get(k) for k in ("outcome", "seconds")} | {"calls": [c["name"] for c in r.get(
        "tool_calls", [])]} for r in rows]))


asyncio.run(main())
