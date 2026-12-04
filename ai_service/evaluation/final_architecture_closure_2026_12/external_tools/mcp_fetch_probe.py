"""MCP compatibility probe: official `mcp-server-fetch` (stdio) vs a direct HTTP fetch (2026-12-04).

Runs in the ISOLATED mcp-venv (not the project .venv), started with ``python -I``:

  <mcp-venv>/Scripts/python.exe -I mcp_fetch_probe.py --out <results json>

What it does (read-only; public URLs; no project data, no credential, no repository access is given to the server):
  1. starts ``python -m mcp_server_fetch`` over stdio with a minimal environment (no secrets), pure-Python extraction
     (``--no-readability-js``: no Node/npm), an explicit host allow-list and a 15 s timeout;
  2. lists the tools and validates the ``fetch`` input schema;
  3. calls ``fetch`` on a fixed synthetic case set (valid pages, 404, DNS failure, private address, host outside the
     allow-list, malformed URL) and records status, latency, length, title/date presence;
  4. fetches the same public URLs directly with httpx for comparison (same timeout, no robots.txt check).
Nothing is persisted except the results JSON (text excerpts are limited to 200 characters).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import re
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ALLOWED = ["en.wikipedia.org", "www.example.com", "example.com", "www.data.gov.my", "data.gov.my", "127.0.0.1",
           "nonexistent-gowell-probe.invalid"]
CASES = [
    ("valid_airport_page", "https://en.wikipedia.org/wiki/Kuala_Lumpur_International_Airport", "ok"),
    ("valid_medical_tourism_page", "https://en.wikipedia.org/wiki/Medical_tourism_in_Malaysia", "ok"),
    ("valid_simple_page", "https://www.example.com/", "ok"),
    ("not_found_404", "https://en.wikipedia.org/wiki/GoWell_probe_page_that_does_not_exist_zz", "error"),
    ("dns_failure", "https://nonexistent-gowell-probe.invalid/", "error"),
    ("private_address_refused", "http://127.0.0.1:9/", "error"),
    ("host_outside_allow_list", "https://www.google.com/", "error"),
    ("malformed_url", "not a url", "error"),
]
TIMEOUT_MS = 15000
DATE = re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b|\b\d{1,2} (?:January|February|March|April|May|June|July|August|"
                  r"September|October|November|December) (?:19|20)\d{2}\b")


def _text(result) -> str:
    return "\n".join(getattr(c, "text", "") for c in (result.content or []))


def _summary(text: str) -> dict:
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return {"chars": len(text), "first_line": first[:200], "date_like_strings": len(DATE.findall(text)),
            "truncated_marker": "start_index" in text[-400:]}


async def mcp_run() -> dict:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "mcp_server_fetch", "--no-readability-js", "--timeout-ms", str(TIMEOUT_MS),
              "--allowed-hosts", *ALLOWED],
        env={k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ})
    out = {"server_args": params.args[3:], "cases": []}
    t0 = time.perf_counter()
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            out["startup_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            info = init.server_info                                     # mcp 2.x: snake_case attributes
            out["server_info"] = {"name": info.name, "version": info.version, "protocol": init.protocol_version}
            tools = (await session.list_tools()).tools
            out["tools"] = [{"name": t.name, "input_schema": t.input_schema,
                             "annotations": t.annotations.model_dump() if t.annotations else None} for t in tools]
            schema = next(t.input_schema for t in tools if t.name == "fetch")
            out["schema_check"] = {"required": schema.get("required"),
                                   "properties": sorted(schema.get("properties", {})),
                                   "url_required": "url" in (schema.get("required") or [])}
            for case_id, url, expect in CASES:
                t = time.perf_counter()
                try:
                    res = await session.call_tool("fetch", {"url": url, "max_length": 20000,
                                                            "timeout_ms": TIMEOUT_MS})
                    text, is_error, exc = _text(res), bool(res.is_error), None
                except Exception as e:                                   # noqa: BLE001 - recorded, not raised
                    text, is_error, exc = "", True, type(e).__name__
                ms = round((time.perf_counter() - t) * 1000, 1)
                outcome = "error" if is_error else "ok"
                out["cases"].append({"case": case_id, "url": url, "expected": expect, "outcome": outcome,
                                     "as_expected": outcome == expect, "latency_ms": ms, "exception": exc,
                                     "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                                     **(_summary(text) if not is_error else {"error_excerpt": text[:200]})})
    return out


def direct_run() -> list:
    rows = []
    headers = {"User-Agent": "GoWellMY-eval/1.0 (offline evaluation probe)"}
    with httpx.Client(timeout=TIMEOUT_MS / 1000, follow_redirects=True, headers=headers) as client:
        for case_id, url, _ in CASES:
            if not url.startswith("http") or "127.0.0.1" in url:
                rows.append({"case": case_id, "outcome": "not_attempted (direct baseline has no URL guard)"})
                continue
            t = time.perf_counter()
            try:
                r = client.get(url)
                body = r.text
                title = re.search(r"<title>(.*?)</title>", body, re.S | re.I)
                rows.append({"case": case_id, "outcome": "ok" if r.status_code < 400 else "error",
                             "http_status": r.status_code, "latency_ms": round((time.perf_counter() - t) * 1000, 1),
                             "html_chars": len(body), "title": (title.group(1).strip()[:120] if title else None),
                             "last_modified_header": r.headers.get("last-modified")})
            except httpx.HTTPError as e:
                rows.append({"case": case_id, "outcome": "error", "exception": type(e).__name__,
                             "latency_ms": round((time.perf_counter() - t) * 1000, 1)})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    result = {"_meta": {"date": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
                        "packages": {p: metadata.version(p) for p in ("mcp", "mcp-server-fetch", "httpx")},
                        "evidence_class": "LIVE (public web pages, read-only) via local stdio MCP server",
                        "data_sent": "public URLs only; no project data, no credential"},
              "mcp": asyncio.run(mcp_run()), "direct": direct_run()}
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps({"cases": [(c["case"], c["outcome"], c["as_expected"], c["latency_ms"])
                                for c in result["mcp"]["cases"]], "startup_ms": result["mcp"]["startup_ms"]}))


if __name__ == "__main__":
    main()
