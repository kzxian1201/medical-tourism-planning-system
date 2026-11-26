-- Wave-0 1C: retry ledger schema, version 1.
-- Copied verbatim from docs/progress/w2-wave0-retry-architecture-contract.md section 16 (Decision D).
-- Status: DRAFT AWAITING OWNER SQL REVIEW (the 1C gate). Run manually by an operator, against a
-- disposable database only (Wave 1C/1D tests); production needs separate authorisation.
-- The application never runs this file.
BEGIN;
CREATE TABLE gocare_retry_schema (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE gocare_retry_plan (
    thread_id text NOT NULL, plan_id text NOT NULL,
    max_total integer NOT NULL DEFAULT 9, attempts_total integer NOT NULL DEFAULT 0,
    fence_seq bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (thread_id, plan_id),
    CHECK (attempts_total BETWEEN 0 AND max_total));

CREATE TABLE gocare_retry_chain (
    thread_id text NOT NULL, plan_id text NOT NULL,
    operation text NOT NULL CHECK (operation IN ('medical.plan','travel.plan','travel.verify','logistics.plan')),
    chain_seq integer NOT NULL,
    state text NOT NULL CHECK (state IN ('OPEN','SUCCEEDED','FAILED','EXHAUSTED','DEADLINE_EXPIRED')),
    max_attempts integer NOT NULL DEFAULT 3, attempts_started integer NOT NULL DEFAULT 0,
    auto_retry boolean NOT NULL, ambiguous_429_used integer NOT NULL DEFAULT 0,
    input_fingerprint text NOT NULL, window_deadline_at timestamptz, last_redo_nonce text,
    succeeded_attempt integer,
    opened_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (thread_id, plan_id, operation, chain_seq),
    FOREIGN KEY (thread_id, plan_id) REFERENCES gocare_retry_plan (thread_id, plan_id) ON DELETE CASCADE,
    CHECK (attempts_started BETWEEN 0 AND max_attempts),
    CHECK (ambiguous_429_used IN (0, 1)));
CREATE UNIQUE INDEX gocare_retry_chain_one_open
    ON gocare_retry_chain (thread_id, plan_id, operation) WHERE state = 'OPEN';

CREATE TABLE gocare_retry_attempt (
    thread_id text NOT NULL, plan_id text NOT NULL, operation text NOT NULL, chain_seq integer NOT NULL,
    attempt_no integer NOT NULL CHECK (attempt_no BETWEEN 1 AND 3),
    kind text NOT NULL CHECK (kind IN ('RUN','AUTO','REDO')),
    fencing_token bigint NOT NULL,
    status text NOT NULL CHECK (status IN ('RESERVED','SUCCEEDED','FAILED_RETRYABLE','FAILED_TERMINAL','INTERRUPTED')),
    input_fingerprint text NOT NULL,
    reserved_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz NOT NULL, settled_at timestamptz,
    failure_kind text, failure_detail text,
    result_schema text, result_schema_version integer, result_sha256 text, result_payload jsonb,
    PRIMARY KEY (thread_id, plan_id, operation, chain_seq, attempt_no),
    UNIQUE (thread_id, plan_id, fencing_token),
    FOREIGN KEY (thread_id, plan_id, operation, chain_seq)
        REFERENCES gocare_retry_chain (thread_id, plan_id, operation, chain_seq) ON DELETE CASCADE,
    CHECK ((status = 'SUCCEEDED') = (result_payload IS NOT NULL)));
CREATE INDEX gocare_retry_attempt_live ON gocare_retry_attempt (thread_id, plan_id, lease_until)
    WHERE status = 'RESERVED';

INSERT INTO gocare_retry_schema (version) VALUES (1);
COMMIT;
