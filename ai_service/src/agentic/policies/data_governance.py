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

Record-level runtime eligibility (owner decision 2026-12-04, final data-governance closure):

  * RESTRICTED_RIGHTS_NOT_ESTABLISHED: the three Gleneagles hospital records (provider sites RESTRICTED for
    collection; origin project seed, publisher unknown, rights not established). Runtime status
    EXCLUDED_PENDING_RIGHTS_CLEARANCE. Excluded by id and by provider name in the record's own name. Not PROHIBITED.
  * RIGHTS_NOT_ESTABLISHED: fail-closed default. A record that is not synthetic (provenance ``is_mock_data`` true)
    is runtime-eligible only when its own provenance establishes usage rights (``rights_status`` in
    RIGHTS_CLEARED_STATUSES), an external source (http/https ``source_url``) and claim evidence
    (``verification_status`` verified or partial). No current seed record meets this; every one is quarantined from
    runtime retrieval (not deleted). The per-record disposition is `runtime_record_register.json` beside this module.

Staged / live data lifecycle (owner decision 2026-12-04, final architecture sprint):

  * Five runtime dispositions, kept separate from verification, source classification and rights status:
    LIVE_APPROVED, STAGED_EVALUATION_ONLY, QUARANTINED_PENDING_RIGHTS, EXCLUDED_PROHIBITED, WITHHELD_PERSONAL_DATA
    (``runtime_disposition``). Only LIVE_APPROVED is runtime-eligible.
  * A non-synthetic record reaches LIVE_APPROVED only through the deterministic promotion gate
    (``promotion_gate``: identity and origin, publisher evidence, claim evidence, usage and redistribution rights,
    verification status, freshness, explicit human approval evidence, audit history). Any failed check gives a
    non-Live disposition. An LLM or automatic approval is never accepted.
  * Synthetic records (``is_mock_data`` true) are STAGED_EVALUATION_ONLY: usable by tests and evaluation runners
    that build their own KB, never by live runtime retrieval.

A record named after an excluded provider is excluded even when synthetic, and a hospital query naming one returns
nothing (no other provider is substituted).

The stored KB is not changed (historical evaluation evidence reads it as it was). Every runtime reader of the KB applies
this module: the planner lookup tool, the medical catalogue (E-4) and the intent-sovereignty place and accessibility
evidence (IC-2). There is no override. Lifting an exclusion needs recorded permission and a reviewed change here, with
its regression test (`ai_service/test/agentic/test_data_governance_exclusion.py`).

Deterministic, read-only, no dependency.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, FrozenSet, Mapping, Optional, Tuple

POLICY_NAME = "data_governance"
POLICY_VERSION = "2.1"   # 2026-12-04: record-level fail-closed eligibility; 2.1 staged/live lifecycle + promotion gate

PROHIBITED_SOURCE = "prohibited_source"
PERSONAL_DATA_UNKNOWN_ORIGIN = "personal_data_unknown_origin"
RESTRICTED_RIGHTS_NOT_ESTABLISHED = "restricted_rights_not_established"
RIGHTS_NOT_ESTABLISHED = "rights_not_established"
STAGED_EVALUATION_ONLY_REASON = "staged_evaluation_only"
REASONS = (PROHIBITED_SOURCE, PERSONAL_DATA_UNKNOWN_ORIGIN, RESTRICTED_RIGHTS_NOT_ESTABLISHED, RIGHTS_NOT_ESTABLISHED,
           STAGED_EVALUATION_ONLY_REASON)

# Staged / live lifecycle dispositions (2026-12-04, final architecture sprint).
LIVE_APPROVED = "LIVE_APPROVED"
STAGED_EVALUATION_ONLY = "STAGED_EVALUATION_ONLY"
QUARANTINED_PENDING_RIGHTS = "QUARANTINED_PENDING_RIGHTS"
EXCLUDED_PROHIBITED = "EXCLUDED_PROHIBITED"
WITHHELD_PERSONAL_DATA = "WITHHELD_PERSONAL_DATA"
DISPOSITIONS = (LIVE_APPROVED, STAGED_EVALUATION_ONLY, QUARANTINED_PENDING_RIGHTS, EXCLUDED_PROHIBITED,
                WITHHELD_PERSONAL_DATA)
DISPOSITION_BY_REASON = {
    PROHIBITED_SOURCE: EXCLUDED_PROHIBITED,
    PERSONAL_DATA_UNKNOWN_ORIGIN: WITHHELD_PERSONAL_DATA,
    RESTRICTED_RIGHTS_NOT_ESTABLISHED: QUARANTINED_PENDING_RIGHTS,
    RIGHTS_NOT_ESTABLISHED: QUARANTINED_PENDING_RIGHTS,
    STAGED_EVALUATION_ONLY_REASON: STAGED_EVALUATION_ONLY,
}

