# ai_service/src/agentic/pricing_registry.py
"""Configurable model pricing with effective periods (master sprint, 2026-12-03).

The project ships NO prices. Prices are owner-set in GOWELL_PRICING_JSON, in either form:

* legacy (CostGuard, 2026-11-25): {"<model id>": {"input_per_1m": x, "output_per_1m": y}}
  -> one open-ended record per model, currency UNSPECIFIED, verification OWNER_SET_UNVERIFIED;
* records: {"records": [{"provider", "model", "input_per_1m", "output_per_1m", "currency",
  "effective_from" (YYYY-MM-DD), "effective_to" (YYYY-MM-DD, exclusive, optional), "source", "verification"}]}
  -> several periods per model (e.g. a provider price change on a known date).

A record without a positive finite price is ignored (unknown is never zero). Parsing never raises: malformed
input gives an empty registry, so every estimate is "unpriced" and CostGuard refuses every call (fail closed).
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Dict, List, Optional

UNSPECIFIED = "UNSPECIFIED"


@dataclass(frozen=True)
class PriceRecord:
    provider: str
    model: str
    input_per_1m: float
    output_per_1m: float
    currency: str = UNSPECIFIED
    effective_from: Optional[str] = None      # inclusive; None = always
    effective_to: Optional[str] = None        # exclusive; None = open-ended
    source: str = "GOWELL_PRICING_JSON (owner-set)"
    verification: str = "OWNER_SET_UNVERIFIED"

    def applies_on(self, day: str) -> bool:
        return (self.effective_from is None or self.effective_from <= day) and \
               (self.effective_to is None or day < self.effective_to)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _rate(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _day(value: Any) -> Optional[str]:
    if value is None:
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError("bad date")


class PricingRegistry:
    def __init__(self, records: List[PriceRecord], problems: Optional[List[str]] = None):
        self.records = list(records)
        self.problems = list(problems or [])

    @classmethod
    def parse(cls, text: Optional[str]) -> "PricingRegistry":
        try:
            data = json.loads(text or "{}")
        except (TypeError, ValueError):
            return cls([], ["pricing_json_malformed"])
        return cls.from_obj(data)

    @classmethod
    def from_obj(cls, data: Any) -> "PricingRegistry":
        if not isinstance(data, dict):
            return cls([], ["pricing_not_an_object"])
        records, problems = [], []
        if "records" in data:
            for i, row in enumerate(data.get("records") or []):
                try:
                    rin, rout = _rate(row.get("input_per_1m")), _rate(row.get("output_per_1m"))
                    if rin is None or rout is None or not row.get("model"):
                        problems.append(f"record{i}:no_positive_price_or_model")
                        continue
                    records.append(PriceRecord(str(row.get("provider") or UNSPECIFIED), str(row["model"]), rin, rout,
                                               str(row.get("currency") or UNSPECIFIED), _day(row.get("effective_from")),
                                               _day(row.get("effective_to")),
                                               str(row.get("source") or "GOWELL_PRICING_JSON (owner-set)"),
                                               str(row.get("verification") or "OWNER_SET_UNVERIFIED")))
                except (AttributeError, ValueError):
                    problems.append(f"record{i}:malformed")
            return cls(records, problems)
        for model, price in data.items():
            price = price if isinstance(price, dict) else {}
            rin, rout = _rate(price.get("input_per_1m")), _rate(price.get("output_per_1m"))
            if rin is None or rout is None:
                problems.append(f"{model}:no_positive_price")
                continue
            records.append(PriceRecord(UNSPECIFIED, str(model), rin, rout))
        return cls(records, problems)

    def price_for(self, model: Optional[str], day: Optional[str] = None) -> Optional[PriceRecord]:
        """The record for `model` on `day` (YYYY-MM-DD, default today); the latest-starting one if several."""
        if not model:
            return None
        day = day or date.today().isoformat()
        hits = [r for r in self.records if r.model == model and r.applies_on(day)]
        return max(hits, key=lambda r: r.effective_from or "") if hits else None

    def flat(self, day: Optional[str] = None) -> Dict[str, Dict[str, float]]:
        """The legacy {model: {input_per_1m, output_per_1m}} view for one day (what CostGuard consumes)."""
        out: Dict[str, Dict[str, float]] = {}
        for model in {r.model for r in self.records}:
            r = self.price_for(model, day)
            if r is not None:
                out[model] = {"input_per_1m": r.input_per_1m, "output_per_1m": r.output_per_1m}
        return out
