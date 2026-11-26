# ai_service/test/agentic/test_wave0_1c_retry_ledger_migration.py
"""Wave-0 1C: the retry-ledger migration (written, awaiting owner SQL review).

Offline checks always run: the files are the contract's section 16 SQL and the
application never references them. The database checks run only with
GOCARE_TEST_POSTGRES_URI (a throwaway server): each test module creates its own
empty database there and drops it afterwards.
"""
import os
import re
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = ROOT / "ai_service" / "migrations" / "retry_ledger"
CREATE = MIGRATIONS / "0001_create_retry_ledger.sql"
ROLLBACK = MIGRATIONS / "0001_rollback.sql"
CONTRACT = ROOT / "docs" / "progress" / "w2-wave0-retry-architecture-contract.md"
PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")
needs_postgres = pytest.mark.skipif(not PG_URI, reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database")
LEDGER_TABLES = {"gocare_retry_schema", "gocare_retry_plan", "gocare_retry_chain", "gocare_retry_attempt"}


def _statements(sql: str) -> str:
    return "\n".join(line for line in sql.splitlines() if line.strip() and not line.lstrip().startswith("--"))


# ---------------------------------------------------------------------------
# Offline
# ---------------------------------------------------------------------------

def test_the_migration_is_the_contracts_section_16_sql():
    block = CONTRACT.read_text(encoding="utf-8").split("```sql", 1)[1].split("```", 1)[0]
    create, rollback = block.split("-- 0001_rollback.sql (DRAFT)")
    assert _statements(CREATE.read_text(encoding="utf-8")) == _statements(create)
    assert _statements(ROLLBACK.read_text(encoding="utf-8")) == _statements(rollback)
    assert "AWAITING OWNER SQL REVIEW" in CREATE.read_text(encoding="utf-8")


def test_the_application_never_runs_the_ledger_ddl():
    # Decision D: DDL is an operator step, never run at startup.
    sources = [*(ROOT / "ai_service" / "src").rglob("*.py"), ROOT / "ai_service" / "main.py"]
    for path in sources:
        text = path.read_text(encoding="utf-8", errors="replace")
        assert "gocare_retry_" not in text and "0001_create_retry_ledger" not in text, path


# ---------------------------------------------------------------------------
# On a throwaway database
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def ledger_db():
    import psycopg
    name = f"gocare_ledger_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(PG_URI, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    uri = re.sub(r"/[^/?]+(\?|$)", f"/{name}\\1", PG_URI, count=1) if "/" in PG_URI.split("@")[-1] else PG_URI
    try:
        yield uri
    finally:
        with psycopg.connect(PG_URI, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _run(uri, sql):
    import psycopg
    with psycopg.connect(uri, autocommit=True) as conn:
        conn.execute(sql)


def _tables(uri):
    import psycopg
    with psycopg.connect(uri) as conn:
        return {r[0] for r in conn.execute("select tablename from pg_tables where schemaname = 'public'")}


@pytest.fixture
def applied(ledger_db):
    _run(ledger_db, "DROP TABLE IF EXISTS gocare_retry_attempt, gocare_retry_chain, gocare_retry_plan, "
                    "gocare_retry_schema; CREATE TABLE IF NOT EXISTS checkpoints_stand_in (id int)")
    _run(ledger_db, CREATE.read_text(encoding="utf-8"))
    return ledger_db


def _rejected(uri, sql):
    import psycopg
    with pytest.raises(psycopg.errors.IntegrityError):
        _run(uri, sql)


PLAN = "INSERT INTO gocare_retry_plan (thread_id, plan_id) VALUES ('t', 'p')"
CHAIN = ("INSERT INTO gocare_retry_chain (thread_id, plan_id, operation, chain_seq, state, auto_retry, "
         "input_fingerprint) VALUES ('t', 'p', 'medical.plan', {seq}, '{state}', true, 'f')")
ATTEMPT = ("INSERT INTO gocare_retry_attempt (thread_id, plan_id, operation, chain_seq, attempt_no, kind, "
           "fencing_token, status, input_fingerprint, lease_until, result_payload) VALUES "
           "('t', 'p', 'medical.plan', 1, {no}, 'RUN', {token}, '{status}', 'f', now(), {payload})")


@needs_postgres
def test_the_migration_creates_the_ledger_at_version_1(applied):
    import psycopg
    assert LEDGER_TABLES <= _tables(applied)
    with psycopg.connect(applied) as conn:
        assert conn.execute("select version from gocare_retry_schema").fetchall() == [(1,)]
        plan_defaults = conn.execute("select column_default from information_schema.columns where "
                                     "table_name = 'gocare_retry_plan' and column_name = 'max_total'").fetchone()
        chain_defaults = conn.execute("select column_default from information_schema.columns where "
                                      "table_name = 'gocare_retry_chain' and column_name = 'max_attempts'").fetchone()
    assert plan_defaults == ("9",) and chain_defaults == ("3",)


@needs_postgres
def test_the_constraints_enforce_the_caps_and_invariants(applied):
    _run(applied, PLAN)
    _rejected(applied, "UPDATE gocare_retry_plan SET attempts_total = 10")              # plan cap 9
    _run(applied, CHAIN.format(seq=1, state="OPEN"))
    _rejected(applied, CHAIN.format(seq=2, state="OPEN"))                                 # one OPEN chain per op
    _rejected(applied, "UPDATE gocare_retry_chain SET attempts_started = 4")              # chain cap 3
    _rejected(applied, "UPDATE gocare_retry_chain SET ambiguous_429_used = 2")
    _rejected(applied, CHAIN.format(seq=3, state="DONE"))                                 # unknown state
    _rejected(applied, CHAIN.replace("medical.plan", "other.op").format(seq=4, state="FAILED"))
    _run(applied, ATTEMPT.format(no=1, token=1, status="RESERVED", payload="NULL"))
    _rejected(applied, ATTEMPT.format(no=2, token=1, status="RESERVED", payload="NULL"))  # token unique per plan
    _rejected(applied, ATTEMPT.format(no=4, token=4, status="RESERVED", payload="NULL"))  # attempt_no 1..3
    _rejected(applied, ATTEMPT.format(no=2, token=2, status="SUCCEEDED", payload="NULL"))  # success needs a result
    _rejected(applied, ATTEMPT.format(no=2, token=2, status="FAILED_TERMINAL", payload="'{}'"))  # and only success


@needs_postgres
def test_applying_twice_fails_and_keeps_version_1(applied):
    import psycopg
    with pytest.raises(psycopg.errors.DuplicateTable):
        _run(applied, CREATE.read_text(encoding="utf-8"))
    with psycopg.connect(applied) as conn:
        assert conn.execute("select version from gocare_retry_schema").fetchall() == [(1,)]


@needs_postgres
def test_rollback_removes_only_the_ledger(applied):
    _run(applied, ROLLBACK.read_text(encoding="utf-8"))
    tables = _tables(applied)
    assert not (LEDGER_TABLES & tables)
    assert "checkpoints_stand_in" in tables