# Runtime status of an excluded record, by reason (the register's vocabulary).
EXCLUDED_PENDING_RIGHTS_CLEARANCE = "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
RUNTIME_STATUS = {
    PROHIBITED_SOURCE: "EXCLUDED_PROHIBITED",
    PERSONAL_DATA_UNKNOWN_ORIGIN: "WITHHELD_PERSONAL_DATA",
    RESTRICTED_RIGHTS_NOT_ESTABLISHED: EXCLUDED_PENDING_RIGHTS_CLEARANCE,
    RIGHTS_NOT_ESTABLISHED: EXCLUDED_PENDING_RIGHTS_CLEARANCE,
    STAGED_EVALUATION_ONLY_REASON: STAGED_EVALUATION_ONLY,
}
GLENEAGLES_RUNTIME_STATUS = EXCLUDED_PENDING_RIGHTS_CLEARANCE

# Values of provenance.rights_status that establish permission to use a record at runtime. A record must also name
# an external source and carry claim evidence (see runtime_eligibility_reason). Nothing is inferred from public access.
RIGHTS_CLEARED_STATUSES: FrozenSet[str] = frozenset({"rights_cleared", "open_licence", "provider_agreement"})
CLAIM_EVIDENCE_STATUSES: FrozenSet[str] = frozenset({"verified", "partial"})

# entity id -> reason (reviewed 2026-12-02; provenance matrix R-2)
EXCLUDED_ENTITY_IDS: Dict[str, str] = {
    "hosp_my_joh_02": PROHIBITED_SOURCE,   # KPJ Puteri Specialist Hospital
}
# Gleneagles (owner-directed disposition 2026-12-04): RESTRICTED for collection, rights not established.
GLENEAGLES_ENTITY_IDS = ("hosp_my_kl_02", "hosp_my_pen_02", "hosp_my_joh_01")
EXCLUDED_ENTITY_IDS.update({eid: RESTRICTED_RIGHTS_NOT_ESTABLISHED for eid in GLENEAGLES_ENTITY_IDS})
# Provider names whose sites are PROHIBITED for collection; matched as whole words in a record's name.
PROHIBITED_PROVIDER_WORDS: FrozenSet[str] = frozenset({"kpj"})
# Provider names whose records are excluded pending rights clearance (not prohibited); whole words in a record's name.
RESTRICTED_PROVIDER_WORDS: FrozenSet[str] = frozenset({"gleneagles"})
EXCLUDED_PROVIDER_WORDS: FrozenSet[str] = PROHIBITED_PROVIDER_WORDS | RESTRICTED_PROVIDER_WORDS

# The record-level disposition register (audit record; also an explicit id list). Missing or unreadable register:
# the fail-closed provenance rule still excludes every record without established rights.
REGISTER_PATH = Path(__file__).with_name("runtime_record_register.json")


def _load_register(path: Path = REGISTER_PATH) -> Dict[str, str]:
    try:
        records = json.loads(path.read_text(encoding="utf-8")).get("records", [])
    except (OSError, ValueError, AttributeError):
        return {}
    out: Dict[str, str] = {}
    for rec in records:
        if isinstance(rec, dict) and rec.get("runtime_eligible") is False and rec.get("exclusion_reason") in REASONS:
            out[str(rec.get("entity_id"))] = rec["exclusion_reason"]
    return out


REGISTER_EXCLUSIONS: Dict[str, str] = _load_register()
_MISSING = object()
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


# ------------------------------------------------------------------ promotion gate (SOURCE -> STAGED -> VALIDATION ->
# OWNER APPROVAL -> LIVE_APPROVED). Deterministic; reads only the record's own provenance.
MAX_EVIDENCE_AGE_DAYS = 365
HUMAN_APPROVAL_METHODS: FrozenSet[str] = frozenset({"owner_approval", "human_review"})
PROMOTION_CHECKS = ("identity_and_origin", "publisher_evidence", "claim_evidence", "usage_and_redistribution_rights",
                    "verification_status", "freshness", "approval_evidence", "audit_history")


def _text_of(value: Any) -> str:
    return str(value or "").strip()


def _iso_day(value: Any) -> Optional[date]:
    try:
        return date.fromisoformat(_text_of(value)[:10])
    except ValueError:
        return None


