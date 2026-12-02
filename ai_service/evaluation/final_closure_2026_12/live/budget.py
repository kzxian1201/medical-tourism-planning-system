"""Cumulative live-evaluation budget for the final closure cycle (owner hard limit USD 10.00).

One ledger file holds every reservation and charge across all live parts of this execution. The working cap is
USD 8.00 (USD 2.00 safety margin under the owner's USD 10.00). A request is refused BEFORE submission when its
worst-case cost would take spent + this bound over the part cap or the overall cap. Costs are computed at the
official paid-tier list price (official pricing page read 2026-12-01); the API does not report a billed amount,
so "actual" means usage-based cost at list price, never an invoice.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

OWNER_HARD_LIMIT_USD = 10.00
WORKING_CAP_USD = 8.00
LEDGER = Path(__file__).resolve().parent / "results" / "budget_ledger.json"
# Official Gemini API paid-tier standard prices, USD per 1M tokens; output price includes thinking tokens
# (aistudio.google.com/docs/pricing, read 2026-12-01; gemini-3.6-flash price valid through 2026-12-31).
PRICING = {"gemini-3.6-flash": {"input_per_1m": 0.75, "output_per_1m": 3.75},
           "gemini-3.5-flash-lite": {"input_per_1m": 0.30, "output_per_1m": 2.50}}
UNPRICED_NOT_CALLED = {"gemini-3.7-flash": "configured planner default; absent from the official pricing page"}
_LOCK = threading.Lock()


class BudgetRefused(RuntimeError):
    pass


def _load():
    if LEDGER.is_file():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {"owner_hard_limit_usd": OWNER_HARD_LIMIT_USD, "working_cap_usd": WORKING_CAP_USD, "entries": []}


def spent(ledger=None, part=None) -> float:
    ledger = ledger or _load()
    return round(sum(e["charged_usd"] for e in ledger["entries"] if part is None or e["part"] == part), 6)


def cost(model, input_tokens, output_tokens) -> float:
    p = PRICING[model]
    return input_tokens * p["input_per_1m"] / 1e6 + output_tokens * p["output_per_1m"] / 1e6


def reserve(part: str, part_cap: float, model: str, input_bound: int, output_bound: int, label: str) -> float:
    if model not in PRICING:
        raise BudgetRefused(f"no official price for {model}: not called")
    bound = cost(model, input_bound, output_bound)
    with _LOCK:
        ledger = _load()
        total, mine = spent(ledger), spent(ledger, part)
        if total + bound > WORKING_CAP_USD or mine + bound > part_cap:
            raise BudgetRefused(f"refused before submission: bound {bound:.4f} would exceed the cap "
                                f"(spent {total:.4f}, part {mine:.4f} of {part_cap})")
    return bound


def charge(part: str, model: str, label: str, bound: float, usage: dict | None, status: str) -> float:
    """Charge usage-based cost at list price; without usage the full bound is charged."""
    if usage and usage.get("prompt") is not None:
        out_tokens = (usage.get("candidates") or 0) + (usage.get("thoughts") or 0)
        amount = cost(model, usage["prompt"], out_tokens)
        basis = "usage_metadata at list price"
    else:
        amount, basis = bound, "no usage reported: full bound charged"
    with _LOCK:
        ledger = _load()
        ledger["entries"].append({"at": datetime.now(timezone.utc).isoformat(), "part": part, "label": label,
                                  "model": model, "bound_usd": round(bound, 6), "charged_usd": round(amount, 6),
                                  "basis": basis, "status": status, "usage": usage})
        LEDGER.parent.mkdir(exist_ok=True)
        LEDGER.write_text(json.dumps(ledger, indent=1) + "\n", encoding="utf-8")
    return amount
