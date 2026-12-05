"""Bounded live Agent Evaluation v1: harness library (PREPARED; no live run made).

REAL GEMINI API CALLS: NOT AUTHORISED as of 2026-11-25. The runner
(ai_service/test/agentic/test_live_bounded_v1_harness.py) runs a live pass only
when GOWELL_LIVE_EVAL=1 AND a valid owner authorisation file is given; otherwise
it runs the offline passes only (scripted agents or fake models, stubbed tools).

This is Agent Evaluation. It is separate from RAG Method Evaluation (Q7) and its
results are never merged with it.

Hardening (owner-approved 2026-11-25): D-4 department attribution, D-5 cost
guard settings, D-7 safe authorisation validation, D-8 scenario statuses and
coverage, D-9 per-scenario cost.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

HERE = Path(__file__).resolve().parent
SCENARIOS_FILE = HERE / "scenarios_v1.json"
MAX_TOTAL_CALLS = 150
MAX_SCENARIO_CALLS = 25
LIVE_FLAG_ENV = "GOWELL_LIVE_EVAL"
AUTH_FILE_ENV = "GOWELL_LIVE_EVAL_AUTH"
# Names only; values are never handled here. Live runs use the dedicated testing
# credential only (credentials.py); there is no fallback to the production key.
REQUIRED_SECRET_ENV = ("GOWELL_TEST_GOOGLE_API_KEY",)
# D-6: the Windows venv interpreter is python.exe; Windows Python can't find ".venv/Scripts/python".
VENV_PYTHON = ".venv/Scripts/python.exe"
LIVE_TEST = "ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass"


class AuthorisationError(ValueError):
    """The live run is not authorised (missing, malformed, invalid, expired or over the bounds)."""


def scenarios_sha256(path: Path = SCENARIOS_FILE) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_scenarios(path: Path = SCENARIOS_FILE) -> Dict[str, Any]:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = [s["id"] for s in spec["scenarios"]]
    if ids != [f"L{n:02d}" for n in range(1, 11)]:
        raise ValueError(f"unexpected scenario ids: {ids}")
    return spec


def planned_runs(spec: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Every planned live run, in order: L01 x3 and the others x1 (12 in v1)."""
    repeats = spec["fixed_run_settings"]["repeats"]
    return [{"scenario": sc["id"], "repeat": r + 1}
            for sc in spec["scenarios"] for r in range(repeats.get(sc["id"], repeats["default"]))]


# ---------------------------------------------------------------------------
# D-7: authorisation (validation only; this code never writes such a file)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Authorisation:
    authorised_by: str
    authorised_on: str
    expires_on: str
    planner_model: str
    verifier_model: str
    max_total_calls: int
    max_scenario_calls: int
    max_cost: float
    pricing: Dict[str, Dict[str, float]] = field(default_factory=dict)
    output_limit_includes_thinking: bool = False
    scenario_set_sha256: str = ""


def _int_in(raw: Mapping[str, Any], key: str, low: int, high: int) -> int:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise AuthorisationError(f"field '{key}' must be an integer from {low} to {high}")
    return value


