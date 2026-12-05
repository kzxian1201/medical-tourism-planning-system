# ai_service/evaluation/monitoring/daily.py
"""Daily deterministic monitoring (2026-12-05). No model call and no external request.

    python -m ai_service.evaluation.monitoring.daily [--skip-frontend]

Writes ai_service/evaluation/monitoring/reports/daily_<UTC>.json and prints the health decision.
Exit code: 0 HEALTHY / BLOCKED / INSUFFICIENT_DATA (reported, not hidden), 1 DEGRADED or FAILED.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import checks as c
from .health import DEGRADED, FAILED


def run(skip_frontend: bool = False) -> dict:
    results = [c.config_validation(), c.secret_scan(), c.governance_kb(), c.contract_check(),
               c.dependency_consistency()]
    for group in ("auth_security", "rag_governance", "agent_workflow", "api_contract", "persistence_postgres"):
        results.append(c.run_pytest_group(group))
    if not skip_frontend:
        results.extend(c.frontend_checks())
    results.extend(c.external_configuration())
    results.append(c.local_model_runtime())
    return c.report("daily", results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-frontend", action="store_true")
    args = ap.parse_args(argv)
    out = run(args.skip_frontend)
    for ch in out["checks"]:
        print(f"{ch['status']:<17} {ch['check_id']:<34} {ch['detail'][:110]}")
    print(json.dumps({k: out["decision"][k] for k in ("health", "critical_failures", "blocked", "insufficient_data",
                                                      "regressions_since_previous")}))
    print("report:", out["report_path"])
    return 1 if out["decision"]["health"] in (DEGRADED, FAILED) else 0


if __name__ == "__main__":
    sys.exit(main())
