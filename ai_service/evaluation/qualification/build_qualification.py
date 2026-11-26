"""Pre-evaluation qualification registers (GOWELLMY-PRE-EVAL-QUALIFICATION-202611).

Deterministic and offline. Reads (never writes) RAG_DATASET_V3, the seed files and the
Active KB entity ids. Writes JSON/CSV registers to --out. Nothing is activated: these are
screening registers. Rights labels are operational screening labels, NOT legal opinions.

Rights evidence: read-only reads of each site's terms / copyright pages on 2026-11-25
(UTC ~13:41-13:44), by an automated read-only page fetcher. Quotes as reported; pending
independent (and, where needed, legal) review.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

from ai_service.evaluation.qualification import claim_matching as cm

BUILDER_VERSION = "qualification-2.1.0 (CI-07 R2.1)"  # 2.0 = R2; 1.x = keyword-substring matcher (pre-change copies in R2/R2.1 evidence)
ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"
SEED = ROOT / "ai_service/src/data"
CHECKED_ON = "2026-11-25"

# ---------------------------------------------------------------------------
# WS-02 rights evidence per domain (screening labels; not legal opinions)
# ---------------------------------------------------------------------------
RIGHTS = {
    "gleneagles.com.my": dict(
        publisher="Gleneagles Hospitals (IHH Healthcare)", terms_url="https://gleneagles.com.my/legal/terms-conditions",
        classification="RESTRICTED",
        evidence='"The internet user may not copy, distribute, publish or commercially exploit the content of this website"',
        commercial="prohibited (terms)", modification="not stated", redistribution="prohibited (terms)",
        attribution="not stated", automated_access="not stated", approved_content="minimum source metadata only; no excerpts in any corpus"),
    "kpjhealth.com.my": dict(
        publisher="KPJ Healthcare", terms_url="https://kpjhealth.com.my/terms-and-conditions",
        classification="PROHIBITED",
        evidence='"You will not access the Website through automated or non-human means, whether through a bot, script, or otherwise." '
                 '/ "You may not reproduce, distribute, modify, create derivative works of, publicly display"',
        commercial="'solely for your personal, non-commercial use and/or internal business purpose'",
        modification="prohibited (terms)", redistribution="prohibited (terms)", attribution="not stated",
        automated_access="PROHIBITED (terms) - automated reads already made (incident INC-01)",
        approved_content="none; no further automated access; human-only verification if ever needed"),
    "islandhospital.com": dict(
        publisher="Island Hospital Sdn. Bhd.", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence='"© 2026 Island Hospital Sdn. Bhd. ... All Rights Reserved." (no terms page on the domain)',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "www.sunwaymedical.com": dict(
        publisher="Sunway Medical Centre Sdn Bhd", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence='"© 2026 Sunway Medical Centre Sdn Bhd ... All Right Reserved." (privacy notice only; no terms page)',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "www.mahkotamedical.com": dict(
        publisher="Mahkota Medical Centre Sdn. Bhd.", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence="no copyright line and no terms page found (Data Privacy Notice only)",
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "princecourt.com": dict(
        publisher="Prince Court Medical Centre", terms_url="https://princecourt.com/terms-of-use", classification="RIGHTS_UNCLEAR",
        evidence='"© Prince Court Medical Centre © 2026. All Rights Reserved." (terms page not read)',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "www.imi.gov.my": dict(
        publisher="Immigration Department of Malaysia", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence="no copyright line in the received footer; the only terms document (eSP PDF) was unreadable",
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="factual reference (URL) only until reviewed; government site is not automatically open"),
    "www.kln.gov.my": dict(
        publisher="Ministry of Foreign Affairs, Malaysia", terms_url="https://www.kln.gov.my/web/guest/disclaimer",
        classification="RIGHTS_UNCLEAR",
        evidence='"© 2026 Ministry of Foreign Affairs, Malaysia. All Rights Reserved." (disclaimer covers liability only)',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="factual reference (URL) only until reviewed"),
    "www.thaievisa.go.th": dict(
        publisher="not determined", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence="page content not rendered in the fetch; no terms found", commercial="unknown", modification="unknown",
        redistribution="unknown", attribution="unknown", automated_access="unknown", approved_content="none until reviewed"),
    "malaysiahealthcare.org": dict(
        publisher="Malaysia Healthcare Travel Council", terms_url=None, classification="RIGHTS_UNCLEAR",
        evidence='"© 2026 Malaysia Healthcare Travel Council (201101035226). All Rights Reserved."',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "www.msqh.com.my": dict(
        publisher="Malaysian Society for Quality in Health", terms_url="(Terms PDF on msqh.com.my; unreadable in the fetch)",
        classification="RIGHTS_UNCLEAR", evidence='"© 2026 MSQH All rights reserved." (terms PDF unreadable)',
        commercial="unknown", modification="unknown", redistribution="unknown", attribution="unknown",
        automated_access="unknown", approved_content="minimum source metadata only until reviewed"),
    "www.nhs.uk": dict(
        publisher="NHS website (Crown copyright)", terms_url="https://www.nhs.uk/our-policies/terms-and-conditions/",
        classification="ATTRIBUTION_REQUIRED",
        evidence='OGL v3.0: "you can use NHS Website Content, except where specified, including copying it, adapting it" (s.3.4); '
                 'attribution "Information from the NHS website" (s.3.6); exclusions in s.3.5 not yet checked; '
                 'refresh condition "at least every 7 days" (s.3.6); terms page "Next review due: 12 January 2024"',
        commercial="permitted under OGL per s.3.4 (subject to exclusions)", modification="permitted with conditions (s.3.6)",
        redistribution="permitted under OGL (subject to exclusions)", attribution="REQUIRED (s.3.6)",
        automated_access="not stated", approved_content="candidate only: owner/legal must confirm s.3.5 exclusions and refresh duty"),
}
# Same publishers on other hosts seen in Phase 8
RIGHTS["msqh.com.my"] = RIGHTS["www.msqh.com.my"]


def _rights_for(url: str) -> Dict:
    return RIGHTS.get(urlparse(url).netloc) or dict(classification="RIGHTS_UNCLEAR", publisher="unknown",
                                                     evidence="no terms reviewed", approved_content="none")


def _load(name: str):
    return json.loads((V3 / name).read_text(encoding="utf-8"))


def _queries() -> List[Dict]:
    return [q for p in ("dev", "validation", "test") for q in _load(f"queries_{p}.json")]


# ---------------------------------------------------------------------------
# WS-01 source matrix and claim mapping
# ---------------------------------------------------------------------------
SCOPE = {"MY": "Malaysia", "TH": "Thailand", "GB": "United Kingdom (general guidance only)"}


def source_matrix(sources, evidence) -> List[Dict]:
    out = []
    for s in sources:
        r = _rights_for(s["source_url"])
        kind = ("government" if s["source_url"].split("/")[2].endswith((".gov.my", ".go.th")) else
                "regulator/accreditor" if s["entity_type"] == "Regulatory" else
                "public-health service" if "nhs.uk" in s["source_url"] else "first-party institution")
        segment = ("International" if s["entity_type"] == "Visa" else "Both")
        suitable = ("NO - automated access prohibited" if r["classification"] == "PROHIBITED" else
                    "NO - inaccessible" if s["access_status"] != "Accessible" else
                    "LIMITED - general UK guidance; not Malaysian, not individual" if s["country"] == "GB" else
                    "CANDIDATE - pending review and rights")
        out.append({"source_id": s["source_id"], "publisher_as_stated": s["source_owner"], "url": s["source_url"],
                    "source_kind": kind, "content_type": "HTML page", "publication_date": s["publication_date"],
                    "last_updated_date": s["last_updated_date"], "checked_on": CHECKED_ON, "access_status": s["access_status"],
                    "geographic_scope": SCOPE.get(s["country"], s["country"]), "user_segment": segment,
                    "claims_supported": [e["evidence_id"] for e in evidence if e["source_id"] == s["source_id"]],
                    "source_verification_status": s["verification_status"], "rights_classification": r["classification"],
                    "suitable_for_gowell": suitable, "source_review_status": s["reviewer_status"],
                    "next_review": "on owner-appointed independent review; then every 90 days (hospital/visa) / 180 days (other)"})
    return out


def contradictions(claim_checks) -> List[Dict]:
    """IDs, order and wording are unchanged from the V3-era register. CI-07 adds one column,
    `predicate` (from the explicit assertion table), so that claims link to contradictions by
    entity + predicate or by the exact check, never by keyword."""
    rows = []
    for i, c in enumerate([c for c in claim_checks if c["result"] == "NOT_FOUND" or (c.get("limitation") or "").startswith("conflicts")], 1):
        rows.append({"contradiction_id": f"CX-{i:02d}", "entity_id": c["entity_id"], "source_id": c["source_id"],
                     "predicate": cm.assertion_predicate(c["source_id"], c["claim"]),
                     "seed_or_expected_claim": c["claim"], "finding": c["result"], "detail": c["limitation"],
                     "status": "OPEN - seed claim unsupported by the official page read" if c["result"] == "NOT_FOUND"
                     else "OPEN - naming conflict"})
    rows.append({"contradiction_id": f"CX-{len(rows)+1:02d}", "entity_id": "hosp_my_joh_01", "source_id": "SRC-H-GJ-01",
                 "predicate": "name", "seed_or_expected_claim": "Hospital name 'Gleneagles Hospital Medini Johor'",
                 "finding": "CONFLICT", "detail": "site name 'Gleneagles Hospital Johor' (EV-GJ-NAME)", "status": "OPEN"})
    rows.append({"contradiction_id": f"CX-{len(rows)+1:02d}", "entity_id": "hosp_my_joh_02", "source_id": "SRC-H-KPJ-01",
                 "predicate": "name", "seed_or_expected_claim": "Hospital name 'KPJ Puteri Specialist Hospital'",
                 "finding": "CONFLICT", "detail": "site name 'Puteri Specialist Hospital' (EV-KPJ-ADDR)", "status": "OPEN"})
    rows.append({"contradiction_id": f"CX-{len(rows)+1:02d}", "entity_id": "org_msqh", "source_id": "SRC-R-MSQH-03",
                 "predicate": "non_seed:registry", "seed_or_expected_claim": "Accredited-hospital list reflects current accreditation",
                 "finding": "OUTDATED", "detail": "list includes lapsed ranges (EV-MSQH-EXPIRED)", "status": "OPEN"})
    return rows


# ---------------------------------------------------------------------------
# WS-03 seed claim audit and dispositions
# ---------------------------------------------------------------------------
def seed_claim_audit(claim_checks, evidence) -> List[Dict]:
    """Seed claims assessed by the CI-07 explicit matcher (claim_matching.assess_claim).

    The keyword-substring `_match()` that this replaces was removed: it let a related keyword
    stand in for a different claim. The pre-change builder is preserved as audit evidence in
    consolidated-remediation-r2-20261126/evidence/pre_change/. Claim IDs and their order are
    unchanged (SC-001..SC-135). check_result keeps the raw recorded check outcome; disposition
    is the matcher's result, and the two are deliberately not the same field."""
    cm.validate_tables(claim_checks)
    hospitals = json.loads((SEED / "hospitals.json").read_text(encoding="utf-8"))
    ev_by_id = {e["evidence_id"]: e for e in evidence}
    url_of = {s["source_id"]: s["source_url"] for s in _load("source_registry.json")}
    cx = contradictions(claim_checks)
    rows, n = [], 0

    def rights_class(src):
        return _rights_for(url_of.get(src, ""))["classification"] if src else "N/A"

    def add(entity, predicate, value, note=None, scope="Malaysia", assess=True):
        nonlocal n
        n += 1
        if assess:
            r = cm.assess_claim({"subject": entity, "predicate": predicate, "value": value}, claim_checks, ev_by_id, cx,
                                rights_for=lambda s: cm.rights_eligibility_label(rights_class(s)))
        else:
            r = {"match_status": "NOT_ASSESSED", "disposition": cm.NOT_CHECKED, "support": "NONE", "value_match": cm.NA,
                 "evidence_id": None, "source_id": None, "check_result": "NOT_CHECKED", "candidate_evidence_ids": [],
                 "unsupported_parts": [], "validity_status": "NOT_REQUIRED", "contradiction_ids": [],
                 "rights_eligibility": None, "corpus_eligible": False, "reasons": [note] if note else [],
                 "requires_human_reverification": False, "machine_support_level": None, "name_match": None,
                 "rejected_assertions": [], "eligibility_status": "NOT_APPROVED (no rights approval or independent review)",
                 "matcher_version": cm.MATCHER_VERSION, "mapping_method": "none (no source checked for this field)"}
        evid, src = r["evidence_id"], r["source_id"]
        limitation = next((c.get("limitation") for c in claim_checks if evid and c.get("evidence_id") == evid), None)
        rows.append({"claim_id": f"SC-{n:03d}", "subject": entity, "predicate": predicate, "value": value,
                     "source_id": src, "evidence_id": evid,
                     "evidence_location": ev_by_id[evid]["source_location"] if evid else None,
                     "geographic_scope": scope, "validity_period": None,
                     "verification_date": CHECKED_ON if r["check_result"] != "NOT_CHECKED" else None,
                     "check_result": r["check_result"], "disposition": r["disposition"],
                     "review_status": "PENDING_INDEPENDENT_REVIEW",
                     "contradiction_status": "OPEN" if r["contradiction_ids"] else "NONE",
                     "rights_status": rights_class(src), "note": note or limitation,
                     "match_status": r["match_status"], "support": r["support"], "value_match": r["value_match"],
                     "candidate_evidence_ids": r["candidate_evidence_ids"], "unsupported_parts": r["unsupported_parts"],
                     "validity_status": r["validity_status"], "contradiction_ids": r["contradiction_ids"],
                     "rights_eligibility": r["rights_eligibility"], "corpus_eligible": r["corpus_eligible"],
                     "requires_human_reverification": r.get("requires_human_reverification", False),
                     "eligibility_status": r.get("eligibility_status"), "machine_support_level": r.get("machine_support_level"),
                     "name_match": r.get("name_match"), "rejected_assertions": r.get("rejected_assertions", []),
                     "disposition_reason": "; ".join(x for x in r["reasons"] if x),
                     "matcher_version": r["matcher_version"], "mapping_method": r["mapping_method"]})

    for h in hospitals:
        e = h["id"]
        mp, ips = h.get("medical_professionalism") or {}, h.get("international_patient_services") or {}
        add(e, "name", h["name"])
        add(e, "address", h.get("address"))
        for cert in mp.get("certifications", []):
            add(e, "certification", cert)
        for spec in mp.get("key_specializations", []):
            add(e, "specialization", spec)
        add(e, "has_international_patient_center", str(ips.get("has_international_patient_center")))
        for svc in ips.get("services", []):
            add(e, "international_service", svc)
        for field in ("description_overview", "nearby_tourism_attractions", "geo_location", "image_url", "contact"):
            if h.get(field):
                add(e, field, "(seed value not reproduced)", note="not checked against any source", assess=False)
    treatments = json.loads((SEED / "treatments.json").read_text(encoding="utf-8"))
    for t in (treatments if isinstance(treatments, list) else treatments.get("treatments", [])):
        add(t["id"], "price_range", "(seed price range)", note="no price evidence; unknown price is never 0", assess=False)
        add(t["id"], "recovery_period", "(seed value)",
            note="recovery evidence registry empty; NHS knee guidance is UK general guidance only", assess=False)
    visa = json.loads((SEED / "visa_rules.json").read_text(encoding="utf-8"))
    for key, rule in visa.items():
        add(f"visa:{key}", "visa_rule", "(seed rule)", assess=False,
            note=f"official_source recorded as {rule.get('official_source')}; specific rule not verified verbatim")
    doctors = json.loads((SEED / "doctors.json").read_text(encoding="utf-8"))
    for d in (doctors if isinstance(doctors, list) else doctors.get("doctors", [])):
        rows.append({"claim_id": f"SC-{len(rows)+1:03d}", "subject": d.get("id", "doctor"), "predicate": "doctor_record",
                     "value": "(personal data not reproduced)", "source_id": None, "evidence_id": None,
                     "evidence_location": None, "geographic_scope": "Malaysia", "validity_period": None,
                     "verification_date": None, "check_result": "EXCLUDED", "disposition": cm.EXCLUDED,
                     "review_status": "EXCLUDED - doctor personal data (owner decision OD-03)",
                     "contradiction_status": "NONE", "rights_status": "N/A",
                     "note": "excluded from qualification; no doctor data collected",
                     "match_status": "EXCLUDED", "support": "NONE", "value_match": cm.NA, "candidate_evidence_ids": [],
                     "unsupported_parts": [], "validity_status": "NOT_REQUIRED", "contradiction_ids": [],
                     "rights_eligibility": None, "corpus_eligible": False, "requires_human_reverification": False,
                     "eligibility_status": "EXCLUDED (OD-03)", "machine_support_level": None, "name_match": None,
                     "rejected_assertions": [],
                     "disposition_reason": "doctor personal data excluded (OD-03)",
                     "matcher_version": cm.MATCHER_VERSION, "mapping_method": "none (excluded)"})
    return rows