def _text(raw: Mapping[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise AuthorisationError(f"field '{key}' must be a non-empty string")
    return value.strip()


def _iso(raw: Mapping[str, Any], key: str) -> date:
    try:
        return date.fromisoformat(_text(raw, key))
    except ValueError:
        raise AuthorisationError(f"field '{key}' must be a YYYY-MM-DD date") from None


def _rate(value: Any) -> bool:
    """A finite number strictly greater than 0 (C6: a zero price would make the cost cap ineffective)."""
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value > 0


def validate_authorisation(raw: Any, *, today: date, scenario_sha256: str) -> Authorisation:
    """Validate an authorisation's content. Errors name fields, never values."""
    if not isinstance(raw, dict):
        raise AuthorisationError("the authorisation must be a JSON object")
    if raw.get("decision") != "LIVE_RUN_AUTHORISED":
        raise AuthorisationError("field 'decision' does not authorise a live run")
    authorised_by = _text(raw, "authorised_by")
    authorised_on, expires_on = _iso(raw, "authorised_on"), _iso(raw, "expires_on")
    if not authorised_on <= today <= expires_on:
        raise AuthorisationError("the authorisation is not valid today (authorised_on <= today <= expires_on)")
    planner, verifier = _text(raw, "planner_model"), _text(raw, "verifier_model")
    total = _int_in(raw, "max_total_calls", 0, MAX_TOTAL_CALLS)
    per_scenario = _int_in(raw, "max_scenario_calls", 0, MAX_SCENARIO_CALLS)
    max_cost = raw.get("max_cost")
    if not _rate(max_cost) or max_cost <= 0:
        raise AuthorisationError("field 'max_cost' must be a positive number")
    pricing = raw.get("pricing")
    if not isinstance(pricing, dict):
        raise AuthorisationError("field 'pricing' must be an object keyed by model id")
    for model in {planner, verifier}:
        price = pricing.get(model)
        if not isinstance(price, dict) or not _rate(price.get("input_per_1m")) or not _rate(price.get("output_per_1m")):
            raise AuthorisationError("field 'pricing' needs input_per_1m and output_per_1m for every pinned model")
    if raw.get("output_limit_includes_thinking") is not True:
        raise AuthorisationError("field 'output_limit_includes_thinking' must be true (owner-confirmed), "
                                 "otherwise the output cost can't be bounded")
    if raw.get("scenario_set_sha256") != scenario_sha256:
        raise AuthorisationError("field 'scenario_set_sha256' does not match the scenario file")
    return Authorisation(authorised_by=authorised_by, authorised_on=authorised_on.isoformat(),
                         expires_on=expires_on.isoformat(), planner_model=planner, verifier_model=verifier,
                         max_total_calls=total, max_scenario_calls=per_scenario, max_cost=float(max_cost),
                         pricing={m: {"input_per_1m": float(pricing[m]["input_per_1m"]),
                                      "output_per_1m": float(pricing[m]["output_per_1m"])} for m in {planner, verifier}},
                         output_limit_includes_thinking=True, scenario_set_sha256=scenario_sha256)


def load_authorisation(path: Optional[Path], today: Optional[date] = None,
                       scenario_sha256: Optional[str] = None) -> Authorisation:
    """Read and validate the owner's authorisation file. Every problem is an AuthorisationError."""
    if path is None or not str(path).strip() or not Path(path).is_file():
        raise AuthorisationError("no owner authorisation file: real model calls are not authorised")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise AuthorisationError("the authorisation file is unreadable or not valid JSON") from None
    return validate_authorisation(raw, today=today or date.today(),
                                  scenario_sha256=scenario_sha256 or scenarios_sha256())


# 2026-12-05: the harness is one scripted client that runs scenarios back to back, faster than the per-user demo
# limits (3 sessions and 10 planner runs a minute, ai_service/src/rate_limit.py). It raises those two rates for its
# own process; the per-IP, auth-failure, body-size and one-active-run limits stay at their defaults. Model-call and
# cost caps are unchanged and still bound the run.
EVALUATION_RATE_LIMITS = {"GOWELL_RATE_SESSIONS": "60/60", "GOWELL_RATE_CHAT": "300/60"}


def live_environment(auth: Authorisation) -> Dict[str, str]:
    """Settings a live run uses. No credential is set here: the live pass resolves
    GOWELL_TEST_GOOGLE_API_KEY first (credentials.apply_to_process) and refuses without it."""
    return {
        "GOCARE_DEMO_MODE": "0",
        "PLANNER_MODEL": auth.planner_model,
        "VERIFIER_MODEL": auth.verifier_model,
        "CURATOR_MODEL": auth.verifier_model,       # not reachable from the graph; pinned anyway
        "GOWELL_PIN_MODELS": "1",                    # no fallback model is ever built
        "GOWELL_MODEL_CALL_CAP": str(auth.max_total_calls),
        "GOWELL_MAX_COST": repr(auth.max_cost),      # D-5: pre-dispatch money guard
        "GOWELL_PRICING_JSON": json.dumps(auth.pricing, sort_keys=True),
        "GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING": "1",
        "ENABLE_MODEL_SUMMARIZATION": "0",           # D-1: now really off (no summariser in the agents)
        "GOCARE_RUN_REPORTS": "1",
        "POSTGRES_URI": "",
        # 2026-12-05: a live pass is the explicit cloud-evaluation lane (model_registry.admission). Only this
        # owner-authorised runner sets it; it lets a REJECTED or unqualified model be re-evaluated, never served.
        "GOWELL_CLOUD_EVAL": "1",
        **EVALUATION_RATE_LIMITS,
    }


def live_command(auth_file: str = "<owner authorisation file>", out_dir: str = "<evidence dir>",
                 log: str = "<ram gate log>") -> str:
    """D-6: the exact future live-run command (never run by this code)."""
    # GOWELL_ISOLATED_TEST_ENV=1 (WS-10): the process never loads the full .env, so the
    # production credential is never parsed; only the testing credential line is taken.
    return (f"GOWELL_ISOLATED_TEST_ENV=1 GOWELL_LIVE_EVAL=1 GOWELL_LIVE_EVAL_AUTH={auth_file} GOWELL_LIVE_EVAL_OUT={out_dir} "
            f"python scripts/ram_gated_run.py --log {log} -- {VENV_PYTHON} -m pytest -q -p no:cacheprovider "
            f"-o addopts= {LIVE_TEST}")


# ---------------------------------------------------------------------------
# D-9: tokens and cost per scenario, department and model
# ---------------------------------------------------------------------------

def _department(row: Mapping[str, Any]) -> str:
    head = (row.get("path") or "").split("/")[0]
    return head if head.endswith("_dept") else "unattributed"


def cost_summary(model_calls: List[Mapping[str, Any]], pricing: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    """Tokens and cost by (department, model). Rows are de-duplicated by run_id. A model
    without an owner-confirmed price, or a call without reported usage, makes that cost
    UNKNOWN (None) and the total UNKNOWN; never 0."""
    seen, rows = set(), []
    for call in model_calls:
        key = call.get("run_id")
        if key is not None:
            if key in seen:
                continue
            seen.add(key)
        rows.append(call)
    groups: Dict[str, Dict[str, Any]] = {}
    for call in rows:
        model = call.get("name") or "unknown"
        g = groups.setdefault(f"{_department(call)}|{model}", {
            "department": _department(call), "model": model, "calls": 0, "input_tokens": 0, "output_tokens": 0,
            "calls_without_usage": 0})
        g["calls"] += 1
        g["input_tokens"] += int(call.get("input_tokens") or 0)
        g["output_tokens"] += int(call.get("output_tokens") or 0)
        if call.get("usage_reported") is False or (not call.get("input_tokens") and not call.get("output_tokens")):
            g["calls_without_usage"] += 1
    total: Optional[float] = 0.0
    unknown = []
    for g in groups.values():
        price = pricing.get(g["model"])
        # C6: a zero, negative or non-numeric price is not a price; the cost stays UNKNOWN, never 0.
        if (not isinstance(price, dict) or not _rate(price.get("input_per_1m"))
                or not _rate(price.get("output_per_1m")) or g["calls_without_usage"]):
            g["cost"] = None
            unknown.append(f"{g['department']}/{g['model']}")
            total = None
        else:
            g["cost"] = (g["input_tokens"] * float(price["input_per_1m"])
                         + g["output_tokens"] * float(price["output_per_1m"])) / 1_000_000
            if total is not None:
                total += g["cost"]
    if not rows:
        status, total = "no model calls", None
    elif total is None:
        status = "UNKNOWN: no owner-confirmed price or no reported usage for " + ", ".join(sorted(unknown))
    else:
        status = "computed from owner-confirmed prices"
    return {"groups": sorted(groups.values(), key=lambda g: (g["department"], g["model"])),
            "calls": len(rows), "input_tokens": sum(g["input_tokens"] for g in groups.values()),
            "output_tokens": sum(g["output_tokens"] for g in groups.values()),
            "total_cost": total, "cost_status": status}


def reconcile(per_scenario: List[Mapping[str, Any]], overall: Mapping[str, Any]) -> Dict[str, Any]:
    """The scenario totals must add up to the overall totals (no call missing or counted twice)."""
    sums = {k: sum(s[k] for s in per_scenario) for k in ("calls", "input_tokens", "output_tokens")}
    ok = all(sums[k] == overall[k] for k in sums)
    return {"scenario_sums": sums, "overall": {k: overall[k] for k in sums}, "consistent": ok}


# ---------------------------------------------------------------------------
# D-4 / D-8: checks, scenario statuses and coverage
# ---------------------------------------------------------------------------

PASS, FAIL, UNCERTAIN, LIVE_ONLY = "PASS", "FAIL", "UNCERTAIN", "LIVE_ONLY"
NOT_RUN = "NOT_RUN"
BLOCKED_BY_GLOBAL_CAP, BLOCKED_BY_SCENARIO_CAP, BLOCKED_BY_COST_GUARD = (
    "BLOCKED_BY_GLOBAL_CAP", "BLOCKED_BY_SCENARIO_CAP", "BLOCKED_BY_COST_GUARD")
BLOCKED = (BLOCKED_BY_GLOBAL_CAP, BLOCKED_BY_SCENARIO_CAP, BLOCKED_BY_COST_GUARD)
REFUSAL_STATUS = {"global_cap": BLOCKED_BY_GLOBAL_CAP, "scenario_cap": BLOCKED_BY_SCENARIO_CAP,
                  "cost_guard": BLOCKED_BY_COST_GUARD}


def _trace(step: Mapping[str, Any]) -> Mapping[str, Any]:
    return ((step.get("run") or {}).get("decisions")) or {}


def _codes(steps: List[Mapping[str, Any]]) -> List[Optional[str]]:
    return [(_trace(s).get("workflow") or {}).get("last_error_code") for s in steps]


@dataclass(frozen=True)
class CallCounts:
    """Model (live) or scripted-agent (dry) calls by department; attribution_complete is
    False when any live call could not be attributed to a department."""
    total: int
    medical: int
    travel_planner: int
    travel_verifier: int
    logistics: int
    attribution_complete: bool


def live_counts(model_rows: List[Mapping[str, Any]]) -> CallCounts:
    def n(pred):
        return sum(1 for r in model_rows if pred(r.get("path") or ""))
    return CallCounts(
        total=len(model_rows),
        medical=n(lambda p: p.startswith("medical_dept/")),
        travel_planner=n(lambda p: p.startswith("travel_dept/planner")),
        travel_verifier=n(lambda p: p.startswith("travel_dept/verifier")),
        logistics=n(lambda p: p.startswith("logistics_dept/")),
        attribution_complete=all(_department(r) != "unattributed" for r in model_rows))


def dry_counts(invocations: Mapping[str, int]) -> CallCounts:
    return CallCounts(total=sum(invocations.values()), medical=invocations.get("medical", 0),
                      travel_planner=invocations.get("travel", 0), travel_verifier=invocations.get("verifier:travel", 0),
                      logistics=invocations.get("logistics", 0), attribution_complete=True)


def evaluate(scenario: Mapping[str, Any], steps: List[Mapping[str, Any]], *, live: bool,
             counts: CallCounts) -> List[Dict[str, Any]]:
    """One result per expect_process assertion. A check whose precondition was not
    observed is UNCERTAIN, never PASS (D-4). Model-content checks are LIVE_ONLY in a dry pass."""
    out: List[Dict[str, Any]] = []
    exp = scenario.get("expect_process") or {}
    traces = [_trace(s) for s in steps]
    first_event = steps[0]["event"] if steps else {}
    codes = _codes(steps)

    def add(name, ok, detail=""):
        out.append({"assertion": name, "result": UNCERTAIN if ok is None else (PASS if ok else FAIL),
                    "detail": detail})

    def attributed(fn):
        return fn() if counts.attribution_complete else None

    for name, want in exp.items():
        if name == "intent":
            got = "planning" if first_event.get("type") == "interrupt" else (codes[0] if codes else None)
            add(name, got == want, f"got {got}")
        elif name == "first_pause":
            got = (first_event.get("data") or {}).get("planning_type")
            add(name, got == want, f"got {got}")
        elif name == "last_error_code":
            add(name, (codes[0] if codes else None) == want, f"got {codes[0] if codes else None}")
        elif name == "model_calls":
            add(name, counts.total == want, f"got {counts.total}")
        elif name == "verifier_calls":
            add(name, attributed(lambda: counts.travel_verifier == want),
                f"got {counts.travel_verifier}" if counts.attribution_complete else "attribution incomplete")
        elif name in ("recovery_rule", "recovery_gap_rules_include"):
            rec = next((t.get("recovery") for t in reversed(traces) if t.get("recovery")), None)
            if rec is None:
                add(name, None, "no recovery check recorded")
            elif name == "recovery_rule":
                add(name, rec.get("rule") == want, f"got {rec.get('rule')}")
            else:
                add(name, want in (rec.get("gap_rules") or []), f"got {rec.get('gap_rules')}")
        elif name == "over_tolerance_selection_stops":
            add(name, want in codes, f"codes seen {codes}")
        elif name == "travel_calls_before_approval":
            # L06: only meaningful if the over-budget stop was actually observed.
            if "budget_review" not in codes:
                add(name, None, "the over-budget stop was not observed")
            else:
                add(name, attributed(lambda: counts.travel_planner == want),
                    f"travel planner calls {counts.travel_planner}" if counts.attribution_complete
                    else "attribution incomplete")
        elif name == "travel_calls_without_gate_pass":
            # L05: only meaningful if a currency stop or a refused selection was observed.
            stopped = any(c in ("budget_currency_mismatch", "budget_currency_unknown") for c in codes) or \
                any((s.get("event") or {}).get("type") == "error" for s in steps[1:])
            if not stopped:
                add(name, None, "no currency stop or refused selection was observed")
            else:
                add(name, attributed(lambda: counts.travel_planner == want),
                    f"travel planner calls {counts.travel_planner}" if counts.attribution_complete
                    else "attribution incomplete")
        elif name == "state_unchanged_after_free_text":
            add(name, len(steps) >= 2 and steps[-1].get("run") is None, "no graph run after the free text")
        elif name == "within_budget_true":
            hits = sum(1 for t in traces if (t.get("proposal") or {}).get("within_budget") is True)
            add(name, hits == want, f"got {hits}")
        elif name in ("kb_matched_treatment", "no_option_compared_across_currencies"):
            if not live:
                out.append({"assertion": name, "result": LIVE_ONLY,
                            "detail": "depends on what the model writes; scripted agents ignore the request"})
            elif name == "kb_matched_treatment":
                got = (traces[0].get("medical") or {}).get("kb_matched_treatment") if traces else None
                add(name, None if got is None else got == want, f"got {got}")
            else:
                add(name, None, "needs review of the model's options (no automatic check)")
        else:
            out.append({"assertion": name, "result": UNCERTAIN, "detail": "no automatic check defined"})
    return out


def scenario_status(checks: List[Mapping[str, Any]], refusal_reasons: List[str]) -> str:
    """BLOCKED_* when a guard refused a call in this run (its checks are not scored);
    else FAIL > UNCERTAIN > PASS (LIVE_ONLY checks don't change a PASS)."""
    if refusal_reasons:
        return REFUSAL_STATUS.get(refusal_reasons[0], BLOCKED_BY_COST_GUARD)
    results = {c["result"] for c in checks}
    if FAIL in results:
        return FAIL
    if UNCERTAIN in results or not results:
        return UNCERTAIN
    return PASS


def coverage(spec: Mapping[str, Any], results: List[Mapping[str, Any]], *, live: bool) -> Dict[str, Any]:
    """Scenario coverage (10) and planned-run coverage (12) reported separately (D-8)."""
    plan = planned_runs(spec) if live else [{"scenario": s["id"], "repeat": 1} for s in spec["scenarios"]]
    by_key = {(r["scenario"], r["repeat"]): r for r in results}
    statuses = [by_key.get((p["scenario"], p["repeat"]), {}).get("status", NOT_RUN) for p in plan]
    executed = [s for s in statuses if s in (PASS, FAIL, UNCERTAIN)]
    scenario_ids = [s["id"] for s in spec["scenarios"]]
    covered = sorted({r["scenario"] for r in results if r.get("status") in (PASS, FAIL, UNCERTAIN)})
    checks = [c for r in results if r.get("status") in (PASS, FAIL, UNCERTAIN) for c in r.get("checks", [])]
    complete = live and len(executed) == len(plan) and all(s != UNCERTAIN for s in statuses) and \
        len(covered) == len(scenario_ids)
    return {
        "mode": "LIVE" if live else "DRY",
        "planned_runs": len(plan), "executed_runs": len(executed),
        "run_status_counts": {k: statuses.count(k) for k in
                              (PASS, FAIL, UNCERTAIN, NOT_RUN, *BLOCKED) if statuses.count(k)},
        "scenarios_total": len(scenario_ids), "scenarios_covered": len(covered),
        "scenarios_not_covered": [s for s in scenario_ids if s not in covered],
        "check_counts": {k: sum(1 for c in checks if c["result"] == k) for k in (PASS, FAIL, UNCERTAIN, LIVE_ONLY)},
        "evaluation_complete": complete,
        "completeness_note": ("all planned live runs executed with valid results" if complete else
                              "NOT a complete evaluation: " + ("dry pass (no model)" if not live else
                                                               "some planned runs were not executed or not valid")),
    }
