"""Bounded LIVE probe of the real web-search and currency tools (final architecture sprint, 2026-12-04).

Runs the project's own LangChain tools (`web_research_tool`, `currency_converter`) through `async_http` with the
external-tool switch set to live for exactly two hosts (google.serper.dev, open.er-api.com). Synthetic, non-personal
queries only; read-only; no project data is sent. Hard call caps: 7 Serper queries (prepaid credits, 1 credit each),
3 currency lookups (free open endpoint). Flight search is NOT called (see FLIGHT below). Keys are read by the tools
from the environment and never printed or written.

Usage (repository root):
  .venv/Scripts/python.exe -m ai_service.evaluation.final_architecture_closure_2026_12.external_tools.live_tool_probe
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.tools import external_contract as xc
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool

OUT = Path(__file__).resolve().parent / "results" / "live_tool_probe_2026-12-04.json"
MAX_SERPER_CALLS, MAX_CURRENCY_CALLS = 7, 3

SEARCH_CASES = [
    ("general_travel", {"query": "Malaysia tourist visa requirements", "num_results": 5}),
    ("medical_tourism", {"query": "Malaysia Healthcare Travel Council medical tourism", "num_results": 5}),
    ("public_airport", {"query": "Kuala Lumpur International Airport KLIA Ekspres to city", "num_results": 5}),
    ("recency_news", {"query": "Malaysia medical tourism", "num_results": 5, "search_type": "news",
                      "time_period": "past_month"}),
    ("domain_restricted_via_operator", {"query": "site:data.gov.my hospital beds Malaysia", "num_results": 5}),
    ("exclusion_filter", {"query": "medical tourism Malaysia", "num_results": 5, "exclude_sites": ["wikipedia.org"]}),
    ("unanswerable", {"query": "zqxv9 gowellprobe nonexistentterm 7f3k2 qwplm", "num_results": 5}),
]
CURRENCY_CASES = [
    ("usd_to_myr", {"amount": 1000, "base_currency": "USD", "target_currency": "MYR"}),
    ("myr_to_sgd", {"amount": 500, "base_currency": "MYR", "target_currency": "SGD"}),
    ("unsupported_code", {"amount": 10, "base_currency": "USD", "target_currency": "XYZ"}),
    ("same_currency_no_network", {"amount": 10, "base_currency": "MYR", "target_currency": "MYR"}),
]
FLIGHT = {
    "status": "BLOCKED",
    "reason": ("RapidAPI 'sky-scanner3' is a third-party API (not Skyscanner's official Travel API, which is "
               "partner-approval only); the subscribed plan, its quota and whether overage is billed could not be "
               "read (pricing page did not render), so no enforceable budget exists; data rights of the "
               "redistributed fares are not established. Duffel test mode needs an account and token that do not "
               "exist. Kiwi.com MCP: publisher and terms could not be verified (endpoint returned 405 to a read; "
               "install repo owned by a third party). No call was made."),
}


async def _timed(tool, args):
    t = time.perf_counter()
    out = await tool.ainvoke(args)
    return out, round((time.perf_counter() - t) * 1000, 1)


def _search_checks(case_id, args, result: xc.ExternalToolResult) -> dict:
    urls = [i["url"] for i in result.items if i.get("url")]
    checks = {"items": len(result.items), "https_urls": sum(u.startswith("https://") for u in urls),
              "with_snippet": sum(bool(i.get("snippet")) for i in result.items),
              "with_date": sum(bool(i.get("date")) for i in result.items)}
    if case_id == "exclusion_filter":
        checks["excluded_domain_present"] = sum("wikipedia.org" in u for u in urls)
    if case_id == "domain_restricted_via_operator":
        checks["off_domain_results"] = sum("data.gov.my" not in u for u in urls)
    return checks


async def main() -> dict:
    os.environ["EXTERNAL_TOOLS"] = "live"
    os.environ["EXTERNAL_TOOLS_ALLOW"] = "google.serper.dev,open.er-api.com"
    config = AppConfig.from_env()
    web, fx = create_web_research_tool(config), create_currency_converter_tool(config)
    rows, calls = {"search": [], "currency": []}, {"serper": 0, "currency": 0}
    for case_id, args in SEARCH_CASES:
        if calls["serper"] >= MAX_SERPER_CALLS:
            break
        calls["serper"] += 1
        out, ms = await _timed(web, args)
        res = xc.from_web_output(out, args, ms)
        rows["search"].append({"case": case_id, "result": res.model_dump(),
                               "checks": _search_checks(case_id, args, res)})
    for case_id, args in CURRENCY_CASES:
        network = args["base_currency"] != args["target_currency"]
        if network and calls["currency"] >= MAX_CURRENCY_CALLS:
            break
        calls["currency"] += int(network)
        out, ms = await _timed(fx, args)
        rows["currency"].append({"case": case_id, "result": xc.from_currency_output(out, args, ms).model_dump()})
    # Policy path: a host outside the allow-list is refused before any socket (no call made).
    os.environ["EXTERNAL_TOOLS_ALLOW"] = "open.er-api.com"
    out, ms = await _timed(web, {"query": "allow-list refusal check", "num_results": 1})
    rows["search_refused_by_allow_list"] = xc.from_web_output(out, {"query": "allow-list refusal check"}, ms).model_dump()
    report = {"_meta": {"date": datetime.now(timezone.utc).isoformat(), "evidence_class":
                        "LIVE (Serper web search, ExchangeRate-API open endpoint); real project tools; synthetic "
                        "queries", "calls_made": calls, "caps": {"serper": MAX_SERPER_CALLS,
                                                                 "currency": MAX_CURRENCY_CALLS},
                        "cost": "Serper: <= 7 prepaid credits (USD <= 0.007 at the highest listed rate); currency: "
                                "free", "data_sent": "synthetic queries and currency codes only"},
              **rows, "flight": FLIGHT}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    r = asyncio.run(main())
    print(json.dumps({"calls": r["_meta"]["calls_made"],
                      "search": [(x["case"], x["result"]["status"], x["result"]["latency_ms"], x["checks"])
                                 for x in r["search"]],
                      "currency": [(x["case"], x["result"]["status"], x["result"]["freshness"],
                                    x["result"]["latency_ms"]) for x in r["currency"]],
                      "refused": (r["search_refused_by_allow_list"]["status"],
                                  r["search_refused_by_allow_list"]["error_category"])}, indent=1))
