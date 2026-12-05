"""Master completion sprint 2026-12-05: one minimal call per Gemini planner candidate (testing key only).

Reads only GOWELL_TEST_GOOGLE_API_KEY from .env (never printed). Max 3 calls, max_output_tokens 64.
Worst case: 3 x (50 in + 64 out) tokens at <= USD 0.75/3.75 per 1M = < USD 0.001.
"""
import json, sys, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).with_name("connectivity_probe_2026-12-05.json")
MODELS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]


def test_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("GOWELL_TEST_GOOGLE_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("testing key missing")


def main():
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=test_key())
    rows = []
    for m in MODELS:
        t0 = time.perf_counter()
        row = {"model": m, "at": datetime.now(timezone.utc).isoformat()}
        try:
            r = client.models.generate_content(
                model=m, contents="Reply with the single word OK.",
                config=types.GenerateContentConfig(max_output_tokens=64))
            u = r.usage_metadata
            row.update(status="SUCCESS", text=(r.text or "")[:20],
                       input_tokens=getattr(u, "prompt_token_count", None),
                       output_tokens=(getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0))
        except Exception as e:  # provider error: record class and status code only
            row.update(status="ERROR", error_class=type(e).__name__, code=getattr(e, "code", None),
                       message=str(e)[:160])
        row["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        rows.append(row)
        print(row["model"], row["status"], row.get("code"), row["latency_ms"])
    OUT.write_text(json.dumps({"evidence_class": "REAL_LIVE", "requests": len(rows), "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
