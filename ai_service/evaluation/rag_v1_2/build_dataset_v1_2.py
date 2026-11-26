"""Build rag_eval_dataset_v1_2.json = v1.1 + the ten owner-approved difficulty annotations (RD-6) only.

    python ai_service/evaluation/rag_v1_2/build_dataset_v1_2.py

Only `difficulty` (7 cases) and a new `difficulty_note` (3 cases) change. Expected results, relevance
labels, statuses, cost expectations, units and behaviours are copied unchanged; the builder verifies this.
Refuses to overwrite an existing output. v1.1 is read, never written.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V11 = HERE.parent / "rag_v1_1" / "rag_eval_dataset_v1_1.json"
OUT = HERE / "rag_eval_dataset_v1_2.json"

# Owner review 2026-11-21 (RAG_METRIC_AND_LABEL_REVIEW.md §2), approved as RD-6.
DIFFICULTY = {"R-H03": "partial_name", "R-H04": "partial_name", "R-T02": "abbreviation",
              "R-T03": "partial_name", "R-T04": "partial_name", "R-D02": "attribute_query",
              "R-D03": "attribute_query"}
NOTES = {
    "V11-KB-12": "abbreviation 'CABG' appears verbatim in the stored name 'Heart Bypass Surgery (CABG)': weak abbreviation test",
    "V11-KB-28": "passes through incidental description text ('medical center'), not spelling-variant handling",
    "V11-KB-30": "passes through incidental description text ('hospitals'), not variant handling",
}
CHANGED_FIELDS = {"difficulty", "difficulty_note"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(v11: dict) -> dict:
    ids = {c["case_id"] for c in v11["cases"]}
    missing = (set(DIFFICULTY) | set(NOTES)) - ids
    if missing:
        raise SystemExit(f"approved change targets not in v1.1: {sorted(missing)}")
    cases = []
    for c in v11["cases"]:
        new = copy.deepcopy(c)
        if c["case_id"] in DIFFICULTY:
            new["difficulty"] = DIFFICULTY[c["case_id"]]
        if c["case_id"] in NOTES:
            new["difficulty_note"] = NOTES[c["case_id"]]
        # guard: nothing but the approved annotation fields may differ
        assert {k: v for k, v in new.items() if k not in CHANGED_FIELDS} == \
               {k: v for k, v in c.items() if k not in CHANGED_FIELDS}, c["case_id"]
        cases.append(new)
    return {**{k: v for k, v in v11.items() if k not in ("cases", "version", "sources", "description", "case_count")},
            "version": "1.2.0", "created": "2026-11-21",
            "description": "v1.1 cases with the ten RD-6 difficulty annotations; no expected result changed.",
            "sources": {"rag_eval_dataset_v1_1.json": sha256(V11)},
            "annotation_changes": {"difficulty": DIFFICULTY, "difficulty_note": NOTES},
            "case_count": len(cases), "cases": cases}


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; datasets are never overwritten")
    spec = build(json.loads(V11.read_text(encoding="utf-8")))
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {spec['case_count']} cases, sha256 {sha256(OUT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
