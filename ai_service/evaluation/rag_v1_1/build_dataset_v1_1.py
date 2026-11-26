"""Build rag_eval_dataset_v1_1.json from existing, already-authored cases only (no new facts).

    python ai_service/evaluation/rag_v1_1/build_dataset_v1_1.py

Sources (both developer-authored, owner review pending):
  * every case of rag_v1/rag_eval_dataset_v1.json, unchanged, plus two annotation fields;
  * the cases of evaluation/kb_lookup_cases.json (17 Nov) whose (category, query) is not already in v1.
    Imported cases carry retrieval expectations only: their source file states no provenance, date or
    cost expectations, so none are added here.
Refuses to overwrite an existing output file.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
V1 = EVAL / "rag_v1" / "rag_eval_dataset_v1.json"
KB = EVAL / "kb_lookup_cases.json"
OUT = HERE / "rag_eval_dataset_v1_1.json"

# Difficulty annotation from the case type (how the query relates to the stored name), not a judgement
# of the system's behaviour.
V1_DIFFICULTY = {"hospital_retrieval": "exact_name", "treatment_retrieval": "exact_name",
                 "doctor_retrieval": "exact_name", "cost": "exact_name", "missing_date": "exact_name", "missing_price": "exact_name",
                 "multi_condition": "multi_entity", "ambiguous": "ambiguous", "no_answer": "negative_control"}
# provenance cases differ in how they name the record, so they are labelled one by one
V1_CASE_DIFFICULTY = {"R-P01": "partial_name", "R-P02": "exact_identifier", "R-P03": "exact_identifier"}
KB_DIFFICULTY = {"exact": "exact_name", "partial": "partial_name", "abbreviation": "abbreviation",
                 "variant": "spelling_or_synonym_variant", "ambiguous": "ambiguous", "not_in_kb": "negative_control"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; datasets are never overwritten")
    v1 = json.loads(V1.read_text(encoding="utf-8"))
    kb = json.loads(KB.read_text(encoding="utf-8"))
    cases, seen = [], {}
    for c in v1["cases"]:
        key = (c["category"], c["query"].casefold())
        case = dict(c, origin="rag_eval_dataset_v1", difficulty=V1_CASE_DIFFICULTY.get(c["case_id"], V1_DIFFICULTY.get(c["type"], "unclassified")),
                    retrieval_aggregate=key not in seen)
        if key in seen:
            case["duplicate_of"] = seen[key]
        seen.setdefault(key, c["case_id"])
        cases.append(case)
    for c in kb["cases"]:
        key = (c["category"], c["query"].casefold())
        if key in seen:
            continue
        expected = c.get("expected") or c.get("acceptable") or []
        if c["type"] == "not_in_kb":
            behaviour = "abstain"
        elif c["type"] == "ambiguous":
            behaviour = "clarify" if len(expected) >= 2 else "answer"
        else:
            behaviour = "answer"
        seen[key] = "V11-" + c["id"]
        cases.append({"case_id": "V11-" + c["id"], "type": "kb_lookup_" + c["type"], "category": c["category"],
                      "query": c["query"], "expected_relevant_ids": expected, "expected_behaviour": behaviour,
                      "expected_verification_status": {}, "expected_date_status": None,
                      "expected_cost_behaviour": None, "origin": "kb_lookup_cases.json:" + c["id"],
                      "difficulty": KB_DIFFICULTY.get(c["type"], "unclassified"), "retrieval_aggregate": True,
                      "ground_truth_confidence": "as in source file", "manual_review_status": "pending"})
    spec = {"dataset_id": "gowellmy-rag-eval", "version": "1.1.0", "created": "2026-11-20",
            "description": ("v1 cases unchanged plus non-duplicate cases imported from kb_lookup_cases.json. "
                            "Synthetic/curated demonstration corpus; no real patient data."),
            "sources": {"rag_eval_dataset_v1.json": sha256(V1), "kb_lookup_cases.json": sha256(KB)},
            "case_count": len(cases), "cases": cases}
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(cases)} cases, sha256 {sha256(OUT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
