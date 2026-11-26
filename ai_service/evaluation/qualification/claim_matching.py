"""CI-07 (GOWELLMY-ODR-20261126-R2): deterministic, explicit claim-to-evidence matching.

Replaces build_qualification._match(), a first-match keyword-substring search. That search let
"ACHS International accreditation" support "has an international patient centre" (SC-069),
gave a different hospital name a SUPPORTED result (SC-089), and turned every SUPPORTED check
into CONFIRMED whatever the evidence limitation said (SC-084, SC-020, SC-077).

The model here keeps these apart:
  entity identity        claim.subject == assertion entity (never a similar name)
  predicate              an explicit (claim predicate, evidence predicate) relation table
  claimed value          value keys from explicit tables, plus name/address string comparison
  evidence support       the recorded check result (SUPPORTED / WEAK / NOT_FOUND / NOT_CHECKED)
  evidence limitation    scope (facility/group), uncovered qualifiers, unknown validity
  contradiction          open CONFLICT contradictions for the same entity and predicate
  rights eligibility     a separate field; it never changes the support result

Every claim check in RAG_DATASET_V3 has exactly one entry in CHECK_ASSERTIONS. The table was
written by the engineer from each check's own recorded claim text and excerpt
(mapping_method RULE_TABLE). It is NOT a human review. A keyword alone never establishes support:
a value without an explicit rule is NOT_CHECKED.

Dispositions (closed vocabulary, never converted into each other):
  CONFIRMED, PARTIALLY_SUPPORTED, CONFLICT, NOT_FOUND, NOT_CHECKED, WEAK, EXCLUDED, UNRESOLVED.
CONFIRMED_ABSENT is part of the vocabulary but this matcher never produces it: no recorded
evidence establishes an absence.
"""
from __future__ import annotations

import re
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

MATCHER_VERSION = "ci07-2.1.0"   # R2.1: centre rule (OD-ACC-01), incident/rights cap (ACC-02/03), anchored names (ACC-05), generic-definition cap (A5)
MAPPING_METHOD = "RULE_TABLE (engineer-authored from recorded check text; not human-reviewed)"

CONFIRMED, PARTIAL, CONFLICT, NOT_FOUND, NOT_CHECKED, WEAK, EXCLUDED, UNRESOLVED, CONFIRMED_ABSENT = (
    "CONFIRMED", "PARTIALLY_SUPPORTED", "CONFLICT", "NOT_FOUND", "NOT_CHECKED", "WEAK", "EXCLUDED",
    "UNRESOLVED", "CONFIRMED_ABSENT")
DISPOSITIONS = (CONFIRMED, PARTIAL, CONFLICT, NOT_FOUND, NOT_CHECKED, WEAK, EXCLUDED, UNRESOLVED, CONFIRMED_ABSENT)

# value_match values
EXACT, ENTAILED, SUBSET, DIFFERENT, RELATED, NA = "EXACT", "ENTAILED", "SUBSET", "DIFFERENT", "RELATED", "NOT_APPLICABLE"

