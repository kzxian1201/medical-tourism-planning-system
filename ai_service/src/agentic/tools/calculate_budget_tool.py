# ai_service/src/agentic/tools/calculate_budget_tool.py
"""Budget Lite (E-2): an indicative trip estimate that never hides what it doesn't know.

Rules (owner decisions D-3, D-4, D-4c, D-14; engineering rules of the E-2 brief):

* Unknown is never zero. A missing, boolean, negative or unparseable amount is
  UNKNOWN or INVALID and is not counted; only a genuine numeric 0 is 0.
* A model-reported amount counts only if its currency was stated in the parsed
  output (state["currency_evidence"], written at parse time; see
  models/currency_evidence.py). Otherwise it is shown as reported, uncounted.
* Amounts in a currency other than the comparison currency are kept with their
  own currency and not counted: there is no conversion evidence, so nothing is
  converted and nothing is summed across currencies.
* A KB treatment seed range counts only when the KB field states USD (a *_usd
  field); it is labelled seed data, never a quote.
* Stay length comes only from valid departure and return dates; there is no
  default number of days.
* The flight search is one-way, so the return flight is never priced and the
  estimate stays INCOMPLETE (D-14). An incomplete estimate never blocks the
  final proposal; it is shown as incomplete.
* within_budget: False when the known costs alone (range minimums) already
  exceed the budget; True only when the estimate is complete and within it;
  None otherwise.

The medical 20% budget tolerance (policies/budget.py) is not used here.
"""
from __future__ import annotations
import json
import logging
import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, List, Optional, Tuple
from langchain_core.tools import tool
from ..config import AppConfig
from ..policies import data_governance
from ..models.budget import (BudgetComponent, BudgetResult, BudgetStatus, BudgetValueClass,
                             CalculateBudgetInput, FinancialSummary)
from ..models.common import Money, MoneyRange, OperationStatus
from ..models.currency_evidence import (LOGISTICS, LOGISTICS_KEY, MEDICAL, TRANSFER_FIELD, TRAVEL,
                                        currency_established, option_key)

logger = logging.getLogger(__name__)
# Text that means "no amount". It is UNKNOWN, never 0.
NO_AMOUNT_VALUES = {"", "n/a", "na", "none", "null", "pending", "unknown", "contact for price", "contact for pricing"}

AI = BudgetValueClass.AI_REPORTED_UNVERIFIED
SEED = BudgetValueClass.SEED_RANGE
SYSTEM = BudgetValueClass.SYSTEM_ESTIMATE
UNKNOWN = BudgetValueClass.UNKNOWN
INVALID = BudgetValueClass.INVALID

RETURN_FLIGHT = "return flight"
# D-14 (frozen owner decision): the search is one-way, so RETURN_FLIGHT is always
# missing, budget_status is always INCOMPLETE and within_budget is never True
# (compare_with_budget needs a complete estimate). The note text is unchanged
# because the frontend fixture e5a_demo_workflow.json pins it.
RETURN_FLIGHT_NOTE = "Return flight not priced: the flight search covers the outbound flight only."
AI_NOTE = ("Indicative estimate: prices reported by the planning assistant are not verified quotes "
           "and may change.")


def _safe_dump(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="python")
    if hasattr(value, "dict"):
        return value.dict()
    return value

def _get_value(obj: Any, key: str, default: Any = None) -> Any:
    safe_obj = _safe_dump(obj)
    if isinstance(safe_obj, dict):
        return safe_obj.get(key, default)
    return getattr(safe_obj, key, default)

