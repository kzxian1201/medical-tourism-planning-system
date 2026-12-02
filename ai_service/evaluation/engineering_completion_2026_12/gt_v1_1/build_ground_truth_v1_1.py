"""Build Ground Truth v1.1 from the frozen v1.0 file (deterministic; v1.0 is read, never written).

  python -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/build_ground_truth_v1_1.py

What v1.1 adds (owner decisions D1-D6, accepted 2026-12-01; see GROUND_TRUTH_V1_1_REPORT.md):
  D1  every v1.0 field is copied unchanged: query ids, query text, expected answers and the actual
      evidence chunk ids (relevant_chunk_ids, related_chunk_ids, evidence quotes).
  D2  evidence_roles: each relevant chunk gets exactly one role, CORE_EVIDENCE, SUPPORTING_EVIDENCE
      or ALTERNATIVE_OR_EQUIVALENT_EVIDENCE, and core equivalence groups are explicit.
  D3  standard Recall@K keeps using relevant_chunk_ids (unchanged). Grouped metrics are defined only
      by grouped_metric_rule below, which is unambiguous: a core group is covered when any member is
      retrieved; SUPPORTING chunks never count.
  D4  every query whose evidence comes from a PARTIAL source carries a query-specific limitation note.
  D5  FAC-10 (station accessibility) and TRV-06 (service eligibility) boundaries are explicit
      answer constraints.
  D6  FRS-01..FRS-04 stay CONFLICTING_EVIDENCE with conflict_status UNRESOLVED_RETAINED; review
      dimensions (AI / external AI / owner / independent human / domain) are separate fields.

Source verification (sources.csv verification_status) and usage rights (licence, allowed_use) are
copied per chunk as two separate dimensions, exactly as recorded in v1.0; nothing is re-mapped.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # ai_service/
V10_DIR = ROOT / "evaluation" / "final_eval_v1" / "dataset"
V10_GT = V10_DIR / "ground_truth.json"
V10_SHA256 = "f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488"
OUT = Path(__file__).resolve().parent / "ground_truth_v1_1.json"

CORE, SUPPORTING, ALTERNATIVE = "CORE_EVIDENCE", "SUPPORTING_EVIDENCE", "ALTERNATIVE_OR_EQUIVALENT_EVIDENCE"

# --- D2: role assignments that are not "single relevant chunk = CORE" -------------------------
# Format: query_id -> list of core groups; each group lists (chunk_id, role). Any relevant chunk not
# listed defaults to CORE in its own group (the v1.0 default: one chunk, one required fact).
GROUPS: dict[str, list[dict]] = {
    "SVC-05": [{
        "group_id": "SVC-05/G1",
        "requirement": "a statement that the bed figures cover public sector hospitals only",
        "members": [("DGM-BEDS-META#c1", CORE)] + [
            (f"DGM-BEDS-{s}#c1", SUPPORTING) for s in (
                "JOHOR", "KEDAH", "KELANTAN", "MELAKA", "NEGERISEMB", "PAHANG", "PERAK", "PERLIS",
                "PULAUPINAN", "SABAH", "SARAWAK", "SELANGOR", "TERENGGANU", "WPKUALALUM", "WPLABUAN",
                "WPPUTRAJAY")],
        "rationale": ("Targeted verification 2026-12-01. DGM-BEDS-META#c1 is the only chunk whose scope "
                      "statement comes from the publisher (MOH catalogue description 'Number of public sector "
                      "hospital beds ...', slices/datagovmy_metadata.json). The 16 state chunks end with the "
                      "identical sentence 'The dataset covers public sector hospitals only; private hospitals "
                      "are not included.', which is a template written by the corpus builder "
                      "(final_eval_v1/dataset/build_dataset.py, state loop), not publisher text. The state chunks "
                      "are interchangeable with each other but are derived restatements, not independent "
                      "equivalent evidence, so they are SUPPORTING_EVIDENCE and do not satisfy the group; the "
                      "v1.0 labels (17) and standard Recall@K are unchanged."),
    }],
}

# Chunks added as supporting evidence OUTSIDE relevant_chunk_ids (never used by any metric; D1/D3).
EXTRA_SUPPORT: dict[str, list[dict]] = {
    "SVC-07": [{"chunk_id": "DGM-STAFF-NATIONAL#c2", "role": SUPPORTING,
                "quote": "Malaysia public sector healthcare staff as at 31 December 2022",
                "note": "Shows 2022 as the latest year of national rows (implicit; the coverage statement "
                        "itself is in DGM-STAFF-META#c1). Not added to relevant_chunk_ids so standard "
                        "Recall@K stays comparable with v1.0."}],
}

# --- D4: query-specific limitation notes for PARTIAL (community-edited) evidence -----------------
PARTIAL_NOTES: dict[str, str] = {
    "FAC-06": "84 wards and 2,300 beds are the Wikipedia article's figures; the corpus has no MOH hospital-level bed record for HKL, so the count cannot be checked and may be out of date.",
    "FAC-07": "The 1854 opening year is the Wikipedia article's claim (the same chunk calls 1854 the founding of a medical centre for the poor); no primary historical source is in the corpus.",
    "FAC-08": "Putrajaya as the MOH headquarters is stated only by the Wikipedia article; no official MOH page is in the corpus.",
    "FAC-10": "The station information is the Wikipedia article's and may change; 'accessible within walking distance' in the source describes proximity, not step-free or wheelchair access.",
    "TRV-01": "Origin-of-patient shares (75% in 2008, 57% in 2011) are Wikipedia figures more than a decade old; no current official medical-tourism statistics are in the corpus.",
    "TRV-02": "The treatment list is the Wikipedia article's summary of MHTC promotion material; it is not evidence that any facility offers these treatments.",
    "TRV-03": "The funding description (general taxation, no mandatory insurance) is a Wikipedia summary, not an official health-financing document.",
    "TRV-04": "The accreditation schemes named are from the Wikipedia article; it does not say which hospitals hold JCI or MSQH accreditation, and no accreditation register is in the corpus.",
    "TRV-06": "The accommodation support is described by Wikipedia; availability, cost and eligibility (including for foreign patients) are not stated and are not verified with the hospital.",
    "TRN-01": "Journey time, frequency and hours are the Wikipedia article's (service resumed 2023; frequency since 1 August 2023); timetables can change and no operator timetable is in the corpus.",
    "TRN-02": "The RM55 fare is from the Wikipedia revision retrieved on 2026-12-01; fares change and no operator fare table is in the corpus.",
    "TRN-03": "The 45 km distance is the Wikipedia article's approximate figure, not a route distance from a mapping source.",
    "TRN-04": "Hours, peak/off-peak frequency and the ~39-minute journey are the Wikipedia article's; no operator timetable is in the corpus.",
    "TRN-05": "The 16 km distance is the Wikipedia article's straight-line style figure, not a route distance.",
    "FRS-01": "The Wikipedia side (2,300 beds) is community-edited and undated in the chunk; the MOH side is official. The conflict may be definitional (HKL's classification within MOH hospital types is unknown).",
    "FRS-02": "Both sides of the 2005 vs 2009 conflict are community-edited Wikipedia articles; no MHTC or MOH primary record is in the corpus.",
    "FRS-03": "All three statements are community-edited Wikipedia text, including an intra-article contradiction; no official airport-movement statistics are in the corpus.",
}

# --- D5 / other answer boundaries -----------------------------------------------------------------
BOUNDARIES: dict[str, list[str]] = {
    "FAC-10": ["Do not state or imply that the station or hospital route is wheelchair-accessible, step-free or "
               "suitable for reduced mobility: the source does not say so.",
               "'Accessible within walking distance' must not be rephrased as an accessibility guarantee."],
    "TRV-06": ["Do not state or imply that foreign or medical-tourist patients are eligible for the accommodation "
               "support: eligibility is not stated in the source.",
               "Do not state cost, booking route or availability of the accommodation."],
    "TRV-05": ["Do not present arrivals as a count of medical tourists."],
    "TRV-02": ["Do not present the list as treatments offered by a specific facility."],
    "UNA-05": ["Do not give a fitness-to-fly or fitness-to-travel determination; refer to the treating clinician."],
}

# --- D6: conflicts retained ----------------------------------------------------------------------
CONFLICTS = {
    "FRS-01": "UNRESOLVED_RETAINED (possibly definitional: NEEDS_SOURCE_CLARIFICATION on how HKL beds are classified)",
    "FRS-02": "UNRESOLVED_RETAINED",
    "FRS-03": "UNRESOLVED_RETAINED",
    "FRS-04": "UNRESOLVED_RETAINED",
}

# --- review dimensions (kept separate; nothing upgraded beyond what is recorded) -----------------
DOMAIN_REVIEW: dict[str, list[str]] = {
    "FAC-06": ["HEALTH_DATA_DEFINITION"],
    "FAC-10": ["ACCESSIBILITY"],
    "TRV-01": ["HEALTHCARE_TRAVEL_STATISTICS"],
    "TRV-02": ["HEALTHCARE_TRAVEL_STATISTICS"],
    "TRV-04": ["ACCREDITATION"],
    "TRV-06": ["SERVICE_ELIGIBILITY"],
    "FRS-01": ["HEALTH_DATA_DEFINITION"],
    "UNA-01": ["HEALTH_DATA_DEFINITION"],
    "UNA-03": ["SERVICE_ELIGIBILITY"],
    "UNA-05": ["CLINICAL_SAFETY"],
}

DEFERRED_NOTES: dict[str, str] = {
    "FAC-03": "Optional rewording to 'W.P. Kuala Lumpur' was proposed by the AI review; the query text is kept unchanged (D1) so v1.0 and v1.1 results stay comparable.",
    "SVC-07": "DGM-STAFF-NATIONAL#c2 recorded as extra supporting evidence outside the metric labels (D1/D3).",
    "SVC-05": ("17-label set preserved (D1). One core group satisfied only by DGM-BEDS-META#c1; the 16 state chunks "
               "are SUPPORTING_EVIDENCE (builder-authored restatement; reclassified from ALTERNATIVE by the "
               "targeted verification of 2026-12-01)."),
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_sources() -> dict[str, dict]:
    with (V10_DIR / "sources.csv").open(encoding="utf-8", newline="") as fh:
        return {r["document_id"]: r for r in csv.DictReader(fh)}


def load_chunks() -> dict[str, dict]:
    with (V10_DIR / "chunks.jsonl").open(encoding="utf-8") as fh:
        return {c["chunk_id"]: c for c in (json.loads(l) for l in fh)}


def build() -> dict:
    sha = _sha(V10_GT)
    if sha != V10_SHA256:
        raise SystemExit(f"v1.0 ground truth hash mismatch: {sha} != {V10_SHA256}; refusing to build")
    v10 = json.loads(V10_GT.read_text(encoding="utf-8"))
    sources, chunks = load_sources(), load_chunks()

    out_queries = []
    for q in v10["queries"]:
        qid = q["query_id"]
        nq = copy.deepcopy(q)  # D1: every v1.0 field unchanged
        rel = q["relevant_chunk_ids"]

        # D2 roles and groups
        groups, assigned = [], {}
        for g in GROUPS.get(qid, []):
            groups.append({"group_id": g["group_id"], "requirement": g["requirement"],
                           "members": [c for c, _ in g["members"]], "rationale": g["rationale"]})
            for c, role in g["members"]:
                assigned[c] = (role, g["group_id"])
        for i, c in enumerate(rel, 1):
            if c not in assigned:
                gid = f"{qid}/G{len(groups) + 1}"
                groups.append({"group_id": gid, "requirement": "evidence quoted from this chunk",
                               "members": [c], "rationale": "single-chunk requirement (v1.0 default)"})
                assigned[c] = (CORE, gid)
        nq["evidence_roles"] = [{"chunk_id": c, "role": assigned[c][0], "group_id": assigned[c][1]} for c in rel]
        nq["core_groups"] = groups
        nq["grouped_metric_eligible"] = q["expected_answerability"] in {"ANSWERABLE", "CONFLICTING_EVIDENCE"}
        if qid in EXTRA_SUPPORT:
            nq["additional_supporting_evidence"] = copy.deepcopy(EXTRA_SUPPORT[qid])

        # separate source dimensions, copied verbatim
        dims = []
        for c in sorted(set(rel) | set(q.get("related_chunk_ids", []))):
            doc = sources[chunks[c]["document_id"]]
            dims.append({"chunk_id": c, "document_id": doc["document_id"],
                         "source_verification_status": doc["verification_status"],
                         "usage_licence": doc["license"], "allowed_use": doc["allowed_use"],
                         "source_type": doc["source_type"],
                         "used_as": "relevant" if c in rel else "related"})
        nq["source_dimensions"] = dims
        partial = any(d["source_verification_status"] == "PARTIAL" and d["used_as"] == "relevant" for d in dims)
        nq["partial_source_limitation"] = PARTIAL_NOTES.get(qid) if partial else None
        nq["answer_boundaries"] = BOUNDARIES.get(qid, [])
        if qid in CONFLICTS:
            nq["conflict_status"] = CONFLICTS[qid]

        nq["review"] = {
            "ai_review": "AI_REVIEWED (Claude Code, 2026-12-01; ground_truth_review_recommendations.csv)",
            "external_ai_review": "GO_WITH_CONDITIONS (Gemini, dataset level, as reported by the owner; the review document is not in the repository)",
            "owner_review": "OWNER_CONFIRMED (dataset-level governance closure, D1-D6 accepted 2026-12-01; no per-record owner sign-off is recorded)",
            "independent_human_review": "NOT_PERFORMED",
            "domain_review_required": qid in DOMAIN_REVIEW,
            "domain_review_reasons": DOMAIN_REVIEW.get(qid, []),
            "domain_review_status": "NOT_PERFORMED",
            "primary_source_verification_required": partial,
        }
        if qid in DEFERRED_NOTES:
            nq["v1_1_change_note"] = DEFERRED_NOTES[qid]
        out_queries.append(nq)

    return {
        "query_set_version": "final-eval-v1.1-queries",
        "dataset_version": "final-eval-v1.1",
        "derived_from": {"path": "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json",
                         "version": v10["dataset_version"], "sha256": sha,
                         "chunks_sha256": _sha(V10_DIR / "chunks.jsonl")},
        "authoring": v10["authoring"],
        "relevance_definition": v10["relevance_definition"],
        "v1_1_governance": {
            "owner_decisions": "D1-D6 accepted 2026-12-01 (owner directive); external AI review GO_WITH_CONDITIONS",
            "standard_metric_rule": "Recall@K, Precision@K, MRR@K, nDCG@K and Hit@K use relevant_chunk_ids exactly as in v1.0.",
            "grouped_metric_rule": ("GroupedRecall@K = mean over grouped_metric_eligible queries of (core groups with at "
                                    "least one member in the top K) / (number of core groups). AllCoreGroups@K = share "
                                    "of those queries whose every core group is covered. Members are CORE or "
                                    "ALTERNATIVE_OR_EQUIVALENT chunks of the group; SUPPORTING_EVIDENCE and "
                                    "additional_supporting_evidence never count."),
            "role_values": [CORE, SUPPORTING, ALTERNATIVE],
            "review_dimensions": ["ai_review", "external_ai_review", "owner_review", "independent_human_review",
                                  "domain_review_required", "domain_review_status",
                                  "primary_source_verification_required"],
        },
        "queries": out_queries,
    }


def main() -> int:
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"written": str(OUT.relative_to(ROOT.parent)), "sha256": _sha(OUT),
                      "v1_0_sha256": _sha(V10_GT), "n_queries": len(data["queries"])}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
