-- 001_legal_library_schema.sql
-- Justitia Phase 2 (Milestone 2.1): Core Legal Library Schema, Graph Tables & RLS
-- Requirements: FR-61, FR-63, FR-66, NFR-02, NFR-18
-- Fully idempotent: safe to re-run without dropping existing data.

-- =============================================================================
-- Extensions
-- =============================================================================
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- =============================================================================
-- Provisions & Versioned Statutory History
-- =============================================================================
CREATE TABLE IF NOT EXISTS legal_provisions (
    provision_id          TEXT PRIMARY KEY,
    act_key               TEXT NOT NULL,
    act_title             TEXT NOT NULL,
    canonical_act         TEXT NOT NULL,
    canonical_section_key TEXT,
    jurisdiction          TEXT NOT NULL,
    authority_tier        TEXT NOT NULL,
    unit                  TEXT NOT NULL DEFAULT 'section',
    section               TEXT,
    title                 TEXT,
    chapter               TEXT,
    library_scope         TEXT NOT NULL DEFAULT 'shared_base'
                          CHECK (library_scope IN ('shared_base', 'org_private', 'case'))
);

CREATE TABLE IF NOT EXISTS provision_versions (
    version_id            TEXT PRIMARY KEY,
    provision_id          TEXT NOT NULL REFERENCES legal_provisions(provision_id) ON DELETE CASCADE,
    status                TEXT NOT NULL,
    act_status            TEXT,
    effective_from        DATE,
    effective_to          DATE,
    retrieved_at          TIMESTAMPTZ,
    version_note          TEXT,
    source_url            TEXT,
    sha256                TEXT,
    parse_ok              BOOLEAN NOT NULL DEFAULT TRUE,
    has_text              BOOLEAN NOT NULL DEFAULT TRUE,
    amendment_footnotes   JSONB NOT NULL DEFAULT '[]'::jsonb,
    amended_text_markers  JSONB NOT NULL DEFAULT '[]'::jsonb,
    concordance_ids       TEXT[] NOT NULL DEFAULT '{}',
    continuation_urls     TEXT[] NOT NULL DEFAULT '{}',
    continuation_ids      TEXT[] NOT NULL DEFAULT '{}',
    chunk_count           INT NOT NULL DEFAULT 0,
    supersedes_version_id TEXT NULL REFERENCES provision_versions(version_id)
);

-- =============================================================================
-- Statutory Concordance Edges (IPC <-> BNS, CrPC <-> BNSS, IEA <-> BSA)
-- =============================================================================
-- No hard FK on bd_equivalent_provision_id so unlinked/omitted refs never fail ingestion.
CREATE TABLE IF NOT EXISTS concordance_edges (
    id                         TEXT PRIMARY KEY,
    table_name                 TEXT NOT NULL,
    jurisdiction               TEXT NOT NULL DEFAULT 'IN',
    status                     TEXT NOT NULL,
    old_act                    TEXT,
    old_section                TEXT,
    old_provision              TEXT,
    old_title                  TEXT,
    old_statute_id             TEXT,
    old_chapter                TEXT,
    new_act                    TEXT,
    new_section                TEXT,
    new_provision              TEXT,
    new_title                  TEXT,
    new_statute_id             TEXT,
    new_chapter                TEXT,
    canonical_section_key      TEXT,
    bd_equivalent_provision_id TEXT,
    source_url                 TEXT,
    retrieved_at               TIMESTAMPTZ,
    provenance                 TEXT
);

-- =============================================================================
-- Legal Documents (Judgments & Case Documents)
-- =============================================================================
-- judgment_date is intentionally TEXT because BD/IN source formats are DD.MM.YYYY / DD-MM-YYYY.
CREATE TABLE IF NOT EXISTS legal_documents (
    doc_id                 TEXT PRIMARY KEY,
    source_type            TEXT NOT NULL DEFAULT 'judgment'
                           CHECK (source_type IN ('judgment', 'statute', 'case_doc')),
    library_scope          TEXT NOT NULL DEFAULT 'shared_base'
                           CHECK (library_scope IN ('shared_base', 'org_private', 'case')),
    case_id                TEXT NULL,
    jurisdiction           TEXT NOT NULL,
    authority_tier         TEXT NOT NULL,
    court                  TEXT,
    division               TEXT,
    file                   TEXT,
    case_title             TEXT NOT NULL,
    case_number            TEXT,
    case_numbers           TEXT[] NOT NULL DEFAULT '{}',
    citation               TEXT,
    neutral_citation       TEXT,
    citation_display       TEXT NOT NULL,
    cnr                    TEXT,
    judgment_date          TEXT,
    year                   INT,
    bench                  TEXT[] NOT NULL DEFAULT '{}',
    author_judge           TEXT,
    concurring_judges      TEXT[] NOT NULL DEFAULT '{}',
    parties                JSONB NOT NULL DEFAULT '[]'::jsonb,
    lower_court            JSONB,
    outcome_line           TEXT,
    disposal_nature        TEXT,
    disposition            TEXT,
    outcome_tags           TEXT[] NOT NULL DEFAULT '{}',
    statute_refs_raw       TEXT[] NOT NULL DEFAULT '{}',
    statute_refs_canonical TEXT[] NOT NULL DEFAULT '{}',
    cited_cases            JSONB NOT NULL DEFAULT '[]'::jsonb,
    language               TEXT NOT NULL DEFAULT 'en',
    pages                  INT,
    ocr_quality            REAL,
    has_headnote           BOOLEAN NOT NULL DEFAULT FALSE,
    span_strategy          TEXT NOT NULL DEFAULT 'none',
    source_url             TEXT,
    sha256                 TEXT,
    provenance             TEXT,
    license                TEXT,
    attribution            TEXT,
    body_chunk_count       INT NOT NULL DEFAULT 0,
    headnote_chunk_count   INT NOT NULL DEFAULT 0,
    CHECK (library_scope <> 'case' OR case_id IS NOT NULL)
);