def _parse_cost(value: Any) -> Optional[float]:
    """A non-negative amount from a number or text, or None when there is none.

    None, booleans, negatives, non-finite numbers and text without a number are
    None (unknown or invalid), never 0. A range such as "$1,000 - $2,000" gives
    its midpoint. The text is not a currency: a "$" says nothing here.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None

    text = str(value).strip().lower()
    if not text or text in NO_AMOUNT_VALUES:
        return None
    if re.search(r"(^|[^\d])-\s*\$?\s*\d", text.replace(" - ", " to ")):
        return None                      # a negative amount
    matches = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
    if not matches:
        return None
    numbers = [float(item) for item in matches]
    return sum(numbers) / len(numbers)

def _given(value: Any) -> bool:
    """Whether an amount was supplied at all (as opposed to left out)."""
    return value is not None and not (isinstance(value, str) and value.strip().lower() in NO_AMOUNT_VALUES)


@dataclass
class _Amount:
    low: Optional[float] = None
    mid: Optional[float] = None
    high: Optional[float] = None
    currency: str = "USD"
    invalid: bool = False

    @property
    def known(self) -> bool:
        return self.mid is not None


def _amount(value: Any) -> _Amount:
    """Amount and currency from a Money / MoneyRange (model or dict) or a legacy number."""
    safe = _safe_dump(value)
    if isinstance(safe, dict):
        currency = str(safe.get("currency") or "USD").upper()
        if "amount" in safe:
            number = _parse_cost(safe.get("amount"))
            return _Amount(number, number, number, currency, invalid=number is None and _given(safe.get("amount")))
        if "min" in safe or "max" in safe:
            low, high = _parse_cost(safe.get("min")), _parse_cost(safe.get("max"))
            bad = (low is None and _given(safe.get("min"))) or (high is None and _given(safe.get("max")))
            if bad or (low is not None and high is not None and low > high):
                return _Amount(currency=currency, invalid=True)
            low = low if low is not None else high
            high = high if high is not None else low
            if low is None:
                return _Amount(currency=currency)
            return _Amount(low, (low + high) / 2.0, high, currency)
        return _Amount(currency=currency, invalid=bool(safe))
    number = _parse_cost(safe)
    return _Amount(number, number, number, "USD", invalid=number is None and _given(safe))

def _get_trip_days(session_state: dict[str, Any], default_days: Optional[int] = None) -> Optional[int]:
    """Nights between the user's departure and return dates, or None.

    Only valid YYYY-MM-DD dates with return after departure count. There is no
    fallback: `default_days` is ignored and kept only so old calls still work.
    """
    profile = _safe_dump(session_state.get("user_profile"))
    trip = profile.get("current_trip") if isinstance(profile, dict) else None
    if not isinstance(trip, dict):
        return None
    departure, return_date = trip.get("departure_date"), trip.get("return_date")
    if not departure or not return_date:
        return None
    try:
        days = (datetime.strptime(str(return_date), "%Y-%m-%d") - datetime.strptime(str(departure), "%Y-%m-%d")).days
    except (TypeError, ValueError):
        logger.warning("Invalid trip dates: departure=%s return=%s", departure, return_date)
        return None
    if days <= 0:
        logger.warning("Invalid trip duration: %s -> %s", departure, return_date)
        return None
    return days

def _accommodation_price(accommodation: Any, days: Optional[int]) -> Tuple[_Amount, Optional[str], str]:
    """(amount, field it came from, how it was worked out)."""
    total = _get_value(accommodation, "total_cost_estimate")
    if total is not None:
        return _amount(total), "total_cost_estimate", "hotel total estimate"
    nightly = _get_value(accommodation, "cost_per_night")
    legacy = False
    if nightly is None:
        # Legacy compatibility fields (USD by name).
        low = _parse_cost(_get_value(accommodation, "min_cost_per_night_usd"))
        high = _parse_cost(_get_value(accommodation, "max_cost_per_night_usd"))
        if low is None and high is None:
            return _Amount(), None, "no hotel price"
        nightly, legacy = {"min": low if low is not None else high, "max": high if high is not None else low,
                           "currency": "USD"}, True
    rate = _amount(nightly)
    field = "min_cost_per_night_usd" if legacy else "cost_per_night"
    if not rate.known:
        return rate, field, "nightly rate"
    if days is None:
        return _Amount(currency=rate.currency), field, "nightly rate, but the stay length is unknown"
    return (_Amount(rate.low * days, rate.mid * days, rate.high * days, rate.currency), field,
            f"{days} nights x nightly rate")

def _calculate_accommodation_cost(accommodation: Any, days: Optional[int]) -> Tuple[Optional[float], str]:
    if accommodation is None:
        return None, "USD"
    amount, _, _ = _accommodation_price(accommodation, days)
    return amount.mid, amount.currency

def _transfer_cost(logistics: Any) -> _Amount:
    """Cost of one airport transfer (canonical Money, or the legacy USD field)."""
    pickup = _get_value(logistics, "airport_pick_up_details")
    transfer = _get_value(pickup, TRANSFER_FIELD)
    if transfer is not None:
        return _amount(transfer)
    legacy = _get_value(pickup, "estimated_cost_per_transfer_usd")
    if legacy is None:
        return _Amount()
    amount = _amount(legacy)
    amount.currency = "USD"
    return amount

def _calculate_logistics_cost(logistics: Any, daily_transport_cost: float, days: Optional[int]) -> Tuple[Optional[float], str]:
    """Two airport transfers plus local transport at the configured daily USD rate.

    None when nothing can be worked out, or when the transfer is priced in another
    currency than the USD daily rate (they are not added up).
    """
    if logistics is None:
        return None, "USD"
    transfer = _transfer_cost(logistics)
    local = max(daily_transport_cost, 0.0) * days if days is not None else None
    if transfer.known and local is not None and transfer.currency != "USD":
        return None, transfer.currency
    parts = [p for p in (transfer.mid * 2.0 if transfer.known else None, local) if p is not None]
    if not parts:
        return None, "USD"
    return sum(parts), transfer.currency if transfer.known else "USD"

def _insurance_candidates(logistics: Any) -> List[Tuple[Any, bool]]:
    """(price value, currency written) for insurance services, structured first."""
    services = _get_value(logistics, "additional_local_services_suggestions")
    found: List[Tuple[Any, bool]] = []
    if isinstance(services, list):
        for service in services:
            safe = _safe_dump(service)
            if not isinstance(safe, dict) or "insur" not in json.dumps(safe, default=str).lower():
                continue
            for key in ("insurance_cost", "premium", "estimated_cost", "cost"):
                if key in safe:
                    value = safe[key]
                    # A free-form dict is kept exactly as the model wrote it, so a
                    # "currency" key there was stated (E-2.0).
                    found.append((value, isinstance(value, dict) and bool(value.get("currency"))))
                    break
    if found or not services:
        return found
    text = str(services).lower()
    for pattern in (r"premium.*?\$?\s*(\d+(?:\.\d+)?)", r"insurance.*?\$?\s*(\d+(?:\.\d+)?)"):
        match = re.search(pattern, text)
        if match:
            return [(float(match.group(1)), False)]      # a "$" in text is not a currency
    return found

def _extract_insurance_cost(logistics: Any) -> Tuple[Optional[float], str]:
    for value, _ in _insurance_candidates(logistics):
        amount = _amount(value)
        if amount.known:
            return amount.mid, amount.currency
    return None, "USD"


# ---------------------------------------------------------------------------
# Knowledge-base treatment seed ranges (D-3)
# ---------------------------------------------------------------------------

_SEED_FIELDS = ("cost_estimate_usd", "estimated_market_cost_range_usd")   # USD stated by the KB field


@dataclass
class _Seed:
    name: str
    low: float
    high: float
    unit: Optional[str]
    date: Optional[str]


def _tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z]+", str(text).lower()) if len(t) >= 3}

def _treatment_seed(config: AppConfig, treatment_name: Any) -> Optional[_Seed]:
    """The KB seed range for this treatment, if exactly one KB treatment matches.

    Read-only. Only fields that state USD by name count; a bare "$" range does
    not. Any problem means no seed range.
    """
    wanted = _tokens(treatment_name or "")
    if not wanted or wanted <= {"unknown"}:
        return None
    db_file = config.storage.db_dir / "medical_knowledge.db"
    if not db_file.exists():
        return None
    try:
        with sqlite3.connect(f"{db_file.as_uri()}?mode=ro", uri=True) as db:
            rows = db.execute("SELECT entity_id, name, full_json, last_updated FROM knowledge_entities "
                              "WHERE category = 'treatment'").fetchall()
    except sqlite3.Error:
        logger.warning("Treatment seed ranges unavailable", exc_info=True)
        return None
    eligible = []
    for entity_id, name, full_json, last_updated in rows:
        try:
            payload = json.loads(full_json) or {}
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        # Data governance (record-level, 2026-12-04): a record not eligible for runtime use gives no seed range.
        if data_governance.is_excluded("treatment", entity_id, name, data_governance.provenance_of(payload)):
            continue
        eligible.append((name, payload, last_updated))
    matches = [row for row in eligible if wanted <= _tokens(row[0])]
    if len(matches) != 1:
        return None
    name, payload, last_updated = matches[0]
    data = payload.get("data") or {}
    if not isinstance(data, dict):
        return None
    for field in _SEED_FIELDS:
        numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(data.get(field) or "").replace(",", ""))]
        if numbers:
            unit = data.get("cost_unit")
            return _Seed(name, min(numbers), max(numbers), unit if isinstance(unit, str) else None,
                         str(last_updated)[:10] if last_updated else None)
    return None


# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------

@dataclass
class _Part:
    category: str
    required: bool
    value_class: BudgetValueClass
    amount: _Amount
    established: bool
    source: str
    note: Optional[str] = None
    source_date: Optional[str] = None
    is_range: bool = False
    # When a seed range stands in: why the model figure was not used, and that figure.
    reported: Optional[Tuple[Optional[str], _Amount]] = None


def _model_part(category: str, required: bool, value: Any, established: bool, source: str,
                what: str, is_range: bool = False) -> _Part:
    """A part priced by a planning model."""
    amount = _amount(value)
    if value is None:
        return _Part(category, required, UNKNOWN, amount, False, source, f"No {what} price was given.")
    if amount.invalid:
        return _Part(category, required, INVALID, amount, False, source, f"The {what} price is not a valid amount.")
    if not amount.known:
        return _Part(category, required, UNKNOWN, amount, False, source, f"No {what} price was given.")
    note = None if established else f"The {what} price was given without a currency, so it is not counted."
    return _Part(category, required, AI, amount, established, source, note, is_range=is_range)


def _medical_part(config: AppConfig, state: dict, evidence: Any) -> Tuple[_Part, List[str]]:
    plan = state.get("final_selected_medical_plan")
    value = _get_value(plan, "estimated_cost")
    established = currency_established(evidence, MEDICAL, option_key("medical", _safe_dump(plan)),
                                       "estimated_cost", _amount(value).currency) if value is not None else False
    if value is None and _get_value(plan, "estimated_cost_usd") is not None:
        value, established = _get_value(plan, "estimated_cost_usd"), True       # legacy: USD by name
    part = _model_part("medical", True, value, established, "medical plan", "treatment", is_range=True)

    notes: List[str] = []
    seed = _treatment_seed(config, _get_value(plan, "treatment_name")) if plan is not None else None
    if seed is not None:
        label = (f"GoWell MY knowledge-base seed range for {seed.name}: USD {seed.low:,.0f}-{seed.high:,.0f}"
                 f"{' ' + seed.unit if seed.unit else ''} (seed data{', ' + seed.date if seed.date else ''}). "
                 "A general estimate, not a hospital quote.")
        if part.value_class == AI and part.established:
            notes.append(f"Reference: {label}")
        else:
            # No usable model figure: the seed range stands in, labelled as such.
            part = _Part("medical", True, SEED, _Amount(seed.low, (seed.low + seed.high) / 2.0, seed.high, "USD"),
                         True, "GoWell MY knowledge base (seed data)", label, source_date=seed.date, is_range=True,
                         reported=(part.note, part.amount))
    return part, notes


def _flight_part(state: dict, evidence: Any) -> _Part:
    flight = state.get("final_selected_flight")
    value = _get_value(flight, "total_cost")
    if flight is None:
        return _Part("flight", True, UNKNOWN, _Amount(), False, "flight selection", "No flight selected.")
    established = currency_established(evidence, TRAVEL, option_key("flight", _safe_dump(flight)), "total_cost",
                                       _amount(value).currency) if value is not None else False
    if value is None and _get_value(flight, "estimated_cost_usd") is not None:
        value, established = _get_value(flight, "estimated_cost_usd"), True       # legacy: USD by name
    part = _model_part("flight", True, value, established, "flight selection (outbound, one-way)", "flight")
    part.note = " ".join(filter(None, ["Outbound flight only.", part.note]))
    return part


def _accommodation_part(state: dict, evidence: Any, days: Optional[int]) -> _Part:
    hotel = state.get("final_selected_accommodation")
    if hotel is None:
        return _Part("accommodation", True, UNKNOWN, _Amount(), False, "accommodation selection", "No hotel selected.")
    amount, field, how = _accommodation_price(hotel, days)
    if field is None:
        return _Part("accommodation", True, UNKNOWN, amount, False, "accommodation selection", "No hotel price was given.")
    if field == "min_cost_per_night_usd":
        established = True                                                     # legacy: USD by name
    else:
        established = currency_established(evidence, TRAVEL, option_key("hotel", _safe_dump(hotel)), field,
                                           amount.currency)
    if amount.invalid:
        return _Part("accommodation", True, INVALID, amount, False, "accommodation selection",
                     "The hotel price is not a valid amount.")
    if not amount.known:
        note = ("Stay length unknown: valid departure and return dates are needed to price the nights."
                if days is None and field != "total_cost_estimate" else "No hotel price was given.")
        return _Part("accommodation", True, UNKNOWN, amount, False, "accommodation selection", note)
    note = f"Worked out from the {how}."
    if not established:
        note += " The price was given without a currency, so it is not counted."
    return _Part("accommodation", True, AI, amount, established, "accommodation selection", note)


def _logistics_part(config: AppConfig, state: dict, evidence: Any, days: Optional[int], currency: str) -> _Part:
    logistics = state.get("logistics_plan")
    daily = config.domain.local_transport_daily_cost_usd
    if logistics is None:
        return _Part("logistics", False, UNKNOWN, _Amount(), False, "logistics plan", "No logistics plan.")
    transfer = _transfer_cost(logistics)
    transfer_ok = transfer.known and currency_established(
        evidence, LOGISTICS, LOGISTICS_KEY, TRANSFER_FIELD, transfer.currency)
    if transfer.known and _get_value(_get_value(logistics, "airport_pick_up_details"), TRANSFER_FIELD) is None:
        transfer_ok = True                                                     # legacy field: USD by name
    notes, total, value_class = [], 0.0, None
    if transfer.known and transfer_ok and transfer.currency == currency:
        total += transfer.mid * 2.0
        value_class = AI
        notes.append(f"Airport transfers: 2 x {transfer.mid:,.2f} {transfer.currency} (reported, not verified).")
    elif transfer.known:
        notes.append("The airport transfer price is not counted ("
                     + ("no currency given" if not transfer_ok else f"{transfer.currency}, not converted") + ").")
    elif transfer.invalid:
        # P7-RM-24 (item 11, PV-30 invalid variant): disclosed, never 0.
        notes.append("The airport transfer price is not a valid amount, so it is not counted.")
    elif _get_value(logistics, "airport_pick_up_details") is not None:
        # P7-RM-24 (item 11, PV-30): a pick-up with no price is unknown, never 0.
        notes.append("Airport transfer price unknown: no price was given, so it is not counted.")
    if days is not None and daily > 0 and currency == "USD":
        total += daily * days
        value_class = value_class or SYSTEM
        notes.append(f"Local transport: {daily:,.0f} USD per day x {days} days (GoWell MY estimate rate).")
    elif days is None:
        notes.append("Local transport not estimated: the stay length is unknown.")
    elif not daily > 0:
        # P7-RM-24 (item 13): a zero, negative or unusable daily rate is not a price of 0.
        notes.append("Local transport not estimated: no usable daily rate is configured.")
    else:
        # P7-RM-24 (item 12): the GoCare rate is in USD and is not converted.
        notes.append(f"Local transport not estimated: the GoWell MY daily rate is in USD and your budget is in "
                     f"{currency}; it is not converted.")
    if value_class is None:
        return _Part("logistics", False, UNKNOWN, _Amount(), False, "logistics plan", " ".join(notes) or None)
    return _Part("logistics", False, value_class, _Amount(total, total, total, currency), True,
                 "logistics plan", " ".join(notes))


def _insurance_part(state: dict) -> _Part:
    logistics = state.get("logistics_plan")
    for value, stated in _insurance_candidates(logistics) if logistics is not None else []:
        amount = _amount(value)
        if amount.known:
            note = None if stated else "The insurance price was given without a currency, so it is not counted."
            return _Part("insurance", False, AI, amount, stated, "logistics insurance suggestion", note)
    return _Part("insurance", False, UNKNOWN, _Amount(), False, "logistics insurance suggestion",
                 "No insurance price.")


def _component(part: _Part, counted: bool) -> BudgetComponent:
    amount = part.amount
    known = amount.known and part.established
    reported = part.reported
    reported_amount = None
    if amount.known and not part.established:
        reported_amount = round(amount.mid, 2)
    elif reported is not None and reported[1].known:
        reported_amount = round(reported[1].mid, 2)
    note = part.note
    if reported is not None and reported[0]:
        note = f"{note} {reported[0]}"
    return BudgetComponent(
        category=part.category,
        estimated_cost=Money(amount=round(amount.mid, 2), currency=amount.currency) if known else None,
        cost_range=(MoneyRange(min=round(amount.low, 2), max=round(amount.high, 2), currency=amount.currency)
                    if known and part.is_range else None),
        reported_amount=reported_amount,
        currency_established=part.established if (amount.known or reported_amount is not None) else None,
        value_class=part.value_class,
        counted_in_total=counted,
        required=part.required,
        source=part.source,
        source_date=part.source_date,
        notes=note,
    )


def _budget(state: dict) -> Tuple[Optional[float], Optional[MoneyRange], str, Optional[str]]:
    """(ceiling, range, currency, problem): problem is "not_provided" or "unreadable"."""
    requirements = _safe_dump(state.get("requirements"))
    value = requirements.get("budget") if isinstance(requirements, dict) else None
    if value is None:
        profile = _safe_dump(state.get("user_profile"))
        trip = profile.get("current_trip") if isinstance(profile, dict) else None
        value = trip.get("estimated_budget") if isinstance(trip, dict) else None
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None, "USD", "not_provided"
    # Same reading of the budget as the medical check (lazy import: the graph
    # package imports this tool).
    from ..graph.subgraphs.medical_subgraph import budget_ceiling
    try:
        ceiling, currency = (None, "USD") if isinstance(value, bool) else budget_ceiling(value)
    except (TypeError, ValueError):
        ceiling, currency = None, "USD"
    if ceiling is None or not math.isfinite(ceiling) or ceiling <= 0:
        return None, None, currency, "unreadable"
    safe = _safe_dump(value)
    low = _parse_cost(safe.get("min")) if isinstance(safe, dict) else None
    low = low if low is not None and low <= ceiling else ceiling
    return ceiling, MoneyRange(min=low, max=ceiling, currency=currency), currency, None


def compare_with_budget(ceiling: Optional[float], known_minimum: Optional[float], total: Optional[float],
                        complete: bool) -> Optional[bool]:
    """within_budget by owner decision D-14."""
    if ceiling is None:
        return None
    if known_minimum is not None and known_minimum > ceiling:
        return False
    if complete and total is not None and total <= ceiling:
        return True
    return None


def _plural(names: List[str]) -> str:
    return ", ".join(names)


def summarise_budget(config: AppConfig, state: dict) -> Tuple[FinancialSummary, Optional[str]]:
    """The financial summary for this state, plus an error text for uncounted currencies."""
    evidence = state.get("currency_evidence")
    days = _get_trip_days(state)
    ceiling, budget_range, currency, budget_problem = _budget(state)

    medical, notes = _medical_part(config, state, evidence)
    parts = [medical, _flight_part(state, evidence), _accommodation_part(state, evidence, days),
             _logistics_part(config, state, evidence, days, currency), _insurance_part(state)]

    counted = {p.category: (p.value_class in (AI, SEED, SYSTEM) and p.established
                            and p.amount.known and p.amount.currency == currency) for p in parts}
    other_currencies = sorted({p.amount.currency for p in parts
                               if p.established and p.amount.known and p.amount.currency != currency})
    for p in parts:
        if p.established and p.amount.known and p.amount.currency != currency:
            p.note = " ".join(filter(None, [p.note, f"Priced in {p.amount.currency}; not converted to {currency}, "
                                                      "so it is not in the total."]))

    missing = [p.category for p in parts if p.required and not counted[p.category]] + [RETURN_FLIGHT]
    complete = not missing
    included = [p for p in parts if counted[p.category]]
    total = sum(p.amount.mid for p in included) if included else None
    known_minimum = sum(p.amount.low for p in included) if included else None
    within = compare_with_budget(ceiling, known_minimum, total, complete)

    if days is not None:
        notes.insert(0, f"Stay length: {days} nights, from your departure and return dates.")
    else:
        notes.insert(0, "Stay length unknown: valid departure and return dates are needed.")
    if not counted["medical"]:
        notes.append("Medical cost pending quote: not counted in the total.")
    notes.append(RETURN_FLIGHT_NOTE)
    if any(p.value_class == AI and counted[p.category] for p in parts):
        notes.append(AI_NOTE)
    if other_currencies:
        notes.append(f"Not added to the {currency} total because there is no conversion: "
                     f"{_plural(other_currencies)} amounts.")
    if not complete:
        notes.append(f"Budget estimate is incomplete: not counted - {_plural(missing)}."
                     + (f" Known costs so far: {total:,.2f} {currency}." if total is not None else ""))
    if budget_problem == "not_provided":
        notes.append("Budget not provided; the plan was not checked against a budget.")
    elif budget_problem == "unreadable":
        notes.append("Budget could not be read; the plan was not checked against a budget.")
    elif within is False:
        notes.append(f"The known costs alone already exceed your budget of {ceiling:,.2f} {currency}.")
    elif within is None:
        notes.append("Not yet comparable with your budget: the estimate is incomplete.")

    summary = FinancialSummary(
        currency=currency,
        components=[_component(p, counted[p.category]) for p in parts],
        estimated_total=Money(amount=round(total, 2), currency=currency) if total is not None else None,
        budget_range=budget_range,
        within_budget=within,
        notes=notes,
        budget_status=BudgetStatus.COMPLETE if complete else BudgetStatus.INCOMPLETE,
        missing_components=missing,
    )
    error = (f"Not converted to {currency}: " + _plural(
        f"{p.category} {p.amount.currency}" for p in parts
        if p.established and p.amount.known and p.amount.currency != currency)) if other_currencies else None
    return summary, error


def create_calculate_budget_tool(config: AppConfig):
    """Deterministically calculate the canonical agentic budget result."""

    @tool(
        "calculate_budget_tool",
        args_schema=CalculateBudgetInput,
    )
    async def calculate_budget(session_state: dict) -> BudgetResult:
        """
        Calculate the current medical tourism trip budget from selected
        medical, flight, accommodation, logistics, and insurance costs.

        The tool deterministically aggregates costs already present in the
        session state and evaluates the result against the user's budget
        requirements when available.

        It does not search for prices, perform currency conversion, select
        travel options, or make financial decisions.

        Args:
            session_state: Current agent session state containing selected trip
                components and optional budget requirements.

        Returns:
            A BudgetResult whose financial summary lists every component with
            where its amount came from, the counted total (or none), whether the
            estimate is complete, and the budget comparison.

        Important:
            Unknown amounts are never counted as 0, and amounts in different
            currencies are never added up. The result is PARTIAL whenever the
            estimate is incomplete.
        """
        try:
            summary, error = summarise_budget(config, session_state)
            complete = summary.budget_status == BudgetStatus.COMPLETE
            return BudgetResult(
                status=OperationStatus.SUCCESS if complete else OperationStatus.PARTIAL,
                financial_summary=summary,
                message=("Budget estimate is complete." if complete
                         else "Budget estimate is incomplete: some costs are not known yet."),
                error=error,
            )
        except Exception as exc:
            logger.exception("Budget calculation failed.")
            return BudgetResult(
                status=OperationStatus.FAILED,
                financial_summary=FinancialSummary(budget_status=BudgetStatus.INCOMPLETE,
                                                   notes=["The budget could not be calculated."]),
                message="Budget calculation failed.",
                error=str(exc),
            )

    return calculate_budget