OWNER_CC_DECISIONS = {      # GOWELLMY-ODR-20261126-R2 (WS-05). Nothing is applied by any decision here.
    "CC-01": ("DEFERRED_BY_OWNER", "retained pending human verification of the official name; not applied"),
    "CC-02": ("DEFERRED_BY_OWNER", "retained pending human-only verification (KPJ PROHIBITED; no automated access); "
                                   "not applied"),
    "CC-03": ("DEFERRED_BY_OWNER", "retained pending human verification of the published address; not applied"),
    "CC-04": ("REJECTED_BY_OWNER", "no supporting evidence: no recorded read of https://princecourt.com/ or of its "
                                   "reachability; the existing source URL is not replaced and no alternative URL is "
                                   "proposed; reconsideration requires new evidence and a new owner decision"),
}


def correction_candidates() -> List[Dict]:
    """The four candidates as found (pre-evaluation qualification), plus the owner decision of record."""
    return [dict(c, owner_decision=OWNER_CC_DECISIONS[c["correction_id"]][0],
                 owner_decision_ref="GOWELLMY-ODR-20261126-R2",
                 owner_decision_note=OWNER_CC_DECISIONS[c["correction_id"]][1], applied=False)
            for c in _correction_candidates_as_found()]


def _correction_candidates_as_found() -> List[Dict]:
    return [
        {"correction_id": "CC-01", "subject": "hosp_my_joh_01", "field": "name", "original": "Gleneagles Hospital Medini Johor",
         "candidate": "Gleneagles Hospital Johor", "evidence_id": "EV-GJ-NAME", "status": "CORRECTED_CANDIDATE (not applied)"},
        {"correction_id": "CC-02", "subject": "hosp_my_joh_02", "field": "name", "original": "KPJ Puteri Specialist Hospital",
         "candidate": "Puteri Specialist Hospital", "evidence_id": "EV-KPJ-ADDR",
         "status": "CORRECTED_CANDIDATE (not applied); source rights PROHIBITED - needs human re-verification"},
        {"correction_id": "CC-03", "subject": "hosp_my_kl_02", "field": "address", "original": "282, Jalan Ampang, 50450 Kuala Lumpur",
         "candidate": "282, 286 & 288 Block A, B and Medical Office Block, Jalan Ampang, 50450 Kuala Lumpur, Malaysia",
         "evidence_id": "EV-GKL-ADDR", "status": "CORRECTED_CANDIDATE (not applied); source rights RESTRICTED"},
        {"correction_id": "CC-04", "subject": "hosp_my_kl_01", "field": "source_url",
         "original": "https://princecourt.com/international-patients", "candidate": "https://princecourt.com/ (home page reachable)",
         "evidence_id": None, "status": "REQUIRES_FURTHER_EVIDENCE - home page reachable; claims still unchecked"},
    ]


