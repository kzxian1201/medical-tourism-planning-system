"""Real-provider recheck of the error paths changed on 2026-12-06 (free calls only).

R1 Open-Meteo, Kuala Lumpur, a date inside the window   -> SUCCESS (control)
R2 Open-Meteo, a date beyond the forecast window          -> typed "No forecast..." (real HTTP 400), no traceback
R3 Serper with a deliberately invalid key                 -> AUTH (real 401/403); rejected, so no credit expected
No valid Serper query is sent. Output: JSON with statuses, messages, categories, latency and log-record checks.
Usage: python probe.py <out.json>
"""
import asyncio
import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

os.environ.update({"EXTERNAL_TOOLS": "live", "PYTHON_DOTENV_DISABLED": "1",
                   "EXTERNAL_TOOLS_ALLOW": "google.serper.dev,geocoding-api.open-meteo.com,api.open-meteo.com"})

from ai_service.src.agentic.config import AppConfig  # noqa: E402
from ai_service.src.agentic.tools.external_contract import from_web_output  # noqa: E402
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool  # noqa: E402
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool  # noqa: E402

records = []


class Keep(logging.Handler):
    def emit(self, record):
        records.append(record)


logging.getLogger().addHandler(Keep())
INVALID = "gowell-invalid-test-key-000000000000"


async def timed(coro):
    t = time.perf_counter()
    out = await coro
    return out, round((time.perf_counter() - t) * 1000)


async def main():
    rows = []
    weather = create_get_weather_data_tool(AppConfig.from_env())
    for case, day in (("R1_weather_in_window", (date.today() + timedelta(days=3)).isoformat()),
                      ("R2_weather_beyond_window", (date.today() + timedelta(days=200)).isoformat())):
        before = len(records)
        out, ms = await timed(weather.ainvoke({"destination": "Kuala Lumpur", "date": day}))
        new = records[before:]
        rows.append({"case": case, "date": day, "status": out.status.value, "message": out.message,
                     "error": out.error, "latency_ms": ms,
                     "log_tracebacks": sum(1 for r in new if r.exc_info), "log_lines": len(new)})
    config = AppConfig.from_env()
    config.api.serper_api_key = INVALID
    search = create_web_research_tool(config)
    before = len(records)
    out, ms = await timed(search.ainvoke({"query": "KLIA airport transfer"}))
    new = records[before:]
    rows.append({"case": "R3_serper_invalid_key", "status": out.status.value, "error": out.error,
                 "category": from_web_output(out, {"query": "KLIA airport transfer"}).error_category,
                 "latency_ms": ms, "log_tracebacks": sum(1 for r in new if r.exc_info),
                 "key_in_output_or_logs": INVALID in json.dumps(rows) + "".join(r.getMessage() for r in new)})
    out = {"_meta": {"date": datetime.now(timezone.utc).isoformat(), "evidence_class": "REAL_EXTERNAL",
                     "billable_calls": 0, "note": "no valid Serper query sent; invalid key rejected by provider"},
           "cases": rows}
    with open(sys.argv[1], "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps([{k: r.get(k) for k in ("case", "status", "category", "log_tracebacks")} for r in rows]))


asyncio.run(main())
