"""Deterministic exact statute/citation lookup, relational graph expansion, and FTS.

All functions run inside `db_session(case_id=case_id, user_id=user_id)` so PostgreSQL Row-Level Security
(NFR-02) is enforced on every query.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from psycopg.rows import dict_row

from backend.db.connection import db_session
from backend.rag.chunking.normalize import normalize_statute_refs

_AUTHORITY_TIER_CASE_SQL = """
    CASE {alias}.authority_tier
        WHEN 'bd_ad' THEN 1
        WHEN 'bd_sc' THEN 2
        WHEN 'bd_hcd' THEN 3
        WHEN 'in_sc_persuasive' THEN 4
        WHEN 'bd_statute' THEN 1
        WHEN 'in_statute_2023' THEN 5
        ELSE 6
    END
"""


def _coerce_as_of_date(as_of_date: date | str | None) -> date | None:
    if as_of_date is None:
        return None
    if isinstance(as_of_date, date):
        return as_of_date
    return date.fromisoformat(as_of_date.strip())


def lookup_provision(
    section_key: str,
    jurisdiction: str = "BD",
    as_of_date: date | str | None = None,
    case_id: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Resolve a statutory provision, applicable version, structural chunks, and concordance."""
    raw = (section_key or "").strip()
    if not raw:
        return {
            "found": False,
            "provision": None,
            "version": None,
            "chunks": [],
            "chunks_by_role": {},
            "concordance": [],
            "relations": [],
        }

    target_date = _coerce_as_of_date(as_of_date)
    jur = jurisdiction.upper() if jurisdiction else None

    with db_session(case_id=case_id, user_id=user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            provision: dict[str, Any] | None = None

            # 1. Exact provision_id match (e.g., penal_code_1860:s300, in_bns_2023:s101)
            cur.execute(
                "SELECT * FROM legal_provisions WHERE provision_id = %s LIMIT 1",
                (raw,),
            )
            provision = cur.fetchone()

            # 2. Exact canonical_section_key match (e.g., penal_code:300, crpc:164)
            if provision is None:
                if jur:
                    cur.execute(
                        """
                        SELECT * FROM legal_provisions
                        WHERE lower(canonical_section_key) = lower(%s)
                          AND upper(jurisdiction) = %s
                        ORDER BY
                            CASE authority_tier WHEN 'bd_statute' THEN 1 ELSE 2 END,
                            provision_id ASC
                        LIMIT 1
                        """,
                        (raw, jur),
                    )
                    provision = cur.fetchone()
                if provision is None:
                    cur.execute(
                        """
                        SELECT * FROM legal_provisions
                        WHERE lower(canonical_section_key) = lower(%s)
                        ORDER BY
                            CASE WHEN upper(jurisdiction) = 'BD' THEN 1 ELSE 2 END,
                            provision_id ASC
                        LIMIT 1
                        """,
                        (raw,),
                    )
                    provision = cur.fetchone()

            # 3. Fallback: parse raw string via normalize_statute_refs
            if provision is None:
                candidates = normalize_statute_refs([raw])
                if candidates:
                    canon_key = candidates[0]
                    if jur:
                        cur.execute(
                            """
                            SELECT * FROM legal_provisions
                            WHERE lower(canonical_section_key) = lower(%s)
                              AND upper(jurisdiction) = %s
                            LIMIT 1
                            """,
                            (canon_key, jur),
                        )
                        provision = cur.fetchone()
                    if provision is None:
                        cur.execute(
                            """
                            SELECT * FROM legal_provisions
                            WHERE lower(canonical_section_key) = lower(%s)
                            ORDER BY
                                CASE WHEN upper(jurisdiction) = 'BD' THEN 1 ELSE 2 END,
                                provision_id ASC
                            LIMIT 1
                            """,
                            (canon_key,),
                        )
                        provision = cur.fetchone()

            if provision is None:
                return {
                    "found": False,
                    "provision": None,
                    "version": None,
                    "chunks": [],
                    "chunks_by_role": {},
                    "concordance": [],
                    "relations": [],
                }

            prov_id = provision["provision_id"]
            canon_key = provision.get("canonical_section_key")

            # Resolve applicable provision version (FR-64 effective_from/effective_to hook)
            if target_date is not None:
                cur.execute(
                    """
                    SELECT * FROM provision_versions
                    WHERE provision_id = %s
                      AND (effective_from IS NULL OR effective_from <= %s)
                      AND (effective_to IS NULL OR effective_to >= %s)
                    ORDER BY effective_from DESC NULLS LAST, retrieved_at DESC NULLS LAST
                    LIMIT 1
                    """,
                    (prov_id, target_date, target_date),
                )
                version = cur.fetchone()
            else:
                cur.execute(
                    """
                    SELECT * FROM provision_versions
                    WHERE provision_id = %s
                    ORDER BY
                        (effective_to IS NULL) DESC,
                        effective_from DESC NULLS LAST,
                        retrieved_at DESC NULLS LAST
                    LIMIT 1
                    """,
                    (prov_id,),
                )
                version = cur.fetchone()

            # Load structural chunks (main, exception, explanation, proviso, illustration, etc.)
            if version is not None:
                cur.execute(
                    """
                    SELECT passage_id, doc_id, source_type, library_scope, jurisdiction,
                           authority_tier, language, text, embed_text, source_record_id,
                           source_field, char_start, char_end, text_sha256, chunk_index,
                           token_count_est, chunk_role, is_authoritative_court_text,
                           is_disposition, citation_display, citation_meta, provision_id,
                           version_id, canonical_section_keys, doc_statute_keys,
                           outcome_tags, year, ocr_quality
                    FROM passages
                    WHERE provision_id = %s AND version_id = %s
                    ORDER BY chunk_index ASC
                    """,
                    (prov_id, version["version_id"]),
                )
            else:
                cur.execute(
                    """
                    SELECT passage_id, doc_id, source_type, library_scope, jurisdiction,
                           authority_tier, language, text, embed_text, source_record_id,
                           source_field, char_start, char_end, text_sha256, chunk_index,
                           token_count_est, chunk_role, is_authoritative_court_text,
                           is_disposition, citation_display, citation_meta, provision_id,
                           version_id, canonical_section_keys, doc_statute_keys,
                           outcome_tags, year, ocr_quality
                    FROM passages
                    WHERE provision_id = %s
                    ORDER BY chunk_index ASC
                    """,
                    (prov_id,),
                )
            chunks = cur.fetchall()

            chunks_by_role: dict[str, list[dict[str, Any]]] = {}
            for ch in chunks:
                chunks_by_role.setdefault(ch["chunk_role"], []).append(ch)

            # Concordance counterparts (IPC <-> BNS, CrPC <-> BNSS, IEA <-> BSA)
            cur.execute(
                """
                SELECT * FROM concordance_edges
                WHERE bd_equivalent_provision_id = %s
                   OR new_statute_id = %s
                   OR old_statute_id = %s
                   OR (%s::text IS NOT NULL AND canonical_section_key = %s::text)
                ORDER BY id ASC
                """,
                (prov_id, prov_id, prov_id, canon_key, canon_key),
            )
            concordance = cur.fetchall()

            # Provision relations (CONCORDANCE_OF, HAS_EXCEPTION, AMENDS)
            cur.execute(
                """
                SELECT src_provision_id, rel_type, dst_provision_id, metadata
                FROM provision_relations
                WHERE src_provision_id = %s OR dst_provision_id = %s
                ORDER BY rel_type ASC, dst_provision_id ASC
                """,
                (prov_id, prov_id),
            )
            relations = cur.fetchall()

            return {
                "found": True,
                "provision": provision,
                "version": version,
                "chunks": chunks,
                "chunks_by_role": chunks_by_role,
                "concordance": concordance,
                "relations": relations,
            }


def lookup_citation(
    query_str: str,
    limit: int = 10,
    case_id: str | None = None,
    user_id: str | None = None,
) -> list[dict[str, Any]]:
    """Exact + pg_trgm lookup on citation, neutral_citation, case_number, case_title."""
    q = (query_str or "").strip()
    if not q or limit <= 0:
        return []

    tier_sql = _AUTHORITY_TIER_CASE_SQL.format(alias="d")
    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    with db_session(case_id=case_id, user_id=user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            # Tier 1: exact case-insensitive match
            cur.execute(
                f"""
                SELECT d.doc_id, d.source_type, d.library_scope, d.jurisdiction,
                       d.authority_tier, d.court, d.division, d.case_title,
                       d.case_number, d.case_numbers, d.citation, d.neutral_citation,
                       d.citation_display, d.cnr, d.judgment_date, d.year,
                       d.outcome_line, d.outcome_tags, d.statute_refs_canonical,
                       d.has_headnote, d.language, d.ocr_quality,
                       'exact'::text AS match_type,
                       1.0::real AS score
                FROM legal_documents d
                WHERE lower(d.citation) = lower(%s)
                   OR lower(d.neutral_citation) = lower(%s)
                   OR lower(d.case_number) = lower(%s)
                   OR lower(d.cnr) = lower(%s)
                   OR lower(d.case_title) = lower(%s)
                   OR EXISTS (
                        SELECT 1 FROM unnest(d.case_numbers) AS cn
                        WHERE lower(cn) = lower(%s)
                   )
                ORDER BY {tier_sql} ASC, d.year DESC NULLS LAST
                LIMIT %s
                """,
                (q, q, q, q, q, q, limit),
            )
            for row in cur.fetchall():
                results.append(row)
                seen_ids.add(row["doc_id"])

            remaining = limit - len(results)
            if remaining <= 0:
                return results

            # Tier 2: RLS-safe SECURITY DEFINER pg_trgm similarity + ILIKE fallback
            cur.execute(
                "SELECT * FROM search_legal_documents_trgm(%s, %s::text[], %s)",
                (q, list(seen_ids), remaining),
            )
            results.extend(cur.fetchall())

    return results


def expand_statute_to_judgments(
    canonical_section_keys: list[str] | str,
    jurisdiction: str | None = None,
    outcome_filter: list[str] | None = None,
    authoritative_only: bool = True,
    limit: int = 20,
    max_per_doc: int = 1,
    case_id: str | None = None,
    user_id: str | None = None,
) -> list[dict[str, Any]]:
    """Expand statutory section keys to citing judgments via passage_statute_refs."""
    keys = [canonical_section_keys] if isinstance(canonical_section_keys, str) else list(canonical_section_keys)
    keys = [k.strip() for k in keys if k and k.strip()]
    if not keys or limit <= 0 or max_per_doc <= 0:
        return []

    clauses = [
        "psr.canonical_section_key = ANY(%s::text[])",
        "p.source_type = 'judgment'",
    ]
    params: list[Any] = [keys]

    if jurisdiction:
        clauses.append("upper(p.jurisdiction) = %s")
        params.append(jurisdiction.upper())
    if outcome_filter:
        clauses.append("p.outcome_tags && %s::text[]")
        params.append(list(outcome_filter))
    if authoritative_only:
        clauses.append("p.is_authoritative_court_text = TRUE")

    where_sql = " AND ".join(clauses)
    tier_sql = _AUTHORITY_TIER_CASE_SQL.format(alias="p")
    params.extend([max_per_doc, limit])

    sql_query = f"""
        WITH ranked_hits AS (
            SELECT p.passage_id, p.doc_id, p.jurisdiction, p.authority_tier,
                   p.language, p.text, p.embed_text, p.source_record_id,
                   p.source_field, p.char_start, p.char_end, p.chunk_index,
                   p.chunk_role, p.is_authoritative_court_text, p.is_disposition,
                   p.citation_display, p.citation_meta, p.outcome_tags,
                   p.year, p.ocr_quality,
                   d.case_title, d.case_number, d.citation, d.neutral_citation,
                   d.judgment_date, d.court, d.division, d.outcome_line,
                   psr.canonical_section_key AS matched_section_key,
                   psr.is_chunk_level,
                   {tier_sql} AS tier_rank,
                   ROW_NUMBER() OVER (
                       PARTITION BY p.doc_id
                       ORDER BY psr.is_chunk_level DESC, p.chunk_index ASC
                   ) AS doc_rn
            FROM passage_statute_refs psr
            JOIN passages p ON p.passage_id = psr.passage_id
            JOIN legal_documents d ON d.doc_id = p.doc_id
            WHERE {where_sql}
        )
        SELECT passage_id, doc_id, jurisdiction, authority_tier, language,
               text, embed_text, source_record_id, source_field, char_start,
               char_end, chunk_index, chunk_role, is_authoritative_court_text,
               is_disposition, citation_display, citation_meta, outcome_tags,
               year, ocr_quality, case_title, case_number, citation,
               neutral_citation, judgment_date, court, division, outcome_line,
               matched_section_key, is_chunk_level
        FROM ranked_hits
        WHERE doc_rn <= %s
        ORDER BY is_chunk_level DESC, tier_rank ASC, year DESC NULLS LAST, chunk_index ASC
        LIMIT %s
    """

    with db_session(case_id=case_id, user_id=user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql_query, params)
            return cur.fetchall()


def expand_judgment_citations(
    doc_id: str,
    case_id: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Return cited cases (with resolved_doc_id when in DB) and linked statutory provisions."""
    target_doc = (doc_id or "").strip()
    if not target_doc:
        return {
            "found": False,
            "document": None,
            "cited_cases": [],
            "linked_provisions": [],
        }

    with db_session(case_id=case_id, user_id=user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM legal_documents WHERE doc_id = %s LIMIT 1",
                (target_doc,),
            )
            doc = cur.fetchone()
            if doc is None:
                return {
                    "found": False,
                    "document": None,
                    "cited_cases": [],
                    "linked_provisions": [],
                }

            doc_jur = (doc.get("jurisdiction") or "").upper()

            cur.execute(
                """
                WITH agg AS (
                    SELECT cited_citation,
                           MAX(cited_case_name) AS cited_case_name,
                           MAX(reporter) AS reporter,
                           BOOL_OR(is_chunk_level) AS is_chunk_level,
                           ARRAY_AGG(DISTINCT passage_id) AS passage_ids
                    FROM passage_cited_cases
                    WHERE doc_id = %s
                    GROUP BY cited_citation
                )
                SELECT a.cited_citation,
                       a.cited_case_name,
                       a.reporter,
                       a.is_chunk_level,
                       a.passage_ids,
                       ld.doc_id AS resolved_doc_id
                FROM agg a
                LEFT JOIN LATERAL (
                    SELECT d2.doc_id
                    FROM legal_documents d2
                    WHERE lower(d2.citation) = lower(a.cited_citation)
                       OR lower(d2.neutral_citation) = lower(a.cited_citation)
                    LIMIT 1
                ) ld ON TRUE
                ORDER BY a.is_chunk_level DESC, a.cited_citation ASC
                """,
                (target_doc,),
            )
            cited_cases = cur.fetchall()

            # Combine doc-level and chunk-level canonical section keys
            cur.execute(
                """
                SELECT DISTINCT psr.canonical_section_key
                FROM passage_statute_refs psr
                JOIN passages p ON p.passage_id = psr.passage_id
                WHERE p.doc_id = %s
                """,
                (target_doc,),
            )
            statute_keys = set(doc.get("statute_refs_canonical") or [])
            statute_keys.update(r["canonical_section_key"] for r in cur.fetchall())

            linked_provisions: list[dict[str, Any]] = []
            if statute_keys:
                cur.execute(
                    """
                    SELECT provision_id, act_key, act_title, canonical_act,
                           canonical_section_key, jurisdiction, authority_tier,
                           unit, section, title, chapter
                    FROM legal_provisions
                    WHERE canonical_section_key = ANY(%s::text[])
                    ORDER BY
                        CASE WHEN upper(jurisdiction) = %s THEN 1 ELSE 2 END,
                        canonical_section_key ASC,
                        provision_id ASC
                    """,
                    (sorted(statute_keys), doc_jur),
                )
                linked_provisions = cur.fetchall()

            return {
                "found": True,
                "document": doc,
                "cited_cases": cited_cases,
                "linked_provisions": linked_provisions,
            }


def lexical_search(
    query: str,
    filters: dict[str, Any] | None = None,
    limit: int = 30,
    case_id: str | None = None,
    user_id: str | None = None,
) -> list[dict[str, Any]]:
    """Full-text search via RLS-safe SECURITY DEFINER GIN-indexed function."""
    q = (query or "").strip()
    if not q or limit <= 0:
        return []

    flt = filters or {}
    authoritative_only = flt.get("authoritative_only", True) is not False
    jurisdiction = str(flt["jurisdiction"]).upper() if flt.get("jurisdiction") else None
    source_type = str(flt["source_type"]) if flt.get("source_type") else None

    authority_tiers: list[str] | None = None
    if flt.get("authority_tier"):
        tier_val = flt["authority_tier"]
        if isinstance(tier_val, (list, tuple, set)):
            authority_tiers = [str(v) for v in tier_val]
        else:
            authority_tiers = [str(tier_val)]

    language = str(flt["language"]) if flt.get("language") else None
    year_from = int(flt["year_from"]) if flt.get("year_from") is not None else None
    year_to = int(flt["year_to"]) if flt.get("year_to") is not None else None
    outcome_tags = list(flt["outcome_tags"]) if flt.get("outcome_tags") else None
    canon_keys = (
        list(flt["canonical_section_keys"]) if flt.get("canonical_section_keys") else None
    )
    chunk_role = str(flt["chunk_role"]) if flt.get("chunk_role") else None

    with db_session(case_id=case_id, user_id=user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM search_passages_lexical(
                    p_query                  => %s,
                    p_authoritative_only     => %s,
                    p_jurisdiction           => %s,
                    p_source_type            => %s,
                    p_authority_tiers        => %s::text[],
                    p_language               => %s,
                    p_year_from              => %s,
                    p_year_to                => %s,
                    p_outcome_tags           => %s::text[],
                    p_canonical_section_keys => %s::text[],
                    p_chunk_role             => %s,
                    p_limit                  => %s
                )
                """,
                (
                    q,
                    authoritative_only,
                    jurisdiction,
                    source_type,
                    authority_tiers,
                    language,
                    year_from,
                    year_to,
                    outcome_tags,
                    canon_keys,
                    chunk_role,
                    limit,
                ),
            )
            return cur.fetchall()
