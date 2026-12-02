"""Offline RAG method evaluation v2 on the synthetic corpus (Phase 4, 2026-11-23).

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
        -m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2 [--out FILE] [--repeats 3]

(run from the repository root; C2 2026-11-26: running the file directly put the script folder first on
sys.path, so R0's ``ai_service`` import failed. Direct execution is now refused with this message.)

Retrieval only. Same corpus, queries, labels, category filter and k for every method.
No model, embedding service, network or new package: standard library, sqlite3 (FTS5) and numpy.

Methods (parameters fixed in advance; nothing is tuned on these queries):
  R0  production medical_knowledge_base tool, unchanged, on a temporary SQLite copy of the corpus
      (every query word must occur as a substring; top 3)
  S1  SQLite FTS5 BM25, unicode61 tokenizer, words OR-ed
  S2  SQLite FTS5 trigram index, BM25, words of >= 3 characters OR-ed (spelling variants)
  V1  sparse vector: TF-IDF over character 3-5-grams within words, cosine similarity.
      NOT a neural embedding: no embedding model is installed (adding one needs approval).
  H1  reciprocal rank fusion of S1 and V1 (k=60)
  H2  reciprocal rank fusion of S1 and S2 (k=60)
  X1  cross-encoder reranking: NOT EXECUTED (no local reranker model; would be a new dependency)

The runner never writes to the repository knowledge base; R0 reads a temporary database built
from corpus_v2.json. Results are never overwritten.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import platform
import random
import re
import sqlite3
import statistics
import sys
import tempfile
import time
import tracemalloc
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CORPUS = HERE / "corpus_v2.json"
QUERIES = HERE / "queries_v2.json"
TOP = 10
KS = (1, 3, 5)
RRF_K = 60
SEED = 20261123
METHODS = ("R0", "S1", "S2", "V1", "H1", "H2")
NOT_EXECUTED = {"X1": "cross-encoder reranking: no local reranker model is installed; adding one is a new dependency"}

WORD = re.compile(r"[0-9a-z]+")


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def words(text: str) -> list[str]:
    return WORD.findall(text.casefold())


def flatten(value) -> str:
    if isinstance(value, dict):
        return " ".join(flatten(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(flatten(v) for v in value)
    return "" if value is None else str(value)


def doc_text(record: dict) -> str:
    """The text S1, S2 and V1 index: name and data values (not field names)."""
    return f"{record['name']} {flatten(record['data'])}"


# ---------------------------------------------------------------- methods
class Lexical:
    """S1 / S2: an in-memory FTS5 index per tokenizer."""

    def __init__(self, records: list[dict], tokenizer: str, min_len: int = 1):
        self.min_len = min_len
        self.db = sqlite3.connect(":memory:")
        self.db.execute(f"CREATE VIRTUAL TABLE d USING fts5(eid UNINDEXED, cat UNINDEXED, body, tokenize='{tokenizer}')")
        self.db.executemany("INSERT INTO d VALUES (?, ?, ?)",
                            [(r["entity_id"], r["category"], doc_text(r)) for r in records])

    def search(self, category: str, query: str) -> list[tuple[str, float]]:
        terms = [w for w in dict.fromkeys(words(query)) if len(w) >= self.min_len]
        if not terms:
            return []
        match = " OR ".join('"' + w.replace('"', '""') + '"' for w in terms)
        rows = self.db.execute("SELECT eid, bm25(d) FROM d WHERE d MATCH ? AND cat = ? ORDER BY bm25(d), eid LIMIT ?",
                               (match, category, TOP)).fetchall()
        return [(eid, -score) for eid, score in rows]


class CharVector:
    """V1: TF-IDF over character 3-5-grams within padded words; cosine similarity."""

    def __init__(self, records: list[dict]):
        self.ids = [r["entity_id"] for r in records]
        self.cats = [r["category"] for r in records]
        grams = [self._grams(doc_text(r)) for r in records]
        df = Counter(g for doc in grams for g in set(doc))
        self.vocab = {g: i for i, g in enumerate(sorted(df))}
        n = len(records)
        self.idf = np.array([math.log((1 + n) / (1 + df[g])) + 1 for g in sorted(df)])
        self.matrix = np.vstack([self._vector(doc) for doc in grams])

    @staticmethod
    def _grams(text: str) -> Counter:
        out = Counter()
        for w in words(text):
            padded = f" {w} "
            for size in (3, 4, 5):
                out.update(padded[i:i + size] for i in range(max(len(padded) - size + 1, 0)))
        return out

    def _vector(self, grams: Counter) -> np.ndarray:
        v = np.zeros(len(self.vocab))
        for g, c in grams.items():
            if g in self.vocab:
                v[self.vocab[g]] = 1 + math.log(c)
        v *= self.idf
        norm = np.linalg.norm(v)
        return v / norm if norm else v

    def search(self, category: str, query: str) -> list[tuple[str, float]]:
        scores = self.matrix @ self._vector(self._grams(query))
        ranked = sorted(((float(s), eid) for s, eid, c in zip(scores, self.ids, self.cats) if c == category and s > 0),
                        key=lambda x: (-x[0], x[1]))
        return [(eid, s) for s, eid in ranked[:TOP]]


def rrf(*lists: list[tuple[str, float]]) -> list[tuple[str, float]]:
    score: dict[str, float] = {}
    for ranked in lists:
        for rank, (eid, _) in enumerate(ranked, start=1):
            score[eid] = score.get(eid, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(score.items(), key=lambda x: (-x[1], x[0]))[:TOP]


class Production:
    """R0: the production tool, unchanged, reading a temporary SQLite database built from the corpus."""

    def __init__(self, records: list[dict], workdir: Path):
        from types import SimpleNamespace

        from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool

        db = workdir / "medical_knowledge.db"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                        "full_json TEXT, last_updated TEXT)")
            con.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                            [(r["entity_id"], r["category"], r["name"], json.dumps(r, ensure_ascii=False))
                             for r in records])
        con.close()
        # "Production" = the keyword production tool this evaluation recorded; pinned since the runtime default
        # became bm25 on 2026-12-02.
        self.tool = create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=workdir),
                                                                       kb_retrieval="keyword"))
        self.loop = asyncio.new_event_loop()

    def search(self, category: str, query: str) -> list[tuple[str, float]]:
        out = self.loop.run_until_complete(self.tool.ainvoke({"category": category, "query": query}))
        return [(r["_entity_id"], 0.0) for r in out.results]

    def close(self) -> None:
        self.loop.close()


# ---------------------------------------------------------------- metrics
def recall_at(returned, rel, k):
    return len(set(returned[:k]) & rel) / len(rel)


def precision_at(returned, rel, k):
    return len(set(returned[:k]) & rel) / k


def rr(returned, rel):
    return next((1.0 / i for i, e in enumerate(returned, 1) if e in rel), 0.0)


def ndcg_at(returned, grades, k):
    dcg = sum((2 ** grades.get(e, 0) - 1) / math.log2(i + 1) for i, e in enumerate(returned[:k], 1))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    return dcg / idcg if idcg else 0.0


def score_case(case: dict, returned: list[str]) -> dict:
    rel = set(case["relevant"])
    row = {"returned": returned, "returned_any": bool(returned)}
    if rel:
        grades = {**{e: 1 for e in case["partial"]}, **{e: 2 for e in rel}}
        for k in KS:
            row[f"recall@{k}"] = recall_at(returned, rel, k)
            row[f"hit@{k}"] = float(bool(set(returned[:k]) & rel))
        row["precision@3"] = precision_at(returned, rel, 3)
        row["precision@3_ceiling"] = min(len(rel), 3) / 3
        row["mrr@10"] = rr(returned, rel)
        row["ndcg@5"] = ndcg_at(returned, grades, 5)
    row["hard_negative_in_top3"] = bool(set(returned[:3]) & set(case["hard_negatives"]))
    return row


def mean(values):
    values = list(values)
    return {"value": round(sum(values) / len(values), 4) if values else None, "n": len(values)}


def bootstrap_diff(a: list[float], b: list[float], reps: int = 10000) -> dict:
    """Paired bootstrap of mean(b - a); 95% percentile interval."""
    rng = random.Random(SEED)
    d = [y - x for x, y in zip(a, b)]
    n = len(d)
    means = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return {"mean_diff": round(sum(d) / n, 4), "ci95": [round(means[int(0.025 * reps)], 4),
                                                       round(means[int(0.975 * reps) - 1], 4)],
            "n": n, "reps": reps, "seed": SEED}


def sign_test(a: list[float], b: list[float]) -> dict:
    """Exact two-sided sign test (McNemar exact) on paired binary outcomes."""
    wins = sum(1 for x, y in zip(a, b) if y > x)
    losses = sum(1 for x, y in zip(a, b) if x > y)
    m = wins + losses
    if m == 0:
        return {"b_wins": 0, "a_wins": 0, "p_two_sided": 1.0}
    tail = sum(math.comb(m, i) for i in range(0, min(wins, losses) + 1)) / 2 ** m
    return {"b_wins": wins, "a_wins": losses, "p_two_sided": round(min(1.0, 2 * tail), 4)}


# ---------------------------------------------------------------- run
def run_once(corpus: dict, queries: dict) -> dict:
    records = corpus["records"]
    built, timings = {}, {}
    tracemalloc.start()
    with tempfile.TemporaryDirectory(prefix="gowell-rag-method-v2-", ignore_cleanup_errors=True) as tmp:
        t0 = time.perf_counter(); built["S1"] = Lexical(records, "unicode61 remove_diacritics 2"); timings["S1"] = time.perf_counter() - t0
        t0 = time.perf_counter(); built["S2"] = Lexical(records, "trigram", min_len=3); timings["S2"] = time.perf_counter() - t0
        t0 = time.perf_counter(); built["V1"] = CharVector(records); timings["V1"] = time.perf_counter() - t0
        t0 = time.perf_counter(); built["R0"] = Production(records, Path(tmp)); timings["R0"] = time.perf_counter() - t0
        _, peak_build = tracemalloc.get_traced_memory()
        rows = {m: [] for m in METHODS}
        latency = {m: [] for m in METHODS}
        for case in queries["cases"]:
            got = {}
            for m in ("R0", "S1", "S2", "V1"):
                t0 = time.perf_counter()
                got[m] = built[m].search(case["category"], case["query"])
                latency[m].append((time.perf_counter() - t0) * 1000)
            for m, parts in (("H1", ("S1", "V1")), ("H2", ("S1", "S2"))):
                t0 = time.perf_counter()
                got[m] = rrf(*(got[p] for p in parts))
                latency[m].append((time.perf_counter() - t0) * 1000 + sum(latency[p][-1] for p in parts))
            for m in METHODS:
                rows[m].append({"case_id": case["case_id"], **score_case(case, [e for e, _ in got[m]])})
        built["R0"].close()
        _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"rows": rows, "latency": latency, "build_seconds": timings,
            "python_heap_peak_mb": round(peak / 2 ** 20, 2), "python_heap_peak_build_mb": round(peak_build / 2 ** 20, 2)}


def summarise(queries: dict, run: dict) -> dict:
    cases = {c["case_id"]: c for c in queries["cases"]}
    answerable = [c["case_id"] for c in queries["cases"] if c["relevant"]]
    negatives = [c["case_id"] for c in queries["cases"] if not c["relevant"]]
    types = sorted({c["type"] for c in queries["cases"]})
    out = {}
    for m in METHODS:
        by = {r["case_id"]: r for r in run["rows"][m]}
        ans = [by[c] for c in answerable]
        s = {f"recall@{k}": mean(r[f"recall@{k}"] for r in ans) for k in KS}
        s.update({f"hit@{k}": mean(r[f"hit@{k}"] for r in ans) for k in KS})
        s["precision@3"] = {**mean(r["precision@3"] for r in ans),
                            "ceiling": round(sum(r["precision@3_ceiling"] for r in ans) / len(ans), 4)}
        s["mrr@10"] = mean(r["mrr@10"] for r in ans)
        s["ndcg@5_graded"] = mean(r["ndcg@5"] for r in ans)
        s["returned_nothing_on_no_answer_cases"] = {
            "numerator": sum(not by[c]["returned_any"] for c in negatives), "denominator": len(negatives)}
        s["hard_negative_in_top3"] = {"numerator": sum(r["hard_negative_in_top3"] for r in by.values()
                                                       if cases[r["case_id"]]["hard_negatives"]),
                                      "denominator": sum(1 for c in cases.values() if c["hard_negatives"])}
        s["recall@3_by_type"] = {t: mean(by[c]["recall@3"] for c in answerable if cases[c]["type"] == t)
                                 for t in types if any(cases[c]["type"] == t for c in answerable)}
        s["recall@3_by_category"] = {cat: mean(by[c]["recall@3"] for c in answerable if cases[c]["category"] == cat)
                                     for cat in sorted({cases[c]["category"] for c in answerable})}
        lat = run["latency"][m]
        s["latency_ms"] = {"median": round(statistics.median(lat), 3),
                           "p95": round(sorted(lat)[int(0.95 * len(lat)) - 1], 3), "n": len(lat)}
        s["failures_recall@3_zero"] = [c for c in answerable if by[c]["recall@3"] == 0]
        out[m] = s
    comparisons = {}
    base = {r["case_id"]: r for r in run["rows"]["R0"]}
    for m in METHODS[1:]:
        by = {r["case_id"]: r for r in run["rows"][m]}
        comparisons[f"{m}_vs_R0"] = {
            "recall@3": bootstrap_diff([base[c]["recall@3"] for c in answerable], [by[c]["recall@3"] for c in answerable]),
            "mrr@10": bootstrap_diff([base[c]["mrr@10"] for c in answerable], [by[c]["mrr@10"] for c in answerable]),
            "hit@3_sign_test": sign_test([base[c]["hit@3"] for c in answerable], [by[c]["hit@3"] for c in answerable])}
    for a_m, b_m in (("S1", "H1"), ("S1", "V1"), ("S1", "H2"), ("V1", "H1")):
        a_by = {r["case_id"]: r for r in run["rows"][a_m]}
        b_by = {r["case_id"]: r for r in run["rows"][b_m]}
        comparisons[f"{b_m}_vs_{a_m}"] = {
            "recall@3": bootstrap_diff([a_by[c]["recall@3"] for c in answerable], [b_by[c]["recall@3"] for c in answerable]),
            "hit@3_sign_test": sign_test([a_by[c]["hit@3"] for c in answerable], [b_by[c]["hit@3"] for c in answerable])}
    return {"answerable_cases": len(answerable), "no_answer_cases": len(negatives), "methods": out,
            "paired_comparisons": comparisons}


def evaluate(repeats: int = 3) -> dict:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))
    assert corpus["synthetic"] is True and queries["synthetic"] is True
    ids = {r["entity_id"] for r in corpus["records"]}
    for c in queries["cases"]:
        missing = set(c["relevant"] + c["partial"] + c["hard_negatives"]) - ids
        assert not missing, f"{c['case_id']}: unknown ids {missing}"
    runs = [run_once(corpus, queries) for _ in range(repeats)]
    strip = lambda run: {m: [{k: v for k, v in r.items()} for r in rows] for m, rows in run["rows"].items()}  # noqa: E731
    identical = all(strip(r) == strip(runs[0]) for r in runs[1:])
    first = runs[0]
    return {
        "evaluation_id": "gowellmy-rag-method-eval", "version": "2.0.0",
        "corpus": {"file": CORPUS.name, "sha256": sha256(CORPUS), "records_sha256": corpus["records_sha256"],
                   "records": corpus["record_count"], "synthetic": True},
        "queries": {"file": QUERIES.name, "sha256": sha256(QUERIES), "cases_sha256": queries["cases_sha256"],
                    "cases": queries["case_count"], "review_status": queries["review_status"]},
        "code_sha256": {p.name: sha256(p) for p in (Path(__file__), ROOT / "ai_service/src/agentic/tools/medical_knowledge_base_tool.py")},
        "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "numpy": np.__version__,
                        "platform": platform.platform()},
        "parameters": {"top": TOP, "k": list(KS), "rrf_k": RRF_K, "v1_char_ngrams": [3, 4, 5], "seed": SEED,
                       "tuning": "none; all parameters fixed before the run"},
        "not_executed": NOT_EXECUTED,
        "repeats": repeats, "repeats_identical_excluding_latency": identical,
        "build_seconds": {k: round(v, 4) for k, v in first["build_seconds"].items()},
        "python_heap_peak_mb": first["python_heap_peak_mb"],
        "summary": summarise(queries, first),
        "rows": first["rows"],
    }


MODULE_COMMAND = "python -m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2"


def refuse_direct_execution(package: str | None) -> None:
    """C2: the documented and the actual invocation must agree; a direct file run is refused clearly."""
    if not package:
        raise SystemExit(f"Run this as a module from the repository root: {MODULE_COMMAND} [--out FILE] [--repeats 3]")


def main() -> int:
    refuse_direct_execution(__package__)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.out is not None and args.out.exists():
        raise SystemExit(f"{args.out} exists; results are never overwritten")
    result = evaluate(args.repeats)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    s = result["summary"]["methods"]
    print(f"corpus {result['corpus']['sha256'][:12]} queries {result['queries']['sha256'][:12]} "
          f"repeats identical: {result['repeats_identical_excluding_latency']}")
    print(f"{'method':6} {'R@1':>6} {'R@3':>6} {'R@5':>6} {'MRR':>6} {'nDCG5':>6} {'P@3':>6} {'abstain':>8} {'HN@3':>6} {'ms':>7}")
    for m, v in s.items():
        ab = v["returned_nothing_on_no_answer_cases"]; hn = v["hard_negative_in_top3"]
        print(f"{m:6} {v['recall@1']['value']:6.3f} {v['recall@3']['value']:6.3f} {v['recall@5']['value']:6.3f} "
              f"{v['mrr@10']['value']:6.3f} {v['ndcg@5_graded']['value']:6.3f} {v['precision@3']['value']:6.3f} "
              f"{ab['numerator']:>3}/{ab['denominator']:<4} {hn['numerator']:>2}/{hn['denominator']:<3} {v['latency_ms']['median']:7.3f}")
    for k, v in result["summary"]["paired_comparisons"].items():
        print(k, "R@3 diff", v["recall@3"]["mean_diff"], v["recall@3"]["ci95"], "sign", v["hit@3_sign_test"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
