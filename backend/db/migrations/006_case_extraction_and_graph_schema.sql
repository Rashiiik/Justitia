-- 006_case_extraction_and_graph_schema.sql
-- Justitia Phase 3 (Milestone 3.3–3.5): Extraction, Case Knowledge Graph & Analysis Schema
-- Requirements: FR-32–FR-41, FR-56–FR-57, FR-71, FR-73, NFR-02, NFR-05, NFR-11, NFR-12, NFR-20
-- Fully idempotent: safe to re-run without dropping existing data.

-- =============================================================================
-- Extraction Runs & Checkpointed Per-Passage Extractions (FR-32–34, FR-71, FR-73)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_extraction_runs (
    run_id             TEXT PRIMARY KEY,
    case_id            TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    model              TEXT NOT NULL,
    prompt_version     TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'running'
                       CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    stop_reason        TEXT,
    total_passages     INT NOT NULL DEFAULT 0,
    completed_passages INT NOT NULL DEFAULT 0,
    failed_passages    INT NOT NULL DEFAULT 0,
    skipped_local_only INT NOT NULL DEFAULT 0,
    items_submitted    INT NOT NULL DEFAULT 0,
    items_verified     INT NOT NULL DEFAULT 0,
    items_rejected     INT NOT NULL DEFAULT 0,
    prompt_tokens      INT NOT NULL DEFAULT 0,
    completion_tokens  INT NOT NULL DEFAULT 0,
    total_tokens       INT NOT NULL DEFAULT 0,
    total_latency_ms   REAL NOT NULL DEFAULT 0,
    started_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at       TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_case_extraction_runs_case_started
    ON case_extraction_runs (case_id, started_at DESC);

CREATE TABLE IF NOT EXISTS case_passage_extractions (
    extraction_id       TEXT PRIMARY KEY,
    case_id             TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    doc_id              TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    passage_id          TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    run_id              TEXT REFERENCES case_extraction_runs(run_id) ON DELETE SET NULL,
    passage_text_sha256 TEXT NOT NULL,
    model               TEXT NOT NULL,
    prompt_version      TEXT NOT NULL,
    status              TEXT NOT NULL
                        CHECK (status IN ('completed', 'failed')),
    error_message       TEXT,
    extracted_payload   JSONB NOT NULL DEFAULT '{}'::jsonb,
    rejected_items      JSONB NOT NULL DEFAULT '[]'::jsonb,
    context_snapshot    JSONB NOT NULL DEFAULT '{}'::jsonb,
    prompt_tokens       INT NOT NULL DEFAULT 0,
    completion_tokens   INT NOT NULL DEFAULT 0,
    total_tokens        INT NOT NULL DEFAULT 0,
    latency_ms          REAL NOT NULL DEFAULT 0,
    retries             INT NOT NULL DEFAULT 0,
    stop_reason         TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (case_id, passage_id, prompt_version)
);

CREATE INDEX IF NOT EXISTS idx_case_passage_extractions_case_doc
    ON case_passage_extractions (case_id, doc_id);
CREATE INDEX IF NOT EXISTS idx_case_passage_extractions_case_passage
    ON case_passage_extractions (case_id, passage_id);

-- =============================================================================
-- Case Knowledge Graph Nodes (Milestones 3.4 & 3.5; FR-35–FR-41)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_persons (
    person_id       TEXT PRIMARY KEY,
    case_id         TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    canonical_name  TEXT NOT NULL,
    aliases         TEXT[] NOT NULL DEFAULT '{}',
    role            TEXT NOT NULL DEFAULT 'unknown',
    party_side      TEXT NOT NULL DEFAULT 'unknown',
    designation     TEXT,
    source_mentions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_persons_case_name
    ON case_persons (case_id, canonical_name);

CREATE TABLE IF NOT EXISTS case_events (
    event_id        TEXT PRIMARY KEY,
    case_id         TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    label           TEXT NOT NULL,
    event_type      TEXT NOT NULL DEFAULT 'other',
    date_raw        TEXT,
    date_normalized DATE,
    date_precision  TEXT NOT NULL DEFAULT 'uncertain'
                    CHECK (date_precision IN ('exact', 'approximate', 'range', 'uncertain')),
    time_raw        TEXT,
    time_uncertain  BOOLEAN NOT NULL DEFAULT TRUE,
    location        TEXT,
    source_mentions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_events_case_date
    ON case_events (case_id, date_normalized NULLS LAST);

CREATE TABLE IF NOT EXISTS case_claims (
    claim_id          TEXT PRIMARY KEY,
    case_id           TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    doc_id            TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    passage_id        TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    speaker_person_id TEXT REFERENCES case_persons(person_id) ON DELETE SET NULL,
    speaker_name      TEXT,
    about_event_id    TEXT REFERENCES case_events(event_id) ON DELETE SET NULL,
    claim_text        TEXT NOT NULL,
    polarity          TEXT NOT NULL
                      CHECK (polarity IN ('affirms', 'denies')),
    basis             TEXT NOT NULL
                      CHECK (basis IN ('direct', 'hearsay', 'belief')),
    claim_status      TEXT NOT NULL DEFAULT 'alleged'
                      CHECK (claim_status IN ('alleged', 'disputed', 'admitted', 'unresolved')),
    quote             TEXT NOT NULL,
    quote_char_start  INT NOT NULL,
    quote_char_end    INT NOT NULL,
    citation_display  TEXT NOT NULL,
    metadata          JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_claims_case_doc
    ON case_claims (case_id, doc_id);
CREATE INDEX IF NOT EXISTS idx_case_claims_case_passage
    ON case_claims (case_id, passage_id);

CREATE TABLE IF NOT EXISTS case_evidence_items (
    evidence_id          TEXT PRIMARY KEY,
    case_id              TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    doc_id               TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    passage_id           TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    name                 TEXT NOT NULL,
    evidence_type        TEXT NOT NULL DEFAULT 'other',
    is_referenced_only   BOOLEAN NOT NULL DEFAULT FALSE,
    reference_identifier TEXT,
    description          TEXT,
    quote                TEXT NOT NULL,
    quote_char_start     INT NOT NULL,
    quote_char_end       INT NOT NULL,
    citation_display     TEXT NOT NULL,
    metadata             JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_evidence_items_case_doc
    ON case_evidence_items (case_id, doc_id);
CREATE INDEX IF NOT EXISTS idx_case_evidence_items_case_passage
    ON case_evidence_items (case_id, passage_id);

CREATE TABLE IF NOT EXISTS case_legal_refs (
    legal_ref_id          TEXT PRIMARY KEY,
    case_id               TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    doc_id                TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    passage_id            TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    raw_ref               TEXT NOT NULL,
    canonical_section_key TEXT,
    act_name              TEXT,
    section               TEXT,
    quote                 TEXT NOT NULL,
    quote_char_start      INT NOT NULL,
    quote_char_end        INT NOT NULL,
    citation_display      TEXT NOT NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_legal_refs_case_doc
    ON case_legal_refs (case_id, doc_id);
CREATE INDEX IF NOT EXISTS idx_case_legal_refs_case_passage
    ON case_legal_refs (case_id, passage_id);
CREATE INDEX IF NOT EXISTS idx_case_legal_refs_case_canon
    ON case_legal_refs (case_id, canonical_section_key);

-- =============================================================================
-- Case Knowledge Graph Edges & Deterministic Analysis Outputs (FR-35, FR-37–41)
-- =============================================================================
CREATE TABLE IF NOT EXISTS case_graph_edges (
    edge_id          TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    src_type         TEXT NOT NULL,
    src_id           TEXT NOT NULL,
    rel_type         TEXT NOT NULL
                     CHECK (rel_type IN (
                         'MAKES',
                         'DESCRIBES',
                         'ASSERTS',
                         'ALLEGED_TO_HAVE_PERFORMED',
                         'MENTIONS_EVIDENCE',
                         'CITES_LAW'
                     )),
    dst_type         TEXT NOT NULL,
    dst_id           TEXT NOT NULL,
    doc_id           TEXT NOT NULL REFERENCES case_documents(doc_id) ON DELETE CASCADE,
    passage_id       TEXT NOT NULL REFERENCES passages(passage_id) ON DELETE CASCADE,
    quote            TEXT NOT NULL,
    citation_display TEXT NOT NULL,
    metadata         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_graph_edges_case_rel
    ON case_graph_edges (case_id, rel_type);
CREATE INDEX IF NOT EXISTS idx_case_graph_edges_case_doc
    ON case_graph_edges (case_id, doc_id);
CREATE INDEX IF NOT EXISTS idx_case_graph_edges_case_passage
    ON case_graph_edges (case_id, passage_id);

CREATE TABLE IF NOT EXISTS case_claim_comparisons (
    comparison_id TEXT PRIMARY KEY,
    case_id       TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    claim_a_id    TEXT NOT NULL REFERENCES case_claims(claim_id) ON DELETE CASCADE,
    claim_b_id    TEXT NOT NULL REFERENCES case_claims(claim_id) ON DELETE CASCADE,
    event_id      TEXT REFERENCES case_events(event_id) ON DELETE SET NULL,
    relation      TEXT NOT NULL
                  CHECK (relation IN ('consistent', 'contradictory', 'different_detail')),
    reason        TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_claim_comparisons_case_rel
    ON case_claim_comparisons (case_id, relation);

CREATE TABLE IF NOT EXISTS case_gaps (
    gap_id           TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    gap_type         TEXT NOT NULL
                     CHECK (gap_type IN ('missing_document', 'legal_element_gap')),
    title            TEXT NOT NULL,
    description      TEXT NOT NULL,
    charged_section  TEXT,
    target_person_id TEXT REFERENCES case_persons(person_id) ON DELETE SET NULL,
    source_citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    severity         TEXT NOT NULL DEFAULT 'medium',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_gaps_case_type
    ON case_gaps (case_id, gap_type);

CREATE TABLE IF NOT EXISTS case_procedural_flags (
    flag_id          TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    flag_type        TEXT NOT NULL,
    title            TEXT NOT NULL,
    description      TEXT NOT NULL,
    severity         TEXT NOT NULL DEFAULT 'medium',
    metric_data      JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_case_procedural_flags_case_type
    ON case_procedural_flags (case_id, flag_type);

CREATE TABLE IF NOT EXISTS advocate_corrections (
    correction_id TEXT PRIMARY KEY,
    case_id       TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    target_type   TEXT NOT NULL,
    target_id     TEXT NOT NULL,
    action        TEXT NOT NULL
                  CHECK (action IN (
                      'edit',
                      'merge',
                      'split',
                      'status_override',
                      'link_add',
                      'link_remove',
                      'dismiss'
                  )),
    payload       JSONB NOT NULL DEFAULT '{}'::jsonb,
    note          TEXT,
    created_by    TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    reverted_at   TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_advocate_corrections_case_target
    ON advocate_corrections (case_id, target_type, target_id);

-- =============================================================================
-- Forced Row-Level Security on All 12 New Tables (NFR-02)
-- =============================================================================
DO $$
DECLARE
    t TEXT;
    tables TEXT[] := ARRAY[
        'case_extraction_runs',
        'case_passage_extractions',
        'case_persons',
        'case_events',
        'case_claims',
        'case_evidence_items',
        'case_legal_refs',
        'case_graph_edges',
        'case_claim_comparisons',
        'case_gaps',
        'case_procedural_flags',
        'advocate_corrections'
    ];
BEGIN
    FOREACH t IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS %I ON %I', t || '_case_isolation', t);
        EXECUTE format(
            'CREATE POLICY %I ON %I FOR ALL '
            'USING (case_id IS NOT NULL AND case_id = NULLIF(current_setting(''app.current_case_id'', true), '''')) '
            'WITH CHECK (case_id IS NOT NULL AND case_id = NULLIF(current_setting(''app.current_case_id'', true), ''''))',
            t || '_case_isolation',
            t
        );
    END LOOP;
END $$;
