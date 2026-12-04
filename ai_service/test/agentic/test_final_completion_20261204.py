# ai_service/test/agentic/test_final_completion_20261204.py
"""Decisions recorded by the final engineering completion sprint (2026-12-04) that need a regression guard."""
from __future__ import annotations

import inspect

from ai_service.src.agentic import model_registry
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.tools import kb_retrieval


def test_travel_planner_has_no_call_time_fallback_by_decision():
    """Travel makes ONE planner attempt; a failure is a recoverable error the user can retry. Fallback is defined
    as a switch inside the OD-4 attempt budget (attempt 3), so there is no attempt to switch on: adding one would
    change travel's retry policy, which is an owner decision, not a symmetry fix."""
    src = inspect.getsource(travel_subgraph)
    assert "planner_agents(" not in src and "mark_fallback(" not in src
    assert "recoverable=True" in src


def test_runtime_retrieval_stays_bm25_without_reranking():
    """The evaluation recommends keeping BM25 at runtime (doc 04): no encoder ships, and no reranker exists."""
    assert kb_retrieval.DEFAULT_STRATEGY == kb_retrieval.BM25
    assert kb_retrieval.dense_encoder() is None
    assert not any("rerank" in name.lower() for name in dir(kb_retrieval))


def test_no_planner_model_is_verified_so_fallback_cannot_activate():
    verified = [r.model_id for r in model_registry.REGISTRY.values()
                if model_registry.verification_status(r, "planner") == "VERIFIED"]
    assert verified == []