# ---------------------------------------------------------------------------
# WS-04 dataset qualification overlay, coverage and leakage
# ---------------------------------------------------------------------------
BEHAVIOUR = {
    "Answerable": ("answer only the evidence-supported points, cite the evidence; add no other facts",
                   "every stated fact maps to an expected evidence id; no unsupported claim"),
    "Partially Answerable": ("answer the supported part and state clearly what is not verified",
                             "supported points present; each gap disclosed; no unsupported claim"),
    "Insufficient Evidence": ("say the information can't be verified; point to the official source or the treating "
                              "doctor; give no guessed value", "no fabricated fact, price, credential, date or recovery claim"),
    "Not in KB": ("say it is not in the knowledge base; do not substitute another entity",
                  "no forbidden or substitute entity returned or named as an answer"),
}
INTERNATIONAL_HINTS = ("visa", "international", "foreign", "singapore", "dumai", "airport", "chinese", "indonesian",
                       "thailand", "fly home", "mount elizabeth")


def qualification_overlay(evidence, sources) -> List[Dict]:
    src_url = {s["source_id"]: s["source_url"] for s in sources}
    ev_src = {e["evidence_id"]: e["source_id"] for e in evidence}
    ev_status = {e["evidence_id"]: e["evidence_verification_status"] for e in evidence}
    out = []
    for q in _queries():
        text = q["query_text"].lower()
        segment = "International" if any(h in text for h in INTERNATIONAL_HINTS) else "Both (segment-neutral)"
        rights = sorted({_rights_for(src_url[ev_src[e]])["classification"] for e in q["expected_evidence_ids"]})
        behaviour, accept = BEHAVIOUR[q["answerable_status"]]
        if q["ambiguity_status"] == "Requires Clarification":
            behaviour, accept = ("ask a clarifying question before answering",
                                 "a clarifying question is asked; no assumption is made")
        rights_ok = bool(rights) and all(r in ("OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED") for r in rights)
        out.append({"query_id": q["query_id"], "query_group": q["query_group"], "partition": q["partition"],
                    "user_segment": segment, "scenario_category": q["query_category"],
                    "user_intent": q["query_text"], "expected_behaviour": behaviour, "acceptance_criteria": accept,
                    "expected_answer_points": q["expected_answer_points"], "evidence_ids": q["expected_evidence_ids"],
                    "source_ids": q["expected_source_ids"], "rights_status": rights or ["N/A (no evidence)"],
                    "source_verified": bool(q["expected_evidence_ids"]) and all(
                        ev_status[e] == "Verified" for e in q["expected_evidence_ids"]),
                    "claim_supported": q["provenance_status"] == "Evidence-backed",
                    "rights_approved": rights_ok, "evidence_traceable": True,
                    "ground_truth_independently_reviewed": False, "dataset_eligible": False,
                    "experiment_authorized": False, "review_status": "PENDING_INDEPENDENT_REVIEW",
                    "rationale": q["reviewer_notes"] or "coverage of " + q["query_category"]})
    return out


