# ai_service/src/agentic/policies/data_governance.py
"""Runtime data-governance exclusion for the knowledge base (final engineering closure, 2026-12-02).

The provenance audit (`evaluation/final_regression_audit_2026_12/FINAL_DATA_PROVENANCE_MATRIX.md`, R-2 and R-3) found
two kinds of KB record that must not reach a planner or a user:

  * PROHIBITED_SOURCE: records about a provider whose sites are classed PROHIBITED for automated collection (KPJ,
    incident INC-01). The stored record has no recorded source or permission, so it cannot be shown to be outside that
    prohibition. It is excluded by entity id and by provider name in the record's own name, so a rebuilt KB with a new
    id is excluded too.
  * PERSONAL_DATA_UNKNOWN_ORIGIN: the whole `doctor` category. The entries carry personal names, ratings and
    affiliations of unknown origin; it is not known whether these are real people. They are withheld, never presented
    as providers, verified or otherwise.

The stored KB is not changed (historical evaluation evidence reads it as it was). Every runtime reader of the KB applies
this module: the planner lookup tool, the medical catalogue (E-4) and the intent-sovereignty place and accessibility
evidence (IC-2). There is no override. Lifting an exclusion needs recorded permission and a reviewed change here, with
its regression test (`ai_service/test/agentic/test_data_governance_exclusion.py`).

Deterministic, read-only, no dependency.
"""
from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, Optional, Tuple

POLICY_NAME = "data_governance"
POLICY_VERSION = "1.0"

PROHIBITED_SOURCE = "prohibited_source"
PERSONAL_DATA_UNKNOWN_ORIGIN = "personal_data_unknown_origin"

# entity id -> reason (reviewed 2026-12-02; provenance matrix R-2)
EXCLUDED_ENTITY_IDS: Dict[str, str] = {
    "hosp_my_joh_02": PROHIBITED_SOURCE,   # KPJ Puteri Specialist Hospital
}
# Provider names whose sites are PROHIBITED for collection; matched as whole words in a record's name.
PROHIBITED_PROVIDER_WORDS: FrozenSet[str] = frozenset({"kpj"})
# category -> reason (provenance matrix R-3)
WITHHELD_CATEGORIES: Dict[str, str] = {
    "doctor": PERSONAL_DATA_UNKNOWN_ORIGIN,
}

WITHHELD_CATEGORY_MESSAGE = (
    "Doctor records are withheld: the knowledge base's doctor entries carry personal names of unknown origin and are "
    "not shown. Do not name, invent or suggest a specific doctor; say that the clinic assigns the doctor.")
EXCLUDED_RECORDS_NOTE = (
    "{n} record(s) were withheld by data governance (no recorded permission to use them). Do not name, describe or "
    "suggest them.")

_WORD = re.compile(r"[0-9a-z]+")


def withheld_category(category: Any) -> Optional[str]:
    """The reason a whole category is withheld, or None."""
    return WITHHELD_CATEGORIES.get(str(category or "").strip().casefold())


def exclusion_reason(category: Any, entity_id: Any, name: Any) -> Optional[str]:
    """Why a KB record must not be used at runtime, or None when it may be used."""
    reason = withheld_category(category)
    if reason:
        return reason
    reason = EXCLUDED_ENTITY_IDS.get(str(entity_id or ""))
    if reason:
        return reason
    if PROHIBITED_PROVIDER_WORDS & set(_WORD.findall(str(name or "").casefold())):
        return PROHIBITED_SOURCE
    return None


def is_excluded(category: Any, entity_id: Any, name: Any) -> bool:
    return exclusion_reason(category, entity_id, name) is not None


# --------------------------------------------------------------------------- text naming a prohibited provider
# (2026-12-02, final runtime governance closure.) A record that is itself allowed (e.g. a hotel) or a model's own text
# can still NAME a prohibited provider ("near KPJ Puteri Specialist"). Removing only the word would still identify the
# provider, so the whole string value is replaced by a visible marker. Nothing is substituted for it.
WITHHELD_TEXT = "[Withheld: this text named a provider GoWell MY has no permission to use.]"
PROHIBITED_PROVIDER_CODE = "prohibited_provider_withheld"
PROHIBITED_OPTIONS_MESSAGE = (
    "The treatment options proposed for this request named a provider GoWell MY has no permission to use, so they "
    "were withheld. No other hospital was put in their place. Ask for new options, or name a different hospital.")


def names_prohibited_provider(text: Any) -> bool:
    """True when the text contains a prohibited provider's name as a whole word."""
    return isinstance(text, str) and bool(PROHIBITED_PROVIDER_WORDS & set(_WORD.findall(text.casefold())))


def redact(value: Any) -> Tuple[Any, int]:
    """(value with every string naming a prohibited provider replaced by WITHHELD_TEXT, number replaced).

    Walks dicts, lists and tuples; dict keys and non-string values are kept. The input is not modified.
    """
    if isinstance(value, str):
        return (WITHHELD_TEXT, 1) if names_prohibited_provider(value) else (value, 0)
    if isinstance(value, dict):
        out, n = {}, 0
        for key, item in value.items():
            out[key], k = redact(item)
            n += k
        return out, n
    if isinstance(value, (list, tuple)):
        items, n = [], 0
        for item in value:
            new, k = redact(item)
            items.append(new)
            n += k
        return (type(value)(items) if isinstance(value, tuple) else items), n
    return value, 0
