# ai_service/src/agentic/policies/intent_sovereignty.py
"""Deterministic intent sovereignty for clinic city and accessibility (IC-2, 2026-12-02).

Owner principle "User Intent Sovereignty" (OD-2): agents suggest, they never replace a hard requirement. Before
this module the user's medical city and accessibility needs reached the planners only as prompt text; no code
compared a proposed clinic's city or a proposed hotel's accessibility with them. Two runtime boundaries now do:

  medical_subgraph.node_medical_planner   every plan option's clinic city vs the user's medical city
  travel_subgraph (selection + verifier)  the selected hotel's accessibility evidence vs the user's needs,
                                          and the hotel's city vs the user's medical city

Vocabulary (the project's own, see the IC-2 report): the requested value is USER_SELECTED; every option is
AGENT_SUGGESTED and stays so (this module never marks anything user-confirmed); evidence is graded and an
unknown is never upgraded:

  location evidence   system_verified (KB record, verification_status "verified") | catalogue_recorded (KB record,
                      not verified) | agent_claimed (only the planner's text) | unknown
  location outcome    match | mismatch | conflict (KB and planner disagree) | unresolved
  accessibility       confirmed (verified KB record) | provider_claimed (KB record lists it, unverified) |
                      unverified (only the planner's output lists it) | unknown (no evidence) |
                      unsupported (explicitly negative)

Places come from a small REVIEWED table of Malaysian cities and their states (plus the two Thai hubs in the KB
metadata). A requested state matches any city in it; a requested city matches only that city. A name not in the
table is never guessed: it matches only by literal containment, otherwise the outcome is unresolved.
No model call, no network, no dependency.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .data_governance import is_excluded, provenance_of

POLICY_NAME = "intent_sovereignty"
POLICY_VERSION = "1.0"
CITY_MISMATCH_CODE = "clinic_city_mismatch"
USER_SELECTED, AGENT_SUGGESTED = "USER_SELECTED", "AGENT_SUGGESTED"
SYSTEM_VERIFIED, CATALOGUE_RECORDED, AGENT_CLAIMED, UNKNOWN = "system_verified", "catalogue_recorded", "agent_claimed", "unknown"
MATCH, MISMATCH, CONFLICT, UNRESOLVED = "match", "mismatch", "conflict", "unresolved"
CONFIRMED, PROVIDER_CLAIMED, UNVERIFIED, UNSUPPORTED = "confirmed", "provider_claimed", "unverified", "unsupported"

# --------------------------------------------------------------------------- places (reviewed 2026-12-02)
# state key -> aliases; city key -> (state key, aliases). Federal territories are their own state.
STATES: Dict[str, Tuple[str, ...]] = {
    "kuala lumpur": ("kuala lumpur", "wilayah persekutuan kuala lumpur"), "putrajaya": ("putrajaya",),
    "labuan": ("labuan",), "selangor": ("selangor",), "penang": ("penang", "pulau pinang"),
    "johor": ("johor",), "melaka": ("melaka", "malacca"), "perak": ("perak",), "sabah": ("sabah",),
    "sarawak": ("sarawak",), "kedah": ("kedah",), "kelantan": ("kelantan",), "terengganu": ("terengganu",),
    "pahang": ("pahang",), "negeri sembilan": ("negeri sembilan",), "perlis": ("perlis",),
    "bangkok": ("bangkok",), "phuket": ("phuket",),
}
CITIES: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "kuala lumpur": ("kuala lumpur", ("kuala lumpur", "kl", "klcc")),
    "shah alam": ("selangor", ("shah alam",)), "petaling jaya": ("selangor", ("petaling jaya",)),
    "subang jaya": ("selangor", ("subang jaya",)), "bandar sunway": ("selangor", ("bandar sunway",)),
    "klang": ("selangor", ("klang",)), "cyberjaya": ("selangor", ("cyberjaya",)),
    "george town": ("penang", ("george town", "georgetown")), "bayan lepas": ("penang", ("bayan lepas",)),
    "butterworth": ("penang", ("butterworth",)),
    "johor bahru": ("johor", ("johor bahru", "johor baharu", "jb")),
    "iskandar puteri": ("johor", ("iskandar puteri", "nusajaya", "medini")),
    "ipoh": ("perak", ("ipoh",)), "kota kinabalu": ("sabah", ("kota kinabalu",)),
    "kuching": ("sarawak", ("kuching",)), "miri": ("sarawak", ("miri",)), "alor setar": ("kedah", ("alor setar",)),
    "kota bharu": ("kelantan", ("kota bharu",)), "kuala terengganu": ("terengganu", ("kuala terengganu",)),
    "kuantan": ("pahang", ("kuantan",)), "seremban": ("negeri sembilan", ("seremban",)), "kangar": ("perlis", ("kangar",)),
}
# A name that is both a city and its state ("Melaka", "Penang") is read as the state: it covers both.
WORD = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class Place:
    state: str
    city: Optional[str] = None  # None = state-level only

    def label(self) -> str:
        return self.city.title() if self.city else self.state.title()


def _norm(text: Any) -> str:
    return " " + " ".join(WORD.findall(str(text or "").casefold())) + " "


def _has(norm: str, alias: str) -> bool:
    return f" {alias} " in norm


def resolve_place(text: Any) -> Optional[Place]:
    """The single place a text names, or None (nothing known, or two different places)."""
    norm = _norm(text)
    cities = {c for c, (_, aliases) in CITIES.items() if any(_has(norm, a) for a in aliases)}
    states = {s for s, aliases in STATES.items() if any(_has(norm, a) for a in aliases)}
    city_states = {CITIES[c][0] for c in cities}
    if len(city_states) > 1 or (cities and states - city_states):
        return None                                    # cities of different states, or a city plus another state
    if len(cities) == 1:
        city = next(iter(cities))
        return Place(CITIES[city][0], city)
    if cities:                                         # several cities of one state
        return Place(next(iter(city_states)))
    return Place(next(iter(states))) if len(states) == 1 else None


def compare_places(requested: Place, candidate: Place) -> str:
    if requested.city is None:
        return MATCH if candidate.state == requested.state else MISMATCH
    if candidate.state != requested.state:
        return MISMATCH
    if candidate.city is None:
        return UNRESOLVED                      # same state, city not stated
    return MATCH if candidate.city == requested.city else MISMATCH


# --------------------------------------------------------------------------- KB evidence (read-only)
def _kb_rows(db_dir: Optional[Path], category: str) -> List[Tuple[str, str, dict]]:
    if db_dir is None:
        return []
    db = (Path(db_dir) / "medical_knowledge.db").resolve()
    if not db.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)) as con:
            rows = con.execute("SELECT entity_id, name, full_json FROM knowledge_entities WHERE category = ?",
                               (category,)).fetchall()
    except sqlite3.Error:
        return []
    out = []
    for eid, name, full_json in rows:
        try:
            payload = json.loads(full_json) if full_json else {}
        except (TypeError, ValueError):
            payload = {}
        if is_excluded(category, eid, name, provenance_of(payload)):
            continue  # data governance (2026-12-02; record-level 2026-12-04): a withheld record gives no evidence
        out.append((str(eid), str(name or ""), payload if isinstance(payload, dict) else {}))
    return out


def _verified(payload: dict) -> bool:
    from ..tools.medical_knowledge_base_tool import verification_status  # local import: no cycle at load time
    return verification_status(payload.get("provenance")) == "verified"


def _location_text(data: dict) -> str:
    parts = []
    for key in ("city", "state", "location", "address"):
        value = data.get(key)
        parts.append(" ".join(str(v) for v in value.values()) if isinstance(value, dict) else str(value or ""))
    return " ".join(parts)


def hospital_places(db_dir: Optional[Path]) -> Dict[str, Tuple[Optional[Place], bool]]:
    """entity_id -> (place stated by the KB hospital record, record verified?)."""
    return {eid: (resolve_place(_location_text(p.get("data") or {})), _verified(p))
            for eid, _, p in _kb_rows(db_dir, "hospital")}


def _tokens(text: Any) -> set:
    return {t for t in WORD.findall(str(text or "").casefold()) if len(t) >= 3}


def match_kb_record(rows: List[Tuple[str, str, dict]], name: Any) -> Optional[Tuple[str, str, dict]]:
    """The single KB record whose name contains every 3+ letter word of `name` (the E-4 catalogue rule)."""
    wanted = _tokens(name)
    if not wanted:
        return None
    found = [r for r in rows if wanted <= _tokens(r[1])]
    return found[0] if len(found) == 1 else None


# --------------------------------------------------------------------------- clinic city
def requested_city(profile: Any, request_text: Any = None) -> Tuple[Optional[str], Optional[str]]:
    """(the user's medical city, its source). The profile field first; else a single place named in the request."""
    trip = getattr(profile, "current_trip", None)
    value = getattr(trip, "medical_destination_city", None)
    if value and str(value).strip():
        return str(value).strip(), "profile.medical_destination_city"
    place = resolve_place(request_text) if request_text else None
    return (place.label(), "request_text") if place else (None, None)


def location_check(requested: str, *, option_location: Any, kb_place: Optional[Place], kb_verified: bool,
                   kb_entity_id: Optional[str]) -> Dict[str, Any]:
    """Compare one AGENT_SUGGESTED clinic with the USER_SELECTED city. Returns a JSON-compatible record."""
    req_place = resolve_place(requested)
    agent_place = resolve_place(option_location)
    record = {"policy": f"{POLICY_NAME} {POLICY_VERSION}", "requested_city": requested,
              "requested_status": USER_SELECTED, "option_status": AGENT_SUGGESTED,
              "kb_entity_id": kb_entity_id, "kb_place": kb_place.label() if kb_place else None,
              "agent_place": agent_place.label() if agent_place else None}
    if req_place is None:
        literal = _norm(requested).strip()
        hit = bool(literal) and (f" {literal} " in _norm(option_location))
        record.update(evidence=AGENT_CLAIMED if hit else UNKNOWN, outcome=MATCH if hit else UNRESOLVED,
                      reason="requested city is not in the reviewed place table; compared literally")
        return record
    if kb_place is not None and agent_place is not None and compare_places(kb_place, agent_place) == MISMATCH \
            and compare_places(agent_place, kb_place) == MISMATCH:
        record.update(evidence=CATALOGUE_RECORDED, outcome=CONFLICT,
                      reason=f"the catalogue places this clinic in {kb_place.label()}, the plan says {agent_place.label()}")
        return record
    place, evidence = ((kb_place, SYSTEM_VERIFIED if kb_verified else CATALOGUE_RECORDED) if kb_place is not None
                       else (agent_place, AGENT_CLAIMED) if agent_place is not None else (None, UNKNOWN))
    if place is None:
        record.update(evidence=UNKNOWN, outcome=UNRESOLVED, reason="no usable location for this clinic")
        return record
    outcome = compare_places(req_place, place)
    record.update(evidence=evidence, outcome=outcome,
                  reason={MATCH: f"in {req_place.label()}",
                          MISMATCH: f"in {place.label()}, not {req_place.label()}",
                          UNRESOLVED: f"in {place.label()}; the city within it is not stated"}[outcome])
    return record


UNRESOLVED_CITY_NOTE = "Clinic city not confirmed ({reason}); check it before you choose this plan."


def city_mismatch_message(requested: str, records: Iterable[dict]) -> str:
    reasons = "; ".join(sorted({r["reason"] for r in records}))
    return (f"Medical planning stopped: every proposed clinic is outside {requested}, the city you chose "
            f"({reasons}). Nothing was substituted. Keep {requested}, or change the city in your request.")


# --------------------------------------------------------------------------- accessibility
# need category -> words that evidence it (reviewed 2026-12-02). Matching needs the category's own word:
# "Accessible rooms" or "Step-free entrance" alone is not wheelchair evidence.
ACCESS_CATEGORIES: Dict[str, Tuple[str, ...]] = {
    "wheelchair": ("wheelchair",),
    "elevator": ("elevator", "lift"),
    "step_free": ("step free", "stepfree", "ground floor", "barrier free"),
    "accessible_bathroom": ("accessible bathroom", "roll in shower", "grab bar", "grab bars"),
}
NEGATIONS = ("no", "not", "without", "lacks", "unavailable", "none")


def need_category(need: Any) -> Optional[str]:
    norm = _norm(need)
    for cat, words in ACCESS_CATEGORIES.items():
        if any(_has(norm, w) for w in words):
            return cat
    return None


def _feature_says(need: Any, feature: Any) -> Optional[bool]:
    """True = the feature evidences the need, False = it explicitly denies it, None = says nothing about it.
    A denial is a negation word within the two words before the evidence word ("no wheelchair access",
    "not wheelchair accessible"), or "not available" / "unavailable" right after it."""
    words_f = _norm(feature).split()
    cat = need_category(need)
    terms = ACCESS_CATEGORIES[cat] if cat else (_norm(need).strip(),)
    for term in terms:
        t = term.split()
        if not t:
            continue
        for i in range(len(words_f) - len(t) + 1):
            if words_f[i:i + len(t)] == t:
                before = words_f[max(0, i - 2):i]
                after = words_f[i + len(t):i + len(t) + 3]
                denied = any(w in NEGATIONS for w in before) or "unavailable" in after or                     any(after[j:j + 2] == ["not", "available"] for j in range(len(after)))
                return not denied
    return None


def accessibility_check(needs: Iterable[Any], hotel: Any, kb_rows: List[Tuple[str, str, dict]]) -> Dict[str, Any]:
    """Grade the selected hotel's evidence for each USER_SELECTED need. JSON-compatible record."""
    needs = [str(n) for n in needs or [] if str(n).strip()]
    name = getattr(hotel, "name", None)
    agent_features = list(getattr(hotel, "accessibility_features", None) or [])
    kb = match_kb_record(kb_rows, name)
    kb_features = list(((kb[2].get("data") or {}).get("accessibility_features") or [])) if kb else []
    kb_ok = _verified(kb[2]) if kb else False
    per_need = []
    for need in needs:
        kb_says = [s for s in (_feature_says(need, f) for f in kb_features) if s is not None]
        ag_says = [s for s in (_feature_says(need, f) for f in agent_features) if s is not None]
        if False in kb_says or False in ag_says:
            grade = UNSUPPORTED
        elif True in kb_says:
            grade = CONFIRMED if kb_ok else PROVIDER_CLAIMED
        elif True in ag_says:
            grade = UNVERIFIED
        else:
            grade = UNKNOWN
        per_need.append({"need": need, "status": USER_SELECTED, "category": need_category(need), "evidence": grade})
    grades = {n["evidence"] for n in per_need}
    outcome = (UNSUPPORTED if UNSUPPORTED in grades else UNKNOWN if UNKNOWN in grades
               else UNVERIFIED if UNVERIFIED in grades else PROVIDER_CLAIMED if PROVIDER_CLAIMED in grades
               else CONFIRMED if grades else "not_requested")
    return {"policy": f"{POLICY_NAME} {POLICY_VERSION}", "hotel": name, "option_status": AGENT_SUGGESTED,
            "kb_entity_id": kb[0] if kb else None, "needs": per_need, "outcome": outcome}


ACCESS_RANK = {CONFIRMED: 0, PROVIDER_CLAIMED: 1, "not_requested": 1, UNVERIFIED: 2, UNKNOWN: 3, UNSUPPORTED: 4}
UNVERIFIED_ACCESS_NOTE = ("Accessibility ({needs}) is stated only by the planning assistant and is not confirmed; "
                          "check with the hotel.")


UNKNOWN_ACCESS_NOTE = "No evidence that this hotel offers: {needs}. It is not treated as accessible."
UNSUPPORTED_ACCESS_NOTE = "This hotel states it does not offer: {needs}."


def access_note(check: Dict[str, Any]) -> Optional[str]:
    """The visible card note for a hotel's accessibility evidence (None when it is recorded evidence)."""
    def needs(grade):
        return ", ".join(n["need"] for n in check["needs"] if n["evidence"] == grade)
    parts = [template.format(needs=needs(grade)) for grade, template in
             ((UNSUPPORTED, UNSUPPORTED_ACCESS_NOTE), (UNKNOWN, UNKNOWN_ACCESS_NOTE), (UNVERIFIED, UNVERIFIED_ACCESS_NOTE))
             if needs(grade)]
    return " ".join(parts) or None


def accessibility_needs(profile: Any) -> List[str]:
    prefs = getattr(profile, "preferences", None)
    if isinstance(profile, dict):
        prefs = profile.get("preferences")
    value = prefs.get("accessibility_needs") if isinstance(prefs, dict) else getattr(prefs, "accessibility_needs", None)
    return [str(v) for v in (value or []) if str(v).strip()]
