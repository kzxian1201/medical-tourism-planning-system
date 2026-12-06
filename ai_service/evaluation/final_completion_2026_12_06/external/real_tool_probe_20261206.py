"""REAL_EXTERNAL probe of GoWell MY's own tool objects (2026-12-06). Owner-authorised; shared budget USD 10.

Synthetic, non-personal inputs only. Caps: Serper <= 9 requests (8 valid + 1 invalid-key), currency <= 4,
Open-Meteo <= 6 (geocode + forecast). Flights: 0 calls (pricing not establishable). Keys are read by the tools
from the environment and never printed or written; the output is scanned for the key values before it is saved.
Run from the repository root:  .venv/Scripts/python.exe <this file> <out.json>
"""
import asyncio, json, os, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv
load_dotenv(".env", override=False)          # existing credential source; nothing is printed

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools import external_contract as xc
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool

CAP = {"serper": 9, "currency": 4, "open_meteo_tool_calls": 3}
SEARCH = [
    ("S1_general_travel", {"query": "Malaysia visa requirements for Indonesian citizens", "num_results": 5}),
    ("S2_medical_tourism_body", {"query": "Malaysia Healthcare Travel Council", "num_results": 5}),
    ("S3_airport_transfer", {"query": "KLIA Ekspres to KL Sentral journey time", "num_results": 5}),
    ("S4_news_recency", {"query": "Malaysia medical tourism", "num_results": 5, "search_type": "news",
                         "time_period": "past_month"}),
    ("S5_site_operator", {"query": "site:data.gov.my hospital beds", "num_results": 5}),
    ("S6_exclusion", {"query": "medical tourism Malaysia", "num_results": 5, "exclude_sites": ["wikipedia.org"]}),
    ("S7_empty_expected", {"query": "zqxv9 gowellprobe nonexistentterm 7f3k2 qwplm", "num_results": 5}),
    ("S8_duplicate_of_S2", {"query": "Malaysia Healthcare Travel Council", "num_results": 5}),
]
CURRENCY = [
    ("C1_usd_myr", {"amount": 1000, "base_currency": "USD", "target_currency": "MYR"}),
    ("C2_idr_myr", {"amount": 15000000, "base_currency": "IDR", "target_currency": "MYR"}),
    ("C3_unsupported_code", {"amount": 10, "base_currency": "USD", "target_currency": "XYZ"}),
    ("C4_same_currency_no_network", {"amount": 10, "base_currency": "MYR", "target_currency": "MYR"}),
]
soon = (datetime.now(timezone.utc).date() + timedelta(days=4)).isoformat()
WEATHER = [
    ("W1_kl_valid", {"destination": "Kuala Lumpur", "date": soon}),
    ("W2_unknown_place", {"destination": "Zzqxv Gowellprobe Nowhere", "date": soon}),
    ("W3_far_future_date", {"destination": "Kuala Lumpur", "date": "2027-06-01"}),
]


async def timed(tool, args):
    t = time.perf_counter()
    try:
        out = await tool.ainvoke(args)
        err = None
    except Exception as e:                       # tool raised instead of returning a typed result
        out, err = None, f"{type(e).__name__}: {str(e)[:200]}"
    return out, round((time.perf_counter() - t) * 1000, 1), err


def dump(x):
    if x is None:
        return None
    if hasattr(x, "model_dump"):
        return x.model_dump()
    return x if isinstance(x, (dict, list, str, int, float)) else str(x)