# ---------------------------------------------------------------------------
# Evidence side: one entry per V3 claim check, keyed by (source_id, recorded claim text).
# Assertion: (predicate, value[, options]). value is a key, a name string, "EXCERPT" (compare
# against the evidence excerpt), or a set of locality tokens. "non_seed:*" predicates describe
# evidence no seed claim can use. "*" marks a whole-entity NOT_CHECKED record.
# ---------------------------------------------------------------------------
GROUP = {"scope": "group"}
CHECK_ASSERTIONS: Dict[Tuple[Optional[str], str], List[tuple]] = {
    ("SRC-H-PC-01", "International patient services / visa extension / airport transfer / interpreter / MSQH / MHTC / "
                    "orthopaedics / name / address"): [("*", None)],
    ("SRC-H-GKL-01", "Hospital name is Gleneagles Hospital Kuala Lumpur"): [("name", "Gleneagles Hospital Kuala Lumpur")],
    ("SRC-H-GKL-03", "Located on Jalan Ampang, 50450 Kuala Lumpur"): [("address", "EXCERPT")],
    ("SRC-H-GKL-02", "Serves international patients"): [("international_patient_services", True)],
    ("SRC-H-GKL-02", "Accredited by Joint Commission International (JCI)"): [("certification", ("JCI", "accreditation"))],
    ("SRC-H-GKL-02", "MSQH accredited"): [("certification", ("MSQH", "accreditation"))],
    ("SRC-H-GKL-01", "Offers orthopaedic & trauma surgery"): [("specialization", "orthopaedics")],
    # The excerpt is the address block only; the name in the recorded claim text is not in the
    # excerpt, so this record supports the address and not the name.
    ("SRC-H-IH-01", "Island Hospital at 308 Macalister Road, George Town, Penang"): [("address", "EXCERPT")],
    ("SRC-H-IH-03", "End-to-end services for international patients"): [("international_patient_services", True)],
    ("SRC-H-IH-03", "Offers airport transfer to the hospital"): [("international_service", ("airport_transfer", ()))],
    ("SRC-H-IH-03", "Offers visa extension arrangements"): [("international_service", ("visa_extension", ()))],
    ("SRC-H-IH-02", "Recognised by ACHS"): [("certification", ("ACHS", "accreditation"))],
    ("SRC-H-IH-02", "MSQH accreditation"): [("certification", ("MSQH", "accreditation"))],
    ("SRC-H-IH-01", "MHTC Elite Partner (seed claim)"): [("certification", ("MHTC", "elite_partner"))],
    ("SRC-H-IH-01", "Orthopaedic surgery available"): [("specialization", "orthopaedics")],
    ("SRC-H-GP-02", "Hospital name is Gleneagles Hospital Penang"): [("name", "Gleneagles Hospital Penang")],
    ("SRC-H-GP-02", "JCI accredited (2016)"): [("certification", ("JCI", "accreditation"))],
    # R2.1 (A5): the excerpt is a generic definition of the specialty, not a hospital-specific
    # statement; provision is inferred only from the section location -> at most PARTIAL.
    ("SRC-H-GP-01", "Offers cardiology"): [("specialization", "cardiology", {"excerpt_kind": "generic_definition"})],
    ("SRC-H-GP-01", "International patient services"): [("international_patient_services", True)],
    ("SRC-H-GP-01", "Address 1 Jalan Pangkor (seed claim)"): [("address", "ANY")],
    ("SRC-H-GP-01", "Airport transfer (seed claim)"): [("international_service", ("airport_transfer", ()))],
    ("SRC-H-SMC-01", "ACHS International accreditation"): [("certification", ("ACHS", "accreditation"))],
    ("SRC-H-SMC-01", "Welcomes international patients"): [("international_patient_services", True)],
    ("SRC-H-SMC-01", "Robotic surgery available"): [("specialization", "robotic_surgery")],
    ("SRC-H-SMC-01", "Has a cancer centre"): [("specialization", "cancer_centre")],
    ("SRC-H-SMC-01", "Located in Sunway City"): [("location", frozenset({"sunway", "city"}))],
    ("SRC-H-SMC-01", "MHTC Elite Partner (seed claim)"): [("certification", ("MHTC", "elite_partner"))],
    ("SRC-H-MMC-01", "Located in Melaka town centre"): [("location", frozenset({"melaka", "town", "centre"}))],
    ("SRC-H-MMC-02", "Services for foreign patients"): [("international_patient_services", True)],
    ("SRC-H-MMC-02", "Helps arrange travel from airport or ferry terminal"): [
        ("international_service", ("ferry_terminal_travel_assistance", ())),
        ("international_service", ("airport_travel_assistance", ()))],
    ("SRC-H-MMC-02", "MHTC Elite Partner"): [("certification", ("MHTC", "elite_partner"))],
    ("SRC-H-MMC-01", "MSQH accreditation"): [("certification", ("MSQH", "accreditation"))],
    ("SRC-H-MMC-03", "Bone & joint replacement / orthopaedics"): [("specialization", "orthopaedics")],
    ("SRC-H-GJ-01", "Site name is Gleneagles Hospital Johor"): [("name", "Gleneagles Hospital Johor")],
    ("SRC-H-GJ-02", "In Medini's Lifestyle precinct"): [("location", frozenset({"medini", "lifestyle", "precinct"}))],
    ("SRC-H-GJ-01", "About 20 minutes from the Singapore-Tuas checkpoint"): [("non_seed:proximity", "singapore_tuas_checkpoint")],
    ("SRC-H-GJ-01", "Offers orthopaedic & trauma surgery"): [("specialization", "orthopaedics")],
    ("SRC-H-GJ-01", "JCI accredited (seed claim)"): [("certification", ("JCI", "accreditation"))],
    ("SRC-H-GJ-01", "Located in Iskandar Puteri (seed claim)"): [("address", "ANY")],
    ("SRC-H-GJ-01", "Singapore transfer service (seed claim)"): [("international_service", ("singapore_transfer", ()))],
    # An address block is an address. It never establishes the hospital's name (CC-02 / CX-15).
    ("SRC-H-KPJ-01", "Puteri Specialist Hospital address in Johor Bahru"): [("address", "EXCERPT")],
    ("SRC-H-KPJ-01", "Orthopaedic and trauma surgery offered"): [("specialization", "orthopaedics")],
    ("SRC-H-KPJ-02", "International patient services (group level)"): [("international_patient_services", True, GROUP)],
    ("SRC-H-KPJ-01", "MSQH accredited (seed claim)"): [("certification", ("MSQH", "accreditation"))],
    ("SRC-V-IMI-01", "The portal is the official Immigration Department of Malaysia site"): [("non_seed:visa_portal", "owner")],
    ("SRC-V-IMI-03", "A by-country list of visa requirements is published"): [("non_seed:visa_list", "published")],
    ("SRC-V-IMI-03", "Citizens of China need/do not need a visa"): [("non_seed:visa_rule", "china")],
    ("SRC-V-IMI-03", "A medical treatment visa / medical visit rule exists"): [("non_seed:visa_rule", "medical_visit")],
    ("SRC-V-KLN-01", "MOFA points visitors to the electronic visa application"): [("non_seed:visa_portal", "evisa_pointer")],
    ("SRC-V-TH-01", "Thai e-visa medical treatment category"): [("non_seed:visa_rule", "th_medical")],
    ("SRC-R-MHTC-01", "MHTC guides patients to hospitals and processes"): [("non_seed:org_role", "mhtc")],
    ("SRC-R-MHTC-01", "MHTC cost benchmarks are guided by the Ministry of Health"): [("non_seed:org_role", "mhtc_moh")],
    ("SRC-R-MSQH-02", "What MSQH hospital accreditation is"): [("non_seed:definition", "msqh")],
    ("SRC-R-MSQH-03", "MSQH publishes a public list of accredited hospitals with date ranges"): [("non_seed:registry", "msqh_list")],
    ("SRC-R-MSQH-03", "Some listed accreditation ranges had ended before the access date"): [("non_seed:registry", "msqh_lapsed")],
    ("SRC-C-NHS-01", "Full recovery from knee replacement may take months"): [("non_seed:recovery_guidance", "overall")],
    ("SRC-C-NHS-01", "Driving: at least 6 weeks (total) / 3 weeks (partial knee replacement)"): [("non_seed:recovery_guidance", "drive")],
    ("SRC-C-NHS-01", "Return to work usually after about 6 to 12 weeks"): [("non_seed:recovery_guidance", "work")],
    ("SRC-C-NHS-01", "Usually leave hospital 1 to 4 days after the operation"): [("non_seed:recovery_guidance", "stay")],
    ("SRC-C-NHS-01", "When it is safe to fly after knee replacement"): [("non_seed:recovery_guidance", "fly")],
    (None, "Hip replacement recovery period"): [("non_seed:recovery_guidance", "hip")],
}

