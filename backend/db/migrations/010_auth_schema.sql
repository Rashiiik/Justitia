-- 010_auth_schema.sql
-- Justitia auth: accounts, invitations, sessions and the append-only audit log.
-- Requirements: FR-01 to FR-16, FR-69, NFR-04, NFR-05
-- 005 to 009 are left free for the case intake migrations, which must run before 011.
-- Ids are TEXT holding a uuid so they match owner_user_id / user_id in the case tables.

CREATE TABLE IF NOT EXISTS users (
    id                  TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    email               TEXT NOT NULL UNIQUE CHECK (email = lower(email)),
    name                TEXT NOT NULL,
    role                TEXT NOT NULL CHECK (role IN ('admin', 'senior', 'junior', 'clerk')),
    status              TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deactivated')),
    password_hash       TEXT NOT NULL,
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    totp_secret_enc     BYTEA NOT NULL,
    totp_last_step      BIGINT NOT NULL DEFAULT 0,
    recovery_key_hash   TEXT,
    must_reenroll_2fa   BOOLEAN NOT NULL DEFAULT FALSE,
    failed_logins       INT NOT NULL DEFAULT 0,
    locked_until        TIMESTAMPTZ,
    session_version     INT NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_users_active_admins
    ON users (id) WHERE role = 'admin' AND status = 'active';

-- One single-use link table for both invitations and login resets.
CREATE TABLE IF NOT EXISTS invitations (
    id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    purpose     TEXT NOT NULL DEFAULT 'invite' CHECK (purpose IN ('invite', 'login_reset')),
    email       TEXT NOT NULL CHECK (email = lower(email)),
    role        TEXT NOT NULL CHECK (role IN ('admin', 'senior', 'junior', 'clerk')),
    user_id     TEXT REFERENCES users(id),
    token_hash  TEXT NOT NULL UNIQUE,
    case_ids    TEXT[] NOT NULL DEFAULT '{}',
    expiry_hours INT NOT NULL CHECK (expiry_hours IN (24, 72, 168)),
    expires_at  TIMESTAMPTZ NOT NULL,
    invited_by  TEXT REFERENCES users(id),
    status      TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'accepted', 'revoked', 'expired')),
    emailed_at  TIMESTAMPTZ,
    email_error TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (purpose <> 'login_reset' OR user_id IS NOT NULL)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_invitations_one_pending
    ON invitations (email, purpose) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_invitations_created
    ON invitations (created_at DESC);

CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      TEXT NOT NULL UNIQUE,
    session_version INT NOT NULL,
    user_agent      TEXT,
    ip              TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);

-- Ids, counts and timings only, never case text (NFR-05). No foreign keys, so an
-- entry outlives the case or user it is about. migrate.py removes UPDATE and DELETE
-- from the application role after its blanket grant.
CREATE TABLE IF NOT EXISTS audit_log (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id    TEXT,
    action      TEXT NOT NULL,
    target_type TEXT,
    target_id   TEXT,
    case_id     TEXT,
    ip          TEXT,
    result      TEXT NOT NULL DEFAULT 'ok' CHECK (result IN ('ok', 'failed', 'locked', 'refused'))
);

CREATE INDEX IF NOT EXISTS idx_audit_log_actor ON audit_log (actor_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_case ON audit_log (case_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_action ON audit_log (action, id DESC);