async def main(out_path):
    os.environ["EXTERNAL_TOOLS"] = "live"
    os.environ["EXTERNAL_TOOLS_ALLOW"] = ("google.serper.dev,open.er-api.com,api.open-meteo.com,"
                                          "geocoding-api.open-meteo.com")
    cfg = AppConfig.from_env()
    web, fx, wx = create_web_research_tool(cfg), create_currency_converter_tool(cfg), create_get_weather_data_tool(cfg)
    calls = {"serper": 0, "currency": 0, "open_meteo_tool_calls": 0}
    rows = {"search": [], "currency": [], "weather": [], "failure_modes": []}
    started = datetime.now(timezone.utc).isoformat()

    for cid, args in SEARCH:
        if calls["serper"] >= CAP["serper"] - 1:
            break
        calls["serper"] += 1
        out, ms, err = await timed(web, args)
        res = xc.from_web_output(out, args, ms) if err is None else None
        urls = [i.get("url") for i in (res.items if res else []) if i.get("url")]
        rows["search"].append({"case": cid, "args": args, "latency_ms": ms, "exception": err,
                               "result": dump(res), "checks": {
                                   "items": len(urls), "https": sum(u.startswith("https://") for u in urls),
                                   "wikipedia_present": sum("wikipedia.org" in u for u in urls),
                                   "off_domain_for_site_operator": sum("data.gov.my" not in u for u in urls),
                                   "urls": urls}})
    for cid, args in CURRENCY:
        net = args["base_currency"] != args["target_currency"]
        if net and calls["currency"] >= CAP["currency"] - 1:
            break
        calls["currency"] += int(net)
        out, ms, err = await timed(fx, args)
        rows["currency"].append({"case": cid, "args": args, "latency_ms": ms, "exception": err,
                                 "raw": dump(out), "result": dump(xc.from_currency_output(out, args, ms)) if err is None else None})
    for cid, args in WEATHER:
        calls["open_meteo_tool_calls"] += 1
        out, ms, err = await timed(wx, args)
        rows["weather"].append({"case": cid, "args": args, "latency_ms": ms, "exception": err, "result": dump(out)})

    # F1 real timeout: a 1 ms timeout on a real currency request (free endpoint).
    orig = async_http.request
    async def tiny_timeout(method, url, *, timeout=None, **kw):
        return await orig(method, url, timeout=0.001, **kw)
    async_http.request = tiny_timeout
    calls["currency"] += 1
    out, ms, err = await timed(fx, {"amount": 5, "base_currency": "EUR", "target_currency": "MYR"})
    async_http.request = orig
    rows["failure_modes"].append({"case": "F1_real_timeout_currency", "latency_ms": ms, "exception": err, "raw": dump(out)})

    # F2 authentication failure: a deliberately invalid Serper key (rejected by the provider; no credit expected).
    real = os.environ.get("SERPER_API_KEY")
    os.environ["SERPER_API_KEY"] = "gowell-invalid-test-key-000000000000"
    bad_web = create_web_research_tool(AppConfig.from_env())
    calls["serper"] += 1
    out, ms, err = await timed(bad_web, {"query": "authentication failure check", "num_results": 1})
    if real is not None:
        os.environ["SERPER_API_KEY"] = real
    rows["failure_modes"].append({"case": "F2_serper_invalid_key", "latency_ms": ms, "exception": err,
                                  "result": dump(xc.from_web_output(out, {"query": "auth"}, ms)) if err is None else None})

    # F3 allow-list refusal: Serper host removed; refused before any socket (0 calls).
    os.environ["EXTERNAL_TOOLS_ALLOW"] = "open.er-api.com"
    out, ms, err = await timed(web, {"query": "allow-list refusal check", "num_results": 1})
    rows["failure_modes"].append({"case": "F3_host_outside_allow_list", "latency_ms": ms, "exception": err,
                                  "result": dump(xc.from_web_output(out, {"query": "x"}, ms)) if err is None else None})

    # F4 switch off: EXTERNAL_TOOLS unset -> stub mode, no network (0 calls).
    os.environ.pop("EXTERNAL_TOOLS", None)
    out, ms, err = await timed(fx, {"amount": 5, "base_currency": "USD", "target_currency": "MYR"})
    rows["failure_modes"].append({"case": "F4_switch_unset_stub_mode", "latency_ms": ms, "exception": err, "raw": dump(out)})

    report = {"_meta": {"started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
                        "evidence_class": "REAL_EXTERNAL (project tool objects through async_http; synthetic inputs)",
                        "calls_made": calls, "caps": CAP, "flight_calls": 0,
                        "data_sent": "synthetic search strings, currency codes, a city name and a date"}, **rows}
    text = json.dumps(report, indent=1, ensure_ascii=False, default=str)
    secrets = [v for k, v in os.environ.items() if k.endswith(("_API_KEY", "_KEY")) and v and len(v) >= 12]
    leaked = sum(1 for v in secrets if v in text)
    report["_meta"]["secret_values_found_in_output"] = leaked
    if leaked:
        print("REFUSING TO SAVE: a credential value appears in the output"); return
    Path(out_path).write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str) + "\n",
                              encoding="utf-8", newline="\n")
    print(json.dumps({"calls": calls, "leaked": leaked,
                      "search": [(r["case"], (r["result"] or {}).get("status"), r["latency_ms"], r["checks"]["items"])
                                 for r in rows["search"]],
                      "currency": [(r["case"], (r["result"] or {}).get("status"), r["latency_ms"]) for r in rows["currency"]],
                      "weather": [(r["case"], r["latency_ms"], str(r["result"])[:120], r["exception"]) for r in rows["weather"]],
                      "failures": [(r["case"], r["latency_ms"], str(r.get("result") or r.get("raw"))[:160], r["exception"])
                                   for r in rows["failure_modes"]]}, indent=1, default=str))


asyncio.run(main(sys.argv[1]))