# ---------------------------------------------------------------------------
# Claim side: explicit value keys for seed values. A value missing from these tables is never
# guessed by keyword; it is NOT_CHECKED (no rule).
# ---------------------------------------------------------------------------
CERT_KEYS = {"JCI Accredited": ("JCI", "accreditation"), "MSQH Accredited": ("MSQH", "accreditation"),
             "ACHS Accredited": ("ACHS", "accreditation"), "MHTC Elite Partner": ("MHTC", "elite_partner"),
             "MHTC Partner": ("MHTC", "partner")}
SPEC_KEYS = {"Orthopaedics": "orthopaedics", "Orthopedics": "orthopaedics", "Cardiology": "cardiology",
             "Cancer Center": "cancer_centre", "Robotic Surgery": "robotic_surgery"}
SERVICE_KEYS = {"Airport Transfer": ("airport_transfer", ()), "Visa Extension": ("visa_extension", ()),
                "Ferry terminal pickup": ("ferry_terminal_pickup", ()),
                "Ferry terminal pickup (from Dumai/Bengkalis)": ("ferry_terminal_pickup", ("Dumai", "Bengkalis")),
                "Singapore Transfer Service": ("singapore_transfer", ()), "Visa processing": ("visa_processing", ())}
# Service evidence that is related to, but narrower or broader than, the claimed service.
SERVICE_PARTIAL = {("ferry_terminal_pickup", "ferry_terminal_travel_assistance"),
                   ("airport_transfer", "airport_travel_assistance")}
