# ai_service/evaluation/monitoring/checks.py
"""Check runners shared by the daily and weekly monitoring (2026-12-05).

Deterministic by default: no model call, no external request. Each runner returns a CheckResult; a missing
credential or database is NOT_CONFIGURED/BLOCKED, never PASS. Reports never contain secrets, user content or
environment values (only whether a variable is set).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .health import (BLOCKED, FAIL, GOVERNANCE_VIOLATION, INSUFFICIENT, NOT_CONFIGURED, PASS, CheckResult,
                     pytest_status)

ROOT = Path(__file__).resolve().parents[3]
PYTHON = sys.executable
MONITOR_VERSION = "monitoring-1.0 (2026-12-05)"
REPORTS = Path(__file__).resolve().parent / "reports"
KB_PATH = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
REGISTER_PATH = ROOT / "ai_service" / "src" / "agentic" / "policies" / "runtime_record_register.json"
SCENARIOS_PATH = ROOT / "ai_service" / "evaluation" / "live_bounded_v1" / "scenarios_v1.json"
T = "ai_service/test/agentic/"

# Deterministic pytest groups (existing modules only; nothing duplicated).
GROUPS: Dict[str, Dict] = {
    "auth_security": {"category": "authentication_security", "modules": [
        "test_auth_api.py", "test_auth_dependency.py", "test_auth_settings.py", "test_auth_verifier.py",
        "test_session_ownership.py", "test_route_inventory.py", "test_p01_route_entries.py",
        "test_final_eval_v1_security.py", "test_redaction_boundary_20261204.py", "test_env.py",
        "test_environment_model_admission_20261205.py", "test_rate_limit_20261205.py",
        "test_disconnect_integrity.py"]},
    "rag_governance": {"category": "rag_data_governance", "modules": [
        "test_data_governance_exclusion.py", "test_record_level_governance_20261204.py",
        "test_staged_live_lifecycle_20261204.py", "test_prohibited_provider_output_guard.py",
        "test_output_safety_boundary_20261204.py", "test_empty_kb_abstention_20261204.py",
        "test_bm25_runtime_default.py", "test_kb_retrieval_integration.py", "test_data_provenance_v1.py",
        "test_live_candidate_20261205.py"]},
    "agent_workflow": {"category": "agent_workflow", "modules": [
        "test_graph_flow.py", "test_e5_demo_mode.py", "test_e5a_workflow.py", "test_ws_f_e2e_acceptance.py",
        "test_session_runs.py", "test_r2b_verified_selection.py", "test_s6b0_treatment_date_contract.py"]},
    "api_contract": {"category": "application", "modules": ["test_api_contract.py", "test_frontend_contract_schema.py"]},
    "persistence_postgres": {"category": "database_persistence", "requires": "GOCARE_TEST_POSTGRES_URI", "modules": [
        "test_db02_durable_session_registry.py", "test_db01_postgres_process_restart.py",
        "test_r2b_persistence_and_api.py", "test_r3_s1_redo_session.py", "test_wave0_1c_retry_ledger_migration.py"]},
}

SECRET_PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "groq_key": re.compile(r"gsk_[0-9A-Za-z]{40,}"),
    "langsmith_key": re.compile(r"lsv2_(?:pt|sk)_[0-9A-Za-z_]{20,}"),
    "openai_style_key": re.compile(r"\bsk-(?:proj-)?[0-9A-Za-z]{32,}"),
    "private_key_block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=30).stdout.strip()
    except Exception:
        return ""


def sha256(path: Path) -> Optional[str]:
    import hashlib
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


PLACEHOLDER_VALUES = {"dummy", "changeme", "placeholder", "your-key-here", "xxx"}


def env_set(name: str) -> bool:
    """Set to a real-looking value (CI's GOOGLE_API_KEY=dummy is not a configured credential). Never logged."""
    value = os.environ.get(name, "").strip()
    return bool(value) and value.lower() not in PLACEHOLDER_VALUES


# ------------------------------------------------------------------ pytest

def run_pytest_group(group_id: str, extra_env: Optional[Dict[str, str]] = None) -> CheckResult:
    spec = GROUPS[group_id]
    required = spec.get("requires")
    if required and not env_set(required):
        return CheckResult(group_id, spec["category"], NOT_CONFIGURED, detail=f"{required} is not set (throwaway "
                           "database only); the PostgreSQL tests would only skip")
    modules = [T + m for m in spec["modules"] if (ROOT / T / m).exists()]
    missing = [m for m in spec["modules"] if not (ROOT / T / m).exists()]
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "junit.xml"
        env = {**os.environ, "POSTGRES_URI": "", **(extra_env or {})}
        started = time.monotonic()
        proc = subprocess.run([PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                               f"--junitxml={junit}", *modules], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        duration = round(time.monotonic() - started, 1)
        counts = junit_counts(junit)
    status = pytest_status(counts)
    failed = re.findall(r"^FAILED (\S+)", proc.stdout, flags=re.M)[:20]
    detail = f"{counts}" + (f"; missing modules {missing}" if missing else "")
    if status == FAIL:
        detail += f"; failing: {failed}"
    return CheckResult(group_id, spec["category"], status if not missing else (FAIL if status == FAIL else INSUFFICIENT),
                       detail=detail, counts=counts, duration_s=duration, evidence={"modules": spec["modules"]})


def junit_counts(path: Path) -> Dict[str, int]:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return {"passed": 0, "failed": 0, "errors": 1, "skipped": 0}
    suites = [root] if root.tag == "testsuite" else list(root)
    total = sum(int(s.get("tests", 0)) for s in suites)
    failed = sum(int(s.get("failures", 0)) for s in suites)
    errors = sum(int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    return {"passed": total - failed - errors - skipped, "failed": failed, "errors": errors, "skipped": skipped}


# ------------------------------------------------------------------ configuration and secrets

def config_validation() -> CheckResult:
    """The environment resolves explicitly; providers parse; production admits no unqualified model."""
    from ai_service.src.agentic.env import UnknownEnvironmentError, app_env
    from ai_service.src.agentic.config import ModelConfig
    from ai_service.src.agentic import model_registry as mr
    try:
        environment = app_env()
        models = ModelConfig.from_env()
    except (UnknownEnvironmentError, ValueError) as exc:
        return CheckResult("config_validation", "application", FAIL, detail=str(exc))
    rows = mr.export_qualifications()
    prod_admitted = [f"{r['provider']}/{r['model_id']}:{r['role']}" for r in rows if r["admitted"]["prod"]]
    illegal = [r for r in prod_admitted if r.startswith("ollama/")]
    status = FAIL if illegal else PASS
    return CheckResult("config_validation", "application", status,
                       detail=f"environment={environment}; planner={models.planner_provider}/{models.planner_primary}; "
                              f"production-admitted models: {prod_admitted or 'none'}",
                       evidence={"environment": environment, "production_admitted": prod_admitted,
                                 "qualifications": rows})


def secret_scan() -> CheckResult:
    """Tracked files only (git ls-files); reports file paths and pattern names, never the matched text."""
    files = [f for f in git("ls-files").splitlines() if f]
    if not files:
        return CheckResult("secret_scan", "security", INSUFFICIENT, detail="git ls-files returned nothing")
    hits: List[str] = []
    for rel in files:
        path = ROOT / rel
        try:
            if path.stat().st_size > 2_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                hits.append(f"{rel}:{name}")
    return CheckResult("secret_scan", "security", FAIL if hits else PASS, classification=GOVERNANCE_VIOLATION if hits else None,
                       detail=f"{len(files)} tracked files scanned; {len(hits)} hit(s)", evidence={"hits": hits})


# ------------------------------------------------------------------ data governance

def governance_kb() -> CheckResult:
    """Every KB record's runtime disposition under the real policy; staged, prohibited and withheld never eligible."""
    from ai_service.src.agentic.policies import data_governance as dg
    if not KB_PATH.exists():
        return CheckResult("data_governance_kb", "rag_data_governance", BLOCKED, detail="KB file missing")
    register = json.loads(REGISTER_PATH.read_text(encoding="utf-8"))
    with closing(sqlite3.connect(f"{KB_PATH.as_uri()}?mode=ro", uri=True)) as con:
        rows = con.execute("SELECT entity_id, category, name, full_json FROM knowledge_entities").fetchall()
    totals: Counter = Counter()
    violations: List[str] = []
    for eid, category, name, full_json in rows:
        prov = dg.provenance_of(json.loads(full_json) if full_json else {}) or {}
        disposition = dg.runtime_disposition(category, eid, name, prov)
        totals[disposition] += 1
        eligible = dg.exclusion_reason(category, eid, name, prov) is None
        if eligible and disposition != dg.LIVE_APPROVED:
            violations.append(f"{eid}: eligible but {disposition}")
        if eligible and (category in dg.WITHHELD_CATEGORIES or dg.names_excluded_provider(name)):
            violations.append(f"{eid}: withheld/excluded record eligible")
    expected_live = register.get("lifecycle", {}).get("live_approved_records")
    kb_sha = sha256(KB_PATH)
    sha_ok = kb_sha == register.get("kb_sha256")
    live = totals.get(dg.LIVE_APPROVED, 0)
    if live != expected_live:
        violations.append(f"LIVE_APPROVED {live} != register {expected_live}")
    if not sha_ok:
        violations.append("KB sha256 differs from the register (KB changed without a register update)")
    return CheckResult("data_governance_kb", "rag_data_governance", FAIL if violations else PASS,
                       classification=GOVERNANCE_VIOLATION if violations else None,
                       detail=f"{len(rows)} records: {dict(totals)}; kb sha matches register: {sha_ok}",
                       counts=dict(totals), evidence={"violations": violations[:20], "register_version": register.get("version")})


# ------------------------------------------------------------------ application contract and frontend

def contract_check() -> CheckResult:
    started = time.monotonic()
    proc = subprocess.run([PYTHON, "scripts/gen_frontend_types.py", "--check"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return CheckResult("frontend_contract_schema", "application", PASS if proc.returncode == 0 else FAIL,
                       detail=(proc.stdout + proc.stderr).strip()[-300:], duration_s=round(time.monotonic() - started, 1))


def frontend_checks() -> List[CheckResult]:
    fe = ROOT / "frontend"
    npx = shutil.which("npx")
    node = shutil.which("node")
    if not (fe / "node_modules").exists() or not npx or not node:
        return [CheckResult("frontend_typecheck", "application", NOT_CONFIGURED, detail="node_modules or node missing"),
                CheckResult("frontend_tests", "application", NOT_CONFIGURED, detail="node_modules or node missing")]
    out = []
    started = time.monotonic()
    tsc = subprocess.run(f'"{npx}" tsc --noEmit -p tsconfig.json --strict', cwd=fe, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=True)
    errors = len(re.findall(r"error TS", tsc.stdout))
    out.append(CheckResult("frontend_typecheck", "application", PASS if tsc.returncode == 0 and errors == 0 else FAIL,
                           detail=f"{errors} TypeScript error(s)", counts={"errors": errors},
                           duration_s=round(time.monotonic() - started, 1)))
    started = time.monotonic()
    tests = subprocess.run([node, "--import", "./test/support/register.mjs", "--test", "test/*.test.mjs"], cwd=fe,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    counts = {k: int(v) for k, v in re.findall(r"^# (pass|fail|skipped) (\d+)", tests.stdout, flags=re.M)}
    status = FAIL if counts.get("fail", 0) or tests.returncode else (PASS if counts.get("pass") else INSUFFICIENT)
    out.append(CheckResult("frontend_tests", "application", status, detail=str(counts), counts=counts,
                           duration_s=round(time.monotonic() - started, 1)))
    return out


# ------------------------------------------------------------------ external integrations and local runtime

EXTERNALS = {"web_search_serper": "SERPER_API_KEY", "llm_gemini": "GOOGLE_API_KEY", "llm_groq": "GROQ_API_KEY",
             "tracing_langsmith": "LANGCHAIN_API_KEY"}


def dependency_consistency() -> CheckResult:
    """pip check: installed packages have compatible requirements (no network; no vulnerability database)."""
    proc = subprocess.run([PYTHON, "-m", "pip", "check"], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return CheckResult("dependency_consistency", "dependencies", PASS if proc.returncode == 0 else FAIL, critical=False,
                       detail=lines[0][:160] if lines else "no output",
                       evidence={"problems": lines[:20] if proc.returncode else [],
                                 "note": "consistency only; a CVE audit (pip-audit) is not installed and not added"})


def external_configuration() -> List[CheckResult]:
    """Configuration presence only. No request is made: provider reachability is a weekly, authorised probe."""
    out = []
    for check, var in EXTERNALS.items():
        out.append(CheckResult(f"external_config_{check}", "external_integrations",
                               PASS if env_set(var) else NOT_CONFIGURED, critical=False, optional=True,
                               detail=f"{var} {'set' if env_set(var) else 'not set'} (no request made)"))
    out.append(CheckResult("external_config_currency", "external_integrations", PASS, critical=False, optional=True,
                           detail="open endpoint, no credential; host must be in EXTERNAL_TOOLS_ALLOW for live use"))
    out.append(CheckResult("external_config_flight", "external_integrations", BLOCKED, critical=False, optional=True,
                           detail="no authorised flight provider (plan and overage terms unconfirmed)"))
    return out


def local_model_runtime() -> CheckResult:
    from ai_service.src.agentic.local_models import OK, ollama_status
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    status = ollama_status(base)
    return CheckResult("local_model_ollama", "llm_runtime", PASS if status["status"] == OK else NOT_CONFIGURED,
                       critical=False, optional=True,
                       detail=f"{status['status']}; models: {status['models']}", evidence=status)


# ------------------------------------------------------------------ report

def report(kind: str, checks: List[CheckResult], extra: Optional[Dict] = None) -> Dict:
    from .health import as_dicts, decide
    from ai_service.src.agentic.env import app_env
    REPORTS.mkdir(parents=True, exist_ok=True)
    previous = None
    earlier = sorted(REPORTS.glob(f"{kind}_*.json"))
    if earlier:
        try:
            previous = json.loads(earlier[-1].read_text(encoding="utf-8"))
        except ValueError:
            previous = None
    try:
        environment = app_env()
    except ValueError:
        environment = "UNKNOWN (invalid)"
    body = {
        "report": kind, "monitor_version": MONITOR_VERSION, "timestamp_utc": now(),
        "commit_sha": git("rev-parse", "HEAD"), "working_tree_dirty": bool(git("status", "--porcelain", "-uno")),
        "environment": environment, "python": sys.version.split()[0],
        "kb_sha256": sha256(KB_PATH), "register_version": json.loads(REGISTER_PATH.read_text(encoding="utf-8")).get("version"),
        "admission_scenarios_sha256": sha256(SCENARIOS_PATH),
        "checks": as_dicts(checks), "decision": decide(checks, previous), **(extra or {}),
    }
    stamp = body["timestamp_utc"].replace(":", "").replace("-", "")
    path = REPORTS / f"{kind}_{stamp}.json"
    path.write_text(json.dumps(body, indent=1, default=str), encoding="utf-8")
    body["report_path"] = str(path.relative_to(ROOT))
    return body
