"""Hybrid Legal Retrieval Engine (FR-43, FR-44, FR-64, NFR-02, NFR-17).

Executes four RLS-safe retrieval channels inside a SINGLE `db_session(case_id, user_id)`
transaction:
  1. Dense vector search (halfvec cosine HNSW, `hnsw.ef_search = 64`) — top 40
  2. Lexical FTS (`tsvector` 'simple' GIN) — top 40
  3. Exact statute/concordance & citation lookup
  4. Graph expansion (1-hop citing judgments for matched sections & precedents)

Post-fusion stages:
  - Weighted Reciprocal Rank Fusion (RRF, k=60) + authority-tier multipliers
  - Automatic sibling `statute_exception` / `statute_proviso` attachment
  - Headnote -> authoritative `judgment_body` resolution & editorial flagging
  - Optional contrary-authority retrieval (`include_contrary=True`)
"""

from __future__ import annotations

import time
from datetime import date
from typing import Any

import numpy as np
from pgvector import HalfVector
from psycopg.rows import dict_row

from backend.db.connection import db_session
from backend.rag.retrieval.query_parser import ParsedQuery, parse_query

RRF_K = 60

DEFAULT_CHANNEL_WEIGHTS: dict[str, float] = {
    "dense": 1.0,
    "lexical": 0.9,
    "exact": 1.4,
    "graph": 0.65,
}

AUTHORITY_TIER_MULTIPLIERS: dict[str, float] = {
    "bd_statute": 1.25,
    "bd_ad": 1.22,
    "bd_sc": 1.15,
    "bd_hcd": 1.12,
    "in_sc_persuasive": 1.00,
    "in_statute_2023": 0.92,
}

AUTHORITY_TIER_RANK: dict[str, int] = {
    "bd_statute": 1,
    "bd_ad": 1,
    "bd_sc": 2,
    "bd_hcd": 3,
    "in_sc_persuasive": 4,
    "in_statute_2023": 5,
}

HEADNOTE_MULTIPLIER = 0.85

EDITORIAL_HEADNOTE_WARNING = (
    "Editorial headnote — not authoritative court text. Cite attached judgment_body passages."
)

RELIEF_OUTCOME_TAGS: tuple[str, ...] = (
    "acquitted",
    "allowed",
    "partly allowed",
    "set aside",
    "death sentence commuted",
    "sentence modified",
    "accepted",
    "rule made absolute",
)

ADVERSE_OUTCOME_TAGS: tuple[str, ...] = (
    "dismissed",
    "rejected",
    "conviction upheld",
    "death sentence confirmed",
)

_RELIEF_SET = frozenset(RELIEF_OUTCOME_TAGS)
_ADVERSE_SET = frozenset(ADVERSE_OUTCOME_TAGS)

_PASSAGE_COLS_SQL = """
    p.passage_id,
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
    p.ocr_quality
"""

_STATUTE_ROLE_ORDER_SQL = """
    CASE p.chunk_role
        WHEN 'statute_main' THEN 1
        WHEN 'statute_subsection' THEN 2
        WHEN 'statute_exception' THEN 3
        WHEN 'statute_proviso' THEN 4
        WHEN 'statute_explanation' THEN 5
        WHEN 'statute_illustration' THEN 6
        ELSE 7
    END
"""


def _coerce_as_of_date(val: date | str | None) -> date | None:
    if val is None:
        return None
    if isinstance(val, date):
        return val
    s = str(val).strip()
    return date.fromisoformat(s) if s else None


def _normalize_filters(filters: dict[str, Any] | None) -> dict[str, Any]:
    flt = filters or {}
    authority_tiers: list[str] | None = None
    tier_val = flt.get("authority_tier")
    if tier_val:
        if isinstance(tier_val, (list, tuple, set)):
            authority_tiers = [str(v) for v in tier_val if v]
        else:
            authority_tiers = [str(tier_val)]
        if not authority_tiers:
            authority_tiers = None

    outcome_tags = (
        [str(t) for t in flt["outcome_tags"] if t] if flt.get("outcome_tags") else None
    )
    canon_keys = (
        [str(k) for k in flt["canonical_section_keys"] if k]
        if flt.get("canonical_section_keys")
        else None
    )

    return {
        # Default FALSE so headnotes can surface and be resolved to judgment_body
        "authoritative_only": bool(flt.get("authoritative_only", False)),
        "jurisdiction": str(flt["jurisdiction"]).upper() if flt.get("jurisdiction") else None,
        "source_type": str(flt["source_type"]) if flt.get("source_type") else None,
        "authority_tiers": authority_tiers,
        "language": str(flt["language"]) if flt.get("language") else None,
        "year_from": int(flt["year_from"]) if flt.get("year_from") is not None else None,
        "year_to": int(flt["year_to"]) if flt.get("year_to") is not None else None,
        "outcome_tags": outcome_tags,
        "canonical_section_keys": canon_keys,
        "chunk_role": str(flt["chunk_role"]) if flt.get("chunk_role") else None,
        "as_of_date": _coerce_as_of_date(flt.get("as_of_date")),
    }


def _append_passage_filter_sql(
    clauses: list[str],
    params: list[Any],
    nflt: dict[str, Any],
    alias: str = "p",
    *,
    skip_outcome_tags: bool = False,
    skip_source_type: bool = False,
    force_authoritative: bool = False,
) -> None:
    # Unconditionally exclude privileged local-only case documents (FR-29).
    clauses.append(f"{alias}.is_local_only = FALSE")
    if force_authoritative or nflt["authoritative_only"]:
        clauses.append(f"{alias}.is_authoritative_court_text = TRUE")
    if nflt["jurisdiction"]:
        clauses.append(f"upper({alias}.jurisdiction) = %s")
        params.append(nflt["jurisdiction"])
    if not skip_source_type and nflt["source_type"]:
        clauses.append(f"{alias}.source_type = %s")
        params.append(nflt["source_type"])
    if nflt["authority_tiers"]:
        clauses.append(f"{alias}.authority_tier = ANY(%s::text[])")
        params.append(nflt["authority_tiers"])
    if nflt["language"]:
        clauses.append(f"{alias}.language = %s")
        params.append(nflt["language"])
    if nflt["year_from"] is not None:
        clauses.append(f"{alias}.year >= %s")
        params.append(nflt["year_from"])
    if nflt["year_to"] is not None:
        clauses.append(f"{alias}.year <= %s")
        params.append(nflt["year_to"])
    if not skip_outcome_tags and nflt["outcome_tags"]:
        clauses.append(f"{alias}.outcome_tags && %s::text[]")
        params.append(nflt["outcome_tags"])
    if nflt["canonical_section_keys"]:
        clauses.append(f"{alias}.canonical_section_keys && %s::text[]")
        params.append(nflt["canonical_section_keys"])
    if nflt["chunk_role"]:
        clauses.append(f"{alias}.chunk_role = %s")
        params.append(nflt["chunk_role"])


