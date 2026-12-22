-- 012_notifications_and_usage.sql
-- Justitia dashboard: in-app notifications and per-task research usage.
-- Requirements: FR-68, FR-73, FR-74, NFR-05, NFR-16

-- Ids only, no case text. Rows are written by the triggers below, never by the app role.
CREATE TABLE IF NOT EXISTS notifications (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id    TEXT REFERENCES cases(case_id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN (
                   'document_done', 'document_failed', 'pages_need_review',
                   'research_finished', 'research_stopped', 'arguments_flagged',
                   'library_updated', 'backup_finished', 'backup_failed')),
    target_id  TEXT,
    read_at    TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id, id DESC);

-- One row per research task: counts, timings and why it stopped (FR-73). The research
-- workflow writes it; the dashboard and the usage report read it.
CREATE TABLE IF NOT EXISTS research_tasks (
    task_id      TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    case_id      TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    started_by   TEXT REFERENCES users(id),
    status       TEXT NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued', 'running', 'finished', 'stopped', 'failed')),
    current_step TEXT,
    steps_used   INT NOT NULL DEFAULT 0,
    tokens_in    BIGINT NOT NULL DEFAULT 0,
    tokens_out   BIGINT NOT NULL DEFAULT 0,
    cost_usd     NUMERIC(12, 6) NOT NULL DEFAULT 0,
    latency_ms   BIGINT NOT NULL DEFAULT 0,
    stop_reason  TEXT CHECK (stop_reason IN ('sufficient', 'step_limit', 'budget', 'cancelled')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_research_tasks_case ON research_tasks (case_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_research_tasks_created ON research_tasks (created_at DESC);

ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS notifications_own_read ON notifications;
CREATE POLICY notifications_own_read ON notifications FOR SELECT USING (user_id = app_user_id());
DROP POLICY IF EXISTS notifications_own_update ON notifications;
CREATE POLICY notifications_own_update ON notifications FOR UPDATE
    USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());

-- Research is for advocates; Clerks have upload_only access and see none of it.
ALTER TABLE research_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_tasks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS research_tasks_advocates ON research_tasks;
CREATE POLICY research_tasks_advocates ON research_tasks FOR ALL
    USING (case_id IN (SELECT app_my_case_ids('{owner,edit}')))
    WITH CHECK (case_id IN (SELECT app_my_case_ids('{owner,edit}')));

CREATE OR REPLACE FUNCTION notify_case_members(p_case_id TEXT, p_kind TEXT, p_target_id TEXT, p_access TEXT[])
RETURNS VOID
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    INSERT INTO notifications (user_id, case_id, kind, target_id)
    SELECT m.user_id, m.case_id, p_kind, p_target_id
    FROM case_members m JOIN users u ON u.id = m.user_id
    WHERE m.case_id = p_case_id AND m.access = ANY(p_access) AND u.status = 'active'
$$;

-- Hanging this on the status change means the OCR worker needs no notification code.
CREATE OR REPLACE FUNCTION case_documents_notify() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    PERFORM notify_case_members(
        NEW.case_id,
        CASE NEW.status WHEN 'done' THEN 'document_done'
                        WHEN 'failed' THEN 'document_failed'
                        ELSE 'pages_need_review' END,
        NEW.doc_id, '{owner,edit,upload_only}');
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS case_documents_notify ON case_documents;
CREATE TRIGGER case_documents_notify AFTER UPDATE OF status ON case_documents
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('done', 'failed', 'needs_review'))
    EXECUTE FUNCTION case_documents_notify();

CREATE OR REPLACE FUNCTION research_tasks_notify() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    PERFORM notify_case_members(
        NEW.case_id,
        CASE NEW.status WHEN 'finished' THEN 'research_finished' ELSE 'research_stopped' END,
        NEW.task_id, '{owner,edit}');
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS research_tasks_notify ON research_tasks;
CREATE TRIGGER research_tasks_notify AFTER UPDATE OF status ON research_tasks
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('finished', 'stopped', 'failed'))
    EXECUTE FUNCTION research_tasks_notify();

-- Usage across every case, for the Admin only: ids, counts and timings (FR-74).
CREATE OR REPLACE FUNCTION admin_research_usage(p_from TIMESTAMPTZ, p_to TIMESTAMPTZ)
RETURNS TABLE (task_id TEXT, case_id TEXT, case_name TEXT, started_by TEXT, started_by_name TEXT, status TEXT,
               steps_used INT, tokens_in BIGINT, tokens_out BIGINT, cost_usd NUMERIC,
               latency_ms BIGINT, stop_reason TEXT, created_at TIMESTAMPTZ)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT t.task_id, t.case_id, c.name, t.started_by, u.name, t.status, t.steps_used, t.tokens_in,
           t.tokens_out, t.cost_usd, t.latency_ms, t.stop_reason, t.created_at
    FROM research_tasks t JOIN cases c USING (case_id) LEFT JOIN users u ON u.id = t.started_by
    WHERE app_is_admin() AND t.created_at >= p_from AND t.created_at < p_to
    ORDER BY t.created_at DESC
$$;

REVOKE ALL ON FUNCTION notify_case_members(TEXT, TEXT, TEXT, TEXT[]),
    admin_research_usage(TIMESTAMPTZ, TIMESTAMPTZ) FROM PUBLIC;