def promotion_gate(provenance: Any, entity_id: Any = None, today: Optional[date] = None) -> Tuple[str, Tuple[str, ...]]:
    """(disposition, failed checks) for one record. LIVE_APPROVED only when every PROMOTION_CHECKS item passes.

    Reads ``provenance`` (the record's own) and its ``promotion`` block. A failed check never raises; it yields
    QUARANTINED_PENDING_RIGHTS, or STAGED_EVALUATION_ONLY for a synthetic record (which is never promoted).
    """
    if not isinstance(provenance, Mapping):
        return QUARANTINED_PENDING_RIGHTS, PROMOTION_CHECKS
    if provenance.get("is_mock_data") is True:
        return STAGED_EVALUATION_ONLY, ("synthetic_record_not_promotable",)
    promo = provenance.get("promotion")
    promo = promo if isinstance(promo, Mapping) else {}
    today = today or date.today()
    failed = []
    declared = _text_of(promo.get("entity_id"))
    if not (declared and _text_of(promo.get("origin")) and (entity_id is None or declared == _text_of(entity_id))):
        failed.append("identity_and_origin")
    if not (_text_of(provenance.get("source")) and
            _text_of(provenance.get("source_url")).casefold().startswith(("http://", "https://"))):
        failed.append("publisher_evidence")
    evidence = promo.get("claim_evidence")
    if not (isinstance(evidence, list) and evidence and all(isinstance(e, Mapping) and _text_of(e.get("source_url"))
                                                             and _text_of(e.get("field")) for e in evidence)):
        failed.append("claim_evidence")
    rights = _text_of(provenance.get("rights_status")).casefold()
    if not (rights in RIGHTS_CLEARED_STATUSES and _text_of(promo.get("rights_basis"))
            and promo.get("redistribution_permitted") is True):
        failed.append("usage_and_redistribution_rights")
    if _text_of(provenance.get("verification_status")).casefold() not in CLAIM_EVIDENCE_STATUSES:
        failed.append("verification_status")
    verified_on = _iso_day(promo.get("last_verified_on"))
    if verified_on is None or verified_on > today or (today - verified_on).days > MAX_EVIDENCE_AGE_DAYS:
        failed.append("freshness")
    approval = promo.get("approval")
    approval = approval if isinstance(approval, Mapping) else {}
    if not (_text_of(approval.get("approved_by")) and _iso_day(approval.get("approved_on"))
            and _text_of(approval.get("evidence_ref"))
            and _text_of(approval.get("method")).casefold() in HUMAN_APPROVAL_METHODS):
        failed.append("approval_evidence")
    history = promo.get("audit_history")
    if not (isinstance(history, list) and history):
        failed.append("audit_history")
    return (LIVE_APPROVED if not failed else QUARANTINED_PENDING_RIGHTS), tuple(failed)


def runtime_eligibility_reason(provenance: Any) -> Optional[str]:
    """None only when the record passes the promotion gate (LIVE_APPROVED); otherwise why not (fail closed).

    Synthetic records (``is_mock_data`` true) are STAGED_EVALUATION_ONLY, never live. A non-synthetic record needs
    the full promotion gate; missing provenance or any failed check is RIGHTS_NOT_ESTABLISHED.
    """
    disposition, _ = promotion_gate(provenance)
    if disposition == LIVE_APPROVED:
        return None
    if disposition == STAGED_EVALUATION_ONLY:
        return STAGED_EVALUATION_ONLY_REASON
    return RIGHTS_NOT_ESTABLISHED


def exclusion_reason(category: Any, entity_id: Any, name: Any, provenance: Any = _MISSING) -> Optional[str]:
    """Why a KB record must not be used at runtime, or None when it may be used.

    Order: withheld category, prohibited provider (id, name), restricted provider (id, name), register, then the
    fail-closed provenance rule. A caller that does not pass the record's provenance gets the fail-closed result.
    """
    reason = withheld_category(category)
    if reason:
        return reason
    eid = str(entity_id or "")
    named = provider_mentions(str(name or ""))
    if EXCLUDED_ENTITY_IDS.get(eid) == PROHIBITED_SOURCE or PROHIBITED in named:
        return PROHIBITED_SOURCE
    if EXCLUDED_ENTITY_IDS.get(eid) == RESTRICTED_RIGHTS_NOT_ESTABLISHED or RESTRICTED in named:
        return RESTRICTED_RIGHTS_NOT_ESTABLISHED
    reason = REGISTER_EXCLUSIONS.get(eid)
    if reason:
        return reason
    prov = None if provenance is _MISSING else provenance
    reason = runtime_eligibility_reason(prov)
    # A promoted record must be the record it declares itself to be (its promotion block's entity_id).
    if reason is None and isinstance(prov, Mapping) and isinstance(prov.get("promotion"), Mapping)             and _text_of(prov["promotion"].get("entity_id")) not in ("", eid):
        return RIGHTS_NOT_ESTABLISHED
    return reason