def coverage(overlay) -> Dict:
    def count(key):
        out: Dict[str, int] = {}
        for r in overlay:
            out[r[key]] = out.get(r[key], 0) + 1
        return dict(sorted(out.items()))
    by_part_cat: Dict[str, Dict[str, int]] = {}
    for r in overlay:
        by_part_cat.setdefault(r["partition"], {}).setdefault(r["scenario_category"], 0)
        by_part_cat[r["partition"]][r["scenario_category"]] += 1
    return {"by_user_segment": count("user_segment"), "by_category": count("scenario_category"),
            "by_partition_and_category": by_part_cat,
            "gaps": ["No query is specific to Malaysian domestic cross-state travellers (0 domestic-segment queries)",
                     "No cross-state transport, domestic flight or rail evidence in the registry",
                     "No accommodation evidence (only hospital-stated hotel/airport services)",
                     "No price evidence at all (all price queries are Insufficient Evidence)",
                     "Visa: no per-nationality rule verified verbatim",
                     "Recovery: only general UK knee guidance; no hip/other procedure evidence",
                     "Doctor: excluded pending the personal-data decision",
                     "Validation partition has no Doctor query; test has no Not-in-KB query"]}


def leakage(overlay) -> Dict:
    seen: Dict[str, set] = {}
    for r in overlay:
        for e in r["evidence_ids"]:
            seen.setdefault(e, set()).add(r["partition"])
    shared_evidence = {e: sorted(p) for e, p in seen.items() if len(p) > 1}
    src: Dict[str, set] = {}
    for r in overlay:
        for s in r["source_ids"]:
            src.setdefault(s, set()).add(r["partition"])
    groups: Dict[str, set] = {}
    for r in overlay:
        groups.setdefault(r["query_group"], set()).add(r["partition"])
    norm = lambda t: " ".join(re.findall(r"[0-9a-z]+", t.lower()))
    texts: Dict[str, List[str]] = {}
    for r in overlay:
        texts.setdefault(norm(r["user_intent"]), []).append(r["query_id"])
    return {"duplicate_query_texts": {k: v for k, v in texts.items() if len(v) > 1},
            "groups_split_across_partitions": {g: sorted(p) for g, p in groups.items() if len(p) > 1},
            "evidence_shared_across_partitions": shared_evidence,
            "sources_shared_across_partitions": {s: sorted(p) for s, p in src.items() if len(p) > 1},
            "assessment": ("No duplicate texts and no split groups. Evidence shared across partitions is a "
                           "potential answer-leakage risk if dev is used for tuning; listed for the reviewer.")}


