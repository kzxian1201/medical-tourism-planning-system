"""
GoCare - reproduce review findings.

Does not modify any source file. (Importing the app triggers its own logger,
which writes a log file under log/ as it normally does.)

Run from the repo root, inside your normal Python environment:
    python reproduce_findings.py

Each check prints CONFIRMED (the issue exists), NOT REPRODUCED (it does not),
or SKIPPED (could not run). Output is meant to be pasted into a review/ADR as
evidence.
"""
from __future__ import annotations

import ast
import os
import re
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("GOOGLE_API_KEY", "dummy-for-import-only")

results: list[tuple[str, str, str]] = []


def record(cid: str, status: str, detail: str) -> None:
    results.append((cid, status, detail))
    print(f"[{status:<14}] {cid}: {detail}")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# C1 ---------------------------------------------------------------------
def c1_backend_import() -> None:
    try:
        import ai_service.main  # noqa: F401
        record("C1 backend import", "NOT REPRODUCED", "ai_service.main imports cleanly")
    except Exception as e:  # noqa: BLE001
        record("C1 backend import", "CONFIRMED", f"{type(e).__name__}: {e}")


# C2 ---------------------------------------------------------------------
def c2_state_fields() -> None:
    src = read("ai_service/src/agentic/graph/state.py")
    tree = ast.parse(src)
    fields: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "AgentState":
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fields.add(item.target.id)
    used = {"status", "error_message", "current_stage", "budget_summary"}
    missing = sorted(used - fields)
    graph_src = read("ai_service/src/agentic/graph/graph.py")
    really_used = [k for k in missing if f'"{k}"' in graph_src or f"'{k}'" in graph_src]
    if really_used:
        record("C2 AgentState vs graph", "CONFIRMED",
               f"graph.py reads/writes {really_used} but AgentState does not declare them")
    else:
        record("C2 AgentState vs graph", "NOT REPRODUCED", "all control fields declared")


# C3 ---------------------------------------------------------------------
def c3_undeclared_keys_dropped() -> None:
    try:
        from typing import TypedDict
        from langgraph.graph import StateGraph, START, END

        class S(TypedDict, total=False):
            x: int

        g = StateGraph(S)
        g.add_node("n", lambda s: {"status": "blocked", "error_message": "boom"})
        g.add_edge(START, "n")
        g.add_edge("n", END)
        out = g.compile().invoke({"x": 1})
        if "status" not in out:
            record("C3 undeclared keys", "CONFIRMED",
                   f"node wrote status/error_message, final state = {out} (silently dropped)")
        else:
            record("C3 undeclared keys", "NOT REPRODUCED", str(out))
    except Exception as e:  # noqa: BLE001
        record("C3 undeclared keys", "SKIPPED", f"{type(e).__name__}: {e}")


# C4 ---------------------------------------------------------------------
def c4_input_guard_route() -> None:
    src = read("ai_service/src/agentic/graph/graph.py")
    m = re.search(r"def route_after_input_guard.*?(?=\ndef )", src, re.S)
    returns = set(re.findall(r'return\s+"([a-z_]+)"', m.group(0))) if m else set()
    m2 = re.search(r'add_conditional_edges\(\s*"input_guard".*?\{(.*?)\}', src, re.S)
    mapping = set(re.findall(r'"([a-z_]+)"\s*:', m2.group(1))) if m2 else set()
    missing = returns - mapping
    if missing:
        record("C4 input_guard routing", "CONFIRMED",
               f"router can return {sorted(missing)} but path map only has {sorted(mapping)} -> KeyError at runtime")
    else:
        record("C4 input_guard routing", "NOT REPRODUCED", f"returns {returns} all mapped")


# C5 / C6 ----------------------------------------------------------------
def c5_c6_profile() -> None:
    try:
        from ai_service.src.agentic.models import UserProfile
    except Exception as e:  # noqa: BLE001
        record("C5 profile dropped", "SKIPPED", f"cannot import UserProfile: {e}")
        return
    fp = {"originCity": "Sydney", "estimatedBudget": "3000",
          "origin_city": "Sydney", "estimated_budget_usd": "3000"}
    p = UserProfile(user_id="u", session_id="s", **fp)  # what main.py does
    if p.current_trip is None:
        record("C5 profile dropped", "CONFIRMED",
               "UserProfile(**frontend_profile) -> current_trip=None (trip fields discarded)")
    else:
        record("C5 profile dropped", "NOT REPRODUCED", str(p.current_trip))

    if hasattr(UserProfile, "from_legacy"):
        d = UserProfile.from_legacy({"user_id": "u", "session_id": "s", **fp}).model_dump()
        trip = d.get("current_trip") or {}
        breaker_reads = trip.get("estimated_budget_usd", "0")
        sub = read("ai_service/src/agentic/graph/subgraphs/medical_subgraph.py")
        if "estimated_budget_usd" in sub and breaker_reads in ("0", 0, None):
            record("C6 budget breaker key", "CONFIRMED",
                   f"model stores estimated_budget={trip.get('estimated_budget')!r}; "
                   "medical_subgraph reads estimated_budget_usd -> 0")
        else:
            record("C6 budget breaker key", "NOT REPRODUCED", f"breaker reads {breaker_reads!r}")


