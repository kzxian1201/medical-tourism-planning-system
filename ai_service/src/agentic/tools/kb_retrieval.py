# ai_service/src/agentic/tools/kb_retrieval.py
"""Ranked retrieval strategies for the medical knowledge base (engineering completion, 2026-12-01).

Owner decision 2026-12-02 (controlled execution): the runtime default is BM25 (DEFAULT_STRATEGY below, the
single source of truth). The strict keyword match in medical_knowledge_base_tool.py stays available as an explicit
override and as the rollback. One setting:

    GOWELL_KB_RETRIEVAL = bm25 (default) | keyword | dense | hybrid

  keyword  unchanged production behaviour (all query terms must occur; implemented in the tool).
  bm25     SQLite FTS5 bm25() (k1 = 1.2, b = 0.75), unicode61 remove_diacritics 2 tokenizer, query words
           [0-9a-z]+ OR-ed: the benchmark's B_BM25 configuration.
  dense    cosine similarity of L2-normalised vectors (the benchmark's C_DENSE) - only with a registered
           encoder; the project runtime ships none (no embedding dependency in the main environment).
  hybrid   Reciprocal Rank Fusion (k = 60) of the bm25 and dense lists: the benchmark's D_HYBRID.

When dense or hybrid is selected but no encoder is registered, the tool uses bm25 and reports that in
its output (``retrieval_strategy`` / ``retrieval_note``): never silently, never by guessing.

Every function here is deterministic (ties broken by id) and returns only ids of the documents passed in:
no document is created, rewritten or scored by a model.
"""
from __future__ import annotations

import os
import re
import sqlite3
from typing import Dict, List, Optional, Protocol, Sequence, Tuple

STRATEGY_ENV = "GOWELL_KB_RETRIEVAL"
KEYWORD, BM25, DENSE, HYBRID = "keyword", "bm25", "dense", "hybrid"
STRATEGIES = (KEYWORD, BM25, DENSE, HYBRID)
# Runtime default (owner decision 2026-12-02). Rollback: GOWELL_KB_RETRIEVAL=keyword, or set this to KEYWORD.
DEFAULT_STRATEGY = BM25
RRF_K = 60
DEPTH = 10
FTS_TOKENIZER = "unicode61 remove_diacritics 2"
WORD = re.compile(r"[0-9a-z]+")

Ranking = List[Tuple[str, float]]


def strategy_from_env(environ: Optional[Dict[str, str]] = None) -> str:
    """The configured strategy; unset means DEFAULT_STRATEGY. An unknown value also means DEFAULT_STRATEGY and is
    logged as a configuration warning (never a silent change of method)."""
    raw = (environ if environ is not None else os.environ).get(STRATEGY_ENV, "")
    value = raw.strip().lower()
    if value in STRATEGIES:
        return value
    if value:
        import logging
        logging.warning("%s=%r is not one of %s; using the default %s", STRATEGY_ENV, raw, STRATEGIES, DEFAULT_STRATEGY)
    return DEFAULT_STRATEGY


def query_words(text: str) -> List[str]:
    """Distinct query words in order ([0-9a-z]+ after case folding), as the benchmark's BM25 uses them."""
    return list(dict.fromkeys(WORD.findall(str(text or "").casefold())))


