"""Mechanical checks of ground_truth.json against chunks.jsonl (final_eval_v1).

  python -I ai_service/evaluation/final_eval_v1/dataset/verify_ground_truth.py [--write-review-sheet]

Checks (any failure -> exit 1):
  G1 query ids are unique; every category and answerability value is known
  G2 every relevant / related chunk id exists in the corpus
  G3 every evidence quote occurs verbatim in its chunk ("*DGM-BEDS-STATES": in every relevant state chunk)
  G4 every relevant chunk is backed by at least one quote (no label without evidence)
  G5 answerable/conflict queries have >= 1 relevant chunk; unanswerable/out-of-scope have none
  G6 every absence check string occurs in NO chunk (case-insensitive): the answer is genuinely absent
This proves labels point at real text. It does NOT prove the expected answers are the best reading of that
text: that is the pending human review.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATEGORIES = {"facility_institutional", "official_service_information", "healthcare_travel_guidance",
              "transport_logistics", "freshness_conflict", "unanswerable"}
ANSWERABLE = {"ANSWERABLE", "CONFLICTING_EVIDENCE"}
NOT_ANSWERABLE = {"UNANSWERABLE", "OUT_OF_SCOPE_CLINICAL"}


def load():
    chunks = {json.loads(l)["chunk_id"]: json.loads(l) for l in (HERE / "chunks.jsonl").open(encoding="utf-8")}
    gt = json.loads((HERE / "ground_truth.json").read_text(encoding="utf-8"))
    return chunks, gt


def check(chunks, gt):
    errors, ids = [], set()
    corpus = "\n".join(c["title"] + "\n" + c["text"] for c in chunks.values()).casefold()
    for q in gt["queries"]:
        qid = q["query_id"]
        if qid in ids:
            errors.append(f"G1 duplicate {qid}")
        ids.add(qid)
        if q["category"] not in CATEGORIES or q["expected_answerability"] not in ANSWERABLE | NOT_ANSWERABLE:
            errors.append(f"G1 {qid} unknown category/answerability")
        for cid in q["relevant_chunk_ids"] + q.get("related_chunk_ids", []):
            if cid not in chunks:
                errors.append(f"G2 {qid} unknown chunk {cid}")
        backed = set()
        for ev in q["evidence"]:
            if ev["chunk_id"] == "*DGM-BEDS-STATES":
                targets = [c for c in q["relevant_chunk_ids"] if c.startswith("DGM-BEDS-") and "META" not in c]
            else:
                targets = [ev["chunk_id"]]
            for cid in targets:
                if cid not in chunks or ev["quote"] not in chunks[cid]["text"]:
                    errors.append(f"G3 {qid} quote not in {cid}: {ev['quote'][:60]!r}")
                else:
                    backed.add(cid)
        for cid in q["relevant_chunk_ids"]:
            if cid not in backed:
                errors.append(f"G4 {qid} relevant chunk without evidence quote: {cid}")
        if q["expected_answerability"] in ANSWERABLE and not q["relevant_chunk_ids"]:
            errors.append(f"G5 {qid} answerable without relevant chunks")
        if q["expected_answerability"] in NOT_ANSWERABLE and q["relevant_chunk_ids"]:
            errors.append(f"G5 {qid} unanswerable with relevant chunks")
        for s in q.get("absence_checks", []):
            if s.casefold() in corpus:
                errors.append(f"G6 {qid} absence check found in corpus: {s!r}")
    return errors


def main(argv) -> int:
    chunks, gt = load()
    errors = check(chunks, gt)
    qs = gt["queries"]
    summary = {"n_queries": len(qs), "n_chunks": len(chunks),
               "by_category": {c: sum(1 for q in qs if q["category"] == c) for c in sorted(CATEGORIES)},
               "by_answerability": {a: sum(1 for q in qs if q["expected_answerability"] == a)
                                    for a in sorted(ANSWERABLE | NOT_ANSWERABLE)},
               "ground_truth_sha256": hashlib.sha256((HERE / "ground_truth.json").read_bytes()).hexdigest(),
               "chunks_sha256": hashlib.sha256((HERE / "chunks.jsonl").read_bytes()).hexdigest(),
               "checks": "G1-G6", "errors": errors, "status": "PASS" if not errors else "FAIL"}
    print(json.dumps(summary, indent=1))
    if "--write-review-sheet" in argv:
        with (HERE / "ground_truth_review_sheet.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["query_id", "query", "expected_answer", "relevant_chunk_ids", "reviewer", "review_date",
                        "answer_correct (Y/N/AMBIGUOUS)", "labels_complete (Y/N)", "comments"])
            for q in qs:
                w.writerow([q["query_id"], q["query"], q["expected_answer"], " ".join(q["relevant_chunk_ids"]),
                            "", "", "", "", ""])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