-- =============================================================================
-- Passages (Chunks with FTS tsvector + pgvector halfvec(1024))
-- =============================================================================
-- No FK on doc_id because statute passages store provision_id in doc_id.
-- 'simple' FTS config preserves Bangla Unicode, legal section tokens, and citations.
CREATE TABLE IF NOT EXISTS passages (
    passage_id                  TEXT PRIMARY KEY,
    doc_id                      TEXT NOT NULL,
    source_type                 TEXT NOT NULL
                                CHECK (source_type IN ('statute', 'judgment', 'case_doc')),
    library_scope               TEXT NOT NULL DEFAULT 'shared_base'
                                CHECK (library_scope IN ('shared_base', 'org_private', 'case')),
    case_id                     TEXT NULL,
    jurisdiction                TEXT NOT NULL,
    authority_tier              TEXT NOT NULL,
    language                    TEXT NOT NULL DEFAULT 'en'
                                CHECK (language IN ('en', 'bn', 'mixed')),
    text                        TEXT NOT NULL,
    embed_text                  TEXT NOT NULL,
    source_record_id            TEXT NOT NULL,
    source_field                TEXT NOT NULL
                                CHECK (source_field IN ('text', 'body', 'headnote')),
    char_start                  INT NOT NULL,
    char_end                    INT NOT NULL,
    text_sha256                 TEXT NOT NULL,
    chunk_index                 INT NOT NULL,
    token_count_est             INT NOT NULL,
    chunk_role                  TEXT NOT NULL,
    is_authoritative_court_text BOOLEAN NOT NULL DEFAULT TRUE,
    is_disposition              BOOLEAN NOT NULL DEFAULT FALSE,
    citation_display            TEXT NOT NULL,
    citation_meta               JSONB NOT NULL DEFAULT '{}'::jsonb,
    provision_id                TEXT NULL REFERENCES legal_provisions(provision_id) ON DELETE SET NULL,
    version_id                  TEXT NULL REFERENCES provision_versions(version_id) ON DELETE SET NULL,
    canonical_section_keys      TEXT[] NOT NULL DEFAULT '{}',
    doc_statute_keys            TEXT[] NOT NULL DEFAULT '{}',
    cited_cases_chunk           TEXT[] NOT NULL DEFAULT '{}',
    outcome_tags                TEXT[] NOT NULL DEFAULT '{}',
    year                        INT,
    ocr_quality                 REAL,
    tsv                         tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(embed_text, ''))) STORED,
    embedding                   halfvec(1024),
    CHECK (library_scope <> 'case' OR case_id IS NOT NULL)
);

-- =============================================================================
-- Relational Graph Tables
-- =============================================================================
CREATE TABLE IF NOT EXISTS passage_statute_refs (
    passage_id            TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    canonical_section_key TEXT NOT NULL,
    is_chunk_level        BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (passage_id, canonical_section_key)
);

CREATE TABLE IF NOT EXISTS passage_cited_cases (
    id             BIGSERIAL PRIMARY KEY,
    passage_id     TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    doc_id         TEXT NOT NULL,
    cited_citation TEXT NOT NULL,
    cited_case_name TEXT,
    reporter       TEXT,
    is_chunk_level BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (passage_id, cited_citation)
);

-- No hard FK on src_provision_id/dst_provision_id because external concordance IDs
-- (e.g., in_ipc_1860:*) are not stored in legal_provisions.
CREATE TABLE IF NOT EXISTS provision_relations (
    src_provision_id TEXT NOT NULL,
    rel_type         TEXT NOT NULL
                     CHECK (rel_type IN ('HAS_EXCEPTION', 'CONCORDANCE_OF', 'AMENDS')),
    dst_provision_id TEXT NOT NULL,
    metadata         JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (src_provision_id, rel_type, dst_provision_id)
);