# (claim predicate) -> evidence predicates that may bear on it.
PREDICATE_RELATIONS = {
    "name": ("name",), "address": ("address", "location"), "certification": ("certification",),
    "specialization": ("specialization",), "international_service": ("international_service",),
    # Services for international patients do not establish a dedicated centre.
    "has_international_patient_center": ("international_patient_services",),
}
VALIDITY_REQUIRED = {"certification"}      # OD-D: historical evidence never proves current validity

# R2.1 (OD-ACC-01) uniform centre / unit rule: a claim that a named unit exists is CONFIRMED only
# when the evidence EXCERPT itself names the unit (token-anchored). A section heading or location
# alone gives at most PARTIALLY_SUPPORTED. Applies equally to specialty centres and to the
# international patient centre (SC-067 and SC-069 now follow the same rule).
CENTRE_PHRASES = {
    ("specialization", "cancer_centre"): (("cancer", "centre"), ("cancer", "center")),
    ("has_international_patient_center", True): (("international", "patient", "centre"), ("international", "patient", "center"),
                                                 ("international", "patients", "centre"), ("international", "patients", "center")),
}

_RANK = {CONFIRMED: 4, PARTIAL: 3, WEAK: 2, UNRESOLVED: 1}
INCIDENT_REASON = ("support rests on rights-excluded / incident-affected evidence (INC-01); it cannot establish a "
                   "positive result; requires human re-verification")


def norm_tokens(text: str) -> List[str]:
    """Documented normalisation: lower-case, then split on every non-alphanumeric character
    (spaces, punctuation, apostrophes, hyphens, '&'). Comparison is on the token sequence."""
    return re.findall(r"[0-9a-z]+", (text or "").lower())


def contains_tokens(haystack: Sequence[str], needle: Sequence[str]) -> bool:
    """Token-anchored contiguous containment (no partial-word matches)."""
    n = len(needle)
    return n > 0 and any(list(haystack[i:i + n]) == list(needle) for i in range(len(haystack) - n + 1))


def name_match(claim_value: str, excerpt: str) -> str:
    """EXACT: the claim occurs verbatim in the excerpt on word boundaries; NORMALISED: it occurs
    after normalisation; NO_MATCH otherwise."""
    if claim_value and re.search(r"(?<![0-9A-Za-z])" + re.escape(claim_value) + r"(?![0-9A-Za-z])", excerpt or ""):
        return "EXACT"
    return "NORMALISED" if contains_tokens(norm_tokens(excerpt), norm_tokens(claim_value)) else "NO_MATCH"


def claim_key(predicate: str, value) -> Optional[object]:
    """The explicit comparison key of a seed value, or None when no rule exists."""
    if predicate == "certification":
        return CERT_KEYS.get(value)
    if predicate == "specialization":
        return SPEC_KEYS.get(value)
    if predicate == "international_service":
        return SERVICE_KEYS.get(value)
    if predicate == "has_international_patient_center":
        return True if str(value) == "True" else None
    if predicate in ("name", "address"):
        return value if value else None
    return None