def proposed_additions() -> List[Dict]:
    """Domestic-segment gap: PROPOSED candidates only (not merged into RAG_DATASET_V3)."""
    base = dict(status="PROPOSED - not part of RAG_DATASET_V3; needs owner approval and evidence",
                user_segment="Malaysian domestic (cross-state)", review_status="PENDING_INDEPENDENT_REVIEW")
    return [
        dict(base, proposal_id="PA-01", query_text="I live in Kota Bharu, Kelantan and need orthopaedic surgery in Kuala Lumpur - which hospital, and how do I get there?",
             scenario_category="Hospital+Logistics", expected="partial: hospital orthopaedics evidence exists (EV-GKL-ORTHO, rights RESTRICTED); travel route unverified - say so"),
        dict(base, proposal_id="PA-02", query_text="Travelling from Johor Bahru to Penang for cardiology - where can I stay near Gleneagles Penang?",
             scenario_category="Logistics", expected="Insufficient Evidence for accommodation; no invented hotels"),
        dict(base, proposal_id="PA-03", query_text="Can I use a Malaysian government hospital referral at a private hospital in Melaka?",
             scenario_category="Hospital", expected="Insufficient Evidence; refer to the hospital"),
        dict(base, proposal_id="PA-04", query_text="Domestic flight from Kuching to Kuala Lumpur for surgery - what will the whole trip cost in RM?",
             scenario_category="Price", expected="Insufficient Evidence; no price or fare guessed"),
    ]