def runtime_disposition(category: Any, entity_id: Any, name: Any, provenance: Any = _MISSING) -> str:
    """The record's lifecycle disposition (one of DISPOSITIONS). Only LIVE_APPROVED may reach runtime retrieval."""
    reason = exclusion_reason(category, entity_id, name, provenance)
    return LIVE_APPROVED if reason is None else DISPOSITION_BY_REASON[reason]


def is_excluded(category: Any, entity_id: Any, name: Any, provenance: Any = _MISSING) -> bool:
    return exclusion_reason(category, entity_id, name, provenance) is not None


def provenance_of(payload: Any) -> Any:
    """The provenance mapping of a stored KB payload (full_json), or None."""
    return payload.get("provenance") if isinstance(payload, Mapping) else None


def names_excluded_provider(text: Any) -> bool:
    """True when the text names a provider whose records are excluded (prohibited or restricted); the unified
    normalised matcher (provider_mentions, below) since 2026-12-04."""
    return bool(provider_mentions(text))


EXCLUDED_PROVIDER_QUERY_MESSAGE = (
    "The requested provider's records are excluded by data governance (no recorded permission to use them), so "
    "nothing is returned for it and no other provider is put in its place. Do not name, describe or suggest it; "
    "say the knowledge base holds no usable record for it.")


# --------------------------------------------------------------------------- text naming a prohibited provider
# (2026-12-02, final runtime governance closure.) A record that is itself allowed (e.g. a hotel) or a model's own text
# can still NAME a prohibited provider ("near KPJ Puteri Specialist"). Removing only the word would still identify the
# provider, so the whole string value is replaced by a visible marker. Nothing is substituted for it.
WITHHELD_TEXT = "[Withheld: this text named a provider GoWell MY has no permission to use.]"
PROHIBITED_PROVIDER_CODE = "prohibited_provider_withheld"
PROHIBITED_OPTIONS_MESSAGE = (
    "The treatment options proposed for this request named a provider GoWell MY has no permission to use, so they "
    "were withheld. No other hospital was put in their place. Ask for new options, or name a different hospital.")


# (2026-12-04, final architecture sprint.) A model-generated plan option can name a RESTRICTED provider (records
# excluded pending rights clearance, e.g. Gleneagles) from the model's own knowledge. That is not prohibited, so the
# option is not withheld; it is labelled so the user sees that GoWell MY holds no usable record for that provider and
# that the details are the model's own, unverified. Exact whole-word names from the register only; no alias list.
RESTRICTED_PROVIDER_CODE = "restricted_provider_labelled"
RESTRICTED_PROVIDER_NOTE = ("[Not in GoWell MY's approved data: this provider's records are excluded pending rights "
                            "clearance. Details below are the planner's own and unverified.]")


# --------------------------------------------------------------------------- unified provider matcher (2026-12-04)
# One matcher for every output path: KB record names, plan options, the SSE final guard and the token-stream guard.
# Normalisation, not guessing: Unicode compatibility form, accents removed, case folded, every run of non-letters/
# digits is a separator, and up to MAX_JOINED_TOKENS adjacent tokens are also joined. So "Gleneagles", "GLEN EAGLES",
# "Glen-Eagles", "Glëneagles" and "K.P.J." all reach the same key, while "Kpjx" or "Gleneaglesville" (another word)
# do not. Aliases are a separate, explicit table: an alias is added only with record evidence or an owner decision;
# no KB record carries an alias field (checked 2026-12-04), so the table is empty. Misspellings are NOT guessed.
PROHIBITED = "prohibited"
RESTRICTED = "restricted"
MAX_JOINED_TOKENS = 3
PROVIDER_KEYS: Dict[str, str] = {**{w: PROHIBITED for w in PROHIBITED_PROVIDER_WORDS},
                                 **{w: RESTRICTED for w in RESTRICTED_PROVIDER_WORDS}}
# compact alias -> disposition; entries need record evidence or an owner decision (none as of 2026-12-04)
APPROVED_PROVIDER_ALIASES: Dict[str, str] = {}


def _normal_tokens(text: str) -> list:
    import unicodedata
    folded = unicodedata.normalize("NFKD", text)
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch)).casefold()
    return _WORD.findall(folded)


def _keys() -> Dict[str, str]:
    return {**APPROVED_PROVIDER_ALIASES, **PROVIDER_KEYS}