def _compare(predicate: str, key, ev_pred: str, ev_value, excerpt: str) -> Tuple[str, List[str], str]:
    """(value_match, unsupported_parts, explanation). DIFFERENT means the values disagree;
    NA means this evidence does not bear on the claim at all."""
    if predicate == "name":
        # R2.1 (OD-ACC-05): the rule-table name must itself occur in the excerpt, else the
        # assertion is rejected. The claim is then compared token-for-token with that anchored
        # name. A website heading is never treated as the legal / registered name.
        anchored = norm_tokens(ev_value)
        if not contains_tokens(norm_tokens(excerpt), anchored):
            return NA, [], "REJECTED: rule-table name does not occur in the evidence excerpt"
        claim_t = norm_tokens(key)
        if claim_t == anchored:
            return EXACT, [], "claimed name equals the name in the excerpt (normalised)"
        if contains_tokens(anchored, claim_t):
            return SUBSET, ["full name as written on the source"], "claimed name is only part of the name in the excerpt"
        return DIFFERENT, [key], "claimed name differs from the name in the excerpt"
    if predicate == "address":
        claim_t = norm_tokens(key)
        if ev_pred == "address" and ev_value == "EXCERPT":
            ev_t = norm_tokens(excerpt)
            joined, cl = " " + " ".join(ev_t) + " ", " ".join(claim_t)
            if cl and f" {cl} " in joined:
                return EXACT, [], "claimed address appears verbatim (normalised) in the source address"
            missing = [t for t in claim_t if t not in ev_t]
            if not missing:
                return SUBSET, ["exact address form"], "all claimed address parts present, but not as the published string"
            return DIFFERENT, missing, "claimed address parts missing from the source address"
        if ev_pred == "location":
            overlap = sorted(set(ev_value) & set(claim_t))
            if overlap:
                return RELATED, ["street address"], f"source gives a locality only ({', '.join(overlap)}); street address not evidenced"
            return NA, [], "locality on the source does not appear in the claimed address (not a contradiction)"
        return NA, [], "no address assertion"
    if predicate == "certification":
        body, kind = key
        ev_body, ev_kind = ev_value
        if body != ev_body:
            return NA, [], "different accrediting body"
        if kind == ev_kind:
            return EXACT, [], "same body and status"
        if kind == "partner" and ev_kind == "elite_partner":
            return ENTAILED, [], "Elite Partner implies Partner"
        return DIFFERENT, [kind], f"claimed status '{kind}' differs from '{ev_kind}'"
    if predicate == "specialization":
        if key != ev_value:
            return NA, [], "different specialty"
        phrases = CENTRE_PHRASES.get((predicate, key))
        if phrases and not any(contains_tokens(norm_tokens(excerpt), p) for p in phrases):
            return RELATED, ["the centre as an operational unit"], \
                "the centre is named only in a heading / location, not in the excerpt"
        return EXACT, [], "same specialty"
    if predicate == "international_service":
        (svc, quals), (ev_svc, ev_quals) = key, ev_value
        if svc == ev_svc:
            missing = [q for q in quals if q not in ev_quals]
            if missing:
                return SUBSET, missing, f"service stated generically; {', '.join(missing)} not stated on the source"
            return EXACT, [], "same service"
        if (svc, ev_svc) in SERVICE_PARTIAL:
            missing = list(quals)
            return RELATED, [f"'{svc}' as such"] + missing, f"source states '{ev_svc}', not '{svc}'" + (
                f"; {', '.join(missing)} not stated" if missing else "")
        return NA, [], "different service"
    if predicate == "has_international_patient_center":
        if any(contains_tokens(norm_tokens(excerpt), p) for p in CENTRE_PHRASES[(predicate, True)]):
            return EXACT, [], "the excerpt itself names an international patient centre"
        return RELATED, ["a dedicated international patient centre"], \
            "source states services for international patients, not a dedicated centre (a heading alone is not enough)"
    return NA, [], "no rule"


def _level(value_match: str, check_result: str, options: Mapping, predicate: str, validity_known: bool) -> Tuple[str, List[str]]:
    reasons: List[str] = []
    if check_result == "WEAK":
        return WEAK, ["evidence recorded as WEAK"]
    if value_match == DIFFERENT:
        return CONFLICT, ["evidence states a different value"]
    level = CONFIRMED if value_match in (EXACT, ENTAILED) else PARTIAL
    if value_match in (SUBSET, RELATED):
        reasons.append("evidence supports only part of the claimed value")
    if options.get("scope") == "group":
        level = PARTIAL
        reasons.append("evidence is group-level, not facility-specific")
    if options.get("excerpt_kind") == "generic_definition":
        level = PARTIAL if level == CONFIRMED else level
        reasons.append("excerpt is a generic definition, not a hospital-specific statement; provision is "
                       "inferred only from the section location")
    if predicate in VALIDITY_REQUIRED and not validity_known:
        level = PARTIAL if level == CONFIRMED else level
        reasons.append("no current-validity evidence (historical or undated statement only)")
    return level, reasons


