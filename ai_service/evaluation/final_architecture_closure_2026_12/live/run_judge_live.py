"""Live Independent Judge run (Groq openai/gpt-oss-120b), final architecture sprint 2026-12-04.

Wraps the unchanged `independent_eval_v2/run_v2.py --live` (blind prompt, deterministic precedence, DISPUTED on
disagreement) with every guard it requires, then records the CostGuard ledger (provider-reported tokens, cost) and
wall-clock latency. Synthetic judge fixtures only; the prompt never contains the reference label (tested).
Caps: 14 calls (= cases), USD 0.10. Price: Groq docs/models, read 2026-12-04: USD 0.33 in / 0.71 out per 1M.

Usage (repository root):
  .venv/Scripts/python.exe -m ai_service.evaluation.final_architecture_closure_2026_12.live.run_judge_live
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

OUT = Path(__file__).resolve().parent / "judge"
PACE_SECONDS = 20
PRICING = {"openai/gpt-oss-120b": {"input_per_1m": 0.33, "output_per_1m": 0.71}}


def main() -> None:
    os.environ.update({"GOWELL_LIVE_EVAL_AUTHORIZED": "independent_eval_v2", "GOWELL_PIN_MODELS": "1",
                       "GOWELL_MAX_COST": "0.10", "GOWELL_MODEL_CALL_CAP": "14",
                       "GOWELL_PRICING_JSON": json.dumps(PRICING), "GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING": "1",
                       "POSTGRES_URI": ""})
    from ai_service.evaluation.independent_eval_v2 import run_v2
    from ai_service.src.agentic.cost_guard import CostGuard
    # Attempt 3 (2026-12-04): attempt 2 sent the 14 calls back to back and 9 hit Groq HTTP 429 (rate limit). The
    # same unchanged runner and prompt are used; only the calls are paced (PACE_SECONDS between them).
    real_live_invoke = run_v2.live_invoke

    def paced_live_invoke():
        invoke, model_id = real_live_invoke()
        state = {"n": 0}

        def paced(prompt: str) -> str:
            if state["n"]:
                time.sleep(PACE_SECONDS)
            state["n"] += 1
            return invoke(prompt)
        return paced, model_id
    run_v2.live_invoke = paced_live_invoke
    t0 = time.perf_counter()
    code = run_v2.main(["--date", "2026-12-04", "--out", str(OUT), "--live"])
    wall = round((time.perf_counter() - t0) * 1000, 1)
    settled = [r for r in CostGuard.ledger if r.get("event") in ("settled", "bound_exceeded")]
    summary = {"exit_code": code, "wall_ms": wall, "pace_seconds_between_calls": PACE_SECONDS, "calls_settled": len(settled),
               "refusals": [r for r in CostGuard.ledger if r.get("event") == "refused"],
               "input_tokens": sum(r.get("input_tokens", 0) for r in settled),
               "output_tokens": sum(r.get("output_tokens", 0) for r in settled),
               "cost_usd_estimated": round(CostGuard.spent, 6), "pricing": PRICING,
               "pricing_source": "https://console.groq.com/docs/models (Production Models table), read 2026-12-04",
               "token_usage_source": "provider usage_metadata via CostGuard ledger", "ledger": CostGuard.ledger}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "judge_live_cost_ledger_2026-12-04.json").write_text(json.dumps(summary, indent=1, default=str) + "\n",
                                                                encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "ledger"}, indent=1, default=str))


if __name__ == "__main__":
    main()
