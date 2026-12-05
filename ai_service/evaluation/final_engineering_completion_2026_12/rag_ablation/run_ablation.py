# ai_service/evaluation/final_engineering_completion_2026_12/rag_ablation/run_ablation.py
"""RAG retrieval ablation (final engineering completion sprint, 2026-12-04). Offline; no API; no model download.

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
        ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation.run_ablation --date 2026-12-04 \
        [--rerank-scores <file.json>]

Same frozen corpus (101 chunks), same 41 queries, same binary labels and the same single category as the
final_eval_v1 benchmark (hash-checked). Nothing is tuned: every parameter is a library or literature default fixed
before the run. Nothing in final_eval_v1 or in the runtime is written.

First stage (candidate generation, depth 50 = half the corpus):
  KW_R0        the production keyword tool, UNCHANGED (strict AND of whitespace-split terms; returns top 3 only).
  KW_OVERLAP   exact keyword matching on normalised tokens: query words [0-9a-z]+ after case folding; a chunk
               matches if it contains at least one query word as a whole token; score = number of distinct query
               words matched; ties by chunk id. No stop-word list, no stemming.
  TFIDF        word unigrams [0-9a-z]+; tf = raw count; idf = ln((1 + N) / (1 + df)) + 1; L2-normalised; cosine
               (the scikit-learn TfidfVectorizer default formulation, written in numpy: scikit-learn is not
               installed and is not added).
  BM25         the RUNTIME function kb_retrieval.bm25_rank (SQLite FTS5 bm25(), k1 = 1.2, b = 0.75,
               unicode61 remove_diacritics 2, query words OR-ed).
  DENSE        the runtime function kb_retrieval.dense_rank over the precomputed all-MiniLM-L6-v2 vectors
               (bi-encoder, 384 dimensions, cosine of unit vectors, exact search).
  HYBRID       the runtime function kb_retrieval.rrf (Reciprocal Rank Fusion, k = 60, ties by id) of the BM25
               and DENSE lists cut at the same depth N. For N = 10 this is the frozen benchmark's and the
               runtime's configuration (kb_retrieval.DEPTH = 10).

Second stage (applied to the first stage's top N candidates, N in 10 / 20 / 50; final top 3 and top 5):
  ORACLE           a perfect reranker: relevant candidates first. NOT a method: the ceiling any reranker can reach
                   from those candidates (a reranker cannot recover a chunk the first stage missed).
  BIENC_RESCORE    reorder the candidates by the bi-encoder cosine. A two-stage retrieve-then-rescore with the SAME
                   bi-encoder: it is NOT cross-encoder reranking and is reported only as a diagnostic.
  CROSS_ENCODER    reorder by query-chunk pair scores read from --rerank-scores ({query_id: {chunk_id: score}},
                   produced by rerank_scores.py with a local cross-encoder). NOT RUN when no file is given.

Metrics, binary relevance, answerable + conflicting-evidence queries (relevant set R non-empty), macro mean:
  candidate recall@N = |R n topN| / |R|;  precision@3 = |R n top3| / 3;  recall@3 = |R n top3| / |R|;
  mrr@3; ndcg@k (binary gains, ideal = min(|R|, k) relevant at the top); hit@3.
  Per-query change vs the first stage (ndcg@3): improved / degraded / unchanged.
  Unanswerable queries (R empty): share for which a method returns anything (retrieval cannot abstain).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import re
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np

from ai_service.evaluation.final_eval_v1.rag import run_rag_benchmark as bench
from ai_service.evaluation.rag_method_v2 import run_rag_method_eval_v2 as v2
from ai_service.src.agentic.tools import kb_retrieval

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
DEPTH = 50
CUTOFFS = (5, 10, 20, 50)
RERANK_N = (10, 20, 50)
FIRST_STAGE = ("KW_R0", "KW_OVERLAP", "TFIDF", "BM25", "DENSE", "HYBRID")
WORD = re.compile(r"[0-9a-z]+")
REPEATS = 3


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def words(text: str):
    return WORD.findall(str(text).casefold())


# ---------------------------------------------------------------- first-stage methods
class Overlap:
    def __init__(self, chunks):
        self.ids = [c["chunk_id"] for c in chunks]
        self.tokens = [set(words(c["title"] + " " + c["text"])) for c in chunks]

    def search(self, query, depth=DEPTH):
        q = list(dict.fromkeys(words(query)))
        scored = [(cid, float(sum(1 for w in q if w in toks))) for cid, toks in zip(self.ids, self.tokens)]
        scored = [s for s in scored if s[1] > 0]
        return sorted(scored, key=lambda x: (-x[1], x[0]))[:depth]


class TfIdf:
    def __init__(self, chunks):
        self.ids = [c["chunk_id"] for c in chunks]
        docs = [Counter(words(c["title"] + " " + c["text"])) for c in chunks]
        df = Counter(w for d in docs for w in d)
        self.vocab = {w: i for i, w in enumerate(sorted(df))}
        n = len(docs)
        self.idf = np.array([math.log((1 + n) / (1 + df[w])) + 1 for w in sorted(df)])
        self.M = np.vstack([self._vec(d) for d in docs])

    def _vec(self, counts):
        v = np.zeros(len(self.vocab))
        for w, c in counts.items():
            if w in self.vocab:
                v[self.vocab[w]] = c
        v *= self.idf
        norm = np.linalg.norm(v)
        return v / norm if norm else v

    def search(self, query, depth=DEPTH):
        q = self._vec(Counter(words(query)))
        if not q.any():
            return []
        s = self.M @ q
        order = sorted((i for i in range(len(self.ids)) if s[i] > 0), key=lambda i: (-float(s[i]), self.ids[i]))
        return [(self.ids[i], float(s[i])) for i in order[:depth]]


def staged_evaluation_gate():
    """Evaluation-only access to the staged benchmark corpus (fix 2026-12-05).

    Since the 2026-12-04 staged/live lifecycle, the production keyword tool's runtime governance withholds every
    eval_corpus chunk (none is LIVE_APPROVED), so KW_R0 measured 0 on every query: a harness artefact, not a
    retrieval result. STAGED_EVALUATION_ONLY data may be used by evaluation runners, so the fail-closed rights rule
    is neutralised for this call only, exactly as the test fixture `kb_rights_gate_neutral` does. The prohibited,
    restricted and doctor rules stay active. The runtime is unchanged.
    """
    from unittest import mock
    from ai_service.src.agentic.policies import data_governance as dg
    stack = mock.patch.multiple(dg, runtime_eligibility_reason=lambda provenance: None,
                                REGISTER_EXCLUSIONS={k: v for k, v in dg.REGISTER_EXCLUSIONS.items()
                                                     if v != dg.RIGHTS_NOT_ESTABLISHED})
    return stack


class Methods:
    def __init__(self, chunks, records, dense, workdir):
        self.docs = [(c["chunk_id"], c["title"] + " " + c["text"]) for c in chunks]
        self.overlap, self.tfidf, self.dense = Overlap(chunks), TfIdf(chunks), dense
        self.prod = v2.Production(records, workdir)

    def first_stage(self, method, q, variant, depth=DEPTH):
        text = q["query"] if variant == "nl" else q["keyword_query"]
        if method == "KW_R0":
            with staged_evaluation_gate():
                return self.prod.search(bench.CATEGORY, text)
        if method == "KW_OVERLAP":
            return self.overlap.search(text, depth)
        if method == "TFIDF":
            return self.tfidf.search(text, depth)
        if method == "BM25":
            return kb_retrieval.bm25_rank(self.docs, text, depth=depth)
        qv = self.dense.Q[variant][q["query_id"]]
        if method == "DENSE":
            return kb_retrieval.dense_rank(self.dense.ids, self.dense.C, qv, depth=depth)
        if method == "HYBRID":
            return kb_retrieval.rrf(kb_retrieval.bm25_rank(self.docs, text, depth=depth),
                                    kb_retrieval.dense_rank(self.dense.ids, self.dense.C, qv, depth=depth),
                                    depth=depth)
        raise ValueError(method)

    def close(self):
        self.prod.close()


# ---------------------------------------------------------------- second stage
def oracle(cands, rel):
    return [c for c in cands if c in rel] + [c for c in cands if c not in rel]


def bienc_rescore(cands, qv, dense):
    idx = {cid: i for i, cid in enumerate(dense.ids)}
    return sorted(cands, key=lambda c: (-float(dense.C[idx[c]] @ qv), c))


def score_rerank(cands, scores):
    """Order by externally produced pair scores; a candidate without a score is ranked last (never invented)."""
    return sorted(cands, key=lambda c: (0 if c in scores else 1, -float(scores.get(c, 0.0)), c))


# ---------------------------------------------------------------- metrics
def ndcg(ranked, rel, k):
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(ranked[:k], 1) if c in rel)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return dcg / idcg


def final_metrics(ranked, rel):
    top3 = ranked[:3]
    first = next((i for i, c in enumerate(top3, 1) if c in rel), None)
    hits = len(set(top3) & rel)
    return {"precision@3": hits / 3, "recall@3": hits / len(rel), "mrr@3": 1 / first if first else 0.0,
            "ndcg@3": ndcg(ranked, rel, 3), "ndcg@5": ndcg(ranked, rel, 5), "hit@3": 1.0 if hits else 0.0}


def mean_rows(rows):
    return {k: round(statistics.fmean(r[k] for r in rows), 4) for k in rows[0]} if rows else None


def change(base, new):
    up = [q for q in base if new[q] > base[q] + 1e-12]
    down = [q for q in base if new[q] < base[q] - 1e-12]
    return {"improved": len(up), "degraded": len(down), "unchanged": len(base) - len(up) - len(down),
            "improved_ids": up, "degraded_ids": down}


# ---------------------------------------------------------------- keyword diagnosis
def keyword_diagnosis(queries, chunks):
    """Why the production keyword tool returns nothing for natural-language questions: R0's own matching rule
    (every whitespace-split, case-folded term must be a substring of name + str(data) + id) replayed per query
    against each expected chunk, with the reason each term fails."""
    by_id = {c["chunk_id"]: c for c in chunks}
    searchable = {cid: " ".join([c["title"], str({"text": c["text"]}), cid]).casefold() for cid, c in by_id.items()}
    tally = Counter()
    rows = []
    for q in queries:
        for variant, field in (("nl", "query"), ("kw", "keyword_query")):
            terms = [t.strip().casefold() for t in q[field].split() if t.strip()]
            expected = q["relevant_chunk_ids"]
            per_chunk = {}
            for cid in expected:
                failing = []
                for t in terms:
                    if t in searchable[cid]:
                        continue
                    stripped = "".join(WORD.findall(t))
                    reason = ("punctuation_attached" if stripped and stripped != t and stripped in searchable[cid]
                              else "word_absent_from_chunk")
                    failing.append({"term": t, "reason": reason})
                per_chunk[cid] = failing
            any_chunk_matches = any(not f for f in per_chunk.values()) if expected else None
            if variant == "nl" and expected:
                for f in per_chunk.values():
                    tally.update(x["reason"] for x in f)
            rows.append({"query_id": q["query_id"], "variant": variant, "original": q[field],
                         "r0_terms": terms, "normalised_tokens": list(dict.fromkeys(words(q[field]))),
                         "expected": expected, "failing_terms_per_expected_chunk": per_chunk,
                         "an_expected_chunk_satisfies_strict_and": any_chunk_matches})
    nl = [r for r in rows if r["variant"] == "nl" and r["expected"]]
    return {"rule": "R0: all whitespace-split case-folded terms must be substrings of name + str(data) + id",
            "nl_answerable_queries": len(nl),
            "nl_queries_where_an_expected_chunk_satisfies_strict_and": sum(1 for r in nl
                                                                           if r["an_expected_chunk_satisfies_strict_and"]),
            "nl_failing_term_reasons": dict(tally), "rows": rows}


# ---------------------------------------------------------------- label quality
def label_quality(queries, ranked_by_method):
    """Signals that a label may be incomplete or ambiguous (for human review; nothing is relabelled):
    a non-labelled chunk of a labelled document ranked first by >= 3 methods; a query no method finds in its
    top 10; a query with many relevant chunks."""
    out = []
    for q in queries:
        rel = set(q["relevant_chunk_ids"])
        if not rel:
            continue
        docs = {c.split("#")[0] for c in rel}
        firsts = Counter(r[q["query_id"]][0] for r in ranked_by_method.values() if r[q["query_id"]])
        sibling = [c for c, n in firsts.items() if n >= 3 and c not in rel and c.split("#")[0] in docs]
        missed = all(not (set(r[q["query_id"]][:10]) & rel) for r in ranked_by_method.values())
        flags = []
        if sibling:
            flags.append({"kind": "unlabelled_sibling_ranked_first", "chunks": sibling})
        if missed:
            flags.append({"kind": "no_method_finds_any_relevant_in_top10"})
        if len(rel) > 5:
            flags.append({"kind": "large_relevant_set", "n": len(rel)})
        if q["expected_answerability"] == "CONFLICTING_EVIDENCE":
            flags.append({"kind": "conflicting_evidence_query"})
        if flags:
            out.append({"query_id": q["query_id"], "category": q["category"], "flags": flags,
                        "annotation_notes": q["annotation_notes"]})
    return out


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--rerank-scores", type=Path, help="pair scores from a local cross-encoder (rerank_scores.py)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--write-candidates", action="store_true",
                    help="also write results/rerank_candidates.json, the input of rerank_scores.py")
    a = ap.parse_args(argv)

    ds = bench.DATASET
    chunks = [json.loads(l) for l in (ds / "chunks.jsonl").open(encoding="utf-8")]
    gt = json.loads((ds / "ground_truth.json").read_text(encoding="utf-8"))
    freeze = json.loads((ds / "ground_truth_freeze.json").read_text(encoding="utf-8"))
    assert freeze["ground_truth_sha256"] == sha256(ds / "ground_truth.json"), "ground truth changed"
    meta = json.loads((bench.HERE / "embeddings" / "minilm_l6_v2.meta.json").read_text(encoding="utf-8"))
    assert meta["chunks_sha256"] == sha256(ds / "chunks.jsonl"), "embeddings do not match the corpus"
    queries = gt["queries"]
    records = [{"entity_id": c["chunk_id"], "category": bench.CATEGORY, "name": c["title"],
                "data": {"text": c["text"]}} for c in chunks]
    dense = bench.Dense(bench.HERE / "embeddings" / "minilm_l6_v2.npz")
    ce = json.loads(a.rerank_scores.read_text(encoding="utf-8")) if a.rerank_scores else None
    answerable = [q for q in queries if q["relevant_chunk_ids"]]
    unanswerable = [q for q in queries if not q["relevant_chunk_ids"]]

    results, consistency, cand_union = {}, {}, {}
    with tempfile.TemporaryDirectory(prefix="gowell-rag-abl-", ignore_cleanup_errors=True) as tmp:
        m = Methods(chunks, records, dense, Path(tmp))
        try:
            # Consistency: the runtime functions reproduce the frozen benchmark's B / C / D top 10 exactly.
            lexical = v2.Lexical(records, "unicode61 remove_diacritics 2")
            same = {"BM25": 0, "DENSE": 0, "HYBRID": 0}
            for q in queries:
                b = [c for c, _ in lexical.search(bench.CATEGORY, q["query"])]
                d = [c for c, _ in dense.search("nl", q["query_id"])]
                h = [c for c, _ in bench.rrf(lexical.search(bench.CATEGORY, q["query"]), dense.search("nl", q["query_id"]))]
                same["BM25"] += [c for c, _ in m.first_stage("BM25", q, "nl", 10)] == b
                same["DENSE"] += [c for c, _ in m.first_stage("DENSE", q, "nl", 10)] == d
                same["HYBRID"] += [c for c, _ in m.first_stage("HYBRID", q, "nl", 10)][:10] == h
            consistency = {k: f"{v}/{len(queries)} identical top-10 lists" for k, v in same.items()}

            for variant in ("nl", "kw"):
                ranked, lat = {}, {}
                for meth in FIRST_STAGE:
                    ranked[meth], lat[meth] = {}, []
                    for q in queries:
                        times = []
                        for _ in range(REPEATS):
                            t = time.perf_counter()
                            got = m.first_stage(meth, q, variant)
                            times.append((time.perf_counter() - t) * 1000)
                        ranked[meth][q["query_id"]] = list(dict.fromkeys(c for c, _ in got))
                        lat[meth].append(statistics.median(times))
                # HYBRID at depth N fuses the two lists cut at N (N = 10 is the runtime configuration).
                hyb = {n: {} for n in sorted(set(CUTOFFS) | set(RERANK_N))}
                for q in queries:
                    for n in hyb:
                        hyb[n][q["query_id"]] = [c for c, _ in m.first_stage("HYBRID", q, variant, n)]
                cand_union[variant] = {q["query_id"]: {
                    "query": q["query"] if variant == "nl" else q["keyword_query"],
                    "candidates": sorted(set(ranked["BM25"][q["query_id"]][:DEPTH]) | set(ranked["DENSE"][q["query_id"]][:DEPTH])
                                         | set(hyb[DEPTH][q["query_id"]]))} for q in queries}
                block = {}
                for meth in FIRST_STAGE:
                    cand_at = lambda q, n: (hyb[n][q["query_id"]] if meth == "HYBRID" else ranked[meth][q["query_id"]][:n])  # noqa: E731
                    base_list = (lambda q: hyb[10][q["query_id"]]) if meth == "HYBRID" else (lambda q: ranked[meth][q["query_id"]])
                    rows = {q["query_id"]: final_metrics(base_list(q), set(q["relevant_chunk_ids"])) for q in answerable}
                    entry = {
                        "first_stage": mean_rows(list(rows.values())),
                        "candidate_recall": ({f"recall@{n}": None for n in CUTOFFS} if meth == "KW_R0" else
                                             {f"recall@{n}": round(statistics.fmean(
                                                 len(set(cand_at(q, n)) & set(q["relevant_chunk_ids"]))
                                                 / len(q["relevant_chunk_ids"]) for q in answerable), 4)
                                              for n in CUTOFFS}),
                        "empty_rate": round(sum(1 for q in answerable if not base_list(q)) / len(answerable), 4),
                        "unanswerable_any_return": round(sum(1 for q in unanswerable if base_list(q))
                                                         / len(unanswerable), 4),
                        "latency_ms": {"p50": round(statistics.median(lat[meth]), 4),
                                       "p90": round(sorted(lat[meth])[math.ceil(0.9 * len(lat[meth])) - 1], 4),
                                       "p95": round(bench.p95(lat[meth]), 4), "max": round(max(lat[meth]), 4),
                                       "n": len(lat[meth])},
                        "second_stage": {},
                    }
                    if meth == "KW_R0":
                        entry["second_stage"] = "NOT APPLICABLE: the production tool returns its top 3 only"
                    else:
                        base3 = {qid: r["ndcg@3"] for qid, r in rows.items()}
                        for n in RERANK_N:
                            st = {}
                            for name in ("ORACLE", "BIENC_RESCORE", "CROSS_ENCODER"):
                                if name == "CROSS_ENCODER" and ce is None:
                                    st[name] = "NOT RUN: no cross-encoder scores (no local cross-encoder model)"
                                    continue
                                per, ms = {}, []
                                for q in answerable:
                                    rel, cands = set(q["relevant_chunk_ids"]), cand_at(q, n)
                                    t = time.perf_counter()
                                    if name == "ORACLE":
                                        out = oracle(cands, rel)
                                    elif name == "BIENC_RESCORE":
                                        out = bienc_rescore(cands, dense.Q[variant][q["query_id"]], dense)
                                    else:
                                        out = score_rerank(cands, ce.get(variant, {}).get(q["query_id"], {}))
                                    ms.append((time.perf_counter() - t) * 1000)
                                    per[q["query_id"]] = final_metrics(out, rel)
                                st[name] = {**mean_rows(list(per.values())),
                                            "vs_first_stage_ndcg@3": change(base3, {k: v["ndcg@3"] for k, v in per.items()}),
                                            "rerank_latency_ms_p50": round(statistics.median(ms), 4)}
                            entry["second_stage"][f"top{n}"] = st
                    block[meth] = entry
                block["_per_query_first_stage_top5"] = {meth: {q["query_id"]: (hyb[10][q["query_id"]] if meth == "HYBRID"
                                                                               else ranked[meth][q["query_id"]])[:5]
                                                               for q in queries} for meth in FIRST_STAGE}
                if variant == "nl":
                    block["_label_quality"] = label_quality(
                        queries, {k: ({q["query_id"]: hyb[10][q["query_id"]] for q in queries} if k == "HYBRID" else v)
                                  for k, v in ranked.items() if k != "KW_R0"})
                    block["_by_query_category_ndcg@3"] = {
                        cat: {meth: round(statistics.fmean(
                            final_metrics((hyb[10][q["query_id"]] if meth == "HYBRID" else ranked[meth][q["query_id"]]),
                                          set(q["relevant_chunk_ids"]))["ndcg@3"]
                            for q in answerable if q["category"] == cat), 4) for meth in FIRST_STAGE}
                        for cat in sorted({q["category"] for q in answerable})}
                results[variant] = block
        finally:
            m.close()

    report = {
        "report_version": "1.0.0", "execution_date": a.date,
        "evidence_class": "LOCAL_MODEL_EVALUATION (precomputed local bi-encoder vectors) + deterministic lexical "
                          "methods; no API; no download",
        "dataset_version": json.loads((ds / "manifest.json").read_text(encoding="utf-8"))["dataset_version"],
        "chunks_sha256": sha256(ds / "chunks.jsonl"), "ground_truth_sha256": sha256(ds / "ground_truth.json"),
        "n_chunks": len(chunks), "n_queries": len(queries), "n_answerable_or_conflict": len(answerable),
        "n_unanswerable": len(unanswerable),
        "relevance_labels": "binary, author-written, not independently reviewed (no graded relevance)",
        "embedding": {k: meta[k] for k in ("model", "model_licence", "model_onnx_sha256", "dimensions", "pooling",
                                           "similarity", "index", "max_seq_len", "embedded_text")},
        "embedding_precomputed": True,
        "query_encode_latency_ms_not_included": meta.get("query_encode_latency_ms"),
        "cross_encoder": ({"scores_file": str(a.rerank_scores), "sha256": sha256(a.rerank_scores),
                           "meta": ce.get("_meta")} if ce else
                          "NOT RUN: no local cross-encoder model is cached; downloading one needs owner approval"),
        "configuration": {"first_stage_depth": DEPTH, "candidate_cutoffs": list(CUTOFFS), "rerank_n": list(RERANK_N),
                          "rrf_k": kb_retrieval.RRF_K, "runtime_depth": kb_retrieval.DEPTH,
                          "bm25": "FTS5 defaults k1=1.2 b=0.75", "tuning": "none", "latency_repeats": REPEATS},
        "runtime_function_consistency_with_frozen_benchmark": consistency,
        "keyword_diagnosis": keyword_diagnosis(queries, chunks),
        "results": results,
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "runner_sha256": sha256(Path(__file__)),
        "scope": "retrieval only; answer generation, faithfulness and citation correctness are not measured here",
    }
    a.out.mkdir(parents=True, exist_ok=True)
    if a.write_candidates:
        (a.out / "rerank_candidates.json").write_text(json.dumps(cand_union, indent=1) + "\n", encoding="utf-8")
    path = a.out / f"rag_ablation_{a.date}.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(consistency))
    for meth in FIRST_STAGE:
        r = results["nl"][meth]
        print(meth, r["first_stage"], r["candidate_recall"], r["latency_ms"]["p50"])
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