def flatten(value) -> str:
    """Values only (not field names), depth-first, as the benchmark's doc_text."""
    if isinstance(value, dict):
        return " ".join(flatten(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(flatten(v) for v in value)
    return "" if value is None else str(value)


def bm25_rank(docs: Sequence[Tuple[str, str]], query: str, depth: int = DEPTH) -> Ranking:
    """FTS5 bm25 over (id, text) pairs; higher score = better. Only documents sharing a query word return."""
    terms = query_words(query)
    if not terms or not docs:
        return []
    db = sqlite3.connect(":memory:")
    try:
        db.execute(f"CREATE VIRTUAL TABLE d USING fts5(eid UNINDEXED, body, tokenize='{FTS_TOKENIZER}')")
        db.executemany("INSERT INTO d VALUES (?, ?)", [(str(i), str(t)) for i, t in docs])
        match = " OR ".join('"' + w.replace('"', '""') + '"' for w in terms)
        rows = db.execute("SELECT eid, bm25(d) FROM d WHERE d MATCH ? ORDER BY bm25(d), eid LIMIT ?",
                          (match, depth)).fetchall()
    finally:
        db.close()
    return [(eid, -score) for eid, score in rows]


def dense_rank(ids: Sequence[str], matrix, query_vector, depth: int = DEPTH) -> Ranking:
    """Exact cosine ranking of unit vectors (dot product); ties by id."""
    scores = matrix @ query_vector
    order = sorted(range(len(ids)), key=lambda i: (-float(scores[i]), ids[i]))
    return [(ids[i], float(scores[i])) for i in order[:depth]]


def rrf(*rankings: Ranking, k: int = RRF_K, depth: int = DEPTH) -> Ranking:
    """Reciprocal Rank Fusion; ties by id."""
    score: Dict[str, float] = {}
    for ranked in rankings:
        for rank, (cid, _) in enumerate(ranked, start=1):
            score[cid] = score.get(cid, 0.0) + 1.0 / (k + rank)
    return sorted(score.items(), key=lambda x: (-x[1], x[0]))[:depth]


class DenseEncoder(Protocol):
    """Encodes texts to L2-normalised vectors (numpy array, one row per text)."""

    def encode(self, texts: Sequence[str]): ...


_ENCODER: Optional[DenseEncoder] = None


def register_dense_encoder(encoder: Optional[DenseEncoder]) -> None:
    """Register (or clear, with None) the encoder dense/hybrid use. The runtime registers none."""
    global _ENCODER
    _ENCODER = encoder


def dense_encoder() -> Optional[DenseEncoder]:
    return _ENCODER


# ---------------------------------------------------------------- opt-in retrieval tracing (2026-12-01)
# GOWELL_KB_TRACE = off (default) | fingerprint | terms
#   fingerprint  one structured log record per lookup: categories, configured and effective strategy, number of
#                normalised query terms, a SHA-256 fingerprint of them, result ids, counts, status, latency.
#                No query text. The fingerprint is pseudonymous, not anonymous: short queries can be guessed.
#   terms        as fingerprint, plus the normalised query terms. For authorised evaluation runs only.
# Raw user input is never recorded by this trace.
TRACE_ENV = "GOWELL_KB_TRACE"
TRACE_OFF, TRACE_FINGERPRINT, TRACE_TERMS = "off", "fingerprint", "terms"
TRACE_MODES = (TRACE_OFF, TRACE_FINGERPRINT, TRACE_TERMS)
TRACE_EVENT = "kb_retrieval_trace"
_TRACE_SINKS: List = []


def trace_mode_from(value: Optional[str]) -> str:
    v = str(value or "").strip().lower()
    return v if v in TRACE_MODES else TRACE_OFF


def trace_mode_from_env(environ: Optional[Dict[str, str]] = None) -> str:
    return trace_mode_from((environ if environ is not None else os.environ).get(TRACE_ENV))


def add_trace_sink(sink) -> None:
    """Register a callable receiving each trace record (dict). Used by tests and evaluation harnesses."""
    _TRACE_SINKS.append(sink)


def remove_trace_sink(sink) -> None:
    if sink in _TRACE_SINKS:
        _TRACE_SINKS.remove(sink)


def emit_trace(mode: str, *, requested_category, configured_strategy: str, query_terms: Sequence[str], output,
               latency_ms: float) -> Optional[dict]:
    if mode not in (TRACE_FINGERPRINT, TRACE_TERMS):
        return None
    import hashlib
    import json
    import logging

    normalised = " ".join(str(t) for t in query_terms)
    record = {
        "event": TRACE_EVENT,
        "requested_category": str(requested_category),
        "category": getattr(output, "category", None),
        "unknown_category": bool(getattr(output, "available_categories", None)),
        "configured_strategy": configured_strategy,
        "effective_strategy": getattr(output, "retrieval_strategy", None),
        "strategy_note": getattr(output, "retrieval_note", None),
        "n_query_terms": len(query_terms),
        "query_fingerprint": hashlib.sha256(normalised.encode("utf-8")).hexdigest()[:16],
        "status": getattr(getattr(output, "status", None), "value", None),
        "n_results": len(getattr(output, "results", []) or []),
        "total_matches": getattr(output, "total_matches", None),
        "result_ids": [r.get("_entity_id") for r in (getattr(output, "results", []) or []) if isinstance(r, dict)],
        "latency_ms": round(float(latency_ms), 3),
    }
    if mode == TRACE_TERMS:
        record["query_terms"] = list(query_terms)
    logging.getLogger("gowell.kb_trace").info(json.dumps(record, ensure_ascii=False))
    for sink in list(_TRACE_SINKS):
        sink(record)
    return record


def rank(strategy: str, docs: Sequence[Tuple[str, str]], query: str, depth: int = DEPTH,
         encoder: Optional[DenseEncoder] = None) -> Tuple[Ranking, str, Optional[str]]:
    """Rank docs with a ranked strategy. Returns (ranking, effective strategy, note or None).

    keyword is not handled here (the tool keeps its own unchanged implementation).
    """
    if strategy not in (BM25, DENSE, HYBRID):
        raise ValueError(f"not a ranked strategy: {strategy!r}")
    enc = encoder if encoder is not None else _ENCODER
    lexical = bm25_rank(docs, query, depth)
    if strategy == BM25:
        return lexical, BM25, None
    if enc is None:
        return lexical, BM25, f"{strategy} requested but no dense encoder is available; bm25 used instead"
    ids = [str(i) for i, _ in docs]
    vectors = enc.encode([t for _, t in docs] + [str(query)])
    semantic = dense_rank(ids, vectors[:-1], vectors[-1], depth)
    if strategy == DENSE:
        return semantic, DENSE, None
    return rrf(lexical, semantic, depth=depth), HYBRID, None
