-- 004_dense_search_function.sql
-- RLS-safe SECURITY DEFINER dense vector search function using halfvec HNSW index.
--
-- Why: Under forced RLS on `passages`, PostgreSQL treats pgvector `<=>` as non-LEAKPROOF
-- and refuses to use `idx_passages_embedding_hnsw` for `justitia_app`. This function is
-- owned by `postgres`, pins `search_path`, sets transaction-local `hnsw.ef_search`, reads
-- `app.current_case_id` from the caller's session context, and explicitly enforces the
-- identical case-isolation predicate inside the function body.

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
