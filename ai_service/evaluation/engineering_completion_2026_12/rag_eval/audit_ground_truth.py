"""Deterministic ground-truth quality audit (read-only) for final_eval_v1 corpus + Ground Truth v1.0/v1.1.

  .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/rag_eval/audit_ground_truth.py

Writes rag_eval/results/gt_audit.json. Changes no dataset file. Each check reports the queries and chunks it
affects; "issue" means a measurable property worth disclosing, not necessarily a label error.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI = HERE.parents[2]
DS = AI / "evaluation" / "final_eval_v1" / "dataset"
V10 = DS / "ground_truth.json"
V11 = HERE.parent / "gt_v1_1" / "ground_truth_v1_1.json"
EXPECT = {"v1_0": "f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488",
          "v1_1": "e87b557223cbd67e4efe5b6f96906804877843cc2f44f6e4e5403da90672fd0b"}
WORD = re.compile(r"[0-9a-z]+")
STOP = frozenset("a an the of in on at to for and or is are was were be by with from what which how many much "
                 "does do did there their its it this that as per".split())
YEAR = re.compile(r"\b(19|20)\d{2}\b")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def content_words(text: str) -> set:
    return {w for w in WORD.findall(text.casefold()) if w not in STOP}


def main() -> int:
    hashes = {"v1_0": sha(V10), "v1_1": sha(V11), "chunks": sha(DS / "chunks.jsonl"),
              "documents": sha(DS / "documents.jsonl"), "sources": sha(DS / "sources.csv")}
    integrity = {k: hashes[k] == EXPECT[k] for k in EXPECT}
    chunks = {c["chunk_id"]: c for c in (json.loads(l) for l in (DS / "chunks.jsonl").open(encoding="utf-8"))}
    docs = {d["document_id"]: d for d in (json.loads(l) for l in (DS / "documents.jsonl").open(encoding="utf-8"))}
    with (DS / "sources.csv").open(encoding="utf-8", newline="") as fh:
        sources = {r["document_id"]: r for r in csv.DictReader(fh)}
    gt = json.loads(V11.read_text(encoding="utf-8"))
    qs = gt["queries"]
    by = {q["query_id"]: q for q in qs}
    res = {"hashes": hashes, "integrity": integrity, "n_queries": len(qs), "n_chunks": len(chunks),
           "n_documents": len(docs)}

    # distributions
    res["by_category"] = dict(Counter(q["category"] for q in qs))
    res["by_answerability"] = dict(Counter(q["expected_answerability"] for q in qs))
    res["labels_per_query"] = dict(Counter(len(q["relevant_chunk_ids"]) for q in qs))
    res["n_relevance_judgments"] = sum(len(q["relevant_chunk_ids"]) for q in qs)
    labelled = {c for q in qs for c in q["relevant_chunk_ids"]}
    res["chunks_ever_labelled"] = len(labelled)
    res["documents_ever_labelled"] = len({chunks[c]["document_id"] for c in labelled})

    # uniqueness / duplicate intent
    exact = [k for k, v in Counter(q["query"].strip().casefold() for q in qs).items() if v > 1]
    near = []
    for a, b in itertools.combinations(qs, 2):
        wa, wb = content_words(a["query"]), content_words(b["query"])
        j = len(wa & wb) / len(wa | wb) if wa | wb else 0
        if j >= 0.5:
            near.append({"pair": [a["query_id"], b["query_id"]], "jaccard": round(j, 3),
                         "same_label_set": a["relevant_chunk_ids"] == b["relevant_chunk_ids"] and bool(a["relevant_chunk_ids"])})
    same_labels = [[a["query_id"], b["query_id"]] for a, b in itertools.combinations(qs, 2)
                   if a["relevant_chunk_ids"] and a["relevant_chunk_ids"] == b["relevant_chunk_ids"]]
    res["duplicates"] = {"exact_duplicate_queries": exact, "near_duplicate_pairs_jaccard_ge_0_5": near,
                         "pairs_with_identical_label_sets": same_labels}

    # id validity and document consistency
    invalid = [(q["query_id"], c) for q in qs for c in q["relevant_chunk_ids"] + q.get("related_chunk_ids", [])
               if c not in chunks]
    wrong_doc = [(q["query_id"], c) for q in qs for c in q["relevant_chunk_ids"]
                 if c in chunks and c.split("#")[0] != chunks[c]["document_id"]]
    doc_missing = [c for c, x in chunks.items() if x["document_id"] not in docs or x["document_id"] not in sources]
    res["ids"] = {"invalid_chunk_ids": invalid, "chunk_id_prefix_not_its_document": wrong_doc,
                  "chunks_without_document_or_source_row": doc_missing}

    # answerability consistency
    una = [q for q in qs if q["expected_answerability"] in ("UNANSWERABLE", "OUT_OF_SCOPE_CLINICAL")]
    ans = [q for q in qs if q["expected_answerability"] in ("ANSWERABLE", "CONFLICTING_EVIDENCE")]
    corpus = "\n".join(c["title"] + "\n" + c["text"] for c in chunks.values()).casefold()
    res["answerability"] = {
        "unanswerable_with_positive_labels": [q["query_id"] for q in una if q["relevant_chunk_ids"]],
        "answerable_without_labels": [q["query_id"] for q in ans if not q["relevant_chunk_ids"]],
        "answerable_without_verbatim_evidence": [q["query_id"] for q in ans if not q["evidence"]],
        "absence_checks_failed": [(q["query_id"], s) for q in una for s in q.get("absence_checks", [])
                                  if s.casefold() in corpus],
        "unanswerable_with_related_chunks": {q["query_id"]: q.get("related_chunk_ids", []) for q in una
                                             if q.get("related_chunk_ids")}}

    # conflicts
    res["conflicts"] = {q["query_id"]: {"status": q.get("conflict_status"), "n_chunks": len(q["relevant_chunk_ids"]),
                                        "documents": sorted({chunks[c]["document_id"] for c in q["relevant_chunk_ids"]})}
                        for q in qs if q["expected_answerability"] == "CONFLICTING_EVIDENCE"}

    # source verification and rights
    def partial(c):
        return sources[chunks[c]["document_id"]]["verification_status"] == "PARTIAL"
    res["sources"] = {
        "documents_by_verification": dict(Counter(s["verification_status"] for s in sources.values())),
        "documents_by_licence": dict(Counter(s["license"] for s in sources.values())),
        "chunks_by_verification": dict(Counter(c["verification_status"] for c in chunks.values())),
        "chunk_status_disagrees_with_source_row": [c for c, x in chunks.items()
                                                   if x["verification_status"] != sources[x["document_id"]]["verification_status"]],
        "queries_with_any_partial_relevant_evidence": sorted(q["query_id"] for q in ans if any(partial(c) for c in q["relevant_chunk_ids"])),
        "queries_with_only_partial_relevant_evidence": sorted(q["query_id"] for q in ans if q["relevant_chunk_ids"] and all(partial(c) for c in q["relevant_chunk_ids"])),
        "partial_queries_missing_limitation_note": [q["query_id"] for q in ans if any(partial(c) for c in q["relevant_chunk_ids"])
                                                    and not q.get("partial_source_limitation")],
        "builder_authored_scope_sentence_chunks": sorted(c for c, x in chunks.items() if
                                                         "The dataset covers public sector hospitals only; private hospitals are not included." in x["text"]),
    }

    # temporal coverage
    years = Counter()
    for q in ans:
        for y in YEAR.finditer(q["expected_answer"]):
            years[y.group(0)] += 1
    res["temporal"] = {
        "retrieved_at": dict(Counter(s["retrieved_at"] for s in sources.values())),
        "published_at_range": [min(s["published_at"] for s in sources.values() if s["published_at"]),
                               max(s["published_at"] for s in sources.values() if s["published_at"])],
        "years_in_expected_answers": dict(sorted(years.items())),
        "queries_with_stated_freshness_risk": sorted(q["query_id"] for q in qs if re.search(
            r"old|fresh|stale|may change|out of date|next update|newer", (q["annotation_notes"] or "") + " " + q["expected_answer"], re.I)),
        "partial_sources_without_published_date": sorted(d for d, s in sources.items() if s["verification_status"] == "PARTIAL" and not s["published_at"]),
    }

    # boundaries and roles
    svc = by["SVC-05"]
    res["roles"] = {"role_counts": dict(Counter(r["role"] for q in qs for r in q["evidence_roles"])),
                    "svc05": {"n_labels": len(svc["relevant_chunk_ids"]),
                              "roles": dict(Counter(r["role"] for r in svc["evidence_roles"])),
                              "core": [r["chunk_id"] for r in svc["evidence_roles"] if r["role"] == "CORE_EVIDENCE"]},
                    "boundaries": {k: by[k]["answer_boundaries"] for k in ("FAC-10", "TRV-06")}}
    res["review"] = {"independent_human_review": dict(Counter(q["review"]["independent_human_review"] for q in qs)),
                     "domain_review_status": dict(Counter(q["review"]["domain_review_status"] for q in qs)),
                     "domain_review_required": sum(q["review"]["domain_review_required"] for q in qs)}

    # size adequacy
    n_ans = len(ans)
    res["adequacy"] = {"n_answerable_or_conflict": n_ans, "n_unanswerable_or_out_of_scope": len(una),
                       "min_category_n": min(res["by_category"].values()),
                       "smallest_detectable_difference_note": ("with n = %d paired queries, one query moves a mean "
                                                               "Hit@k by %.3f" % (n_ans, 1 / n_ans))}
    out = HERE / "results" / "gt_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("integrity", "n_queries", "by_category", "by_answerability",
                                          "n_relevance_judgments", "duplicates", "ids", "answerability",
                                          "adequacy")}, indent=1))
    return 0 if all(integrity.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