def _compact_passage(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "passage_id": row["passage_id"],
        "doc_id": row["doc_id"],
        "source_type": row["source_type"],
        "jurisdiction": row["jurisdiction"],
        "authority_tier": row["authority_tier"],
        "chunk_role": row["chunk_role"],
        "source_field": row["source_field"],
        "chunk_index": row["chunk_index"],
        "citation_display": row["citation_display"],
        "is_authoritative_court_text": bool(row["is_authoritative_court_text"]),
        "provision_id": row.get("provision_id"),
        "version_id": row.get("version_id"),
        "text": row["text"],
    }


def _enrich_hit(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    is_auth = bool(out.get("is_authoritative_court_text", True))
    is_headnote = not is_auth and out.get("source_field") == "headnote"
    out["is_authoritative_court_text"] = is_auth
    out["is_headnote"] = is_headnote or (not is_auth)
    if out["is_headnote"]:
        out["editorial_warning"] = EDITORIAL_HEADNOTE_WARNING
        out.setdefault("attached_body_passages", [])
    return out


class HybridRetriever:
    """Four-channel hybrid legal retriever with RRF fusion and legal post-processing."""

    def __init__(
        self,
        embedder: Any | None = None,
        channel_weights: dict[str, float] | None = None,
        ef_search: int = 64,
        dense_k: int = 40,
        lexical_k: int = 40,
        graph_k: int = 25,
        max_chunks_per_judgment: int = 2,
    ) -> None:
        self._embedder = embedder
        self.channel_weights: dict[str, float] = dict(DEFAULT_CHANNEL_WEIGHTS)
        if channel_weights:
            self.channel_weights.update(channel_weights)
        self.ef_search = int(ef_search)
        self.dense_k = int(dense_k)
        self.lexical_k = int(lexical_k)
        self.graph_k = int(graph_k)
        self.max_chunks_per_judgment = int(max_chunks_per_judgment)

    def _get_embedder(self) -> Any:
        if self._embedder is None:
            from backend.rag.embedding.bge_m3 import BGEM3Embedder

            self._embedder = BGEM3Embedder()
        return self._embedder

    def _encode_query(self, text: str) -> np.ndarray:
        return self._get_embedder().encode_query(text)

    # -----------------------------------------------------------------------
    # Channel 1: Dense vector search (halfvec cosine, hnsw.ef_search = 64)
    # -----------------------------------------------------------------------
    def _channel_dense(
        self,
        cur,
        q_vec: np.ndarray,
        nflt: dict[str, Any],
        limit: int | None = None,
        *,
        source_type_override: str | None = None,
        authoritative_only_override: bool | None = None,
        outcome_tags_override: list[str] | None = None,
        canonical_keys_override: list[str] | None = None,
        ef_search_override: int | None = None,
    ) -> list[dict[str, Any]]:
        k = self.dense_k if limit is None else limit
        if k <= 0:
            return []
        cur.execute(
            """
            SELECT * FROM search_passages_dense(
                p_query_embedding        => %s::halfvec(1024),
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
                p_ef_search              => %s,
                p_limit                  => %s
            )
            """,
            (
                HalfVector(q_vec),
                nflt["authoritative_only"]
                if authoritative_only_override is None
                else authoritative_only_override,
                nflt["jurisdiction"],
                nflt["source_type"] if source_type_override is None else source_type_override,
                nflt["authority_tiers"],
                nflt["language"],
                nflt["year_from"],
                nflt["year_to"],
                nflt["outcome_tags"] if outcome_tags_override is None else outcome_tags_override,
                nflt["canonical_section_keys"]
                if canonical_keys_override is None
                else canonical_keys_override,
                nflt["chunk_role"],
                self.ef_search if ef_search_override is None else ef_search_override,
                k,
            ),
        )
        return cur.fetchall()

    # -----------------------------------------------------------------------
    # Channel 2: Lexical FTS (tsvector 'simple' GIN)
    # -----------------------------------------------------------------------
    def _run_lexical_once(
        self,
        cur,
        q_str: str,
        nflt: dict[str, Any],
        limit: int,
    ) -> list[dict[str, Any]]:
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
                q_str,
                nflt["authoritative_only"],
                nflt["jurisdiction"],
                nflt["source_type"],
                nflt["authority_tiers"],
                nflt["language"],
                nflt["year_from"],
                nflt["year_to"],
                nflt["outcome_tags"],
                nflt["canonical_section_keys"],
                nflt["chunk_role"],
                limit,
            ),
        )
        return cur.fetchall()

    def _channel_lexical(
        self,
        cur,
        parsed: ParsedQuery,
        nflt: dict[str, Any],
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        k = self.lexical_k if limit is None else limit
        if k <= 0:
            return []

        results: list[dict[str, Any]] = []
        seen: set[str] = set()

        queries: list[str] = []
        if parsed.lexical_query:
            queries.append(parsed.lexical_query)
        queries.extend(parsed.lexical_fallback_queries)

        for idx, q_str in enumerate(queries):
            if idx > 0 and len(results) >= 5:
                break
            remaining = k - len(results)
            if remaining <= 0:
                break
            rows = self._run_lexical_once(cur, q_str, nflt, k)
            for row in rows:
                pid = row["passage_id"]
                if pid not in seen:
                    seen.add(pid)
                    results.append(row)
                    if len(results) >= k:
                        break
        return results

    # -----------------------------------------------------------------------
    # Channel 3: Exact statute/concordance & case citation lookup
    # -----------------------------------------------------------------------
    def _resolve_active_versions(
        self,
        cur,
        provision_ids: list[str],
        as_of_date: date | None,
    ) -> dict[str, str]:
        if not provision_ids:
            return {}
        if as_of_date is not None:
            cur.execute(
                """
                SELECT DISTINCT ON (provision_id) provision_id, version_id
                FROM provision_versions
                WHERE provision_id = ANY(%s::text[])
                  AND (effective_from IS NULL OR effective_from <= %s)
                  AND (effective_to IS NULL OR effective_to >= %s)
                ORDER BY provision_id, effective_from DESC NULLS LAST, retrieved_at DESC NULLS LAST
                """,
                (provision_ids, as_of_date, as_of_date),
            )
        else:
            cur.execute(
                """
                SELECT DISTINCT ON (provision_id) provision_id, version_id
                FROM provision_versions
                WHERE provision_id = ANY(%s::text[])
                ORDER BY provision_id, (effective_to IS NULL) DESC,
                         effective_from DESC NULLS LAST, retrieved_at DESC NULLS LAST
                """,
                (provision_ids,),
            )
        return {r["provision_id"]: r["version_id"] for r in cur.fetchall()}

    def _channel_exact(
        self,
        cur,
        parsed: ParsedQuery,
        nflt: dict[str, Any],
        q_vec: np.ndarray | None,
    ) -> tuple[list[dict[str, Any]], set[str], list[str], list[dict[str, Any]]]:
        """Return (hits, direct_exact_passage_ids, matched_doc_citations, matched_docs)."""
        hits: list[dict[str, Any]] = []
        seen_pids: set[str] = set()
        direct_pids: set[str] = set()
        matched_doc_citations: list[str] = []
        matched_docs: list[dict[str, Any]] = []

        allow_statutes = nflt["source_type"] in (None, "statute")
        allow_judgments = nflt["source_type"] in (None, "judgment", "case_doc")
        as_of_date = nflt["as_of_date"]

        # 3a. Exact statute & concordance lookup
        if allow_statutes and (parsed.provision_ids or parsed.all_section_keys):
            direct_prov_ids: set[str] = set()
            conc_prov_ids: set[str] = set()
            all_prov_rows: list[dict[str, Any]] = []

            if parsed.provision_ids:
                cur.execute(
                    "SELECT provision_id, canonical_section_key, jurisdiction "
                    "FROM legal_provisions WHERE provision_id = ANY(%s::text[])",
                    (parsed.provision_ids,),
                )
                for r in cur.fetchall():
                    all_prov_rows.append(r)
                    direct_prov_ids.add(r["provision_id"])

            if parsed.all_section_keys:
                cur.execute(
                    "SELECT provision_id, canonical_section_key, jurisdiction "
                    "FROM legal_provisions WHERE lower(canonical_section_key) = ANY(%s::text[])",
                    ([k.lower() for k in parsed.all_section_keys],),
                )
                direct_keys_lower = {k.lower() for k in parsed.section_keys}
                for r in cur.fetchall():
                    all_prov_rows.append(r)
                    ck = (r.get("canonical_section_key") or "").lower()
                    if ck in direct_keys_lower:
                        direct_prov_ids.add(r["provision_id"])
                    else:
                        conc_prov_ids.add(r["provision_id"])

            ordered_prov_ids = sorted(direct_prov_ids | conc_prov_ids)
            if ordered_prov_ids:
                active_versions = self._resolve_active_versions(
                    cur, ordered_prov_ids, as_of_date
                )
                valid_prov_ids = [pid for pid in ordered_prov_ids if pid in active_versions]
                if as_of_date is None and not valid_prov_ids:
                    valid_prov_ids = ordered_prov_ids

                if valid_prov_ids:
                    clauses = [
                        "p.source_type = 'statute'",
                        "p.provision_id = ANY(%s::text[])",
                    ]
                    params: list[Any] = [valid_prov_ids]
                    if active_versions:
                        clauses.append("p.version_id = ANY(%s::text[])")
                        params.append(list(active_versions.values()))
                    _append_passage_filter_sql(clauses, params, nflt, alias="p")

                    cur.execute(
                        f"""
                        SELECT {_PASSAGE_COLS_SQL},
                               1.0::real AS score
                        FROM passages p
                        WHERE {' AND '.join(clauses)}
                        ORDER BY
                            CASE p.authority_tier WHEN 'bd_statute' THEN 1 ELSE 2 END ASC,
                            {_STATUTE_ROLE_ORDER_SQL} ASC,
                            p.chunk_index ASC
                        """,
                        params,
                    )
                    statute_rows = cur.fetchall()

                    # Sort: direct before concordance, BD before IN, main before exception/proviso
                    direct_rows: list[dict[str, Any]] = []
                    conc_rows: list[dict[str, Any]] = []
                    for r in statute_rows:
                        if r["provision_id"] in direct_prov_ids:
                            direct_rows.append(r)
                        else:
                            conc_rows.append(r)

                    for r in direct_rows:
                        if r["passage_id"] not in seen_pids:
                            seen_pids.add(r["passage_id"])
                            direct_pids.add(r["passage_id"])
                            r["exact_match_kind"] = "statute_direct"
                            hits.append(r)

                    for r in conc_rows:
                        if r["passage_id"] not in seen_pids:
                            seen_pids.add(r["passage_id"])
                            r["exact_match_kind"] = "statute_concordance"
                            hits.append(r)

        # 3b. Exact case citation lookup (+ trigram fallback when exact returns 0)
        if allow_judgments and parsed.case_citations:
            seen_doc_ids: set[str] = set()
            for cit_ref in parsed.case_citations:
                cit = cit_ref.normalized
                cur.execute(
                    """
                    SELECT doc_id, citation, neutral_citation, case_number, case_title,
                           authority_tier, jurisdiction, year
                    FROM legal_documents
                    WHERE lower(citation) = lower(%s)
                       OR lower(neutral_citation) = lower(%s)
                       OR lower(case_number) = lower(%s)
                       OR EXISTS (
                            SELECT 1 FROM unnest(case_numbers) AS cn
                            WHERE lower(cn) = lower(%s)
                       )
                    ORDER BY
                        CASE authority_tier
                            WHEN 'bd_ad' THEN 1
                            WHEN 'bd_sc' THEN 2
                            WHEN 'bd_hcd' THEN 3
                            WHEN 'in_sc_persuasive' THEN 4
                            ELSE 5
                        END ASC,
                        year DESC NULLS LAST
                    LIMIT 3
                    """,
                    (cit, cit, cit, cit),
                )
                doc_rows = cur.fetchall()
                if not doc_rows:
                    cur.execute(
                        "SELECT doc_id, citation, neutral_citation, case_number, case_title, "
                        "authority_tier, jurisdiction, year "
                        "FROM search_legal_documents_trgm(%s, %s::text[], 3)",
                        (cit, list(seen_doc_ids)),
                    )
                    doc_rows = cur.fetchall()

                for d in doc_rows:
                    if d["doc_id"] not in seen_doc_ids:
                        seen_doc_ids.add(d["doc_id"])
                        matched_docs.append(d)
                        for c_val in (d.get("citation"), d.get("neutral_citation")):
                            if c_val and c_val not in matched_doc_citations:
                                matched_doc_citations.append(c_val)

            if seen_doc_ids:
                doc_id_list = list(seen_doc_ids)
                clauses = [
                    "p.doc_id = ANY(%s::text[])",
                    "p.source_field = 'body'",
                    "p.is_authoritative_court_text = TRUE",
                ]
                params = [doc_id_list]
                _append_passage_filter_sql(clauses, params, nflt, alias="p", force_authoritative=True)

                if q_vec is not None:
                    hv = HalfVector(q_vec)
                    cur.execute(
                        f"""
                        WITH ranked AS (
                            SELECT {_PASSAGE_COLS_SQL},
                                   (1.0 - (p.embedding <=> %s::halfvec(1024)))::real AS score,
                                   ROW_NUMBER() OVER (
                                       PARTITION BY p.doc_id
                                       ORDER BY (p.embedding <=> %s::halfvec(1024)) ASC NULLS LAST,
                                                p.chunk_index ASC
                                   ) AS rn
                            FROM passages p
                            WHERE {' AND '.join(clauses)}
                        )
                        SELECT * FROM ranked WHERE rn <= 2
                        ORDER BY score DESC NULLS LAST, chunk_index ASC
                        """,
                        [hv, hv, *params],
                    )
                else:
                    cur.execute(
                        f"""
                        WITH ranked AS (
                            SELECT {_PASSAGE_COLS_SQL},
                                   1.0::real AS score,
                                   ROW_NUMBER() OVER (
                                       PARTITION BY p.doc_id
                                       ORDER BY p.chunk_index ASC
                                   ) AS rn
                            FROM passages p
                            WHERE {' AND '.join(clauses)}
                        )
                        SELECT * FROM ranked WHERE rn <= 2
                        ORDER BY chunk_index ASC
                        """,
                        params,
                    )

                for r in cur.fetchall():
                    if r["passage_id"] not in seen_pids:
                        seen_pids.add(r["passage_id"])
                        direct_pids.add(r["passage_id"])
                        r["exact_match_kind"] = "case_citation"
                        hits.append(r)

        return hits, direct_pids, matched_doc_citations, matched_docs

    # -----------------------------------------------------------------------
    # Channel 4: 1-hop graph expansion (citing judgments for sections & cases)
    # -----------------------------------------------------------------------
    def _channel_graph(
        self,
        cur,
        parsed: ParsedQuery,
        nflt: dict[str, Any],
        q_vec: np.ndarray | None,
        dense_hits: list[dict[str, Any]],
        lexical_hits: list[dict[str, Any]],
        matched_doc_citations: list[str],
    ) -> list[dict[str, Any]]:
        if nflt["source_type"] == "statute":
            return []

        graph_section_keys: list[str] = []
        if parsed.section_keys:
            # Include BD-legacy concordance keys because judgments cite penal_code/crpc/evidence_act
            graph_section_keys.extend(parsed.section_keys)
            for ck in parsed.concordance_keys:
                if ck.startswith(("penal_code:", "crpc:", "evidence_act:")) and ck not in graph_section_keys:
                    graph_section_keys.append(ck)
        else:
            # Infer up to 2 statutory keys from top-5 statute hits in Dense/Lexical
            for pool in (dense_hits[:5], lexical_hits[:5]):
                for row in pool:
                    if row.get("source_type") == "statute":
                        for k in row.get("canonical_section_keys") or ():
                            if k and k not in graph_section_keys:
                                graph_section_keys.append(k)
                                if len(graph_section_keys) >= 2:
                                    break
                    if len(graph_section_keys) >= 2:
                        break
                if len(graph_section_keys) >= 2:
                    break

        results: list[dict[str, Any]] = []
        seen_pids: set[str] = set()
        seen_docs: dict[str, int] = {}

        def _add_hit(row: dict[str, Any], reason: str, max_per_doc: int = 1) -> None:
            pid = row["passage_id"]
            did = row["doc_id"]
            if pid in seen_pids or seen_docs.get(did, 0) >= max_per_doc:
                return
            seen_pids.add(pid)
            seen_docs[did] = seen_docs.get(did, 0) + 1
            row["graph_reason"] = reason
            results.append(row)

        # 4a. Precedent 1-hop citing judgments (passage_cited_cases)
        cit_strings = list(
            dict.fromkeys([c.normalized for c in parsed.case_citations] + matched_doc_citations)
        )
        if cit_strings:
            cit_lower = [c.lower() for c in cit_strings]
            clauses = [
                "lower(pcc.cited_citation) = ANY(%s::text[])",
                "p.source_type = 'judgment'",
                "p.is_authoritative_court_text = TRUE",
            ]
            params: list[Any] = [cit_lower]
            _append_passage_filter_sql(clauses, params, nflt, alias="p", force_authoritative=True)
            cur.execute(
                f"""
                SELECT {_PASSAGE_COLS_SQL},
                       pcc.is_chunk_level,
                       0.8::real AS score
                FROM passage_cited_cases pcc
                JOIN passages p ON p.passage_id = pcc.passage_id
                WHERE {' AND '.join(clauses)}
                ORDER BY pcc.is_chunk_level DESC,
                         CASE p.authority_tier
                             WHEN 'bd_ad' THEN 1
                             WHEN 'bd_sc' THEN 2
                             WHEN 'bd_hcd' THEN 3
                             WHEN 'in_sc_persuasive' THEN 4
                             ELSE 5
                         END ASC,
                         p.year DESC NULLS LAST
                LIMIT 40
                """,
                params,
            )
            for row in cur.fetchall():
                _add_hit(row, "citing_precedent", max_per_doc=1)
                if len(results) >= self.graph_k:
                    return results

        # 4b. Statutory 1-hop citing judgments (bounded & fast even for penal_code:302)
        if graph_section_keys:
            # First: BD citing judgments (tiny corpus, fast exact index scan)
            if not nflt["jurisdiction"] or nflt["jurisdiction"] == "BD":
                bd_clauses = [
                    "psr.canonical_section_key = ANY(%s::text[])",
                    "p.source_type = 'judgment'",
                    "p.jurisdiction = 'BD'",
                    "p.is_authoritative_court_text = TRUE",
                ]
                bd_params: list[Any] = [graph_section_keys]
                _append_passage_filter_sql(
                    bd_clauses, bd_params, nflt, alias="p", force_authoritative=True
                )
                cur.execute(
                    f"""
                    SELECT {_PASSAGE_COLS_SQL},
                           psr.is_chunk_level,
                           0.75::real AS score
                    FROM passage_statute_refs psr
                    JOIN passages p ON p.passage_id = psr.passage_id
                    WHERE {' AND '.join(bd_clauses)}
                    ORDER BY psr.is_chunk_level DESC,
                             CASE p.authority_tier
                                 WHEN 'bd_ad' THEN 1
                                 WHEN 'bd_sc' THEN 2
                                 WHEN 'bd_hcd' THEN 3
                                 ELSE 4
                             END ASC,
                             p.year DESC NULLS LAST
                    LIMIT 40
                    """,
                    bd_params,
                )
                bd_added = 0
                for row in cur.fetchall():
                    prev_len = len(results)
                    _add_hit(row, "citing_statute_bd", max_per_doc=1)
                    if len(results) > prev_len:
                        bd_added += 1
                    if bd_added >= 10 or len(results) >= self.graph_k:
                        break

            # Second: topically ranked cross-jurisdiction citing judgments
            if len(results) < self.graph_k:
                if q_vec is not None:
                    in_rows = self._channel_dense(
                        cur,
                        q_vec,
                        nflt,
                        limit=20,
                        source_type_override="judgment",
                        authoritative_only_override=True,
                        canonical_keys_override=graph_section_keys,
                        ef_search_override=self.ef_search,
                    )
                    for row in in_rows:
                        _add_hit(row, "citing_statute_semantic", max_per_doc=1)
                        if len(results) >= self.graph_k:
                            break
                else:
                    in_clauses = [
                        "psr.canonical_section_key = ANY(%s::text[])",
                        "psr.is_chunk_level = TRUE",
                        "p.source_type = 'judgment'",
                        "p.is_authoritative_court_text = TRUE",
                    ]
                    in_params: list[Any] = [graph_section_keys]
                    _append_passage_filter_sql(
                        in_clauses, in_params, nflt, alias="p", force_authoritative=True
                    )
                    cur.execute(
                        f"""
                        SELECT {_PASSAGE_COLS_SQL},
                               psr.is_chunk_level,
                               0.6::real AS score
                        FROM passage_statute_refs psr
                        JOIN passages p ON p.passage_id = psr.passage_id
                        WHERE {' AND '.join(in_clauses)}
                        LIMIT 80
                        """,
                        in_params,
                    )
                    for row in cur.fetchall():
                        _add_hit(row, "citing_statute_ref", max_per_doc=1)
                        if len(results) >= self.graph_k:
                            break

        return results[: self.graph_k]

    # -----------------------------------------------------------------------
    # FR-64: Filter out statute passages not effective on `as_of_date`
    # -----------------------------------------------------------------------
    def _filter_by_as_of_date(
        self,
        cur,
        candidates: list[dict[str, Any]],
        as_of_date: date | None,
    ) -> list[dict[str, Any]]:
        if as_of_date is None or not candidates:
            return candidates
        stat_prov_ids = sorted(
            {
                r["provision_id"]
                for r in candidates
                if r.get("source_type") == "statute" and r.get("provision_id")
            }
        )
        if not stat_prov_ids:
            return candidates
        active_versions = self._resolve_active_versions(cur, stat_prov_ids, as_of_date)
        filtered: list[dict[str, Any]] = []
        for r in candidates:
            if r.get("source_type") == "statute" and r.get("provision_id"):
                active_vid = active_versions.get(r["provision_id"])
                if not active_vid:
                    continue
                if r.get("version_id") and r["version_id"] != active_vid:
                    continue
            filtered.append(r)
        return filtered

    # -----------------------------------------------------------------------
    # Fusion & Legal Ranking (RRF + authority multipliers)
    # -----------------------------------------------------------------------
    def _fuse_and_rank(
        self,
        channel_lists: dict[str, list[dict[str, Any]]],
        direct_exact_pids: set[str],
        parsed: ParsedQuery,
    ) -> list[dict[str, Any]]:
        by_pid: dict[str, dict[str, Any]] = {}
        channel_ranks: dict[str, dict[str, int]] = {}
        channel_scores: dict[str, dict[str, float]] = {}

        for ch_name, rows in channel_lists.items():
            for rank_idx, row in enumerate(rows, start=1):
                pid = row["passage_id"]
                if pid not in by_pid:
                    by_pid[pid] = _enrich_hit(row)
                    channel_ranks[pid] = {}
                    channel_scores[pid] = {}
                else:
                    # Preserve richer flags if later channel sets exact/graph tags
                    existing = by_pid[pid]
                    for tag in ("exact_match_kind", "graph_reason"):
                        if tag in row and tag not in existing:
                            existing[tag] = row[tag]
                if ch_name not in channel_ranks[pid]:
                    channel_ranks[pid][ch_name] = rank_idx
                    channel_scores[pid][ch_name] = float(row.get("score") or 0.0)

        explicit_in_2023_keys = {
            k.lower() for k in parsed.section_keys if k.lower().startswith(("bns:", "bnss:", "bsa:"))
        }

        fused: list[dict[str, Any]] = []
        for pid, item in by_pid.items():
            ranks = channel_ranks[pid]
            rrf_score = 0.0
            for ch_name, r_val in ranks.items():
                w = self.channel_weights.get(ch_name, 0.0)
                rrf_score += w / (RRF_K + r_val)

            tier = item.get("authority_tier") or ""
            mult = AUTHORITY_TIER_MULTIPLIERS.get(tier, 1.0)
            # Do not penalize an IN 2023 statute when the user explicitly queried it
            if (
                tier == "in_statute_2023"
                and pid in direct_exact_pids
                and any(
                    (k or "").lower() in explicit_in_2023_keys
                    for k in item.get("canonical_section_keys") or ()
                )
            ):
                mult = max(mult, 1.0)

            if not item.get("is_authoritative_court_text", True):
                mult *= HEADNOTE_MULTIPLIER

            item["rrf_score"] = round(rrf_score, 6)
            item["authority_multiplier"] = round(mult, 4)
            item["final_score"] = round(rrf_score * mult, 6)
            item["channels"] = sorted(ranks.keys())
            item["channel_ranks"] = ranks
            item["channel_scores"] = {k: round(v, 5) for k, v in channel_scores[pid].items()}
            fused.append(item)

        fused.sort(
            key=lambda x: (
                -x["final_score"],
                AUTHORITY_TIER_RANK.get(x.get("authority_tier") or "", 6),
                -(x.get("year") or 0),
                x.get("chunk_index") or 0,
            )
        )

        # Judgment per-doc diversity cap (never cap statute sibling chunks from same provision)
        diversified: list[dict[str, Any]] = []
        doc_counts: dict[str, int] = {}
        overflow: list[dict[str, Any]] = []
        for item in fused:
            if item.get("source_type") == "judgment":
                did = item["doc_id"]
                cnt = doc_counts.get(did, 0)
                if cnt >= self.max_chunks_per_judgment:
                    overflow.append(item)
                    continue
                doc_counts[did] = cnt + 1
            diversified.append(item)
        diversified.extend(overflow)
        return diversified

    # -----------------------------------------------------------------------
    # Post-processing 1: Automatic sibling statute_exception / statute_proviso
    # -----------------------------------------------------------------------
    def _attach_statute_siblings(
        self,
        cur,
        results: list[dict[str, Any]],
        top_k: int,
        as_of_date: date | None,
    ) -> list[dict[str, Any]]:
        stat_provs: dict[str, str | None] = {}
        for item in results:
            if item.get("source_type") == "statute" and item.get("provision_id"):
                pid = item["provision_id"]
                if pid not in stat_provs:
                    stat_provs[pid] = item.get("version_id")

        if not stat_provs:
            return results

        prov_ids = sorted(stat_provs.keys())
        active_versions = (
            self._resolve_active_versions(cur, prov_ids, as_of_date) if as_of_date else {}
        )

        cur.execute(
            f"""
            SELECT {_PASSAGE_COLS_SQL}
            FROM passages p
            WHERE p.provision_id = ANY(%s::text[])
              AND p.chunk_role IN ('statute_exception', 'statute_proviso')
            ORDER BY p.provision_id ASC, p.chunk_index ASC
            """,
            (prov_ids,),
        )
        sibling_rows = cur.fetchall()
        if not sibling_rows:
            return results

        sibs_by_prov: dict[str, list[dict[str, Any]]] = {}
        for row in sibling_rows:
            pr_id = row["provision_id"]
            if as_of_date and active_versions.get(pr_id) and row.get("version_id") != active_versions[pr_id]:
                continue
            target_vid = stat_provs.get(pr_id)
            if target_vid and row.get("version_id") and row["version_id"] != target_vid:
                continue
            sibs_by_prov.setdefault(pr_id, []).append(row)

        if not sibs_by_prov:
            return results

        present_pids = {item["passage_id"] for item in results}
        max_inject = min(4, max(2, top_k // 3))
        injected_count = 0

        # Attach ALL siblings to each parent statute hit
        new_results: list[dict[str, Any]] = []
        to_inject_after: dict[str, list[dict[str, Any]]] = {}

        for item in results:
            pr_id = item.get("provision_id") if item.get("source_type") == "statute" else None
            if pr_id and pr_id in sibs_by_prov:
                sibs = sibs_by_prov[pr_id]
                other_sibs = [s for s in sibs if s["passage_id"] != item["passage_id"]]
                if other_sibs:
                    item["attached_siblings"] = [_compact_passage(s) for s in other_sibs]
                if injected_count < max_inject and item.get("chunk_role") not in (
                    "statute_exception",
                    "statute_proviso",
                ):
                    for s in sibs:
                        if s["passage_id"] not in present_pids and injected_count < max_inject:
                            present_pids.add(s["passage_id"])
                            inj = _enrich_hit(s)
                            inj["rrf_score"] = item.get("rrf_score", 0.0)
                            inj["authority_multiplier"] = item.get("authority_multiplier", 1.0)
                            inj["final_score"] = round(item.get("final_score", 0.0) * 0.99, 6)
                            inj["channels"] = ["sibling_attachment"]
                            inj["channel_ranks"] = {}
                            inj["channel_scores"] = {}
                            inj["attachment_reason"] = f"sibling_{s['chunk_role']}"
                            inj["attached_from_passage_id"] = item["passage_id"]
                            to_inject_after.setdefault(item["passage_id"], []).append(inj)
                            injected_count += 1

        if not to_inject_after:
            return results

        # Build updated list placing injected siblings right after their parent statute hit
        for item in results:
            new_results.append(item)
            if item["passage_id"] in to_inject_after:
                new_results.extend(to_inject_after[item["passage_id"]])

        # Trim to top_k by dropping lowest-ranked tail non-statute / non-injected items first
        if len(new_results) > top_k:
            keep_indices: set[int] = set()
            # Protect all statute chunks and injected siblings first
            for i, it in enumerate(new_results):
                if it.get("source_type") == "statute":
                    keep_indices.add(i)
                if len(keep_indices) >= top_k:
                    break
            # Fill remaining slots in original rank order
            for i in range(len(new_results)):
                if len(keep_indices) >= top_k:
                    break
                keep_indices.add(i)
            new_results = [it for i, it in enumerate(new_results) if i in keep_indices][:top_k]

        return new_results

    # -----------------------------------------------------------------------
    # Post-processing 2: Headnote -> authoritative judgment_body resolution
    # -----------------------------------------------------------------------
    def _resolve_headnotes(
        self,
        cur,
        results: list[dict[str, Any]],
        q_vec: np.ndarray | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        hn_doc_ids: list[str] = []
        seen_docs: set[str] = set()
        for item in results:
            if not item.get("is_authoritative_court_text", True):
                item["is_headnote"] = True
                item["editorial_warning"] = EDITORIAL_HEADNOTE_WARNING
                did = item["doc_id"]
                if did not in seen_docs:
                    seen_docs.add(did)
                    hn_doc_ids.append(did)

        if not hn_doc_ids:
            return results

        if q_vec is not None:
            hv = HalfVector(q_vec)
            cur.execute(
                f"""
                WITH ranked_body AS (
                    SELECT {_PASSAGE_COLS_SQL},
                           (1.0 - (p.embedding <=> %s::halfvec(1024)))::real AS body_sim,
                           ROW_NUMBER() OVER (
                               PARTITION BY p.doc_id
                               ORDER BY (p.embedding <=> %s::halfvec(1024)) ASC NULLS LAST,
                                        p.chunk_index ASC
                           ) AS rn
                    FROM passages p
                    WHERE p.doc_id = ANY(%s::text[])
                      AND p.source_field = 'body'
                      AND p.is_authoritative_court_text = TRUE
                )
                SELECT * FROM ranked_body WHERE rn <= 2
                ORDER BY doc_id ASC, rn ASC
                """,
                (hv, hv, hn_doc_ids),
            )
        else:
            cur.execute(
                f"""
                WITH ranked_body AS (
                    SELECT {_PASSAGE_COLS_SQL},
                           0.0::real AS body_sim,
                           ROW_NUMBER() OVER (
                               PARTITION BY p.doc_id
                               ORDER BY p.chunk_index ASC
                           ) AS rn
                    FROM passages p
                    WHERE p.doc_id = ANY(%s::text[])
                      AND p.source_field = 'body'
                      AND p.is_authoritative_court_text = TRUE
                )
                SELECT * FROM ranked_body WHERE rn <= 2
                ORDER BY doc_id ASC, rn ASC
                """,
                (hn_doc_ids,),
            )

        body_by_doc: dict[str, list[dict[str, Any]]] = {}
        for row in cur.fetchall():
            body_by_doc.setdefault(row["doc_id"], []).append(row)

        if not body_by_doc:
            return results

        # Track docs that already have an authoritative body passage in results
        auth_body_docs_present = {
            item["doc_id"]
            for item in results
            if item.get("is_authoritative_court_text", True) and item.get("source_field") == "body"
        }
        present_pids = {item["passage_id"] for item in results}

        updated: list[dict[str, Any]] = []
        for item in results:
            if not item.get("is_authoritative_court_text", True):
                bodies = body_by_doc.get(item["doc_id"], [])
                item["attached_body_passages"] = [_compact_passage(b) for b in bodies]
                # Promote top-1 authoritative body chunk immediately before headnote
                if bodies and item["doc_id"] not in auth_body_docs_present:
                    top_b = bodies[0]
                    if top_b["passage_id"] not in present_pids:
                        present_pids.add(top_b["passage_id"])
                        auth_body_docs_present.add(item["doc_id"])
                        promoted = _enrich_hit(top_b)
                        promoted["rrf_score"] = item.get("rrf_score", 0.0)
                        promoted["authority_multiplier"] = AUTHORITY_TIER_MULTIPLIERS.get(
                            top_b.get("authority_tier") or "", 1.0
                        )
                        promoted["final_score"] = round(item.get("final_score", 0.0) * 1.01, 6)
                        promoted["channels"] = ["headnote_body_resolution"]
                        promoted["channel_ranks"] = {}
                        promoted["channel_scores"] = {
                            "body_sim": round(float(top_b.get("body_sim") or 0.0), 5)
                        }
                        promoted["resolved_from_headnote_id"] = item["passage_id"]
                        promoted["attachment_reason"] = "headnote_body_resolution"
                        updated.append(promoted)
            updated.append(item)

        if len(updated) > top_k:
            # Keep promoted authoritative body passages ahead of tail entries
            updated = updated[:top_k]
        return updated

    # -----------------------------------------------------------------------
    # Post-processing 3: Contrary-authority retrieval
    # -----------------------------------------------------------------------
    def _fetch_contrary_authorities(
        self,
        cur,
        primary_results: list[dict[str, Any]],
        parsed: ParsedQuery,
        nflt: dict[str, Any],
        q_vec: np.ndarray | None,
        contrary_k: int,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        relief_count = 0
        adverse_count = 0

        if nflt["outcome_tags"]:
            req_set = set(nflt["outcome_tags"])
            relief_count = len(req_set & _RELIEF_SET)
            adverse_count = len(req_set & _ADVERSE_SET)
        else:
            for item in primary_results:
                if item.get("source_type") != "judgment":
                    continue
                tags = set(item.get("outcome_tags") or ())
                if tags & _RELIEF_SET:
                    relief_count += 1
                if tags & _ADVERSE_SET:
                    adverse_count += 1

        if adverse_count >= relief_count:
            dominant_polarity = "adverse"
            contrary_polarity = "relief"
            target_tags = list(RELIEF_OUTCOME_TAGS)
            dominant_set = _ADVERSE_SET
        else:
            dominant_polarity = "relief"
            contrary_polarity = "adverse"
            target_tags = list(ADVERSE_OUTCOME_TAGS)
            dominant_set = _RELIEF_SET

        target_set = set(target_tags)
        primary_doc_ids = {
            item["doc_id"] for item in primary_results if item.get("source_type") == "judgment"
        }

        matched_keys: list[str] = []
        for k in parsed.section_keys:
            if k not in matched_keys:
                matched_keys.append(k)
        for k in parsed.concordance_keys:
            if k.startswith(("penal_code:", "crpc:", "evidence_act:")) and k not in matched_keys:
                matched_keys.append(k)
        if not matched_keys:
            for item in primary_results[:5]:
                for k in item.get("canonical_section_keys") or ():
                    if k and k not in matched_keys:
                        matched_keys.append(k)
                        if len(matched_keys) >= 3:
                            break
                if len(matched_keys) >= 3:
                    break

        candidates: list[dict[str, Any]] = []
        if q_vec is not None:
            if matched_keys:
                candidates.extend(
                    self._channel_dense(
                        cur,
                        q_vec,
                        nflt,
                        limit=max(20, contrary_k * 4),
                        source_type_override="judgment",
                        authoritative_only_override=True,
                        outcome_tags_override=target_tags,
                        canonical_keys_override=matched_keys,
                        ef_search_override=max(self.ef_search, 100),
                    )
                )
            if len({c["doc_id"] for c in candidates if c["doc_id"] not in primary_doc_ids}) < contrary_k:
                candidates.extend(
                    self._channel_dense(
                        cur,
                        q_vec,
                        nflt,
                        limit=max(20, contrary_k * 4),
                        source_type_override="judgment",
                        authoritative_only_override=True,
                        outcome_tags_override=target_tags,
                        canonical_keys_override=None,
                        ef_search_override=max(self.ef_search, 100),
                    )
                )

        # Also check BD citing judgments with contrary outcome tags
        if matched_keys and (not nflt["jurisdiction"] or nflt["jurisdiction"] == "BD"):
            bd_clauses = [
                "psr.canonical_section_key = ANY(%s::text[])",
                "p.source_type = 'judgment'",
                "p.jurisdiction = 'BD'",
                "p.is_authoritative_court_text = TRUE",
                "p.outcome_tags && %s::text[]",
            ]
            bd_params: list[Any] = [matched_keys, target_tags]
            _append_passage_filter_sql(
                bd_clauses,
                bd_params,
                nflt,
                alias="p",
                skip_outcome_tags=True,
                skip_source_type=True,
                force_authoritative=True,
            )
            cur.execute(
                f"""
                SELECT {_PASSAGE_COLS_SQL},
                       0.72::real AS score
                FROM passage_statute_refs psr
                JOIN passages p ON p.passage_id = psr.passage_id
                WHERE {' AND '.join(bd_clauses)}
                ORDER BY psr.is_chunk_level DESC,
                         CASE p.authority_tier
                             WHEN 'bd_ad' THEN 1
                             WHEN 'bd_sc' THEN 2
                             WHEN 'bd_hcd' THEN 3
                             ELSE 4
                         END ASC,
                         p.year DESC NULLS LAST
                LIMIT 20
                """,
                bd_params,
            )
            candidates.extend(cur.fetchall())

        # Deduplicate by doc_id, exclude primary docs, prefer pure contrary polarity
        best_by_doc: dict[str, dict[str, Any]] = {}
        for row in candidates:
            did = row["doc_id"]
            if did in primary_doc_ids:
                continue
            tags = set(row.get("outcome_tags") or ())
            if not (tags & target_set):
                continue
            is_pure = not bool(tags & dominant_set)
            tier = row.get("authority_tier") or ""
            score = float(row.get("score") or 0.0) * AUTHORITY_TIER_MULTIPLIERS.get(tier, 1.0)
            entry = _enrich_hit(row)
            entry["contrary_polarity"] = contrary_polarity
            entry["is_pure_contrary"] = is_pure
            entry["final_score"] = round(score, 6)
            entry["matched_contrary_tags"] = sorted(tags & target_set)

            prev = best_by_doc.get(did)
            if prev is None or (entry["is_pure_contrary"], entry["final_score"]) > (
                prev["is_pure_contrary"],
                prev["final_score"],
            ):
                best_by_doc[did] = entry

        ordered = sorted(
            best_by_doc.values(),
            key=lambda x: (
                not x["is_pure_contrary"],
                -x["final_score"],
                AUTHORITY_TIER_RANK.get(x.get("authority_tier") or "", 6),
                -(x.get("year") or 0),
            ),
        )[:contrary_k]

        meta = {
            "dominant_polarity": dominant_polarity,
            "contrary_polarity": contrary_polarity,
            "dominant_count": adverse_count if dominant_polarity == "adverse" else relief_count,
            "contrary_count_in_primary": relief_count if dominant_polarity == "adverse" else adverse_count,
            "target_outcome_tags": target_tags,
            "matched_section_keys": matched_keys,
        }
        return ordered, meta

    # -----------------------------------------------------------------------
    # Single entry point
    # -----------------------------------------------------------------------
    def search(
        self,
        query: str,
        case_id: str | None = None,
        filters: dict[str, Any] | None = None,
        top_k: int = 15,
        include_contrary: bool = False,
        *,
        mode: str = "hybrid",
        query_embedding: np.ndarray | None = None,
        contrary_k: int = 5,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        """Run RLS-isolated hybrid legal retrieval inside one DB transaction."""
        if mode not in ("hybrid", "dense", "lexical"):
            raise ValueError(f"Unsupported mode {mode!r}; expected 'hybrid', 'dense', or 'lexical'")

        t_total = time.perf_counter()
        timings: dict[str, float] = {}
        nflt = _normalize_filters(filters)
        k_out = max(1, int(top_k))

        # 1. Embed query outside DB transaction when dense or contrary mode needs it
        needs_embedding = mode in ("hybrid", "dense") or include_contrary
        q_vec: np.ndarray | None = query_embedding
        if needs_embedding and q_vec is None and (query or "").strip():
            t0 = time.perf_counter()
            q_vec = self._encode_query(query)
            timings["embed_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        else:
            timings["embed_ms"] = 0.0

        dense_hits: list[dict[str, Any]] = []
        lexical_hits: list[dict[str, Any]] = []
        exact_hits: list[dict[str, Any]] = []
        graph_hits: list[dict[str, Any]] = []
        direct_exact_pids: set[str] = set()
        matched_doc_citations: list[str] = []
        matched_docs: list[dict[str, Any]] = []
        contrary_authorities: list[dict[str, Any]] = []
        contrary_meta: dict[str, Any] | None = None

        # 2. Single RLS-scoped session for all channels + post-processing (NFR-02 + NFR-17)
        with db_session(case_id=case_id, user_id=user_id) as conn:
            t_parse = time.perf_counter()
            parsed = parse_query(
                query,
                expand_concordance=(mode == "hybrid"),
                use_db_concordance=True,
                conn=conn,
            )
            timings["parse_ms"] = round((time.perf_counter() - t_parse) * 1000.0, 2)

            with conn.cursor(row_factory=dict_row) as cur:
                if mode in ("hybrid", "dense") and q_vec is not None:
                    t0 = time.perf_counter()
                    dense_hits = self._channel_dense(cur, q_vec, nflt)
                    dense_hits = self._filter_by_as_of_date(cur, dense_hits, nflt["as_of_date"])
                    timings["dense_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                if mode in ("hybrid", "lexical"):
                    t0 = time.perf_counter()
                    lexical_hits = self._channel_lexical(cur, parsed, nflt)
                    lexical_hits = self._filter_by_as_of_date(cur, lexical_hits, nflt["as_of_date"])
                    timings["lexical_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                if mode == "hybrid":
                    t0 = time.perf_counter()
                    exact_hits, direct_exact_pids, matched_doc_citations, matched_docs = (
                        self._channel_exact(cur, parsed, nflt, q_vec)
                    )
                    timings["exact_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                    t0 = time.perf_counter()
                    graph_hits = self._channel_graph(
                        cur,
                        parsed,
                        nflt,
                        q_vec,
                        dense_hits,
                        lexical_hits,
                        matched_doc_citations,
                    )
                    timings["graph_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                # Fusion & legal ranking
                t0 = time.perf_counter()
                if mode == "dense":
                    fused = []
                    for rank_idx, row in enumerate(dense_hits, start=1):
                        it = _enrich_hit(row)
                        it["rrf_score"] = round(1.0 / (RRF_K + rank_idx), 6)
                        it["authority_multiplier"] = 1.0
                        it["final_score"] = round(float(row.get("score") or 0.0), 6)
                        it["channels"] = ["dense"]
                        it["channel_ranks"] = {"dense": rank_idx}
                        it["channel_scores"] = {"dense": round(float(row.get("score") or 0.0), 5)}
                        fused.append(it)
                    results = fused[:k_out]
                elif mode == "lexical":
                    fused = []
                    for rank_idx, row in enumerate(lexical_hits, start=1):
                        it = _enrich_hit(row)
                        it["rrf_score"] = round(1.0 / (RRF_K + rank_idx), 6)
                        it["authority_multiplier"] = 1.0
                        it["final_score"] = round(float(row.get("score") or 0.0), 6)
                        it["channels"] = ["lexical"]
                        it["channel_ranks"] = {"lexical": rank_idx}
                        it["channel_scores"] = {"lexical": round(float(row.get("score") or 0.0), 5)}
                        fused.append(it)
                    results = fused[:k_out]
                else:
                    fused = self._fuse_and_rank(
                        {
                            "dense": dense_hits,
                            "lexical": lexical_hits,
                            "exact": exact_hits,
                            "graph": graph_hits,
                        },
                        direct_exact_pids,
                        parsed,
                    )
                    results = fused[:k_out]
                timings["fusion_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                # Post-processing (only full hybrid mode attaches siblings & resolves headnotes)
                if mode == "hybrid":
                    t0 = time.perf_counter()
                    results = self._attach_statute_siblings(cur, results, k_out, nflt["as_of_date"])
                    results = self._resolve_headnotes(cur, results, q_vec, k_out)
                    timings["postprocess_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

                if include_contrary:
                    t0 = time.perf_counter()
                    contrary_authorities, contrary_meta = self._fetch_contrary_authorities(
                        cur,
                        results,
                        parsed,
                        nflt,
                        q_vec,
                        contrary_k=contrary_k,
                    )
                    timings["contrary_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

        timings["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)

        return {
            "query": query,
            "mode": mode,
            "case_id": case_id,
            "parsed_query": parsed.to_dict(),
            "results": results,
            "contrary_authorities": contrary_authorities,
            "contrary_meta": contrary_meta,
            "matched_docs": matched_docs,
            "channel_counts": {
                "dense": len(dense_hits),
                "lexical": len(lexical_hits),
                "exact": len(exact_hits),
                "graph": len(graph_hits),
            },
            "timings_ms": timings,
        }
