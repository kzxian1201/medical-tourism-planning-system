"""Ragas supplement to the existing RAG ablation (2026-12-05): deterministic, ID-based context metrics only.

Runs in a SEPARATE evaluation environment (Ragas pulls ~29 packages incl. pandas/pyarrow/datasets that the runtime
does not need; see requirements-eval-ragas.txt). It imports nothing from the application:

    .venv-ragas/Scripts/python.exe ai_service/evaluation/final_evidence_consolidation_2026_12_05/rag/ragas_id_metrics.py \
        --ablation <rag_ablation_*.json from run_ablation> --out <json>

Inputs (both hash-recorded): the ablation's per-query first-stage top-5 lists (same frozen 101-chunk corpus, same 41
queries) and the frozen ground truth's relevant_chunk_ids. Metrics: Ragas IDBasedContextPrecision and
IDBasedContextRecall at k = 3 (the runtime's final cut) and k = 5, over the 36 answerable/conflicting queries (the 5
unanswerable queries have no reference ids and are excluded and counted). No LLM, no embedding call, no network.

Not computed here: Faithfulness and Answer Relevancy (LLM-judged; need generated answers and an evaluator model; no
cloud evaluator is authorised and a 1B local model is not a credible judge). Ragas scores say nothing about
licensing, clinical correctness, freshness or availability.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata as md
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GT = ROOT / "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json"
METHODS = ("KW_R0", "KW_OVERLAP", "TFIDF", "BM25", "DENSE", "HYBRID")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_metrics():
    try:                                   # Ragas 0.4: collections API first, then the classic metric classes
        from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall
        from ragas.dataset_schema import SingleTurnSample
    except ImportError as exc:             # pragma: no cover
        raise SystemExit(f"Ragas ID-based metrics unavailable: {exc}")
    return IDBasedContextPrecision(), IDBasedContextRecall(), SingleTurnSample


async def score(precision, recall, Sample, retrieved, reference):
    s = Sample(retrieved_context_ids=list(retrieved), reference_context_ids=list(reference))
    p = await precision.single_turn_ascore(s) if retrieved else 0.0
    r = await recall.single_turn_ascore(s)
    return float(p), float(r)


async def run(ablation_path: Path) -> dict:
    precision, recall, Sample = load_metrics()
    abl = json.loads(ablation_path.read_text(encoding="utf-8"))
    gt = json.loads(GT.read_text(encoding="utf-8"))
    refs = {q["query_id"]: q.get("relevant_chunk_ids") or [] for q in gt["queries"]}
    answerable = [q for q, r in refs.items() if r]
    per_query = abl["results"]["nl"]["_per_query_first_stage_top5"]
    out = {}
    for method in METHODS:
        rows = {}
        for k in (3, 5):
            ps, rs, empty = [], [], 0
            for qid in answerable:
                retrieved = (per_query[method].get(qid) or [])[:k]
                empty += not retrieved
                p, r = await score(precision, recall, Sample, retrieved, refs[qid])
                ps.append(p)
                rs.append(r)
            # the project's own strict precision@k divides by k even when fewer are returned
            strict = [len(set((per_query[method].get(q) or [])[:k]) & set(refs[q])) / k for q in answerable]
            rows[f"k{k}"] = {"ragas_id_context_precision": round(statistics.mean(ps), 4),
                             "ragas_id_context_recall": round(statistics.mean(rs), 4),
                             "project_strict_precision": round(statistics.mean(strict), 4),
                             "queries_with_nothing_retrieved": empty}
        out[method] = rows
    return {
        "evidence_class": "DETERMINISTIC (Ragas ID-based metrics; no LLM, no embeddings, no network)",
        "ragas_version": md.version("ragas"),
        "metrics": {"IDBasedContextPrecision": "|retrieved ∩ reference| / |retrieved| (0 when nothing is retrieved)",
                    "IDBasedContextRecall": "|retrieved ∩ reference| / |reference|"},
        "inputs": {"ablation_file": ablation_path.name, "ablation_sha256": sha256(ablation_path),
                   "ground_truth_sha256": sha256(GT), "ground_truth_version": gt.get("query_set_version"),
                   "chunks_sha256": abl.get("chunks_sha256"), "n_chunks": abl.get("n_chunks")},
        "n_queries_scored": len(answerable), "n_unanswerable_excluded": len(refs) - len(answerable),
        "not_computed": {"Faithfulness": "LLM-judged; no authorised cloud evaluator; 1B local model not a credible judge",
                         "AnswerRelevancy": "LLM + embeddings; same reason",
                         "LLM ContextPrecision/Recall": "same reason; the ID-based variants answer the same question "
                                                        "exactly against the author-written chunk ids"},
        "results_nl": out,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ablation", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    result = asyncio.run(run(args.ablation))
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for m, r in result["results_nl"].items():
        print(m, r["k3"])


if __name__ == "__main__":
    main()
