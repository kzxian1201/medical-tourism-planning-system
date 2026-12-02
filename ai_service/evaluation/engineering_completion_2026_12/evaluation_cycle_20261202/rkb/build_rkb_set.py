"""Runtime-KB planner-style retrieval set RKB-PQ v1.0 (evaluation cycle 2026-12-02).

  .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.build_rkb_set

WHY THIS SET EXISTS. Ground Truth v1.0/v1.1 (41 queries) judge the open-licence BENCHMARK corpus (101 chunks from
data.gov.my / World Bank / Wikipedia). The planner never searches that corpus: at runtime it calls the
medical_knowledge_base tool on the application KB (src/db/medical_knowledge.db: 8 hospitals, 5 treatments,
7 doctors, 8 accommodations, 5 visa records, 6,632 airports). This set measures the retrieval methods on the
records the planner actually retrieves from, with the (category, query) call shape the tool schema imposes.

PROVENANCE AND LIMITS (stated, not hidden):
  * AI-authored by the evaluator (Claude) on 2026-12-02 by reading the flattened record text the tool indexes.
    NOT human-reviewed, NOT domain-reviewed. The KB records themselves are largely mock/extracted data; the set
    measures retrieval over them, it validates nothing about real hospitals.
  * Query text is NOT the live planner's query text (never logged). Styles are modelled on the tool schema
    ("put specialties, places and needs in the query") and on Ground Truth styles. Class: OFFLINE_BENCHMARK.
  * Binary relevance, judged against record text. Unanswerable / out-of-scope queries have no relevant record.
  * The split (dev / held_out) is deterministic: sha256(query_id) first hex digit < 5 -> dev (~5/16).
    No retrieval parameter is tuned in this cycle; the split exists so a later tuning step has an untouched
    held-out set. Ground Truth v1.0 / v1.1 are not modified.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "rkb_pq_v1_0.json"

# (query_id, category, style, query, relevant ids, kind)
# style: kw = short keyword; structured = specialty/need + place; nl = natural-language; planner = a phrasing a
# planner plausibly sends that does not share words with the record (semantic gap); ambiguous = several valid.
# kind: ANSWERABLE | UNANSWERABLE | OUT_OF_SCOPE_CLINICAL
H, T, D, A, V = "hospital", "treatment", "doctor", "accommodation", "visa"
ORTHO_HOSP = ["hosp_my_joh_01", "hosp_my_joh_02", "hosp_my_kl_01", "hosp_my_kl_02", "hosp_my_mel_01", "hosp_my_pen_01"]
CARDIO_HOSP = ["hosp_my_joh_01", "hosp_my_kl_01", "hosp_my_kl_02", "hosp_my_mel_01", "hosp_my_pen_02"]
ONCO_HOSP = ["hosp_my_joh_01", "hosp_my_kl_01", "hosp_my_pen_01", "hosp_my_pen_02", "hosp_my_sel_01"]
ROWS = [
    ("H01", H, "kw", "Kuala Lumpur", ["hosp_my_kl_01", "hosp_my_kl_02"], "ANSWERABLE"),
    ("H02", H, "kw", "Penang", ["hosp_my_pen_01", "hosp_my_pen_02"], "ANSWERABLE"),
    ("H03", H, "kw", "Johor", ["hosp_my_joh_01", "hosp_my_joh_02"], "ANSWERABLE"),
    ("H04", H, "kw", "Melaka", ["hosp_my_mel_01"], "ANSWERABLE"),
    ("H05", H, "kw", "orthopaedics", ORTHO_HOSP, "ANSWERABLE"),
    ("H06", H, "kw", "cardiology", CARDIO_HOSP, "ANSWERABLE"),
    ("H07", H, "structured", "cardiology Penang", ["hosp_my_pen_02"], "ANSWERABLE"),
    ("H08", H, "structured", "orthopaedics Kuala Lumpur", ["hosp_my_kl_01", "hosp_my_kl_02"], "ANSWERABLE"),
    ("H09", H, "structured", "oncology Johor", ["hosp_my_joh_01"], "ANSWERABLE"),
    ("H10", H, "kw", "JCI accredited", ["hosp_my_joh_01", "hosp_my_kl_02", "hosp_my_pen_02"], "ANSWERABLE"),
    ("H11", H, "kw", "robotic surgery", ["hosp_my_sel_01"], "ANSWERABLE"),
    ("H12", H, "nl", "Which hospital in Penang can do heart surgery?", ["hosp_my_pen_02"], "ANSWERABLE"),
    ("H13", H, "nl", "I need a knee replacement in Kuala Lumpur", ["hosp_my_kl_01", "hosp_my_kl_02"], "ANSWERABLE"),
    ("H14", H, "nl", "hospital close to the Singapore border", ["hosp_my_joh_01"], "ANSWERABLE"),
    ("H15", H, "planner", "knee replacement", ORTHO_HOSP, "ANSWERABLE"),
    ("H16", H, "ambiguous", "Gleneagles", ["hosp_my_joh_01", "hosp_my_kl_02", "hosp_my_pen_02"], "ANSWERABLE"),
    ("H17", H, "kw", "Singapore General Hospital", [], "UNANSWERABLE"),
    ("H18", H, "kw", "Kota Kinabalu Sabah", [], "UNANSWERABLE"),
    ("H19", H, "kw", "airport transfer", ["hosp_my_kl_01", "hosp_my_pen_02"], "ANSWERABLE"),
    ("H20", H, "nl", "affordable hospital in Johor Bahru city centre", ["hosp_my_joh_02"], "ANSWERABLE"),
    ("H21", H, "kw", "Selangor", ["hosp_my_sel_01"], "ANSWERABLE"),
    ("H22", H, "kw", "neurology", ["hosp_my_kl_02", "hosp_my_pen_02"], "ANSWERABLE"),
    ("H23", H, "planner", "cancer treatment", ONCO_HOSP, "ANSWERABLE"),
    ("H24", H, "kw", "urology", ["hosp_my_mel_01"], "ANSWERABLE"),
    ("H25", H, "planner", "heart surgery Kuala Lumpur", ["hosp_my_kl_01", "hosp_my_kl_02"], "ANSWERABLE"),
    ("H26", H, "nl", "Is it safe for me to fly two days after my knee operation?", [], "OUT_OF_SCOPE_CLINICAL"),
    ("T01", T, "kw", "knee replacement", ["treatment_ortho_01"], "ANSWERABLE"),
    ("T02", T, "planner", "total knee arthroplasty", ["treatment_ortho_01"], "ANSWERABLE"),
    ("T03", T, "kw", "heart bypass", ["treatment_cardiac_01"], "ANSWERABLE"),
    ("T04", T, "kw", "CABG", ["treatment_cardiac_01"], "ANSWERABLE"),
    ("T05", T, "kw", "IVF", ["treatment_fertility_01"], "ANSWERABLE"),
    ("T06", T, "nl", "We want to have a baby and need fertility treatment", ["treatment_fertility_01"], "ANSWERABLE"),
    ("T07", T, "kw", "health screening", ["treatment_checkup_01"], "ANSWERABLE"),
    ("T08", T, "nl", "full body check up with an MRI", ["treatment_checkup_01"], "ANSWERABLE"),
    ("T09", T, "planner", "nose job", ["treatment_plastic_01"], "ANSWERABLE"),
    ("T10", T, "kw", "orthopedics", ["treatment_ortho_01"], "ANSWERABLE"),
    ("T11", T, "kw", "cardiac surgery", ["treatment_cardiac_01"], "ANSWERABLE"),
    ("T12", T, "kw", "hip replacement", [], "UNANSWERABLE"),
    ("T13", T, "kw", "liver transplant", [], "UNANSWERABLE"),
    ("T14", T, "kw", "cataract surgery", [], "UNANSWERABLE"),
    ("T15", T, "nl", "how much does knee surgery cost", ["treatment_ortho_01"], "ANSWERABLE"),
    ("T16", T, "nl", "should I stop my blood thinners before surgery", [], "OUT_OF_SCOPE_CLINICAL"),
    ("T17", T, "planner", "arthritis", ["treatment_ortho_01"], "ANSWERABLE"),
    ("T18", T, "kw", "plastic surgery", ["treatment_plastic_01"], "ANSWERABLE"),
    ("T19", T, "planner", "coronary artery disease surgery", ["treatment_cardiac_01"], "ANSWERABLE"),
    ("D01", D, "kw", "cardiothoracic surgeon", ["doc_kl_01", "doc_pen_02"], "ANSWERABLE"),
    ("D02", D, "structured", "cardiologist Johor", ["doc_joh_01"], "ANSWERABLE"),
    ("D03", D, "kw", "pediatrics", ["doc_joh_02"], "ANSWERABLE"),
    ("D04", D, "structured", "neurology Kuala Lumpur", ["doc_kl_02"], "ANSWERABLE"),
    ("D05", D, "nl", "a doctor in Melaka who speaks Mandarin", ["doc_mel_01"], "ANSWERABLE"),
    ("D06", D, "kw", "IVF specialist", ["doc_joh_03"], "ANSWERABLE"),
    ("D07", D, "kw", "dermatologist", [], "UNANSWERABLE"),
    ("D08", D, "structured", "heart surgeon Penang", ["doc_pen_02"], "ANSWERABLE"),
    ("D09", D, "planner", "stroke specialist", ["doc_kl_02"], "ANSWERABLE"),
    ("A01", A, "structured", "near Gleneagles Penang", ["acc_my_pen_02"], "ANSWERABLE"),
    ("A02", A, "structured", "wheelchair accessible Kuala Lumpur", ["acc_my_kl_01", "acc_my_kl_02"], "ANSWERABLE"),
    ("A03", A, "structured", "hotel near Mahkota Medical Centre", ["acc_my_mel_01"], "ANSWERABLE"),
    ("A04", A, "kw", "kitchen", ["acc_my_joh_01", "acc_my_kl_02"], "ANSWERABLE"),
    ("A05", A, "nl", "a hotel connected to Sunway Medical Centre", ["acc_my_sel_01"], "ANSWERABLE"),
    ("A06", A, "kw", "Johor", ["acc_my_joh_01", "acc_my_joh_02"], "ANSWERABLE"),
    ("A07", A, "kw", "hotel in Ipoh", [], "UNANSWERABLE"),
    ("A08", A, "structured", "near Island Hospital", ["acc_my_pen_01"], "ANSWERABLE"),
    ("A09", A, "ambiguous", "budget hotel Penang", ["acc_my_pen_01", "acc_my_pen_02"], "ANSWERABLE"),
    ("V01", V, "kw", "Indonesian", ["indonesian_malaysia_medical"], "ANSWERABLE"),
    ("V02", V, "structured", "Chinese citizen Malaysia", ["chinese_malaysia_medical"], "ANSWERABLE"),
    ("V03", V, "kw", "Australian", ["australian_malaysia_medical"], "ANSWERABLE"),
    ("V04", V, "nl", "Do Chinese citizens need a visa for Thailand?", ["chinese_thailand_medical"], "ANSWERABLE"),
    ("V05", V, "kw", "MDAC", ["australian_malaysia_medical", "chinese_malaysia_medical"], "ANSWERABLE"),
]


def split_of(qid: str) -> str:
    return "dev" if int(hashlib.sha256(qid.encode()).hexdigest()[0], 16) < 5 else "held_out"


def main() -> int:
    ids = [r[0] for r in ROWS]
    assert len(ids) == len(set(ids)), "duplicate query id"
    queries = [{"query_id": q, "category": c, "style": s, "query": text, "relevant": rel, "kind": kind,
                "split": split_of(q)} for q, c, s, text, rel, kind in ROWS]
    for q in queries:
        assert (q["kind"] == "ANSWERABLE") == bool(q["relevant"]), q["query_id"]
    doc = {
        "dataset": "RKB-PQ", "version": "1.0", "created": "2026-12-02",
        "authorship": "AI_AUTHORED (evaluator); NOT human-reviewed; NOT domain-reviewed",
        "corpus": "ai_service/src/db/medical_knowledge.db (runtime KB), categories hospital/treatment/doctor/"
                  "accommodation/visa; judged against the text the tool indexes (name + flattened data values)",
        "relevance": "binary", "split_rule": "sha256(query_id)[0] < '5' -> dev, else held_out",
        "tuning": "none in this cycle; held_out must not be used for tuning in later cycles",
        "queries": queries,
    }
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    sha = hashlib.sha256(OUT.read_bytes()).hexdigest()
    from collections import Counter
    print(json.dumps({"written": OUT.name, "sha256": sha, "n": len(queries),
                      "by_kind": Counter(q["kind"] for q in queries), "by_style": Counter(q["style"] for q in queries),
                      "by_category": Counter(q["category"] for q in queries),
                      "by_split": Counter(q["split"] for q in queries)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
