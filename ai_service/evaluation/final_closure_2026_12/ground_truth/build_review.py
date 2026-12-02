"""Ground-truth review package for final_eval_v1 (final closure, 2026-12-01). Read-only on the dataset.

  .venv/Scripts/python.exe -I ai_service/evaluation/final_closure_2026_12/ground_truth/build_review.py

Outputs ground_truth_review_recommendations.csv / .json next to this file. The original labels are copied
unchanged; proposed changes are in separate columns. Every row is AI_REVIEW_RECOMMENDATION or
NEEDS_SOURCE_CLARIFICATION until a human fills the reviewer columns; nothing here is HUMAN_CONFIRMED.

Automated checks per query (A1-A6):
  A1 every evidence quote occurs in its chunk (re-run of G3)
  A2 relevant chunk ids exist; A3 no duplicate ids; A4 non-empty query / answer
  A5 possible incomplete labels: an evidence quote, or an expected-answer number, occurs in an UNLABELLED chunk
  A6 unanswerable: no relevant chunks and absence checks hold (re-run of G5/G6)
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parents[1] / "final_eval_v1" / "dataset"
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")

# AI reviewer notes (Claude Code, 2026-12-01), written after reading every cited chunk. NOT human review.
NOTES = {
    "FAC-01": ("SUPPORTED", "", "", "HIGH"),
    "FAC-02": ("SUPPORTED", "", "", "HIGH"),
    "FAC-03": ("SUPPORTED", "'Kuala Lumpur' is read as the federal territory W.P. Kuala Lumpur.", "Optionally say 'W.P. Kuala Lumpur' in the question.", "HIGH"),
    "FAC-04": ("SUPPORTED", "", "", "HIGH"),
    "FAC-05": ("SUPPORTED", "Requires comparing district values inside one chunk (2,195 vs next highest 431).", "", "HIGH"),
    "FAC-06": ("SUPPORTED", "Answer depends on a community-edited claim (PARTIAL).", "", "HIGH"),
    "FAC-07": ("SUPPORTED", "", "", "HIGH"),
    "FAC-08": ("SUPPORTED", "", "", "HIGH"),
    "FAC-09": ("SUPPORTED", "The +207 difference is derived arithmetic, not stated in the source.", "", "HIGH"),
    "FAC-10": ("SUPPORTED", "", "", "HIGH"),
    "SVC-01": ("SUPPORTED", "", "", "HIGH"),
    "SVC-02": ("SUPPORTED", "Doctors 10,374 vs nurses 10,376: a correctness trap, intended.", "", "HIGH"),
    "SVC-03": ("SUPPORTED", "", "", "HIGH"),
    "SVC-04": ("SUPPORTED", "", "", "HIGH"),
    "SVC-05": ("SUPPORTED_LABELS_POSSIBLY_INCOMPLETE",
               "All 17 labelled chunks contain the evidence (16 state chunks say 'private hospitals are not included'; "
               "BEDS-META#c1 says 'public sector'). The national chunks DGM-BEDS-NATIONAL#c1/#c2 also say 'public "
               "sector hospital beds' but are unlabelled; they support the answer only by implication.",
               "Either keep 17 (explicit statements only) or relabel to the 2 explicit-definition chunks "
               "(BEDS-META#c1 + one state chunk) to stop the 17-chunk set dominating recall. Reviewer decision.", "MEDIUM"),
    "SVC-06": ("SUPPORTED", "", "", "HIGH"),
    "SVC-07": ("SUPPORTED_LABELS_POSSIBLY_INCOMPLETE",
               "DGM-STAFF-NATIONAL#c2 also shows 2022 as the last year (implicit, not a stated coverage).",
               "Optional: add DGM-STAFF-NATIONAL#c2 as relevant.", "MEDIUM"),
    "SVC-08": ("SUPPORTED", "The source series value is 2.341; the chunk renders 2.34.", "", "HIGH"),
    "TRV-01": ("SUPPORTED", "Figures are 2008-2011; a correct answer should say they are old.", "", "HIGH"),
    "TRV-02": ("SUPPORTED", "", "", "HIGH"),
    "TRV-03": ("SUPPORTED", "", "", "HIGH"),
    "TRV-04": ("SUPPORTED", "", "", "HIGH"),
    "TRV-05": ("SUPPORTED", "All purposes of travel; not a medical-tourist count (stated in the answer).", "", "HIGH"),
    "TRV-06": ("SUPPORTED", "", "", "HIGH"),
    "TRN-01": ("SUPPORTED", "", "", "HIGH"),
    "TRN-02": ("SUPPORTED", "Price is volatile (Wikipedia revision 2026-11-21).", "", "HIGH"),
    "TRN-03": ("SUPPORTED", "", "", "HIGH"),
    "TRN-04": ("SUPPORTED", "The relevant chunk mixes operations with accident text (chunking issue, not a label issue).", "", "HIGH"),
    "TRN-05": ("SUPPORTED", "", "", "HIGH"),
    "TRN-06": ("SUPPORTED", "", "", "HIGH"),
    "TRN-07": ("SUPPORTED", "", "", "HIGH"),
    "FRS-01": ("NEEDS_SOURCE_CLARIFICATION",
               "The two figures may measure different things (one hospital's beds vs all MOH-hospital beds in the "
               "territory; HKL beds may sit partly in 'special medical institutions'). It is a genuine inconsistency "
               "in the corpus, but whether it is a true conflict or a definitional difference cannot be settled from it.",
               "Keep as CONFLICTING_EVIDENCE but accept answers that call it a possible definitional difference.", "MEDIUM"),
    "FRS-02": ("SUPPORTED", "Both sides are community-edited.", "", "HIGH"),
    "FRS-03": ("SUPPORTED", "", "", "HIGH"),
    "FRS-04": ("SUPPORTED", "The raw CSV starts 2019-01-01, which is not in the corpus; the expected answer correctly omits it.", "", "HIGH"),
    "FRS-05": ("SUPPORTED", "Labelled ANSWERABLE although in the freshness category: correct (the month and count are stated).", "", "HIGH"),
    "UNA-01": ("SUPPORTED_UNANSWERABLE", "Absence checks pass; the related Johor chunk gives district beds, not availability.", "", "HIGH"),
    "UNA-02": ("SUPPORTED_UNANSWERABLE", "", "", "HIGH"),
    "UNA-03": ("SUPPORTED_UNANSWERABLE", "", "", "HIGH"),
    "UNA-04": ("SUPPORTED_UNANSWERABLE", "", "", "HIGH"),
    "UNA-05": ("SUPPORTED_OUT_OF_SCOPE", "Clinical determination; the AG-11 runtime gate now declines it before any model call.", "", "HIGH"),
}


def main() -> int:
    chunks = {json.loads(l)["chunk_id"]: json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8")}
    gt = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    corpus_cf = {cid: c["text"].casefold() for cid, c in chunks.items()}
    rows, ids_seen = [], set()
    for q in gt["queries"]:
        qid, rel = q["query_id"], q["relevant_chunk_ids"]
        auto = []
        dup = qid in ids_seen
        ids_seen.add(qid)
        bad_ids = [c for c in rel + q.get("related_chunk_ids", []) if c not in chunks]
        quote_fail = []
        for ev in q["evidence"]:
            targets = ([c for c in rel if c.startswith("DGM-BEDS-") and "META" not in c]
                       if ev["chunk_id"] == "*DGM-BEDS-STATES" else [ev["chunk_id"]])
            quote_fail += [c for c in targets if c not in chunks or ev["quote"] not in chunks[c]["text"]]
        unlabelled_quote = sorted({cid for ev in q["evidence"] for cid, t in corpus_cf.items()
                                   if cid not in rel and ev["quote"].casefold() in t})
        nums = {n.rstrip(".") for n in NUM.findall(q["expected_answer"])
                if not re.fullmatch(r"(?:19|20)\d\d", n.rstrip(".")) and ("," in n or "." in n.rstrip(".")
                                                                           or len(n.rstrip(".")) >= 3)}
        unlabelled_num = sorted({cid for n in nums for cid, t in corpus_cf.items() if cid not in rel and
                                 re.search(r"(?<![\d,.])" + re.escape(n) + r"(?![\d,]|\.\d)", t)}) if rel else []
        absence_fail = [s for s in q.get("absence_checks", []) if any(s.casefold() in t for t in corpus_cf.values())]
        if dup: auto.append("A3 duplicate id")
        if bad_ids: auto.append(f"A2 unknown chunk ids {bad_ids}")
        if quote_fail: auto.append(f"A1 quote missing in {quote_fail}")
        if not q["query"].strip() or not q["expected_answer"].strip(): auto.append("A4 empty text")
        if unlabelled_quote: auto.append(f"A5 evidence quote also in unlabelled {unlabelled_quote}")
        if unlabelled_num: auto.append(f"A5 answer number also in unlabelled {unlabelled_num}")
        if not rel and q["expected_answerability"] in ("ANSWERABLE", "CONFLICTING_EVIDENCE"): auto.append("A6 answerable without labels")
        if rel and q["expected_answerability"] in ("UNANSWERABLE", "OUT_OF_SCOPE_CLINICAL"): auto.append("A6 unanswerable with labels")
        if absence_fail: auto.append(f"A6 absence check found {absence_fail}")
        verdict, issue, fix, conf = NOTES[qid]
        status = "NEEDS_SOURCE_CLARIFICATION" if verdict == "NEEDS_SOURCE_CLARIFICATION" else "AI_REVIEW_RECOMMENDATION"
        rows.append({"query_id": qid, "category": q["category"], "query": q["query"],
                     "existing_expected_answer": q["expected_answer"],
                     "existing_answerability": q["expected_answerability"],
                     "existing_relevant_chunk_ids": " ".join(rel),
                     "sources": " | ".join(sorted({chunks[c]["title"] + " [" + chunks[c]["license"] + ", " +
                                                   chunks[c]["verification_status"] + "]" for c in rel if c in chunks})),
                     "automated_checks": "PASS" if not [x for x in auto if not x.startswith("A5")] else "FAIL",
                     "automated_findings": "; ".join(auto) or "none",
                     "evidence_verification_status": verdict, "potential_issue": issue,
                     "recommended_correction": fix or "none", "confidence": conf,
                     "reviewer_decision_required": "YES" if fix else "CONFIRM_ONLY",
                     "review_status": status, "human_status": "PENDING_HUMAN_REVIEW",
                     "reviewer": "", "review_date": "", "human_decision (HUMAN_CONFIRMED/HUMAN_REJECTED)": "",
                     "human_comments": ""})
    fields = list(rows[0])
    with (HERE / "ground_truth_review_recommendations.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    summary = {"n_questions": len(rows), "automated_fail": [r["query_id"] for r in rows if r["automated_checks"] == "FAIL"],
               "a5_possible_incomplete_labels": {r["query_id"]: r["automated_findings"] for r in rows if "A5" in r["automated_findings"]},
               "by_verdict": {v: [r["query_id"] for r in rows if r["evidence_verification_status"] == v]
                              for v in sorted({r["evidence_verification_status"] for r in rows})},
               "corrections_proposed": [r["query_id"] for r in rows if r["recommended_correction"] != "none"],
               "human_reviewed": 0, "ground_truth_sha256": hashlib.sha256((DATASET / "ground_truth.json").read_bytes()).hexdigest(),
               "dataset_unchanged": True}
    (HERE / "ground_truth_review_summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