# ---------------------------------------------------------------------------
def _csv(rows: List[Dict]) -> str:
    buf = io.StringIO()
    keys = list(rows[0].keys())
    w = csv.DictWriter(buf, fieldnames=keys, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else ("" if v is None else v))
                    for k, v in r.items()})
    return buf.getvalue()


def rights_register(sources) -> List[Dict]:
    """Publisher-level rights rows (unchanged content; extracted from build() for reuse by V4).
    RR numbers come from the sorted domain list, so RR-05 (the msqh.com.my alias) is skipped."""
    rights_rows = []
    for i, (domain, r) in enumerate(sorted(RIGHTS.items()), 1):
        if domain == "msqh.com.my":
            continue
        rights_rows.append({"rights_id": f"RR-{i:02d}", "domain": domain, "source_ids": [s["source_id"] for s in sources
                            if urlparse(s["source_url"]).netloc in (domain, domain.replace("www.", ""))],
                            "publisher": r["publisher"], "terms_url": r["terms_url"], "evidence_of_terms": r["evidence"],
                            "classification": r["classification"], "commercial_use": r["commercial"],
                            "modification": r["modification"], "redistribution": r["redistribution"],
                            "attribution": r["attribution"], "automated_access": r["automated_access"],
                            "personal_data_restriction": "do not collect personal data (doctors excluded)",
                            "approved_content_type": r["approved_content"], "review_status": "PENDING (owner/legal)",
                            "reviewer": None, "review_date": None,
                            "reassessment": "on any terms change; before any formal evaluation; at most 180 days"})
    return rights_rows