def provider_mentions(text: Any) -> FrozenSet[str]:
    """The dispositions (PROHIBITED / RESTRICTED) of excluded providers the text names; empty when none."""
    if not isinstance(text, str) or not text:
        return frozenset()
    tokens, keys, found = _normal_tokens(text), _keys(), set()
    for i in range(len(tokens)):
        joined = ""
        for token in tokens[i:i + MAX_JOINED_TOKENS]:
            joined += token
            if joined in keys:
                found.add(keys[joined])
    return frozenset(found)


def names_restricted_provider(text: Any) -> bool:
    """True when the text names a RESTRICTED (excluded pending rights clearance, not prohibited) provider."""
    return RESTRICTED in provider_mentions(text)


def names_prohibited_provider(text: Any) -> bool:
    """True when the text names a prohibited provider (normalised whole tokens; see provider_mentions)."""
    return PROHIBITED in provider_mentions(text)


# Inline label for free text in any outgoing event (travel, logistics, final plan, notes) naming a RESTRICTED
# provider; a link naming one is replaced (prefixing would break it). Medical options carry the longer
# RESTRICTED_PROVIDER_NOTE from the medical subgraph.
RESTRICTED_INLINE_NOTE = "[Not in GoWell MY's approved data; unverified]"
RESTRICTED_LINK_TEXT = "[Link removed: this provider is not in GoWell MY's approved data.]"
_LINK = re.compile(r"(?:https?://|www\.)[^\s)\]>\"']+", re.IGNORECASE)


def guard_output(value: Any) -> Tuple[Any, int, int]:
    """(value, withheld, labelled): the one output boundary for user-facing data.

    Strings naming a prohibited provider are replaced by WITHHELD_TEXT; strings naming a restricted provider are
    labelled once (links replaced). Walks dicts, lists and tuples; keys and non-strings are kept; input unchanged.
    """
    if isinstance(value, str):
        named = provider_mentions(value)
        if PROHIBITED in named:
            return WITHHELD_TEXT, 1, 0
        if RESTRICTED in named:
            if value.lstrip().lower().startswith(("http://", "https://", "www.")):
                return RESTRICTED_LINK_TEXT, 0, 1
            text = _LINK.sub(lambda m: RESTRICTED_LINK_TEXT if RESTRICTED in provider_mentions(m.group(0))
                             else m.group(0), value)
            if RESTRICTED_INLINE_NOTE in text or RESTRICTED_PROVIDER_NOTE in text:
                return text, 0, int(text != value)
            return f"{RESTRICTED_INLINE_NOTE} {text}", 0, 1
        return value, 0, 0
    if isinstance(value, dict):
        out, w, l = {}, 0, 0
        for key, item in value.items():
            out[key], a, b = guard_output(item)
            w, l = w + a, l + b
        return out, w, l
    if isinstance(value, (list, tuple)):
        items, w, l = [], 0, 0
        for item in value:
            new, a, b = guard_output(item)
            items.append(new)
            w, l = w + a, l + b
        return (type(value)(items) if isinstance(value, tuple) else items), w, l
    return value, 0, 0


class ProviderStreamGuard:
    """Guards text that arrives in fragments (token streaming), so a name split across chunks ("Glen" + "eagles",
    "KP" + "J") is still caught. A trailing fragment that could be the start of a provider key is held back until
    the next chunk (or flush) decides; at most HOLD_LIMIT characters are ever held."""

    HOLD_LIMIT = 64

    def __init__(self) -> None:
        self._held = ""
        self._labelled = False

    def feed(self, chunk: str) -> str:
        buf = self._held + (chunk or "")
        named = provider_mentions(buf)
        if PROHIBITED in named:
            self._held = ""
            return WITHHELD_TEXT
        if RESTRICTED in named:
            self._held = ""
            out = buf if self._labelled else f"{RESTRICTED_INLINE_NOTE} {buf}"
            self._labelled = True
            return out
        cut = self._hold_from(buf)
        self._held = buf[cut:]
        return buf[:cut]

    def flush(self) -> str:
        out, self._held = self._held, ""
        return out

    def _hold_from(self, buf: str) -> int:
        spans = [m for m in _WORD.finditer(buf.casefold())][-MAX_JOINED_TOKENS:]
        keys = _keys()
        for i, first in enumerate(spans):
            joined = "".join(_normal_tokens(buf[first.start():]))
            if joined and any(k.startswith(joined) and k != joined for k in keys):
                start = first.start()
                return start if len(buf) - start <= self.HOLD_LIMIT else len(buf)
        return len(buf)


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
