# ai_service/src/agentic/policies/budget_gate.py
"""The pre-travel budget gate for ONE medical plan (P7-RM-24, WS-03 §3 layer L1).

One pure, system-owned function, `budget_gate`, decides whether a medical plan
may go on to travel planning against the profile budget. The medical planner
runs it on every option it returns, and the API runs it again on the card the
user selects and before a travel redo, so a plan that never passed it cannot
reach travel planning by another path.

It is NOT the trip comparison (layer L2, `within_budget` in the budget tool,
owner decision D-14). A plan that passes this gate is never "within budget":
only L2 may say that, and today it cannot (the return flight is never priced).

Rules (all unchanged arithmetic of W2-3 / G-1..G-4):

* cost = midpoint of the quoted range, compared only in the budget currency;
  no exchange rate is used, ever;
* more than BUDGET_TOLERANCE (20 %) over is OVER_TOLERANCE (strict ">"): the
  user has to approve it; at or under 20 % over is WITHIN_TOLERANCE with a note;
* N-1: a cost whose currency the model did not state (no `currency_evidence`
  record) is CURRENCY_UNKNOWN. Money.currency defaults to "USD", so without the
  evidence an unstated currency would silently count as USD. The cost is then
  not compared and the plan never passes.

The function writes nothing and reads nothing but its arguments.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from ..models.currency_evidence import MEDICAL, currency_established, option_key
from .budget import BUDGET_TOLERANCE

# Same values as BUDGET_ABSENT / BUDGET_VALID / BUDGET_INVALID in
# graph/subgraphs/medical_subgraph.py (kept literal here to avoid an import
# cycle; test_ws_c_budget_gate pins that they agree).
READING_ABSENT = "absent"
READING_VALID = "valid"
READING_INVALID = "invalid"

COST_FIELD = "estimated_cost"


class GateState(str, Enum):
    OK = "ok"                                   # cost at or under the budget
    WITHIN_TOLERANCE = "within_tolerance"       # over, but by no more than BUDGET_TOLERANCE
    OVER_TOLERANCE = "over_tolerance"           # more than BUDGET_TOLERANCE over: needs the user's approval
    CURRENCY_MISMATCH = "currency_mismatch"     # stated cost currency differs from the budget currency
    CURRENCY_UNKNOWN = "currency_unknown"       # cost currency was not stated (N-1): not compared
    COST_UNKNOWN = "cost_unknown"               # the plan has no cost: nothing to compare (G-4)
    NO_BUDGET = "no_budget"                     # no budget on the profile (G-4)
    BUDGET_INVALID = "budget_invalid"           # the profile budget can't be used (G-0)


# States in which a plan may go on to travel planning without anyone's approval.
# COST_UNKNOWN and NO_BUDGET are "not checked", never "within budget".
PASSING = frozenset({GateState.OK, GateState.WITHIN_TOLERANCE, GateState.COST_UNKNOWN, GateState.NO_BUDGET})


@dataclass(frozen=True)
class BudgetGateResult:
    state: GateState
    note: Optional[str] = None                  # user-facing text for this plan, None when there is nothing to say
    cost: Optional[float] = None
    cost_currency: Optional[str] = None
    budget: Optional[float] = None
    budget_currency: Optional[str] = None
    over: Optional[float] = None                # cost / budget - 1, only when compared

    @property
    def passes(self) -> bool:
        return self.state in PASSING

    @property
    def needs_approval(self) -> bool:
        return self.state is GateState.OVER_TOLERANCE


def _get(obj: Any, key: str) -> Any:
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def plan_cost(plan: Any):
    """(midpoint, currency as written) of the plan's estimated cost, or (None, None)."""
    cost = _get(plan, COST_FIELD)
    if cost is None:
        return None, None
    low, high = _number(_get(cost, "min")), _number(_get(cost, "max"))
    if low is None or high is None:
        return None, None
    currency = _get(cost, "currency")
    return (low + high) / 2.0, (currency.upper() if isinstance(currency, str) else None)