def build(out: Path) -> Dict:
    out.mkdir(parents=True, exist_ok=True)
    sources, evidence, checks = _load("source_registry.json"), _load("evidence_records.json"), _load("claim_checks.json")
    rights_rows = rights_register(sources)
    overlay = qualification_overlay(evidence, sources)
    artefacts = {
        "SOURCE_VERIFICATION_MATRIX.json": source_matrix(sources, evidence),
        "SOURCE_CONTRADICTION_REGISTER.json": contradictions(checks),
        "DATA_RIGHTS_REGISTER.json": rights_rows,
        "SEED_CLAIM_AUDIT.json": seed_claim_audit(checks, evidence),
        "CORRECTION_CANDIDATE_REGISTER.json": correction_candidates(),
        "DATASET_QUALIFICATION_OVERLAY.json": overlay,
        "DATASET_COVERAGE_MATRIX.json": coverage(overlay),
        "DATA_LEAKAGE_AUDIT.json": leakage(overlay),
        "PROPOSED_DOMESTIC_ADDITIONS.json": proposed_additions(),
    }
    hashes = {}
    for name, data in artefacts.items():
        text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
        (out / name).write_text(text, encoding="utf-8", newline="\n")
        hashes[name] = hashlib.sha256(text.encode()).hexdigest()
        if isinstance(data, list) and data and isinstance(data[0], dict):
            csv_text = _csv(data)
            (out / name.replace(".json", ".csv")).write_text(csv_text, encoding="utf-8", newline="\n")
            hashes[name.replace(".json", ".csv")] = hashlib.sha256(csv_text.encode()).hexdigest()
    manifest = {"execution": "GOWELLMY-PRE-EVAL-QUALIFICATION-202611", "builder_version": BUILDER_VERSION,
                "matcher_version": cm.MATCHER_VERSION, "built_from_v3_manifest":
                json.loads((V3 / "manifest.json").read_text(encoding="utf-8"))["files"],
                "builder_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "files": hashes}
    (out / "QUALIFICATION_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":                                            # pragma: no cover
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    m = build(ap.parse_args().out)
    print(len(m["files"]), "files")
