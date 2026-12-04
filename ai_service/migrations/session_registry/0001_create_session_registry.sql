-- Durable session registry, schema version 1 (production-readiness sprint, 2026-12-04).
-- Which verified user owns which planning session, and its internal checkpoint thread id: the durable
-- counterpart of MemorySessionRegistry (ai_service/src/agentic/session_registry.py).
-- Status: DRAFT AWAITING OWNER SQL REVIEW. Run manually by an operator; the application never runs this file.
-- It only checks, at startup, that schema version 1 is present, and refuses to start otherwise.
-- Stored: the verified uid (Firebase uid), two random UUIDs, a timestamp and a status. No profile, prompt,
-- message, medical data or plan content is stored here (plans live in the LangGraph checkpoint tables).
BEGIN;
CREATE TABLE gowell_session_schema (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE gowell_session (
    owner_uid   text        NOT NULL CHECK (length(owner_uid) BETWEEN 1 AND 128),
    session_id  text        NOT NULL UNIQUE,
    thread_id   text        NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    status      text        NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deleting', 'deleted')),
    status_changed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_uid, session_id));

CREATE INDEX gowell_session_owner_active ON gowell_session (owner_uid) WHERE status = 'active';

INSERT INTO gowell_session_schema (version) VALUES (1);
COMMIT;