def validate_tables(checks: Sequence[Mapping], assertions: Mapping = None) -> None:
    """Every check has exactly one table entry and the table has no unknown keys."""
    assertions = CHECK_ASSERTIONS if assertions is None else assertions
    keys = [(c.get("source_id"), c["claim"]) for c in checks]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        raise ValueError(f"duplicate claim checks: {sorted(dup, key=str)}")
    missing = [k for k in keys if k not in assertions]
    extra = [k for k in assertions if k not in set(keys)]
    if missing or extra:
        raise ValueError(f"assertion table out of step with claim checks: missing={missing} extra={extra}")


def assess_claim(claim: Mapping, checks: Sequence[Mapping], evidence_by_id: Mapping[str, Mapping],
                 contradictions: Sequence[Mapping] = (), assertions: Mapping = None,
                 rights_for: Optional[Callable[[str], str]] = None) -> Dict:
    """Assess one seed claim {subject, predicate, value}. Pure and deterministic.

    Rights are a separate dimension, applied on every path (also NOT_FOUND / NOT_CHECKED with a
    source): they never change the support result, but evidence from a PROHIBITED source can be
    used only after a human re-check (KPJ, INC-01)."""
    out = _assess_core(claim, checks, evidence_by_id, contradictions, assertions, rights_for)
    if rights_for and out["source_id"]:
        out["rights_eligibility"] = rights_for(out["source_id"])
        out["requires_human_reverification"] = out["requires_human_reverification"] or \
            str(out["rights_eligibility"]).startswith("EXCLUDED")
    out["eligibility_status"] = ("REQUIRES_HUMAN_REVERIFICATION" if out["requires_human_reverification"]
                                 else "NOT_APPROVED (no rights approval or independent review)")
    return out


def _excluded(rights_for: Optional[Callable[[str], str]], source_id: Optional[str]) -> bool:
    return bool(rights_for and source_id) and str(rights_for(source_id)).startswith("EXCLUDED")