def over_note(cost: float, cost_currency: str, budget: float, budget_currency: str, over: float) -> str:
    # Same wording as check_budget() in the medical subgraph (W2-3 / G-3).
    return (f"Estimated treatment cost is about {cost:,.0f} {cost_currency}, "
            f"{over:.0%} above your budget of {budget:,.0f} {budget_currency}.")


APPROVAL_TAIL = (f"That is more than {BUDGET_TOLERANCE:.0%} over, so this plan goes on to travel planning "
                 "only if you choose it and confirm.")


def currency_mismatch_message(budget_currency: str, cost_currency: str) -> str:
    return (f"Your budget is in {budget_currency}, but the estimated treatment cost is in {cost_currency}. "
            "GoWell MY does not convert currencies, so the budget could not be checked and travel planning "
            f"has stopped. Enter the budget in {cost_currency} on your Profile page, then start a new plan.")


def currency_mismatch_note(budget_currency: str, cost_currency: str) -> str:
    return (f"Budget not checked for this plan: its cost is in {cost_currency} and your budget is in "
            f"{budget_currency}. GoWell MY does not convert currencies, so this plan can't go on to travel planning.")


def currency_unknown_message(budget_currency: str) -> str:
    return ("The estimated treatment cost did not say which currency it is in, so it could not be compared "
            f"with your budget in {budget_currency}. GoWell MY does not guess currencies, so travel planning has "
            "stopped. Start a new plan to get new hospital options, or clear the budget on your Profile page "
            "first and then start a new plan.")


def currency_unknown_note(budget_currency: str) -> str:
    return ("Budget not checked for this plan: its cost was given without a currency, so it can't be compared "
            f"with your budget in {budget_currency} and this plan can't go on to travel planning.")


def budget_gate(plan: Any, reading: Any, currency_evidence: Any) -> BudgetGateResult:
    """Gate one medical plan against the profile budget reading.

    `reading` is a medical_subgraph.BudgetReading (state, ceiling, currency).
    `currency_evidence` is the system-owned state key of the same name.
    """
    state = getattr(reading, "state", None)
    if state == READING_INVALID:
        return BudgetGateResult(GateState.BUDGET_INVALID)
    if state != READING_VALID:
        return BudgetGateResult(GateState.NO_BUDGET)
    budget, budget_currency = float(reading.ceiling), str(reading.currency).upper()

    cost, cost_currency = plan_cost(plan)
    if cost is None:
        return BudgetGateResult(GateState.COST_UNKNOWN, budget=budget, budget_currency=budget_currency)

    # N-1: only a currency the parsed output stated is a currency. A missing
    # record (no id, duplicate id, older checkpoint) is never evidence.
    if not currency_established(currency_evidence, MEDICAL, option_key(MEDICAL, plan), COST_FIELD, cost_currency):
        return BudgetGateResult(GateState.CURRENCY_UNKNOWN, currency_unknown_note(budget_currency),
                                cost=cost, budget=budget, budget_currency=budget_currency)

    if cost_currency != budget_currency:
        return BudgetGateResult(GateState.CURRENCY_MISMATCH, currency_mismatch_note(budget_currency, cost_currency),
                                cost=cost, cost_currency=cost_currency, budget=budget,
                                budget_currency=budget_currency)

    known = dict(cost=cost, cost_currency=cost_currency, budget=budget, budget_currency=budget_currency)
    if cost <= budget:
        return BudgetGateResult(GateState.OK, **known)
    over = cost / budget - 1
    note = over_note(cost, cost_currency, budget, budget_currency, over)
    if over > BUDGET_TOLERANCE:
        return BudgetGateResult(GateState.OVER_TOLERANCE, f"{note} {APPROVAL_TAIL}", over=over, **known)
    return BudgetGateResult(GateState.WITHIN_TOLERANCE, note, over=over, **known)
