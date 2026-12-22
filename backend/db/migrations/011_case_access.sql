-- 011_case_access.sql
-- Justitia case access: membership enforced by the database on every case table.
-- Requirements: FR-10, FR-11, FR-19, FR-20, FR-22, NFR-02, NFR-03
--
-- The case tables below are the ones the case intake migration (005) defines, with the
-- same names and columns, so whichever of the two runs first creates them and the other
-- finds them in place. This file then adds what access control needs on top.

-- =============================================================================
-- Cases (FR-18, FR-19, FR-20, FR-21, FR-22)
-- =============================================================================
CREATE TABLE IF NOT EXISTS cases (
    case_id            TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    thana              TEXT,
    district           TEXT,
    court              TEXT,
    case_numbers       TEXT[] NOT NULL DEFAULT '{}',
    incident_date      DATE,
    fir_date           DATE,
    charge_sheet_date  DATE,
    charge_framed_date DATE,
    relevant_dates     JSONB NOT NULL DEFAULT '{}'::jsonb,
    charged_sections   TEXT[] NOT NULL DEFAULT '{}',
    jurisdiction       TEXT NOT NULL DEFAULT 'BD',
    status             TEXT NOT NULL DEFAULT 'open'
                       CHECK (status IN ('open', 'closed')),
    owner_user_id      TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at          TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_cases_owner_updated
    ON cases (owner_user_id, updated_at DESC);

-- =============================================================================
-- Case Members (FR-19, FR-20, FR-22)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_members (
    case_id  TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    user_id  TEXT NOT NULL,
    role     TEXT
             CHECK (role IN ('senior_advocate', 'junior_advocate', 'clerk')),
    added_by TEXT,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (case_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_case_members_user_case
    ON case_members (user_id, case_id);

-- =============================================================================
-- Case Documents (FR-23, FR-24, FR-27, FR-29, FR-30)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_documents (
    doc_id                   TEXT PRIMARY KEY,
    case_id                  TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    filename                 TEXT NOT NULL,
    mime_type                TEXT NOT NULL
                             CHECK (mime_type IN ('application/pdf', 'image/jpeg', 'image/png')),
    file_size_bytes          BIGINT NOT NULL
                             CHECK (file_size_bytes > 0),
    sha256                   TEXT NOT NULL,
    storage_key              TEXT NOT NULL,
    doc_type                 TEXT NOT NULL DEFAULT 'other'
                             CHECK (doc_type IN (
                                 'fir',
                                 'charge_sheet',
                                 's161_statement',
                                 's164_statement',
                                 'seizure_list',
                                 'gd_record',
                                 'medical_report',
                                 'post_mortem_report',
                                 'inquest_report',
                                 'deposition',
                                 'defence_submission',
                                 'memo',
                                 'other'
                             )),
    local_only               BOOLEAN NOT NULL DEFAULT FALSE,
    status                   TEXT NOT NULL DEFAULT 'queued'
                             CHECK (status IN ('queued', 'processing', 'needs_review', 'done', 'failed')),
    error_message            TEXT,
    page_count               INT NOT NULL DEFAULT 0,
    ocr_avg_confidence       REAL,
    has_handwriting          BOOLEAN NOT NULL DEFAULT FALSE,
    has_low_confidence_pages BOOLEAN NOT NULL DEFAULT FALSE,
    uploaded_by              TEXT,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at             TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_case_documents_case_status
    ON case_documents (case_id, status);
CREATE INDEX IF NOT EXISTS idx_case_documents_case_created
    ON case_documents (case_id, created_at DESC);

-- =============================================================================
-- Case Document Pages (FR-25, FR-26, FR-28)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_document_pages (
    doc_id          TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    case_id         TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    page_number     INT NOT NULL CHECK (page_number >= 1),
    source_mode     TEXT NOT NULL DEFAULT 'text_layer'
                    CHECK (source_mode IN ('text_layer', 'ocr', 'manual')),
    raw_text        TEXT NOT NULL DEFAULT '',
    corrected_text  TEXT,
    effective_text  TEXT GENERATED ALWAYS AS (COALESCE(corrected_text, raw_text)) STORED,
    ocr_confidence  REAL,
    is_handwritten  BOOLEAN NOT NULL DEFAULT FALSE,
    needs_review    BOOLEAN NOT NULL DEFAULT FALSE,
    language        TEXT NOT NULL DEFAULT 'en'
                    CHECK (language IN ('en', 'bn', 'mixed')),
    word_boxes      JSONB NOT NULL DEFAULT '[]'::jsonb,
    page_image_key  TEXT,
    corrected_by    TEXT,
    corrected_at    TIMESTAMPTZ,
    PRIMARY KEY (doc_id, page_number)
);

CREATE INDEX IF NOT EXISTS idx_case_document_pages_case_doc_review
    ON case_document_pages (case_id, doc_id, needs_review);

-- =============================================================================
-- Additions for access control
-- =============================================================================
-- The case data key, wrapped by the master key held outside the database (NFR-03).
-- Deleting the case row destroys it (FR-72).
ALTER TABLE cases ADD COLUMN IF NOT EXISTS dek_wrapped BYTEA;

-- `access` is what every permission check reads. `role` stays as the member's job role
-- for case intake. Triggers below derive both, so they cannot drift from users.role and
-- cases.owner_user_id. Rows older than the users table keep access NULL: no access.
ALTER TABLE case_members ADD COLUMN IF NOT EXISTS access TEXT
    CHECK (access IN ('owner', 'edit', 'upload_only'));
ALTER TABLE case_members ALTER COLUMN role DROP NOT NULL;

-- NOT VALID: applies to new rows without rejecting development data that predates users.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'case_members_user_fk') THEN
        ALTER TABLE case_members ADD CONSTRAINT case_members_user_fk
            FOREIGN KEY (user_id) REFERENCES users(id) NOT VALID;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'cases_owner_fk') THEN
        ALTER TABLE cases ADD CONSTRAINT cases_owner_fk
            FOREIGN KEY (owner_user_id) REFERENCES users(id) NOT VALID;
    END IF;
END $$;

-- =============================================================================
-- Who is asking. db_session(user_id=...) sets app.user_id for one transaction.
-- SECURITY DEFINER lets policies read users and case_members without recursing.
-- =============================================================================
CREATE OR REPLACE FUNCTION app_user_id() RETURNS TEXT
LANGUAGE sql STABLE SET search_path = public, pg_temp AS $$
    SELECT NULLIF(current_setting('app.user_id', true), '')
$$;

CREATE OR REPLACE FUNCTION app_role_of(p_user_id TEXT) RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT role FROM users WHERE id = p_user_id AND status = 'active'
$$;

CREATE OR REPLACE FUNCTION app_is_admin() RETURNS BOOLEAN
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT COALESCE(app_role_of(app_user_id()) = 'admin', FALSE)
$$;

CREATE OR REPLACE FUNCTION app_case_access(p_case_id TEXT) RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT m.access
    FROM case_members m JOIN users u ON u.id = m.user_id
    WHERE m.case_id = p_case_id AND m.user_id = app_user_id() AND u.status = 'active'
$$;

-- Set-returning form: policies use it as an uncorrelated subquery, so a list of
-- thousands of rows evaluates membership once.
CREATE OR REPLACE FUNCTION app_my_case_ids(p_access TEXT[] DEFAULT '{owner,edit,upload_only}')
RETURNS SETOF TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT m.case_id
    FROM case_members m JOIN users u ON u.id = m.user_id
    WHERE m.user_id = app_user_id() AND u.status = 'active' AND m.access = ANY(p_access)
$$;

-- The open case, but only when the current user is a member of it.
CREATE OR REPLACE FUNCTION app_permitted_case_id() RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT c FROM NULLIF(current_setting('app.current_case_id', true), '') AS c
    WHERE app_case_access(c) IS NOT NULL
$$;

-- =============================================================================
-- Triggers that derive access from the user's role and the case's owner
-- =============================================================================
CREATE OR REPLACE FUNCTION case_members_derive_access() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_role  TEXT;
    v_owner TEXT;
BEGIN
    SELECT role INTO v_role FROM users WHERE id = NEW.user_id FOR SHARE;
    IF v_role IS NULL THEN
        RAISE foreign_key_violation USING MESSAGE = 'case member is not a user';
    END IF;
    IF v_role = 'admin' THEN
        RAISE check_violation USING MESSAGE = 'an admin cannot be a case member';
    END IF;
    SELECT owner_user_id INTO v_owner FROM cases WHERE case_id = NEW.case_id;
    NEW.access := CASE
        WHEN v_owner = NEW.user_id THEN 'owner'
        WHEN v_role = 'clerk' THEN 'upload_only'
        ELSE 'edit'
    END;
    NEW.role := CASE v_role
        WHEN 'senior' THEN 'senior_advocate'
        WHEN 'junior' THEN 'junior_advocate'
        ELSE 'clerk'
    END;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS case_members_derive_access ON case_members;
CREATE TRIGGER case_members_derive_access BEFORE INSERT OR UPDATE ON case_members
    FOR EACH ROW EXECUTE FUNCTION case_members_derive_access();

CREATE OR REPLACE FUNCTION cases_check_owner() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF NEW.owner_user_id IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.owner_user_id
                       AND role = 'senior' AND status = 'active' FOR SHARE) THEN
        RAISE check_violation USING MESSAGE = 'a case owner must be an active senior advocate';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS cases_check_owner ON cases;
CREATE TRIGGER cases_check_owner BEFORE INSERT OR UPDATE OF owner_user_id ON cases
    FOR EACH ROW EXECUTE FUNCTION cases_check_owner();

-- The owner is always a member; a new owner turns the old one into an ordinary member.
CREATE OR REPLACE FUNCTION cases_sync_owner_membership() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF NEW.owner_user_id IS NOT NULL THEN
        INSERT INTO case_members (case_id, user_id, added_by)
        VALUES (NEW.case_id, NEW.owner_user_id, app_user_id())
        ON CONFLICT (case_id, user_id) DO NOTHING;
    END IF;
    UPDATE case_members SET user_id = user_id
    WHERE case_id = NEW.case_id AND (access = 'owner' OR user_id = NEW.owner_user_id);
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS cases_sync_owner_membership ON cases;
CREATE TRIGGER cases_sync_owner_membership AFTER INSERT OR UPDATE OF owner_user_id ON cases
    FOR EACH ROW EXECUTE FUNCTION cases_sync_owner_membership();

CREATE OR REPLACE FUNCTION users_sync_memberships() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF NEW.role <> 'senior'
       AND EXISTS (SELECT 1 FROM cases WHERE owner_user_id = NEW.id) THEN
        RAISE check_violation USING MESSAGE = 'user still owns cases';
    END IF;
    IF NEW.role = 'admin' THEN
        DELETE FROM case_members WHERE user_id = NEW.id;
    ELSE
        UPDATE case_members SET user_id = user_id WHERE user_id = NEW.id;
    END IF;
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS users_sync_memberships ON users;
CREATE TRIGGER users_sync_memberships AFTER UPDATE OF role ON users
    FOR EACH ROW WHEN (OLD.role IS DISTINCT FROM NEW.role)
    EXECUTE FUNCTION users_sync_memberships();

-- =============================================================================
-- Row-level security
-- =============================================================================
-- Each rule is created twice: PERMISSIVE so it grants, and RESTRICTIVE so it still
-- applies when another migration adds a wider permissive policy. The case intake
-- policies check only which case is open; on their own they would let a non-member in.
DO $$
DECLARE
    r    RECORD;
    kind TEXT;
    member CONSTANT TEXT := 'case_id IN (SELECT app_my_case_ids())';
    owns   CONSTANT TEXT := 'case_id IN (SELECT app_my_case_ids(''{owner}''))';
    edits  CONSTANT TEXT := 'case_id IN (SELECT app_my_case_ids(''{owner,edit}''))';
    manages TEXT;
BEGIN
    -- Admin on any case; the owner for Juniors and Clerks on their own case (FR-10, FR-19).
    manages := '(SELECT app_is_admin()) OR (' || owns ||
               ' AND (user_id = app_user_id() OR app_role_of(user_id) IN (''junior'', ''clerk'')))';

    FOR r IN
        SELECT * FROM (VALUES
            -- The owner clause covers INSERT ... RETURNING, before the owner's member row exists.
            ('cases', 'SELECT', member || ' OR (owner_user_id = app_user_id()'
             ' AND app_role_of(app_user_id()) = ''senior'')', NULL),
            ('cases', 'INSERT', NULL,
             'owner_user_id = app_user_id() AND app_role_of(app_user_id()) = ''senior'''),
            ('cases', 'UPDATE', owns, owns || ' AND owner_user_id = app_user_id()'),
            ('cases', 'DELETE', owns, NULL),
            ('case_members', 'SELECT', member || ' OR (SELECT app_is_admin())', NULL),
            ('case_members', 'INSERT', NULL, manages),
            ('case_members', 'UPDATE', manages, manages),
            ('case_members', 'DELETE', '(' || manages || ') AND access IS DISTINCT FROM ''owner''', NULL),
            ('case_documents', 'SELECT', member, NULL),
            ('case_documents', 'INSERT', NULL, member),
            ('case_documents', 'UPDATE', member, member),
            ('case_documents', 'DELETE', edits, NULL),
            ('case_document_pages', 'SELECT', member, NULL),
            ('case_document_pages', 'INSERT', NULL, member),
            ('case_document_pages', 'UPDATE', member, member),
            ('case_document_pages', 'DELETE', member, NULL)
        ) AS t(tbl, cmd, using_expr, check_expr)
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', r.tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', r.tbl);
        FOREACH kind IN ARRAY ARRAY['PERMISSIVE', 'RESTRICTIVE'] LOOP
            EXECUTE format('DROP POLICY IF EXISTS %I ON %I',
                           lower(format('member_%s_%s', r.cmd, kind)), r.tbl);
            EXECUTE format('CREATE POLICY %I ON %I AS %s FOR %s %s %s',
                           lower(format('member_%s_%s', r.cmd, kind)), r.tbl, kind, r.cmd,
                           CASE WHEN r.using_expr IS NOT NULL THEN format('USING (%s)', r.using_expr) END,
                           CASE WHEN r.check_expr IS NOT NULL THEN format('WITH CHECK (%s)', r.check_expr) END);
        END LOOP;
    END LOOP;

    -- Case text and its vectors: the existing policy checks the open case, this adds
    -- membership. Shared library rows are unaffected.
    FOR r IN SELECT unnest(ARRAY['passages', 'legal_documents']) AS tbl LOOP
        EXECUTE format('DROP POLICY IF EXISTS member_only ON %I', r.tbl);
        EXECUTE format(
            'CREATE POLICY member_only ON %I AS RESTRICTIVE FOR ALL '
            'USING (library_scope <> ''case'' OR %s) WITH CHECK (library_scope <> ''case'' OR %s)',
            r.tbl, member, member);
    END LOOP;