def _assess_core(claim: Mapping, checks: Sequence[Mapping], evidence_by_id: Mapping[str, Mapping],
                 contradictions: Sequence[Mapping], assertions: Optional[Mapping],
                 rights_for: Optional[Callable[[str], str]] = None) -> Dict:
    assertions = CHECK_ASSERTIONS if assertions is None else assertions
    subject, predicate, value = claim["subject"], claim["predicate"], claim["value"]
    out = {"match_status": None, "disposition": None, "support": "NONE", "value_match": NA,
           "evidence_id": None, "source_id": None, "check_result": NOT_CHECKED, "candidate_evidence_ids": [],
           "unsupported_parts": [], "validity_status": "UNKNOWN" if predicate in VALIDITY_REQUIRED else "NOT_REQUIRED",
           "contradiction_ids": [], "rights_eligibility": None, "corpus_eligible": False,
           "requires_human_reverification": False, "reasons": [],
           "machine_support_level": None, "name_match": None, "rejected_assertions": [],
           "matcher_version": MATCHER_VERSION, "mapping_method": MAPPING_METHOD}

    entity_checks = [c for c in checks if c.get("entity_id") == subject]
    whole_entity = [c for c in entity_checks if any(a[0] == "*" for a in assertions[(c.get("source_id"), c["claim"])])]
    # Name/value conflicts are linked by entity + predicate (rows carry an explicit predicate);
    # NOT_FOUND rows are linked below by the exact check they came from.
    open_conflicts = [x for x in contradictions if x.get("entity_id") == subject and x.get("predicate") == predicate
                      and is_open_conflict(x)]
    out["contradiction_ids"] = sorted(x["contradiction_id"] for x in open_conflicts)
    key = claim_key(predicate, value)
    if key is None:
        out.update(match_status="NO_RULE", disposition=NOT_CHECKED,
                   source_id=whole_entity[0].get("source_id") if whole_entity else None,
                   reasons=["no explicit matching rule for this value; keyword matching is not used"])
        if whole_entity:
            out["reasons"].append(f"entity source not checked ({whole_entity[0].get('limitation')})")
        return _with_conflicts(out, open_conflicts, rights_for)
    if whole_entity:
        out.update(match_status="NOT_CHECKED", disposition=NOT_CHECKED, source_id=whole_entity[0].get("source_id"),
                   reasons=[f"entity source not checked ({whole_entity[0].get('limitation')})"])
        return _with_conflicts(out, open_conflicts, rights_for)

    related = PREDICATE_RELATIONS.get(predicate, ())
    candidates, not_found = [], []
    for c in entity_checks:
        for a in assertions[(c.get("source_id"), c["claim"])]:
            ev_pred, ev_value = a[0], a[1]
            options = a[2] if len(a) > 2 else {}
            if ev_pred not in related:
                continue
            if c["result"] == "NOT_FOUND":
                if ev_pred == predicate and (ev_value == "ANY" or ev_value == key or (
                        predicate in ("international_service", "certification") and ev_value[0] == key[0])):
                    not_found.append(c)
                continue
            if c["result"] not in ("SUPPORTED", "WEAK") or not c.get("evidence_id"):
                continue
            ev = evidence_by_id.get(c["evidence_id"])
            if ev is None or ev.get("entity_id") != subject:
                continue                                    # entity identity is never inferred
            vm, parts, why = _compare(predicate, key, ev_pred, ev_value, ev.get("evidence_excerpt") or "")
            if vm == NA:
                if why.startswith("REJECTED"):
                    out["rejected_assertions"].append({"evidence_id": c["evidence_id"], "reason": why})
                continue
            validity_known = bool(ev.get("validity_period"))
            level, reasons = _level(vm, c["result"], options, predicate, validity_known)
            machine_level = level
            excluded = _excluded(rights_for, c["source_id"])
            if excluded and level in (CONFIRMED, PARTIAL, WEAK, CONFLICT):
                # R2.1 OD-ACC-02/03: rights-excluded (INC-01) evidence can establish neither a
                # positive result nor a conflict; it stays traceable but unresolved.
                level = UNRESOLVED
                reasons = reasons + [INCIDENT_REASON]
            candidates.append({"evidence_id": c["evidence_id"], "source_id": c["source_id"], "check_result": c["result"],
                               "value_match": vm, "level": level, "machine_level": machine_level, "parts": parts,
                               "excluded": excluded,
                               "name_match": name_match(value, ev.get("evidence_excerpt") or "") if predicate == "name" else None,
                               "reasons": [why] + reasons + ([f"limitation: {c['limitation']}"] if c.get("limitation") else []),
                               "asserted": repr(ev_value)})

    if not candidates:
        if not_found:
            nf = sorted(not_found, key=lambda c: (c.get("source_id") or "", c["claim"]))[0]
            out.update(match_status="NOT_FOUND_ON_SOURCES_READ", disposition=NOT_FOUND, source_id=nf.get("source_id"),
                       check_result="NOT_FOUND",
                       reasons=[f"not found on the page(s) read: {nf.get('limitation')}; NOT_FOUND is not CONFIRMED_ABSENT"])
            out["contradiction_ids"] = sorted(set(out["contradiction_ids"]) | {
                x["contradiction_id"] for x in contradictions for n in not_found
                if x.get("source_id") == n.get("source_id") and x.get("seed_or_expected_claim") == n["claim"]})
        else:
            out.update(match_status="NO_CANDIDATE", disposition=NOT_CHECKED,
                       reasons=["no recorded check bears on this claim"])
        if out["rejected_assertions"]:
            out["reasons"].append("rule-table assertion(s) rejected: value not found in the excerpt")
        return _with_conflicts(out, open_conflicts, rights_for)

    candidates.sort(key=lambda x: (-_RANK.get(x["level"], 0), x["evidence_id"]))
    out["candidate_evidence_ids"] = sorted({x["evidence_id"] for x in candidates})
    conflicting = [x for x in candidates if x["level"] == CONFLICT]
    supporting = [x for x in candidates if x["level"] != CONFLICT]
    if conflicting:
        primary = conflicting[0]
        out.update(match_status="CONTRADICTED" if not supporting else "MIXED", disposition=CONFLICT,
                   reasons=primary["reasons"] + (["other evidence supports the claim: contradictory evidence"]
                                                if supporting else []))
    else:
        primary = supporting[0]
        best = [x for x in supporting if x["level"] == primary["level"]]
        if len({x["asserted"] for x in best}) > 1 and primary["level"] == CONFIRMED:
            out.update(match_status="AMBIGUOUS", disposition=UNRESOLVED,
                       reasons=["several evidence records assert different values at the same strength"])
        else:
            out.update(match_status="MATCHED", disposition=primary["level"], reasons=primary["reasons"])
        if not_found:
            out["reasons"].append("another page read did not show it (NOT_FOUND there; not a contradiction)")
    # `support` is the machine (factual-text) dimension and is recorded unchanged; the disposition
    # may be lower because of rights / incident status (a separate dimension).
    out.update(evidence_id=primary["evidence_id"], source_id=primary["source_id"], check_result=primary["check_result"],
               value_match=primary["value_match"], unsupported_parts=primary["parts"],
               support={WEAK: "WEAK", CONFLICT: "CONTRADICTS", CONFIRMED: "DIRECT"}.get(primary["machine_level"], "PARTIAL"),
               machine_support_level=primary["machine_level"], name_match=primary["name_match"])
    if primary["excluded"]:
        out["requires_human_reverification"] = True
    return _with_conflicts(out, open_conflicts, rights_for)


