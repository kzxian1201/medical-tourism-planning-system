"""Build the labelled query set v2 for the synthetic corpus (Phase 4, 2026-11-23).

    python ai_service/evaluation/rag_method_v2/build_queries_v2.py

Labels were written by one author from the record text of corpus_v2.json BEFORE any
method was run (single-reviewer labels: review_status is "pending_owner_review").
Each case: category filter, query, type, expected behaviour, relevant ids (grade 2),
partial ids (grade 1, never counted as relevant for recall/precision) and hard
negatives (records that look relevant but are not). Refuses to overwrite.

Types: keyword, natural_language, synonym (key words absent from the record),
misspelling, malay, ambiguous (several relevant), multi_evidence (needs >= 2 records),
hard_negative, incomplete (should ask for clarification) and unanswerable (should
return nothing).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "queries_v2.json"


def q(cid, category, text, qtype, rel=(), partial=(), hn=(), behaviour=None, note=""):
    behaviour = behaviour or ("answer" if rel else "abstain")
    return {"case_id": cid, "category": category, "query": text, "type": qtype, "expected_behaviour": behaviour,
            "relevant": list(rel), "partial": list(partial), "hard_negatives": list(hn), "note": note}


H, T, A, R, N = "hospital", "treatment", "accommodation", "transport", "travel_note"
h = lambda *n: [f"syn-hosp-{i:02d}" for i in n]   # noqa: E731
t = lambda *n: [f"syn-trt-{i:02d}" for i in n]    # noqa: E731
a = lambda *n: [f"syn-acc-{i:02d}" for i in n]    # noqa: E731
r = lambda *n: [f"syn-trn-{i:02d}" for i in n]    # noqa: E731
n = lambda *k: [f"syn-note-{i:02d}" for i in k]   # noqa: E731

CASES = [
    # ---- hospitals (36) ----
    q("Q-H01", H, "heart hospital kuala lumpur", "keyword", h(1), hn=h(2)),
    q("Q-H02", H, "Which hospital in Kuala Lumpur can do bypass surgery?", "natural_language", h(1)),
    q("Q-H03", H, "cardiac surgeon KL", "synonym", h(1), note="'cardiac' and 'KL' are not in the record"),
    q("Q-H04", H, "Seri Harpan heart", "misspelling", h(1), hn=h(2)),
    q("Q-H05", H, "fertility johor", "keyword", h(9), hn=h(8)),
    q("Q-H06", H, "I want IVF treatment near the Singapore border", "natural_language", h(9), hn=h(8),
      note="'IVF' is in the description of syn-hosp-09; 'border' only in syn-hosp-08"),
    q("Q-H07", H, "hospital jantung Pulau Pinang", "malay", h(6), note="jantung = heart"),
    q("Q-H08", H, "Seri Harapan", "ambiguous", h(1, 2), behaviour="clarify"),
    q("Q-H09", H, "cardiology hospital", "ambiguous", h(1, 6, 8, 10), behaviour="clarify"),
    q("Q-H10", H, "cancer treatment in Penang or Sarawak", "multi_evidence", h(6, 11)),
    q("Q-H11", H, "eye specialist", "keyword", h(5)),
    q("Q-H12", H, "cataract surgeon Petaling Jaya", "synonym", h(5)),
    q("Q-H13", H, "Where can I get a colonoscopy in Selangor?", "natural_language", h(4)),
    q("Q-H14", H, "liver transplant centre", "unanswerable"),
    q("Q-H15", H, "children's heart surgery Kuching", "unanswerable", hn=h(11, 1)),
    q("Q-H16", H, "good hospital", "incomplete", behaviour="clarify"),
    q("Q-H17", H, "dialysis Kelantan", "keyword", h(16)),
    q("Q-H18", H, "Is there somewhere I can have dialysis during a holiday in Kota Bharu?", "natural_language", h(16)),
    q("Q-H19", H, "renal clinic east coast", "synonym", h(16), note="'renal' and 'east coast' are not in the record"),
    q("Q-H20", H, "dermatology Kedah", "keyword", h(15)),
    q("Q-H21", H, "skin doctor Alor Star", "misspelling", h(15), note="Alor Star is a common variant of Alor Setar"),
    q("Q-H22", H, "dental implants Ipoh", "keyword", h(14)),
    q("Q-H23", H, "klinik pergigian Ipoh", "malay", h(14), note="pergigian = dental"),
    q("Q-H24", H, "Which hospital helps with rehabilitation after a stroke in Sabah?", "natural_language", h(13)),
    q("Q-H25", H, "Bukit Damai recovery", "hard_negative", h(3),
      note="the 'Recovery Residence' is accommodation, outside this category"),
    q("Q-H26", H, "orthopaedics Miri", "keyword", h(12), hn=h(3, 6, 8, 10)),
    q("Q-H27", H, "orthopedic hospital kuala lumpur", "misspelling", h(3), note="US spelling 'orthopedic'"),
    q("Q-H28", H, "hospitals with an interpreter", "multi_evidence", h(1, 10)),
    q("Q-H29", H, "ferry terminal pickup", "multi_evidence", h(6, 10)),
    q("Q-H30", H, "Which hospitals speak Bahasa Indonesia?", "multi_evidence", h(6, 10)),
    q("Q-H31", H, "women's heart clinic", "ambiguous", partial=h(1, 2), behaviour="clarify",
      note="no record is both; two partial matches"),
    q("Q-H32", H, "proton therapy", "unanswerable", hn=h(11)),
    q("Q-H33", H, "urology Melaka", "keyword", h(10)),
    q("Q-H34", H, "joint replacement surgeon", "synonym", h(3), partial=h(6, 8, 10, 12)),
    q("Q-H35", H, "clinic near me", "incomplete", behaviour="clarify"),
    q("Q-H36", H, "pakar mata", "malay", h(5), note="pakar mata = eye specialist"),
    # ---- treatments (30) ----
    q("Q-T01", T, "knee replacement", "keyword", t(1), hn=t(2)),
    q("Q-T02", T, "total knee arthroplasty", "synonym", t(1)),
    q("Q-T03", T, "TKR", "synonym", t(1), note="abbreviation absent from the record"),
    q("Q-T04", T, "pembedahan lutut", "malay", t(1), note="knee surgery"),
    q("Q-T05", T, "What is the operation for arthritis in the knee?", "natural_language", t(1), hn=t(2)),
    q("Q-T06", T, "hip replacement", "keyword", t(2), hn=t(1)),
    q("Q-T07", T, "CABG", "synonym", t(3), note="abbreviation absent from the record"),
    q("Q-T08", T, "How do they fix blocked heart arteries?", "multi_evidence", t(3, 4)),
    q("Q-T09", T, "stent", "keyword", t(4)),
    q("Q-T10", T, "PCI", "synonym", t(4), note="abbreviation absent from the record"),
    q("Q-T11", T, "cataract", "keyword", t(5)),
    q("Q-T12", T, "lens replacement eye", "synonym", t(5), hn=t(1, 2)),
    q("Q-T13", T, "IVF", "synonym", t(6), note="abbreviation absent from the record"),
    q("Q-T14", T, "in vitro fertilization", "misspelling", t(6), note="US spelling"),
    q("Q-T15", T, "pemeriksaan kesihatan", "malay", t(7), note="phrase present verbatim in the record"),
    q("Q-T16", T, "full body checkup", "synonym", t(7)),
    q("Q-T17", T, "dental implant", "keyword", t(8)),
    q("Q-T18", T, "colonoscopy", "keyword", t(9)),
    q("Q-T19", T, "bowel cancer screening scope", "synonym", t(9), partial=t(7)),
    q("Q-T20", T, "haemodialysis", "keyword", t(10)),
    q("Q-T21", T, "hemodialysis", "misspelling", t(10)),
    q("Q-T22", T, "treatment for kidney failure", "natural_language", t(10)),
    q("Q-T23", T, "radiotherapy", "keyword", t(11)),
    q("Q-T24", T, "radiation therapy for cancer", "synonym", t(11)),
    q("Q-T25", T, "therapy after a stroke", "natural_language", t(12)),
    q("Q-T26", T, "heart transplant", "unanswerable", hn=t(3)),
    q("Q-T27", T, "rhinoplasty", "unanswerable"),
    q("Q-T28", T, "replacement surgery", "ambiguous", t(1, 2), behaviour="clarify"),
    q("Q-T29", T, "surgery", "incomplete", behaviour="clarify"),
    q("Q-T30", T, "eye laser", "unanswerable", hn=t(5), note="laser vision correction is not a treatment record"),
    # ---- accommodation (14) ----
    q("Q-A01", A, "wheelchair accessible hotel near Bukit Damai Orthopaedic Hospital", "natural_language", a(2)),
    q("Q-A02", A, "serviced apartment kuala lumpur", "keyword", a(1)),
    q("Q-A03", A, "Where can I stay in George Town with a lift?", "hard_negative", a(4), hn=a(5),
      note="syn-acc-05 says 'no lift'"),
    q("Q-A04", A, "heritage guesthouse with lift", "unanswerable", hn=a(5)),
    q("Q-A05", A, "halal breakfast Kuching", "keyword", a(8)),
    q("Q-A06", A, "disabled-friendly room Johor Bahru", "synonym", a(6)),
    q("Q-A07", A, "accommodation with a room for my caregiver in Kota Kinabalu", "natural_language", a(9)),
    q("Q-A08", A, "wheelchair-accessible rooms", "ambiguous", a(2, 6, 9), behaviour="clarify"),
    q("Q-A09", A, "Melacca riverside", "misspelling", a(7)),
    q("Q-A10", A, "Ipoh rooms", "keyword", a(10)),
    q("Q-A11", A, "hotel in Kuantan", "unanswerable"),
    q("Q-A12", A, "stay near a cancer centre in Kuching", "multi_evidence", a(8),
      note="needs the hospital record to know the centre treats cancer"),
    q("Q-A13", A, "penginapan Shah Alam", "malay", a(3), note="penginapan = accommodation"),
    q("Q-A14", A, "cheap hotel", "incomplete", partial=a(3), behaviour="clarify", note="the corpus has no prices"),
    # ---- transport (10) ----
    q("Q-R01", R, "wheelchair van Kuala Lumpur", "keyword", r(1), partial=r(7)),
    q("Q-R02", R, "How do I get from the Penang ferry to the hospital?", "natural_language", r(3)),
    q("Q-R03", R, "accessible taxi Kuching airport", "synonym", r(6)),
    q("Q-R04", R, "wheelchair trishaw Melaka", "unanswerable", hn=r(5), note="the trishaw is not suitable"),
    q("Q-R05", R, "shuttle Shah Alam", "keyword", r(2)),
    q("Q-R06", R, "transfer from Singapore checkpoint", "synonym", r(4)),
    q("Q-R07", R, "wheelchair lift transport", "hard_negative", r(7), partial=r(1)),
    q("Q-R08", R, "helicopter ambulance", "unanswerable"),
    q("Q-R09", R, "teksi lapangan terbang Kuching", "malay", r(6), note="teksi = taxi, lapangan terbang = airport"),
    q("Q-R10", R, "Ipoh railway station", "keyword", r(8)),
    # ---- travel notes (8) ----
    q("Q-N01", N, "What documents should I bring to my first appointment?", "natural_language", n(1)),
    q("Q-N02", N, "dialysis travelling", "keyword", n(3)),
    q("Q-N03", N, "When can I fly after my operation?", "natural_language", n(4)),
    q("Q-N04", N, "halal vegetarian food", "keyword", n(5)),
    q("Q-N05", N, "Can a family member come with me to help after surgery?", "natural_language", n(2)),
    q("Q-N06", N, "driving between states after treatment", "natural_language", n(6)),
    q("Q-N07", N, "visa requirements for Indonesians", "unanswerable", note="no rule or policy exists in the corpus"),
    q("Q-N08", N, "insurance claim procedure", "unanswerable"),
]


def build() -> dict:
    ids = [c["case_id"] for c in CASES]
    assert len(ids) == len(set(ids)), "duplicate case id"
    body = json.dumps(CASES, ensure_ascii=False, sort_keys=True)
    return {"dataset_id": "gowellmy-rag-method-queries", "version": "2.0.0", "created": "2026-11-23",
            "corpus": "corpus_v2.json", "synthetic": True, "review_status": "pending_owner_review",
            "labelling": "single author, from record text, before any method was run",
            "case_count": len(CASES), "cases_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "cases": CASES}


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; the dataset is never overwritten (make a new version)")
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