END $$;

-- The search functions are SECURITY DEFINER, so the policies above do not reach them.
-- Swap only the line that reads the open case, which keeps any other change made to
-- them (such as the local-only filter in 005). migrate.py calls this after every run, in
-- case a migration merged later replaces the functions.
CREATE OR REPLACE FUNCTION enforce_search_membership() RETURNS VOID
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    f        RECORD;
    v_old    CONSTANT TEXT := 'v_case_id := NULLIF(current_setting(''app.current_case_id'', true), '''');';
    v_def    TEXT;
    patched  INT := 0;
BEGIN
    FOR f IN
        SELECT p.oid, p.proname FROM pg_proc p
        WHERE p.pronamespace = 'public'::regnamespace
          AND p.proname IN ('search_passages_lexical', 'search_passages_dense', 'search_legal_documents_trgm')
    LOOP
        v_def := pg_get_functiondef(f.oid);
        IF position(v_old IN v_def) = 0 AND position('app_permitted_case_id()' IN v_def) = 0 THEN
            RAISE EXCEPTION 'cannot add the membership check to %', f.proname;
        END IF;
        EXECUTE replace(v_def, v_old, 'v_case_id := app_permitted_case_id();');
        patched := patched + 1;
    END LOOP;
    IF patched <> 3 THEN
        RAISE EXCEPTION 'expected 3 case search functions, found %', patched;
    END IF;
END $$;

SELECT enforce_search_membership();

-- =============================================================================
-- What an Admin may do with cases: names, members and ownership, never contents.
-- Admins get no policy on `cases`, so these functions are their only way in.
-- =============================================================================
CREATE OR REPLACE FUNCTION admin_list_cases()
RETURNS TABLE (case_id TEXT, name TEXT, status TEXT, owner_user_id TEXT, created_at TIMESTAMPTZ, members JSONB)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT c.case_id, c.name, c.status, c.owner_user_id, c.created_at,
           COALESCE((
               SELECT jsonb_agg(jsonb_build_object('user_id', u.id, 'name', u.name, 'role', u.role,
                                                   'status', u.status, 'access', m.access) ORDER BY u.name)
               FROM case_members m JOIN users u ON u.id = m.user_id
               WHERE m.case_id = c.case_id), '[]'::jsonb)
    FROM cases c
    WHERE app_is_admin()
    ORDER BY c.updated_at DESC
$$;

CREATE OR REPLACE FUNCTION admin_transfer_case(p_case_id TEXT, p_new_owner TEXT, p_keep_previous BOOLEAN)
RETURNS BOOLEAN
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_previous TEXT;
BEGIN
    IF NOT app_is_admin() THEN
        RAISE insufficient_privilege USING MESSAGE = 'only an admin can transfer a case';
    END IF;
    SELECT owner_user_id INTO v_previous FROM cases WHERE case_id = p_case_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;
    UPDATE cases SET owner_user_id = p_new_owner, updated_at = now() WHERE case_id = p_case_id;
    IF NOT p_keep_previous AND v_previous IS DISTINCT FROM p_new_owner THEN
        DELETE FROM case_members WHERE case_id = p_case_id AND user_id = v_previous;
    END IF;
    RETURN TRUE;
END $$;

-- Applies the case list the Admin chose at invite time, once the invite is accepted.
-- The new user is not signed in yet, so no session could pass the member policies.
CREATE OR REPLACE FUNCTION apply_invitation_cases(p_invitation_id TEXT) RETURNS INT
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_count INT;
BEGIN
    INSERT INTO case_members (case_id, user_id, added_by)
    SELECT c.case_id, i.user_id, i.invited_by
    FROM invitations i JOIN cases c ON c.case_id = ANY(i.case_ids)
    WHERE i.id = p_invitation_id AND i.purpose = 'invite' AND i.status = 'accepted'
      AND i.user_id IS NOT NULL
    ON CONFLICT (case_id, user_id) DO NOTHING;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END $$;

-- Only an Admin reads the audit log; anyone may add to it.
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS audit_admin_read ON audit_log;
CREATE POLICY audit_admin_read ON audit_log FOR SELECT USING ((SELECT app_is_admin()));
DROP POLICY IF EXISTS audit_append ON audit_log;
CREATE POLICY audit_append ON audit_log FOR INSERT WITH CHECK (TRUE);

REVOKE ALL ON FUNCTION app_role_of(TEXT), app_is_admin(), app_case_access(TEXT), app_my_case_ids(TEXT[]),
    app_permitted_case_id(), admin_list_cases(), admin_transfer_case(TEXT, TEXT, BOOLEAN),
    apply_invitation_cases(TEXT), enforce_search_membership() FROM PUBLIC;
