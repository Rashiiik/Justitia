-- 005_case_workspace_schema.sql
-- Justitia Phase 3 (Milestone 3.1): Case Workspace Schema, Forced RLS & Local-Only Guard
-- Requirements: FR-18-FR-22, FR-24, FR-29, FR-30, FR-72, NFR-02, NFR-05
-- Fully idempotent: safe to re-run without dropping existing data.
-- Note: Do NOT add hard FKs to a future `users` table so auth integrates cleanly.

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
    role     TEXT NOT NULL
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
-- Forced Row-Level Security on All Case Workspace Tables (NFR-02)
-- =============================================================================
ALTER TABLE cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE cases FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS cases_case_isolation ON cases;
CREATE POLICY cases_case_isolation ON cases
    FOR ALL
    USING (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    )
    WITH CHECK (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    );

ALTER TABLE case_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_members FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS case_members_case_isolation ON case_members;
CREATE POLICY case_members_case_isolation ON case_members
    FOR ALL
    USING (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    )
    WITH CHECK (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    );

ALTER TABLE case_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_documents FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS case_documents_case_isolation ON case_documents;
CREATE POLICY case_documents_case_isolation ON case_documents
    FOR ALL
    USING (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    )
    WITH CHECK (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    );

ALTER TABLE case_document_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_document_pages FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS case_document_pages_case_isolation ON case_document_pages;
CREATE POLICY case_document_pages_case_isolation ON case_document_pages
    FOR ALL
    USING (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    )
    WITH CHECK (
        case_id IS NOT NULL
        AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
    );

-- =============================================================================
-- Local-Only Exclusion Flag on Shared Retrieval Tables (FR-29)
-- =============================================================================
ALTER TABLE legal_documents
    ADD COLUMN IF NOT EXISTS is_local_only BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE passages
    ADD COLUMN IF NOT EXISTS is_local_only BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_passages_case_local
    ON passages (case_id, is_local_only)
    WHERE library_scope = 'case';