# C7 ---------------------------------------------------------------------
def c7_frontend_profile_not_sent() -> None:
    page = read("frontend/pages/plan/index.tsx")
    hook = read("frontend/hooks/useMedicalAgent.ts")
    sends_only_session = re.search(r"sendMessage\([^)]*\{\s*sessionId:[^}]*\}", page) is not None
    hook_reads_profile = "currentSessionState?.profileData" in hook
    if sends_only_session and hook_reads_profile:
        record("C7 frontend profile", "CONFIRMED",
               "plan page passes only {sessionId}; hook reads profileData -> user_profile = {}")
    else:
        record("C7 frontend profile", "NOT REPRODUCED", "profile appears to be passed")


# C8 ---------------------------------------------------------------------
def c8_backend_auth() -> None:
    src = read("ai_service/main.py")
    hits = [k for k in ("verify_id_token", "firebase_admin", "Authorization", "Depends(") if k in src]
    if not hits:
        record("C8 backend auth", "CONFIRMED", "no token verification / auth dependency in main.py")
    else:
        record("C8 backend auth", "NOT REPRODUCED", f"found {hits}")
    fe = read("frontend/hooks/useMedicalAgent.ts")
    if "'default-session'" in fe:
        record("C8b shared default thread", "CONFIRMED", "frontend falls back to session_id='default-session'")


# C9 ---------------------------------------------------------------------
def c9_memory_fallback() -> None:
    src = read("ai_service/src/agentic/graph/server.py")
    if re.search(r"except Exception.*?MemorySaver\(\)", src, re.S):
        record("C9 checkpointer fallback", "CONFIRMED",
               "Postgres init failure falls back to in-process MemorySaver")
    else:
        record("C9 checkpointer fallback", "NOT REPRODUCED", "")


# C10 --------------------------------------------------------------------
def c10_companions() -> None:
    prompt = read("ai_service/src/agentic/prompt/travel_arrangement_prompt.txt")
    profile = read("ai_service/src/agentic/models/profile.py")
    budget = read("ai_service/src/agentic/tools/calculate_budget_tool.py")
    prompt_field = "current_trip.companions" in prompt
    model_has = re.search(r"^\s+companions\s*:", profile, re.M) is not None
    budget_uses = any(k in budget for k in ("num_guests", "companions", "adults"))
    if prompt_field and not model_has:
        record("C10 companions", "CONFIRMED",
               "prompt reads current_trip.companions but TripContext has num_guests (field does not exist); "
               f"budget tool uses guest count: {budget_uses}")
    else:
        record("C10 companions", "NOT REPRODUCED", "")


# C11 --------------------------------------------------------------------
def c11_verifier_fail_open() -> None:
    p = read("ai_service/src/agentic/prompt/verification_prompt.txt")
    if "MUST PASS this check automatically" in p or "ASSUME location matches and PASS" in p:
        record("C11 verifier fail-open", "CONFIRMED", "verification prompt instructs PASS when data is missing")


if __name__ == "__main__":
    print(f"Repo: {ROOT}\nPython: {sys.version.split()[0]}\n")
    for fn in (c1_backend_import, c2_state_fields, c3_undeclared_keys_dropped, c4_input_guard_route,
               c5_c6_profile, c7_frontend_profile_not_sent, c8_backend_auth, c9_memory_fallback,
               c10_companions, c11_verifier_fail_open):
        try:
            fn()
        except Exception:  # noqa: BLE001
            record(fn.__name__, "SKIPPED", traceback.format_exc(limit=1).strip().splitlines()[-1])
    confirmed = sum(1 for _, s, _ in results if s == "CONFIRMED")
    print(f"\n{confirmed} confirmed / {len(results)} checks")
