-- 003_rls_search_functions.sql
-- RLS-safe SECURITY DEFINER search functions unlocking GIN (tsv) and pg_trgm indexes.
--
-- Why: Under forced RLS on `passages` and `legal_documents`, PostgreSQL refuses to push
-- non-LEAKPROOF operators (@@, %, <=>, &&) into index scans for `justitia_app`, causing
-- sequential scans (~360-450 ms vs ~5 ms GIN). These functions are owned by the schema
-- owner (`postgres`), pin `search_path`, read `app.current_case_id` from the caller's
-- transaction-local session context, and explicitly enforce the identical case-isolation
-- predicate inside the function body. Forced RLS remains active for all direct SQL.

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


CREATE OR REPLACE FUNCTION search_legal_documents_trgm(
    p_query       TEXT,
    p_exclude_ids TEXT[] DEFAULT '{}',
    p_limit       INT DEFAULT 10
)
RETURNS TABLE (
    doc_id                 TEXT,
    source_type            TEXT,
    library_scope          TEXT,
    jurisdiction           TEXT,
    authority_tier         TEXT,
    court                  TEXT,
    division               TEXT,
    case_title             TEXT,
    case_number            TEXT,
    case_numbers           TEXT[],
    citation               TEXT,
    neutral_citation       TEXT,
    citation_display       TEXT,
    cnr                    TEXT,
    judgment_date          TEXT,
    year                   INT,
    outcome_line           TEXT,
    outcome_tags           TEXT[],
    statute_refs_canonical TEXT[],
    has_headnote           BOOLEAN,
    language               TEXT,
    ocr_quality            REAL,
    match_type             TEXT,
    score                  REAL
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_case_id   TEXT;
    v_ilike_pat TEXT;
    v_excl      TEXT[];
BEGIN
    IF p_query IS NULL OR btrim(p_query) = '' OR p_limit IS NULL OR p_limit <= 0 THEN
        RETURN;
    END IF;

    v_case_id := NULLIF(current_setting('app.current_case_id', true), '');
    v_ilike_pat := '%' || p_query || '%';
    v_excl := COALESCE(p_exclude_ids, '{}'::text[]);

    RETURN QUERY
    SELECT d.doc_id,
           d.source_type,
           d.library_scope,
           d.jurisdiction,
           d.authority_tier,
           d.court,
           d.division,
           d.case_title,
           d.case_number,
           d.case_numbers,
           d.citation,
           d.neutral_citation,
           d.citation_display,
           d.cnr,
           d.judgment_date,
           d.year,
           d.outcome_line,
           d.outcome_tags,
           d.statute_refs_canonical,
           d.has_headnote,
           d.language,
           d.ocr_quality,
           'trigram'::text AS match_type,
           GREATEST(
               COALESCE(similarity(d.citation, p_query), 0),
               COALESCE(similarity(d.neutral_citation, p_query), 0),
               COALESCE(similarity(d.case_number, p_query), 0),
               COALESCE(similarity(d.case_title, p_query), 0)
           )::real AS score
    FROM legal_documents d
    WHERE (
              d.library_scope = 'shared_base'
              OR (
                  d.library_scope = 'case'
                  AND d.case_id IS NOT NULL
                  AND d.case_id = v_case_id
              )
          )
      AND (
              d.citation % p_query
              OR d.neutral_citation % p_query
              OR d.case_number % p_query
              OR d.case_title % p_query
              OR d.citation ILIKE v_ilike_pat
              OR d.neutral_citation ILIKE v_ilike_pat
              OR d.case_number ILIKE v_ilike_pat
              OR d.case_title ILIKE v_ilike_pat
          )
      AND NOT (d.doc_id = ANY(v_excl))
    ORDER BY (
                 COALESCE(d.citation ILIKE v_ilike_pat, FALSE)
                 OR COALESCE(d.neutral_citation ILIKE v_ilike_pat, FALSE)
                 OR COALESCE(d.case_number ILIKE v_ilike_pat, FALSE)
                 OR COALESCE(d.case_title ILIKE v_ilike_pat, FALSE)
             ) DESC,
             score DESC,
             CASE d.authority_tier
                 WHEN 'bd_ad' THEN 1
                 WHEN 'bd_sc' THEN 2
                 WHEN 'bd_hcd' THEN 3
                 WHEN 'in_sc_persuasive' THEN 4
                 WHEN 'bd_statute' THEN 1
                 WHEN 'in_statute_2023' THEN 5
                 ELSE 6
             END ASC,
             d.year DESC NULLS LAST
    LIMIT p_limit;
END;
$$;

REVOKE ALL ON FUNCTION search_legal_documents_trgm(TEXT, TEXT[], INT) FROM PUBLIC;