-- =============================================================================
-- Indexes
-- =============================================================================
-- legal_provisions
CREATE INDEX IF NOT EXISTS idx_legal_provisions_canon_jur
    ON legal_provisions (canonical_section_key, jurisdiction);
CREATE INDEX IF NOT EXISTS idx_legal_provisions_act_section
    ON legal_provisions (act_key, section);

-- provision_versions
CREATE INDEX IF NOT EXISTS idx_provision_versions_prov_dates
    ON provision_versions (provision_id, effective_from, effective_to);

-- concordance_edges
CREATE INDEX IF NOT EXISTS idx_concordance_old_statute_id
    ON concordance_edges (old_statute_id);
CREATE INDEX IF NOT EXISTS idx_concordance_new_statute_id
    ON concordance_edges (new_statute_id);
CREATE INDEX IF NOT EXISTS idx_concordance_bd_equiv
    ON concordance_edges (bd_equivalent_provision_id);
CREATE INDEX IF NOT EXISTS idx_concordance_canon_key
    ON concordance_edges (canonical_section_key);

-- legal_documents
CREATE INDEX IF NOT EXISTS idx_legal_documents_citation_trgm
    ON legal_documents USING gin (citation gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_legal_documents_neutral_citation_trgm
    ON legal_documents USING gin (neutral_citation gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_legal_documents_case_number_trgm
    ON legal_documents USING gin (case_number gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_legal_documents_case_title_trgm
    ON legal_documents USING gin (case_title gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_legal_documents_scope_case
    ON legal_documents (library_scope, case_id);
CREATE INDEX IF NOT EXISTS idx_legal_documents_jur_tier_year
    ON legal_documents (jurisdiction, authority_tier, year DESC);
CREATE INDEX IF NOT EXISTS idx_legal_documents_statute_refs_gin
    ON legal_documents USING gin (statute_refs_canonical);
CREATE INDEX IF NOT EXISTS idx_legal_documents_outcome_tags_gin
    ON legal_documents USING gin (outcome_tags);

-- passages
CREATE INDEX IF NOT EXISTS idx_passages_tsv_gin
    ON passages USING gin (tsv);
CREATE INDEX IF NOT EXISTS idx_passages_canon_keys_gin
    ON passages USING gin (canonical_section_keys);
CREATE INDEX IF NOT EXISTS idx_passages_doc_statute_keys_gin
    ON passages USING gin (doc_statute_keys);
CREATE INDEX IF NOT EXISTS idx_passages_outcome_tags_gin
    ON passages USING gin (outcome_tags);
CREATE INDEX IF NOT EXISTS idx_passages_scope_case
    ON passages (library_scope, case_id);
CREATE INDEX IF NOT EXISTS idx_passages_provision_id
    ON passages (provision_id);
CREATE INDEX IF NOT EXISTS idx_passages_doc_field_chunk
    ON passages (doc_id, source_field, chunk_index);
CREATE INDEX IF NOT EXISTS idx_passages_jur_tier_year
    ON passages (jurisdiction, authority_tier, year);

-- relational graph tables
CREATE INDEX IF NOT EXISTS idx_passage_statute_refs_key_passage
    ON passage_statute_refs (canonical_section_key, passage_id);
CREATE INDEX IF NOT EXISTS idx_passage_cited_cases_doc_id
    ON passage_cited_cases (doc_id);
CREATE INDEX IF NOT EXISTS idx_passage_cited_cases_citation
    ON passage_cited_cases (cited_citation);
CREATE INDEX IF NOT EXISTS idx_passage_cited_cases_passage_id
    ON passage_cited_cases (passage_id);
CREATE INDEX IF NOT EXISTS idx_provision_relations_dst_type
    ON provision_relations (dst_provision_id, rel_type);

-- =============================================================================
-- Row-Level Security (NFR-02)
-- =============================================================================
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
ALTER TABLE passages FORCE ROW LEVEL SECURITY;

ALTER TABLE legal_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE legal_documents FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS passages_case_isolation ON passages;
CREATE POLICY passages_case_isolation ON passages
    FOR ALL
    USING (
        library_scope = 'shared_base'
        OR (
            library_scope = 'case'
            AND case_id IS NOT NULL
            AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
        )
    )
    WITH CHECK (
        library_scope = 'shared_base'
        OR (
            library_scope = 'case'
            AND case_id IS NOT NULL
            AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
        )
    );

DROP POLICY IF EXISTS legal_documents_case_isolation ON legal_documents;
CREATE POLICY legal_documents_case_isolation ON legal_documents
    FOR ALL
    USING (
        library_scope = 'shared_base'
        OR (
            library_scope = 'case'
            AND case_id IS NOT NULL
            AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
        )
    )
    WITH CHECK (
        library_scope = 'shared_base'
        OR (
            library_scope = 'case'
            AND case_id IS NOT NULL
            AND case_id = NULLIF(current_setting('app.current_case_id', true), '')
        )
    );