-- Replace existing search functions in place (exact same signatures & return types)
-- so local_only passages are unconditionally excluded from retrieval/LLM context.
CREATE OR REPLACE FUNCTION search_passages_lexical(
    p_query                  TEXT,
    p_authoritative_only     BOOLEAN DEFAULT TRUE,
    p_jurisdiction           TEXT DEFAULT NULL,
    p_source_type            TEXT DEFAULT NULL,
    p_authority_tiers        TEXT[] DEFAULT NULL,
    p_language               TEXT DEFAULT NULL,
    p_year_from              INT DEFAULT NULL,
    p_year_to                INT DEFAULT NULL,
    p_outcome_tags           TEXT[] DEFAULT NULL,
    p_canonical_section_keys TEXT[] DEFAULT NULL,
    p_chunk_role             TEXT DEFAULT NULL,
    p_limit                  INT DEFAULT 30
)
RETURNS TABLE (
    passage_id                  TEXT,
    doc_id                      TEXT,
    source_type                 TEXT,
    library_scope               TEXT,
    jurisdiction                TEXT,
    authority_tier              TEXT,
    language                    TEXT,
    text                        TEXT,
    embed_text                  TEXT,
    source_record_id            TEXT,
    source_field                TEXT,
    char_start                  INT,
    char_end                    INT,
    text_sha256                 TEXT,
    chunk_index                 INT,
    token_count_est             INT,
    chunk_role                  TEXT,
    is_authoritative_court_text BOOLEAN,
    is_disposition              BOOLEAN,
    citation_display            TEXT,
    citation_meta               JSONB,
    provision_id                TEXT,
    version_id                  TEXT,
    canonical_section_keys      TEXT[],
    doc_statute_keys            TEXT[],
    cited_cases_chunk           TEXT[],
    outcome_tags                TEXT[],
    year                        INT,
    ocr_quality                 REAL,
    score                       REAL
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_tsq     tsquery;
    v_case_id TEXT;
BEGIN
    IF p_query IS NULL OR btrim(p_query) = '' OR p_limit IS NULL OR p_limit <= 0 THEN
        RETURN;
    END IF;

    v_tsq := websearch_to_tsquery('simple', p_query);
    IF v_tsq IS NULL OR v_tsq = ''::tsquery THEN
        RETURN;
    END IF;

    v_case_id := NULLIF(current_setting('app.current_case_id', true), '');

    RETURN QUERY
    SELECT p.passage_id,
           p.doc_id,
           p.source_type,
           p.library_scope,
           p.jurisdiction,
           p.authority_tier,
           p.language,
           p.text,
           p.embed_text,
           p.source_record_id,
           p.source_field,
           p.char_start,
           p.char_end,
           p.text_sha256,
           p.chunk_index,
           p.token_count_est,
           p.chunk_role,
           p.is_authoritative_court_text,
           p.is_disposition,
           p.citation_display,
           p.citation_meta,
           p.provision_id,
           p.version_id,
           p.canonical_section_keys,
           p.doc_statute_keys,
           p.cited_cases_chunk,
           p.outcome_tags,
           p.year,
           p.ocr_quality,
           ts_rank_cd(p.tsv, v_tsq)::real AS score
    FROM passages p
    WHERE p.tsv @@ v_tsq
      AND p.is_local_only = FALSE
      AND (
          p.library_scope = 'shared_base'
          OR (
              p.library_scope = 'case'
              AND p.case_id IS NOT NULL
              AND p.case_id = v_case_id
          )
      )
      AND (NOT COALESCE(p_authoritative_only, TRUE) OR p.is_authoritative_court_text = TRUE)
      AND (p_jurisdiction IS NULL OR upper(p.jurisdiction) = upper(p_jurisdiction))
      AND (p_source_type IS NULL OR p.source_type = p_source_type)
      AND (p_authority_tiers IS NULL OR p.authority_tier = ANY(p_authority_tiers))
      AND (p_language IS NULL OR p.language = p_language)
      AND (p_year_from IS NULL OR p.year >= p_year_from)
      AND (p_year_to IS NULL OR p.year <= p_year_to)
      AND (p_outcome_tags IS NULL OR p.outcome_tags && p_outcome_tags)
      AND (p_canonical_section_keys IS NULL OR p.canonical_section_keys && p_canonical_section_keys)
      AND (p_chunk_role IS NULL OR p.chunk_role = p_chunk_role)
    ORDER BY score DESC,
             CASE p.authority_tier
                 WHEN 'bd_ad' THEN 1
                 WHEN 'bd_sc' THEN 2
                 WHEN 'bd_hcd' THEN 3
                 WHEN 'in_sc_persuasive' THEN 4
                 WHEN 'bd_statute' THEN 1
                 WHEN 'in_statute_2023' THEN 5
                 ELSE 6
             END ASC,
             p.year DESC NULLS LAST
    LIMIT p_limit;
END;
$$;

REVOKE ALL ON FUNCTION search_passages_lexical(
    TEXT, BOOLEAN, TEXT, TEXT, TEXT[], TEXT, INT, INT, TEXT[], TEXT[], TEXT, INT
) FROM PUBLIC;

CREATE OR REPLACE FUNCTION search_passages_dense(
    p_query_embedding        halfvec(1024),
    p_authoritative_only     BOOLEAN DEFAULT TRUE,
    p_jurisdiction           TEXT DEFAULT NULL,
    p_source_type            TEXT DEFAULT NULL,
    p_authority_tiers        TEXT[] DEFAULT NULL,
    p_language               TEXT DEFAULT NULL,
    p_year_from              INT DEFAULT NULL,
    p_year_to                INT DEFAULT NULL,
    p_outcome_tags           TEXT[] DEFAULT NULL,
    p_canonical_section_keys TEXT[] DEFAULT NULL,
    p_chunk_role             TEXT DEFAULT NULL,
    p_ef_search              INT DEFAULT 64,
    p_limit                  INT DEFAULT 40
)
RETURNS TABLE (
    passage_id                  TEXT,
    doc_id                      TEXT,
    source_type                 TEXT,
    library_scope               TEXT,
    jurisdiction                TEXT,
    authority_tier              TEXT,
    language                    TEXT,
    text                        TEXT,
    embed_text                  TEXT,
    source_record_id            TEXT,
    source_field                TEXT,
    char_start                  INT,
    char_end                    INT,
    text_sha256                 TEXT,
    chunk_index                 INT,
    token_count_est             INT,
    chunk_role                  TEXT,
    is_authoritative_court_text BOOLEAN,
    is_disposition              BOOLEAN,
    citation_display            TEXT,
    citation_meta               JSONB,
    provision_id                TEXT,
    version_id                  TEXT,
    canonical_section_keys      TEXT[],
    doc_statute_keys            TEXT[],
    cited_cases_chunk           TEXT[],
    outcome_tags                TEXT[],
    year                        INT,
    ocr_quality                 REAL,
    score                       REAL
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_case_id TEXT;
BEGIN
    IF p_query_embedding IS NULL OR p_limit IS NULL OR p_limit <= 0 THEN
        RETURN;
    END IF;

    PERFORM set_config('hnsw.ef_search', GREATEST(1, COALESCE(p_ef_search, 64))::text, true);
    v_case_id := NULLIF(current_setting('app.current_case_id', true), '');

    RETURN QUERY
    SELECT p.passage_id,
           p.doc_id,
           p.source_type,
           p.library_scope,
           p.jurisdiction,
           p.authority_tier,
           p.language,
           p.text,
           p.embed_text,
           p.source_record_id,
           p.source_field,
           p.char_start,
           p.char_end,
           p.text_sha256,
           p.chunk_index,
           p.token_count_est,
           p.chunk_role,
           p.is_authoritative_court_text,
           p.is_disposition,
           p.citation_display,
           p.citation_meta,
           p.provision_id,
           p.version_id,
           p.canonical_section_keys,
           p.doc_statute_keys,
           p.cited_cases_chunk,
           p.outcome_tags,
           p.year,
           p.ocr_quality,
           (1.0 - (p.embedding <=> p_query_embedding))::real AS score
    FROM passages p
    WHERE p.embedding IS NOT NULL
      AND p.is_local_only = FALSE
      AND (
          p.library_scope = 'shared_base'
          OR (
              p.library_scope = 'case'
              AND p.case_id IS NOT NULL
              AND p.case_id = v_case_id
          )
      )
      AND (NOT COALESCE(p_authoritative_only, TRUE) OR p.is_authoritative_court_text = TRUE)
      AND (p_jurisdiction IS NULL OR upper(p.jurisdiction) = upper(p_jurisdiction))
      AND (p_source_type IS NULL OR p.source_type = p_source_type)
      AND (p_authority_tiers IS NULL OR p.authority_tier = ANY(p_authority_tiers))
      AND (p_language IS NULL OR p.language = p_language)
      AND (p_year_from IS NULL OR p.year >= p_year_from)
      AND (p_year_to IS NULL OR p.year <= p_year_to)
      AND (p_outcome_tags IS NULL OR p.outcome_tags && p_outcome_tags)
      AND (p_canonical_section_keys IS NULL OR p.canonical_section_keys && p_canonical_section_keys)
      AND (p_chunk_role IS NULL OR p.chunk_role = p_chunk_role)
    ORDER BY p.embedding <=> p_query_embedding ASC
    LIMIT p_limit;
END;
$$;

REVOKE ALL ON FUNCTION search_passages_dense(
    halfvec(1024), BOOLEAN, TEXT, TEXT, TEXT[], TEXT, INT, INT, TEXT[], TEXT[], TEXT, INT, INT
) FROM PUBLIC;

-- =============================================================================
-- RLS-Safe Case Listing Function for Assigned Cases & Progress (FR-20)
-- =============================================================================
CREATE OR REPLACE FUNCTION list_user_cases(
    p_user_id TEXT
)
RETURNS TABLE (
    case_id            TEXT,
    name               TEXT,
    thana              TEXT,
    district           TEXT,
    court              TEXT,
    case_numbers       TEXT[],
    incident_date      DATE,
    fir_date           DATE,
    charge_sheet_date  DATE,
    charge_framed_date DATE,
    relevant_dates     JSONB,
    charged_sections   TEXT[],
    jurisdiction       TEXT,
    status             TEXT,
    owner_user_id      TEXT,
    created_at         TIMESTAMPTZ,
    updated_at         TIMESTAMPTZ,
    closed_at          TIMESTAMPTZ,
    total_docs         INT,
    queued_docs        INT,
    processing_docs    INT,
    needs_review_docs  INT,
    done_docs          INT,
    failed_docs        INT
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF p_user_id IS NULL OR btrim(p_user_id) = '' THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT c.case_id,
           c.name,
           c.thana,
           c.district,
           c.court,
           c.case_numbers,
           c.incident_date,
           c.fir_date,
           c.charge_sheet_date,
           c.charge_framed_date,
           c.relevant_dates,
           c.charged_sections,
           c.jurisdiction,
           c.status,
           c.owner_user_id,
           c.created_at,
           c.updated_at,
           c.closed_at,
           COUNT(d.doc_id)::int AS total_docs,
           COUNT(*) FILTER (WHERE d.status = 'queued')::int AS queued_docs,
           COUNT(*) FILTER (WHERE d.status = 'processing')::int AS processing_docs,
           COUNT(*) FILTER (WHERE d.status = 'needs_review')::int AS needs_review_docs,
           COUNT(*) FILTER (WHERE d.status = 'done')::int AS done_docs,
           COUNT(*) FILTER (WHERE d.status = 'failed')::int AS failed_docs
    FROM cases c
    LEFT JOIN case_documents d
        ON d.case_id = c.case_id
    WHERE c.owner_user_id = p_user_id
       OR EXISTS (
           SELECT 1
           FROM case_members m
           WHERE m.case_id = c.case_id
             AND m.user_id = p_user_id
       )
    GROUP BY c.case_id
    ORDER BY c.updated_at DESC;
END;
$$;

REVOKE ALL ON FUNCTION list_user_cases(TEXT) FROM PUBLIC;