def is_open_conflict(row: Mapping) -> bool:
    """A contradiction row that records a value conflict and is still open. The V3-era register
    stores one naming conflict with finding 'SUPPORTED' and status 'OPEN - naming conflict' (CX-05);
    it is a conflict, not a support finding."""
    status = str(row.get("status", ""))
    return status.startswith("OPEN") and (row.get("finding") == "CONFLICT" or status == "OPEN - naming conflict")


def assertion_predicate(source_id: Optional[str], claim_text: str, assertions: Mapping = None) -> Optional[str]:
    items = (CHECK_ASSERTIONS if assertions is None else assertions).get((source_id, claim_text)) or []
    return items[0][0] if items else None


def _with_conflicts(out: Dict, open_conflicts: Sequence[Mapping], rights_for: Optional[Callable[[str], str]] = None) -> Dict:
    """An open CONFLICT contradiction keeps the claim a CONFLICT until resolved.

    R2.1 (OD-ACC-02): a contradiction whose source is rights-excluded (INC-01) cannot establish a
    conflict. It is kept as an open historical contradiction (contradiction_ids unchanged) and the
    claim becomes UNRESOLVED, requiring human re-verification."""
    if not open_conflicts or out["disposition"] in (NOT_FOUND, EXCLUDED):
        return out
    usable = [x for x in open_conflicts if not _excluded(rights_for, x.get("source_id"))]
    ids = ", ".join(sorted(x["contradiction_id"] for x in open_conflicts))
    if usable:
        if out["disposition"] != CONFLICT:
            out["reasons"] = out["reasons"] + [f"open contradiction {ids} for this entity and predicate"]
        out["disposition"] = CONFLICT
    elif out["disposition"] != CONFLICT:
        out["reasons"] = out["reasons"] + [f"open historical contradiction {ids} rests on rights-excluded / "
                                           "incident-affected evidence: it cannot establish a conflict; unresolved"]
        out["disposition"] = UNRESOLVED
        out["requires_human_reverification"] = True
    return out


def rights_eligibility_label(classification: str) -> str:
    return {"PROHIBITED": "EXCLUDED (PROHIBITED source)", "RESTRICTED": "METADATA_ONLY",
            "ATTRIBUTION_REQUIRED": "CONDITIONAL (attribution and licence conditions unconfirmed)",
            }.get(classification, "PENDING_RIGHTS_REVIEW")


def iter_assertions(assertions: Mapping = None) -> Iterable[Tuple[Tuple[Optional[str], str], tuple]]:
    for k, items in sorted((CHECK_ASSERTIONS if assertions is None else assertions).items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        for a in items:
            yield k, a
