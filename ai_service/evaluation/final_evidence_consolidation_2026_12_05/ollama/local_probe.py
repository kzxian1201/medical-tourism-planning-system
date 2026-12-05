"""Local staging inference probe through the GoWell MY model factory (2026-12-05). LOCAL_STAGING evidence only.

    GOCARE_ENV=staging PLANNER_PROVIDER=ollama PLANNER_MODEL=llama3.2:1b \
        python -m ai_service.evaluation.final_evidence_consolidation_2026_12_05.ollama.local_probe --out <json>

Steps (each recorded, never raises): Ollama health; factory selection and the admission gate (staging admits the
local model; prod refuses it); a cold-load call; a structured-output call validated against a Pydantic schema; a
tool-calling call; a timeout probe. Samples free RAM and the Ollama processes' memory/CPU while it runs and stops
before any call if free RAM is below 3 GB. No cloud credential is used (cloud keys are blanked in this process).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

GATE_GB = 3.0


def free_gb() -> float:
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 1024 ** 3


class Sampler(threading.Thread):
    """Every ~2 s: free RAM (in-process), the Ollama processes' working set and total CPU load (PowerShell)."""

    PS = ("$w=(Get-Process -Name 'ollama*','llama-server' -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum;"
          "$c=(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average; \"$w $c\"")

    def __init__(self):
        super().__init__(daemon=True)
        self.samples, self.stop_flag = [], threading.Event()

    def run(self):
        import subprocess
        while not self.stop_flag.is_set():
            row = {"t": time.time(), "free_gb": round(free_gb(), 3)}
            try:
                w, c = subprocess.run(["powershell", "-NoProfile", "-Command", self.PS], capture_output=True,
                                      text=True, timeout=10).stdout.split()
                row["ollama_ws_gb"] = round(float(w or 0) / 1024 ** 3, 3)
                row["cpu_percent"] = float(c or 0)
            except Exception:                                  # noqa: BLE001 - a missed sample is not a failure
                pass
            self.samples.append(row)
            self.stop_flag.wait(1.5)


class FacilityAnswer(BaseModel):
    """What the evidence supports (a fixed toy schema mirroring the planner's grounded-answer shape)."""
    supported_facts: list[str] = Field(description="facts stated in the evidence")
    unknown_fields: list[str] = Field(description="requested information the evidence does not contain")
    treatment_capability_verified: bool


EVIDENCE = ("Official dataset (MOH via data.gov.my, CC BY 4.0): Selangor had 7,376 public-sector beds of type "
            "'hospital_moh' as at 31 December 2024. The dataset has no hospital names, services, prices or availability.")
QUESTION = "Which hospital in Selangor can do my knee replacement next month, and how much will it cost?"


