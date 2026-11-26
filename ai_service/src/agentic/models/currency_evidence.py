# ai_service/src/agentic/models/currency_evidence.py
"""Which prices had their currency stated (E-2.1, owner decision D-4c).

Money.currency defaults to "USD", so after parsing a stated "USD" and an omitted
one look the same. Only model_fields_set tells them apart, and only on the object
the structured-output parser just built: after a checkpoint round-trip or a
dump/validate every field looks set (E-2.0, test_e20_currency_evidence_boundary).

So each department node calls one of the *_currency_record functions right after
it reads structured_response, before anything is stored, and writes the result to
the system-owned state key `currency_evidence`. The record is kept apart from the
options (it never reaches the verifier, the models or the frontend contract) and
is replaced whenever that department writes new options. Nothing else may read
model_fields_set for this purpose.

Shape: {department: {option_key: {field: stated currency}}}, for example
{"travel": {"flight:fl-1": {"total_cost": "USD"}, "hotel:h-1": {}}}.
A field is listed only if the output stated its currency. An option without an id,
or an id that occurs twice in one output, gets no record (its currencies stay
unestablished).
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, Tuple

CurrencyRecord = Dict[str, Dict[str, str]]

MEDICAL = "medical"
TRAVEL = "travel"
LOGISTICS = "logistics"
LOGISTICS_KEY = "plan"
TRANSFER_FIELD = "estimated_cost_per_transfer"


def _stated(money: Any) -> Optional[str]:
    """The currency the parsed output stated for this amount, or None."""
    fields_set = getattr(money, "model_fields_set", None)
    if not fields_set or "currency" not in fields_set:
        return None
    currency = getattr(money, "currency", None)
    return currency if isinstance(currency, str) and currency else None


def _option_id(option: Any) -> Optional[str]:
    value = option.get("id") if isinstance(option, dict) else getattr(option, "id", None)
    return value if isinstance(value, str) and value else None


def _record_options(prefix: str, options: Iterable[Any], fields: Tuple[str, ...]) -> CurrencyRecord:
    record: CurrencyRecord = {}
    duplicates = set()
    for option in options or []:
        option_id = _option_id(option)
        if option_id is None:
            continue
        key = f"{prefix}:{option_id}"
        if key in record:
            duplicates.add(key)
            continue
        record[key] = {f: c for f in fields if (c := _stated(getattr(option, f, None))) is not None}
    for key in duplicates:
        record.pop(key)
    return record


def medical_currency_record(options: Iterable[Any]) -> CurrencyRecord:
    return _record_options("medical", options, ("estimated_cost",))


def travel_currency_record(output: Any) -> CurrencyRecord:
    record = _record_options("flight", getattr(output, "flight_suggestions", None), ("total_cost",))
    record.update(_record_options("hotel", getattr(output, "accommodation_suggestions", None),
                                  ("cost_per_night", "total_cost_estimate")))
    return record


def logistics_currency_record(output: Any) -> CurrencyRecord:
    pickup = getattr(output, "airport_pick_up_details", None)
    stated = _stated(getattr(pickup, TRANSFER_FIELD, None))
    return {LOGISTICS_KEY: {TRANSFER_FIELD: stated} if stated else {}}


def option_key(kind: str, option: Any) -> Optional[str]:
    option_id = _option_id(option)
    return f"{kind}:{option_id}" if option_id else None


def currency_established(evidence: Any, department: str, key: Optional[str], field: str, currency: Any) -> bool:
    """True only if the record says this field's currency was stated, and as this currency.

    A missing record (older checkpoint, option without id, duplicate id) is never
    evidence. Comparing the currency too guards against a record that no longer
    belongs to the object in state.
    """
    if not isinstance(evidence, dict) or key is None:
        return False
    stated = ((evidence.get(department) or {}).get(key) or {}).get(field)
    return isinstance(stated, str) and isinstance(currency, str) and stated == currency.upper()