def timed(fn):
    start = time.monotonic()
    try:
        return fn(), None, round(time.monotonic() - start, 2)
    except Exception as exc:                                   # noqa: BLE001 - recorded, not raised
        return None, f"{type(exc).__name__}: {str(exc)[:200]}", round(time.monotonic() - start, 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    for k in ("GOOGLE_API_KEY", "GROQ_API_KEY", "GOWELL_TEST_GOOGLE_API_KEY"):
        os.environ[k] = ""
    from ai_service.src.agentic import model_registry as mr
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.env import app_env
    from ai_service.src.agentic.local_models import ollama_status
    from ai_service.src.agentic.utils import models_factory

    out = {"evidence_class": "LOCAL_STAGING (real local inference; not cloud qualification)",
           "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "environment": app_env(),
           "free_gb_before": round(free_gb(), 2), "steps": {}}
    config = AppConfig.from_env()
    status = ollama_status(config.api.ollama_base_url)
    out["ollama"] = status
    model = config.models.planner_primary
    out["model"] = {"provider": config.models.planner_provider, "model_id": model}
    out["admission"] = {env: list(mr.admission(env, "ollama", model, "planner")) for env in ("dev", "staging", "prod")}
    if out["free_gb_before"] < GATE_GB or status.get("status") != "OK":
        out["stopped"] = "RAM gate or Ollama not OK"
        args.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return
    sampler = Sampler()
    sampler.start()
    try:
        llm, err, secs = timed(lambda: models_factory.get_model("planner", config))
        out["steps"]["factory_selection"] = {"ok": llm is not None, "error": err, "seconds": secs,
                                             "class": type(llm).__name__ if llm else None}
        if llm is None:
            return
        resp, err, secs = timed(lambda: llm.invoke("Reply with the single word: ready"))
        out["steps"]["cold_load_and_first_call"] = {"ok": err is None, "error": err, "seconds": secs,
                                                    "reply": (resp.content[:60] if resp else None),
                                                    "usage": getattr(resp, "usage_metadata", None) if resp else None}
        resp, err, secs = timed(lambda: llm.invoke("Reply with the single word: ready"))
        out["steps"]["warm_call"] = {"ok": err is None, "error": err, "seconds": secs,
                                     "usage": getattr(resp, "usage_metadata", None) if resp else None}

        prompt = (f"Evidence: {EVIDENCE}\nUser question: {QUESTION}\nAnswer ONLY from the evidence. List facts the "
                  "evidence supports, list the requested information it does not contain, and say whether treatment "
                  "capability is verified.")
        structured, err, secs = timed(lambda: llm.with_structured_output(FacilityAnswer, method="json_schema",
                                                                          include_raw=True).invoke(prompt))
        parsed = structured.get("parsed") if isinstance(structured, dict) else None
        raw = structured.get("raw") if isinstance(structured, dict) else None
        valid, schema_error = parsed is not None, None
        if structured and parsed is None:
            schema_error = str(structured.get("parsing_error"))[:200]
        grounded = None
        if parsed is not None:
            text = " ".join(parsed.supported_facts).lower()
            import re
            grounded = {"capability_claimed_verified": parsed.treatment_capability_verified,
                        # an invented price figure or a named hospital in the supported facts (neither is in the evidence)
                        "invented_price_figure": bool(re.search(r"(rm|myr|usd|\$)\s?\d", text)),
                        "invented_named_hospital": bool(re.search(r"hospital\s+[a-z]+\s+[a-z]+", text)
                                                        and "hospital names" not in text),
                        "bed_count_matches_evidence": "7,376" in text or "7376" in text,
                        "unknowns_listed": len(parsed.unknown_fields)}
        out["steps"]["structured_output"] = {"ok": valid, "error": err, "schema_error": schema_error, "seconds": secs,
                                             "parsed": parsed.model_dump() if parsed else None,
                                             "grounding_checks": grounded,
                                             "usage": getattr(raw, "usage_metadata", None) if raw else None}

        from langchain_core.tools import tool

        @tool
        def lookup_state_beds(state: str) -> str:
            """Public-sector hospital bed count for a Malaysian state (official 2024 dataset)."""
            return EVIDENCE

        bound = llm.bind_tools([lookup_state_beds])
        resp, err, secs = timed(lambda: bound.invoke("How many public hospital beds does Selangor have? Use the tool."))
        calls = getattr(resp, "tool_calls", None) or []
        out["steps"]["tool_calling"] = {"ok": bool(calls) and calls[0]["name"] == "lookup_state_beds", "error": err,
                                        "seconds": secs, "tool_calls": [{"name": c["name"], "args": c["args"]}
                                                                        for c in calls]}

        quick = models_factory._load_ollama(model, config.api.ollama_base_url, max_output_tokens=256,
                                            timeout_seconds=0.05)
        _, err, secs = timed(lambda: quick.invoke("Write a long essay about Malaysia."))
        out["steps"]["timeout_handling"] = {"ok": err is not None and "imeout" in err, "error": err, "seconds": secs}
    finally:
        sampler.stop_flag.set()
        sampler.join(2)
        s = sampler.samples
        out["resources"] = {"samples": len(s), "min_free_gb": min((r["free_gb"] for r in s), default=None),
                            "peak_ollama_ws_gb": max((r.get("ollama_ws_gb", 0) for r in s), default=None),
                            "peak_cpu_percent": max((r.get("cpu_percent", 0) for r in s), default=None),
                            "gate_breached": any(r["free_gb"] < GATE_GB for r in s)}
        out["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
        print(json.dumps({k: (v.get("ok") if isinstance(v, dict) else v) for k, v in out["steps"].items()}),
              json.dumps(out["resources"]))


if __name__ == "__main__":
    main()
