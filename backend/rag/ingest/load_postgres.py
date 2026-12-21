"""Streaming COPY + upsert bulk loader for Phase 1 JSONL outputs into PostgreSQL.

Usage:
    python -m backend.rag.ingest.load_postgres --corpora all
    python -m backend.rag.ingest.load_postgres --corpora concordance,statutes --batch-size 5000

Logs only table names, counts, and timings (zero case text per NFR-05).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

from backend.db.connection import admin_connection

DEFAULT_BATCH_SIZE = 5000
DEFAULT_DATA_DIR = Path("data/chunks")
VALID_CORPORA = ("concordance", "statutes", "bd", "in")


def _json_dump(val: Any) -> str:
    return json.dumps(val, ensure_ascii=False)


def _json_dump_nullable(val: Any) -> str | None:
    if val is None:
        return None
    return json.dumps(val, ensure_ascii=False)


def _iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def _batched(iterable: Iterable[Any], batch_size: int) -> Iterable[list[Any]]:
    batch: list[Any] = []
    for item in iterable:
        batch.append(item)
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def _dedupe_rows(rows: Sequence[tuple[Any, ...]], key_indices: Sequence[int]) -> list[tuple[Any, ...]]:
    """Keep the last occurrence per key so ON CONFLICT DO UPDATE never hits a row twice."""
    seen: dict[tuple[Any, ...], tuple[Any, ...]] = {}
    for row in rows:
        k = tuple(row[i] for i in key_indices)
        seen[k] = row
    return list(seen.values())


def _copy_and_upsert(
    cur,
    table: str,
    tmp_table: str,
    columns: Sequence[str],
    rows: Sequence[tuple[Any, ...]],
    conflict_cols: Sequence[str],
    update_set_sql: str | None = None,
    like_clause: str | None = None,
) -> int:
    if not rows:
        return 0
    cols_sql = ", ".join(columns)
    conflict_sql = ", ".join(conflict_cols)
    like_sql = (
        like_clause
        if like_clause is not None
        else f"LIKE {table} EXCLUDING CONSTRAINTS EXCLUDING INDEXES"
    )

    cur.execute(f"DROP TABLE IF EXISTS {tmp_table}")
    cur.execute(f"CREATE TEMP TABLE {tmp_table} ({like_sql}) ON COMMIT DROP")

    with cur.copy(f"COPY {tmp_table} ({cols_sql}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)

    if update_set_sql:
        cur.execute(
            f"INSERT INTO {table} ({cols_sql}) SELECT {cols_sql} FROM {tmp_table} "
            f"ON CONFLICT ({conflict_sql}) DO UPDATE SET {update_set_sql}"
        )
    else:
        cur.execute(
            f"INSERT INTO {table} ({cols_sql}) SELECT {cols_sql} FROM {tmp_table} "
            f"ON CONFLICT ({conflict_sql}) DO NOTHING"
        )
    return len(rows)


# =============================================================================
# Column Definitions
# =============================================================================

_CONCORDANCE_COLS = (
    "id",
    "table_name",
    "jurisdiction",
    "status",
    "old_act",
    "old_section",
    "old_provision",
    "old_title",
    "old_statute_id",
    "old_chapter",
    "new_act",
    "new_section",
    "new_provision",
    "new_title",
    "new_statute_id",
    "new_chapter",
    "canonical_section_key",
    "bd_equivalent_provision_id",
    "source_url",
    "retrieved_at",
    "provenance",
)

_CONCORDANCE_UPDATE_SQL = ", ".join(
    f"{c} = EXCLUDED.{c}" for c in _CONCORDANCE_COLS if c != "id"
)

_PROVISION_COLS = (
    "provision_id",
    "act_key",
    "act_title",
    "canonical_act",
    "canonical_section_key",
    "jurisdiction",
    "authority_tier",
    "unit",
    "section",
    "title",
    "chapter",
    "library_scope",
)

_PROVISION_UPDATE_SQL = ", ".join(
    f"{c} = EXCLUDED.{c}" for c in _PROVISION_COLS if c != "provision_id"
)

_VERSION_COLS = (
    "version_id",
    "provision_id",
    "status",
    "act_status",
    "effective_from",
    "effective_to",
    "retrieved_at",
    "version_note",
    "source_url",
    "sha256",
    "parse_ok",
    "has_text",
    "amendment_footnotes",
    "amended_text_markers",
    "concordance_ids",
    "continuation_urls",
    "continuation_ids",
    "chunk_count",
)

_VERSION_UPDATE_SQL = ", ".join(
    f"{c} = EXCLUDED.{c}" for c in _VERSION_COLS if c != "version_id"
)

_DOCUMENT_COLS = (
    "doc_id",
    "source_type",
    "library_scope",
    "case_id",
    "jurisdiction",
    "authority_tier",
    "court",
    "division",
    "file",
    "case_title",
    "case_number",
    "case_numbers",
    "citation",
    "neutral_citation",
    "citation_display",
    "cnr",
    "judgment_date",
    "year",
    "bench",
    "author_judge",
    "concurring_judges",
    "parties",
    "lower_court",
    "outcome_line",
    "disposal_nature",
    "disposition",
    "outcome_tags",
    "statute_refs_raw",
    "statute_refs_canonical",
    "cited_cases",
    "language",
    "pages",
    "ocr_quality",
    "has_headnote",
    "span_strategy",
    "source_url",
    "sha256",
    "provenance",
    "license",
    "attribution",
    "body_chunk_count",
    "headnote_chunk_count",
)

_DOCUMENT_UPDATE_SQL = ", ".join(
    f"{c} = EXCLUDED.{c}" for c in _DOCUMENT_COLS if c != "doc_id"
)

# IMPORTANT: omit `tsv` (GENERATED ALWAYS) and `embedding` (populated in Milestone 2.3).
_PASSAGE_COLS = (
    "passage_id",
    "doc_id",
    "source_type",
    "library_scope",
    "case_id",
    "jurisdiction",
    "authority_tier",
    "language",
    "text",
    "embed_text",
    "source_record_id",
    "source_field",
    "char_start",
    "char_end",
    "text_sha256",
    "chunk_index",
    "token_count_est",
    "chunk_role",
    "is_authoritative_court_text",
    "is_disposition",
    "citation_display",
    "citation_meta",
    "provision_id",
    "version_id",
    "canonical_section_keys",
    "doc_statute_keys",
    "cited_cases_chunk",
    "outcome_tags",
    "year",
    "ocr_quality",
)

_PASSAGE_UPDATE_SQL = (
    ", ".join(f"{c} = EXCLUDED.{c}" for c in _PASSAGE_COLS if c != "passage_id")
    + ", embedding = CASE WHEN passages.text_sha256 IS DISTINCT FROM EXCLUDED.text_sha256 "
    "THEN NULL ELSE passages.embedding END"
)

_PASSAGE_LIKE_CLAUSE = "LIKE passages EXCLUDING GENERATED EXCLUDING CONSTRAINTS EXCLUDING INDEXES"

_STATUTE_REF_COLS = ("passage_id", "canonical_section_key", "is_chunk_level")
_STATUTE_REF_UPDATE_SQL = (
    "is_chunk_level = (passage_statute_refs.is_chunk_level OR EXCLUDED.is_chunk_level)"
)

_CITED_CASE_COLS = (
    "passage_id",
    "doc_id",
    "cited_citation",
    "cited_case_name",
    "reporter",
    "is_chunk_level",
)
_CITED_CASE_LIKE_CLAUSE = (
    "passage_id TEXT, doc_id TEXT, cited_citation TEXT, "
    "cited_case_name TEXT, reporter TEXT, is_chunk_level BOOLEAN"
)
_CITED_CASE_UPDATE_SQL = (
    "cited_case_name = COALESCE(EXCLUDED.cited_case_name, passage_cited_cases.cited_case_name), "
    "reporter = COALESCE(EXCLUDED.reporter, passage_cited_cases.reporter), "
    "is_chunk_level = (passage_cited_cases.is_chunk_level OR EXCLUDED.is_chunk_level)"
)

_PROV_REL_COLS = ("src_provision_id", "rel_type", "dst_provision_id", "metadata")
_PROV_REL_UPDATE_SQL = "metadata = EXCLUDED.metadata"


# =============================================================================
# Row Builders
# =============================================================================

def _passage_row(r: dict[str, Any]) -> tuple[Any, ...]:
    return (
        r["passage_id"],
        r["doc_id"],
        r["source_type"],
        r.get("library_scope") or "shared_base",
        r.get("case_id"),
        r["jurisdiction"],
        r["authority_tier"],
        r.get("language") or "en",
        r["text"],
        r["embed_text"],
        r["source_record_id"],
        r["source_field"],
        r["char_start"],
        r["char_end"],
        r["text_sha256"],
        r["chunk_index"],
        r["token_count_est"],
        r["chunk_role"],
        bool(r.get("is_authoritative_court_text", True)),
        bool(r.get("is_disposition", False)),
        r["citation_display"],
        _json_dump(r.get("citation_meta") or {}),
        r.get("provision_id"),
        r.get("version_id"),
        list(r.get("canonical_section_keys") or []),
        list(r.get("doc_statute_keys") or []),
        list(r.get("cited_cases_chunk") or []),
        list(r.get("outcome_tags") or []),
        r.get("year"),
        r.get("ocr_quality"),
    )


def _document_row(r: dict[str, Any]) -> tuple[Any, ...]:
    return (
        r["doc_id"],
        r.get("source_type") or "judgment",
        r.get("library_scope") or "shared_base",
        r.get("case_id"),
        r["jurisdiction"],
        r["authority_tier"],
        r.get("court"),
        r.get("division"),
        r.get("file"),
        r["case_title"],
        r.get("case_number"),
        list(r.get("case_numbers") or []),
        r.get("citation"),
        r.get("neutral_citation"),
        r["citation_display"],
        r.get("cnr"),
        r.get("judgment_date"),
        r.get("year"),
        list(r.get("bench") or []),
        r.get("author_judge"),
        list(r.get("concurring_judges") or []),
        _json_dump(r.get("parties") or []),
        _json_dump_nullable(r.get("lower_court")),
        r.get("outcome_line"),
        r.get("disposal_nature"),
        r.get("disposition"),
        list(r.get("outcome_tags") or []),
        list(r.get("statute_refs_raw") or []),
        list(r.get("statute_refs_canonical") or []),
        _json_dump(r.get("cited_cases") or []),
        r.get("language") or "en",
        r.get("pages"),
        r.get("ocr_quality"),
        bool(r.get("has_headnote", False)),
        r.get("span_strategy") or "none",
        r.get("source_url"),
        r.get("sha256"),
        r.get("provenance"),
        r.get("license"),
        r.get("attribution"),
        int(r.get("body_chunk_count") or 0),
        int(r.get("headnote_chunk_count") or 0),
    )


# =============================================================================
# Corpus Loaders
# =============================================================================

def _load_concordance(conn, data_dir: Path, batch_size: int) -> dict[str, Any]:
    t0 = time.perf_counter()
    path = data_dir / "concordance_edges.jsonl"
    edge_count = 0
    rel_count = 0

    with conn.transaction():
        with conn.cursor() as cur:
            for batch in _batched(_iter_jsonl(path), batch_size):
                edge_rows: list[tuple[Any, ...]] = []
                rel_rows: list[tuple[Any, ...]] = []
                for r in batch:
                    edge_rows.append(
                        (
                            r["id"],
                            r["table"],
                            r.get("jurisdiction") or "IN",
                            r["status"],
                            r.get("old_act"),
                            r.get("old_section"),
                            r.get("old_provision"),
                            r.get("old_title"),
                            r.get("old_statute_id"),
                            r.get("old_chapter"),
                            r.get("new_act"),
                            r.get("new_section"),
                            r.get("new_provision"),
                            r.get("new_title"),
                            r.get("new_statute_id"),
                            r.get("new_chapter"),
                            r.get("canonical_section_key"),
                            r.get("bd_equivalent_provision_id"),
                            r.get("source_url"),
                            r.get("retrieved_at"),
                            r.get("provenance"),
                        )
                    )
                    meta = _json_dump(
                        {
                            "concordance_id": r["id"],
                            "table_name": r["table"],
                            "status": r["status"],
                            "canonical_section_key": r.get("canonical_section_key"),
                            "old_statute_id": r.get("old_statute_id"),
                        }
                    )
                    bd_id = r.get("bd_equivalent_provision_id")
                    old_id = r.get("old_statute_id")
                    new_id = r.get("new_statute_id")
                    if bd_id and new_id:
                        rel_rows.append((bd_id, "CONCORDANCE_OF", new_id, meta))
                        rel_rows.append((new_id, "CONCORDANCE_OF", bd_id, meta))
                    if old_id and new_id:
                        rel_rows.append((old_id, "CONCORDANCE_OF", new_id, meta))
                        rel_rows.append((new_id, "CONCORDANCE_OF", old_id, meta))

                edge_rows = _dedupe_rows(edge_rows, (0,))
                rel_rows = _dedupe_rows(rel_rows, (0, 1, 2))
                edge_count += _copy_and_upsert(
                    cur,
                    "concordance_edges",
                    "tmp_concordance_edges",
                    _CONCORDANCE_COLS,
                    edge_rows,
                    ("id",),
                    _CONCORDANCE_UPDATE_SQL,
                )
                rel_count += _copy_and_upsert(
                    cur,
                    "provision_relations",
                    "tmp_provision_relations",
                    _PROV_REL_COLS,
                    rel_rows,
                    ("src_provision_id", "rel_type", "dst_provision_id"),
                    _PROV_REL_UPDATE_SQL,
                )

    elapsed = time.perf_counter() - t0
    print(
        f"[ingest:concordance] edges={edge_count} provision_relations={rel_count} "
        f"elapsed={elapsed:.2f}s"
    )
    return {"edges": edge_count, "provision_relations": rel_count, "elapsed_sec": round(elapsed, 2)}


def _load_statutes(conn, data_dir: Path, batch_size: int) -> dict[str, Any]:
    t0 = time.perf_counter()
    prov_path = data_dir / "provisions.jsonl"
    chunks_path = data_dir / "statute_chunks.jsonl"
    prov_count = 0
    ver_count = 0
    chunk_count = 0
    ref_count = 0
    exc_rel_count = 0

    with conn.transaction():
        with conn.cursor() as cur:
            for batch in _batched(_iter_jsonl(prov_path), batch_size):
                prov_rows: list[tuple[Any, ...]] = []
                ver_rows: list[tuple[Any, ...]] = []
                for r in batch:
                    prov_rows.append(
                        (
                            r["provision_id"],
                            r["act_key"],
                            r["act_title"],
                            r["canonical_act"],
                            r.get("canonical_section_key"),
                            r["jurisdiction"],
                            r["authority_tier"],
                            r.get("unit") or "section",
                            r.get("section"),
                            r.get("title"),
                            r.get("chapter"),
                            r.get("library_scope") or "shared_base",
                        )
                    )
                    ver_rows.append(
                        (
                            r["version_id"],
                            r["provision_id"],
                            r["status"],
                            r.get("act_status"),
                            r.get("effective_from"),
                            r.get("effective_to"),
                            r.get("retrieved_at"),
                            r.get("version_note"),
                            r.get("source_url"),
                            r.get("sha256"),
                            bool(r.get("parse_ok", True)),
                            bool(r.get("has_text", True)),
                            _json_dump(r.get("amendment_footnotes") or []),
                            _json_dump(r.get("amended_text_markers") or []),
                            list(r.get("concordance_ids") or []),
                            list(r.get("continuation_urls") or []),
                            list(r.get("continuation_ids") or []),
                            int(r.get("chunk_count") or 0),
                        )
                    )
                prov_rows = _dedupe_rows(prov_rows, (0,))
                ver_rows = _dedupe_rows(ver_rows, (0,))
                prov_count += _copy_and_upsert(
                    cur,
                    "legal_provisions",
                    "tmp_legal_provisions",
                    _PROVISION_COLS,
                    prov_rows,
                    ("provision_id",),
                    _PROVISION_UPDATE_SQL,
                )
                ver_count += _copy_and_upsert(
                    cur,
                    "provision_versions",
                    "tmp_provision_versions",
                    _VERSION_COLS,
                    ver_rows,
                    ("version_id",),
                    _VERSION_UPDATE_SQL,
                )

            for batch in _batched(_iter_jsonl(chunks_path), batch_size):
                p_rows: list[tuple[Any, ...]] = []
                sref_rows: list[tuple[Any, ...]] = []
                exc_rows: list[tuple[Any, ...]] = []
                for r in batch:
                    p_rows.append(_passage_row(r))
                    for key in r.get("canonical_section_keys") or ():
                        if key:
                            sref_rows.append((r["passage_id"], key, True))
                    if r.get("chunk_role") == "statute_exception" and r.get("provision_id"):
                        exc_rows.append(
                            (
                                r["provision_id"],
                                "HAS_EXCEPTION",
                                r["passage_id"],
                                _json_dump(
                                    {
                                        "citation_display": r["citation_display"],
                                        "chunk_index": r["chunk_index"],
                                    }
                                ),
                            )
                        )
                p_rows = _dedupe_rows(p_rows, (0,))
                sref_rows = _dedupe_rows(sref_rows, (0, 1))
                exc_rows = _dedupe_rows(exc_rows, (0, 1, 2))
                chunk_count += _copy_and_upsert(
                    cur,
                    "passages",
                    "tmp_passages",
                    _PASSAGE_COLS,
                    p_rows,
                    ("passage_id",),
                    _PASSAGE_UPDATE_SQL,
                    like_clause=_PASSAGE_LIKE_CLAUSE,
                )
                ref_count += _copy_and_upsert(
                    cur,
                    "passage_statute_refs",
                    "tmp_passage_statute_refs",
                    _STATUTE_REF_COLS,
                    sref_rows,
                    ("passage_id", "canonical_section_key"),
                    _STATUTE_REF_UPDATE_SQL,
                )
                exc_rel_count += _copy_and_upsert(
                    cur,
                    "provision_relations",
                    "tmp_provision_relations",
                    _PROV_REL_COLS,
                    exc_rows,
                    ("src_provision_id", "rel_type", "dst_provision_id"),
                    _PROV_REL_UPDATE_SQL,
                )

    elapsed = time.perf_counter() - t0
    print(
        f"[ingest:statutes] provisions={prov_count} versions={ver_count} "
        f"passages={chunk_count} statute_refs={ref_count} "
        f"has_exception_rels={exc_rel_count} elapsed={elapsed:.2f}s"
    )
    return {
        "provisions": prov_count,
        "versions": ver_count,
        "passages": chunk_count,
        "statute_refs": ref_count,
        "has_exception_rels": exc_rel_count,
        "elapsed_sec": round(elapsed, 2),
    }


def _load_judgments(conn, data_dir: Path, corpus: str, batch_size: int) -> dict[str, Any]:
    t0 = time.perf_counter()
    docs_path = data_dir / f"judgment_docs_{corpus}.jsonl"
    chunks_path = data_dir / f"judgment_chunks_{corpus}.jsonl"

    doc_count = 0
    chunk_count = 0
    sref_chunk_count = 0
    cited_chunk_count = 0
    sref_doc_fallback_count = 0
    cited_doc_fallback_count = 0

    # Compact per-doc metadata maps for graph enrichment and doc-level fallbacks
    doc_cited_meta: dict[str, dict[str, tuple[str, str | None, str | None]]] = {}
    doc_statutes: dict[str, list[str]] = {}
    doc_cited_list: dict[str, list[tuple[str, str | None, str | None]]] = {}

    with conn.transaction():
        with conn.cursor() as cur:
            for batch in _batched(_iter_jsonl(docs_path), batch_size):
                doc_rows: list[tuple[Any, ...]] = []
                for r in batch:
                    doc_id = r["doc_id"]
                    doc_rows.append(_document_row(r))

                    statute_keys = [k for k in (r.get("statute_refs_canonical") or []) if k]
                    if statute_keys:
                        doc_statutes[doc_id] = list(dict.fromkeys(statute_keys))

                    meta_map: dict[str, tuple[str, str | None, str | None]] = {}
                    cited_entries: list[tuple[str, str | None, str | None]] = []
                    seen_cit: set[str] = set()
                    for item in r.get("cited_cases") or ():
                        if not isinstance(item, dict):
                            continue
                        cit = (item.get("citation") or "").strip()
                        name = (item.get("case_name") or "").strip() or None
                        reporter = (item.get("reporter") or "").strip() or None
                        key_str = cit if cit else (name or "")
                        if not key_str:
                            continue
                        triple = (key_str, name, reporter)
                        if cit:
                            meta_map[cit.lower()] = triple
                        if name:
                            meta_map.setdefault(name.lower(), triple)
                        if key_str not in seen_cit:
                            seen_cit.add(key_str)
                            cited_entries.append(triple)
                    if meta_map:
                        doc_cited_meta[doc_id] = meta_map
                    if cited_entries:
                        doc_cited_list[doc_id] = cited_entries

                doc_rows = _dedupe_rows(doc_rows, (0,))
                doc_count += _copy_and_upsert(
                    cur,
                    "legal_documents",
                    "tmp_legal_documents",
                    _DOCUMENT_COLS,
                    doc_rows,
                    ("doc_id",),
                    _DOCUMENT_UPDATE_SQL,
                )

    # Track coverage across chunks so fallback rows insert only uncovered doc-level refs
    covered_statutes: dict[str, set[str]] = {}
    covered_cited: dict[str, set[str]] = {}
    primary_auth_passage: dict[str, str] = {}
    primary_any_passage: dict[str, str] = {}

    for batch in _batched(_iter_jsonl(chunks_path), batch_size):
        p_rows: list[tuple[Any, ...]] = []
        sref_rows: list[tuple[Any, ...]] = []
        cited_rows: list[tuple[Any, ...]] = []

        for r in batch:
            pid = r["passage_id"]
            doc_id = r["doc_id"]
            p_rows.append(_passage_row(r))

            if doc_id not in primary_any_passage:
                primary_any_passage[doc_id] = pid
            if doc_id not in primary_auth_passage and r.get("is_authoritative_court_text", True):
                primary_auth_passage[doc_id] = pid

            c_keys = r.get("canonical_section_keys") or ()
            if c_keys:
                cov = covered_statutes.setdefault(doc_id, set())
                for key in c_keys:
                    if key:
                        sref_rows.append((pid, key, True))
                        cov.add(key)

            c_cits = r.get("cited_cases_chunk") or ()
            if c_cits:
                meta_map = doc_cited_meta.get(doc_id, {})
                cov_c = covered_cited.setdefault(doc_id, set())
                for raw_cit in c_cits:
                    if not raw_cit:
                        continue
                    cit_s = raw_cit.strip()
                    if not cit_s:
                        continue
                    triple = meta_map.get(cit_s.lower())
                    if triple:
                        _, case_name, reporter = triple
                    else:
                        case_name, reporter = None, None
                    cited_rows.append((pid, doc_id, cit_s, case_name, reporter, True))
                    cov_c.add(cit_s)

        p_rows = _dedupe_rows(p_rows, (0,))
        sref_rows = _dedupe_rows(sref_rows, (0, 1))
        cited_rows = _dedupe_rows(cited_rows, (0, 2))

        with conn.transaction():
            with conn.cursor() as cur:
                chunk_count += _copy_and_upsert(
                    cur,
                    "passages",
                    "tmp_passages",
                    _PASSAGE_COLS,
                    p_rows,
                    ("passage_id",),
                    _PASSAGE_UPDATE_SQL,
                    like_clause=_PASSAGE_LIKE_CLAUSE,
                )
                sref_chunk_count += _copy_and_upsert(
                    cur,
                    "passage_statute_refs",
                    "tmp_passage_statute_refs",
                    _STATUTE_REF_COLS,
                    sref_rows,
                    ("passage_id", "canonical_section_key"),
                    _STATUTE_REF_UPDATE_SQL,
                )
                cited_chunk_count += _copy_and_upsert(
                    cur,
                    "passage_cited_cases",
                    "tmp_passage_cited_cases",
                    _CITED_CASE_COLS,
                    cited_rows,
                    ("passage_id", "cited_citation"),
                    _CITED_CASE_UPDATE_SQL,
                    like_clause=_CITED_CASE_LIKE_CLAUSE,
                )

    # Doc-level fallback rows (is_chunk_level = False) ONLY for uncovered statutes/cited cases
    fb_statute_rows: list[tuple[Any, ...]] = []
    for doc_id, keys in doc_statutes.items():
        pid = primary_auth_passage.get(doc_id) or primary_any_passage.get(doc_id)
        if not pid:
            continue
        cov = covered_statutes.get(doc_id, set())
        for key in keys:
            if key not in cov:
                fb_statute_rows.append((pid, key, False))

    fb_cited_rows: list[tuple[Any, ...]] = []
    for doc_id, triples in doc_cited_list.items():
        pid = primary_auth_passage.get(doc_id) or primary_any_passage.get(doc_id)
        if not pid:
            continue
        cov_c = covered_cited.get(doc_id, set())
        for cit_s, case_name, reporter in triples:
            if cit_s not in cov_c:
                fb_cited_rows.append((pid, doc_id, cit_s, case_name, reporter, False))

    for batch in _batched(fb_statute_rows, batch_size):
        deduped = _dedupe_rows(batch, (0, 1))
        with conn.transaction():
            with conn.cursor() as cur:
                sref_doc_fallback_count += _copy_and_upsert(
                    cur,
                    "passage_statute_refs",
                    "tmp_passage_statute_refs_fb",
                    _STATUTE_REF_COLS,
                    deduped,
                    ("passage_id", "canonical_section_key"),
                    update_set_sql=None,
                )

    for batch in _batched(fb_cited_rows, batch_size):
        deduped = _dedupe_rows(batch, (0, 2))
        with conn.transaction():
            with conn.cursor() as cur:
                cited_doc_fallback_count += _copy_and_upsert(
                    cur,
                    "passage_cited_cases",
                    "tmp_passage_cited_cases_fb",
                    _CITED_CASE_COLS,
                    deduped,
                    ("passage_id", "cited_citation"),
                    update_set_sql=None,
                    like_clause=_CITED_CASE_LIKE_CLAUSE,
                )

    elapsed = time.perf_counter() - t0
    print(
        f"[ingest:{corpus}] docs={doc_count} passages={chunk_count} "
        f"statute_refs_chunk={sref_chunk_count} statute_refs_doc_fb={sref_doc_fallback_count} "
        f"cited_chunk={cited_chunk_count} cited_doc_fb={cited_doc_fallback_count} "
        f"elapsed={elapsed:.2f}s"
    )
    return {
        "docs": doc_count,
        "passages": chunk_count,
        "statute_refs_chunk": sref_chunk_count,
        "statute_refs_doc_fallback": sref_doc_fallback_count,
        "cited_chunk": cited_chunk_count,
        "cited_doc_fallback": cited_doc_fallback_count,
        "elapsed_sec": round(elapsed, 2),
    }


def _analyze_tables(conn) -> None:
    t0 = time.perf_counter()
    tables = (
        "concordance_edges",
        "legal_provisions",
        "provision_versions",
        "legal_documents",
        "passages",
        "passage_statute_refs",
        "passage_cited_cases",
        "provision_relations",
    )
    with conn.cursor() as cur:
        for tbl in tables:
            cur.execute(f"ANALYZE {tbl}")
    conn.commit()
    print(f"[ingest] ANALYZE complete ({len(tables)} tables) elapsed={time.perf_counter() - t0:.2f}s")


def _parse_corpora(raw: str) -> list[str]:
    tokens = [t.strip().lower() for t in raw.split(",") if t.strip()]
    if not tokens or "all" in tokens:
        return list(VALID_CORPORA)
    for t in tokens:
        if t not in VALID_CORPORA:
            raise ValueError(f"Unknown corpus {t!r}; expected one of: all, {', '.join(VALID_CORPORA)}")
    return [c for c in VALID_CORPORA if c in tokens]


def ingest_corpora(
    corpora: str | Sequence[str] = "all",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict[str, Any]:
    data_path = Path(data_dir)
    if isinstance(corpora, str):
        selected = _parse_corpora(corpora)
    else:
        selected = _parse_corpora(",".join(corpora))

    t0 = time.perf_counter()
    summary: dict[str, Any] = {}
    with admin_connection(autocommit=False) as conn:
        for corpus in selected:
            if corpus == "concordance":
                summary[corpus] = _load_concordance(conn, data_path, batch_size)
            elif corpus == "statutes":
                summary[corpus] = _load_statutes(conn, data_path, batch_size)
            elif corpus in ("bd", "in"):
                summary[corpus] = _load_judgments(conn, data_path, corpus, batch_size)
        _analyze_tables(conn)

    total_elapsed = time.perf_counter() - t0
    print(f"[ingest] done corpora={','.join(selected)} total_elapsed={total_elapsed:.2f}s")
    summary["total_elapsed_sec"] = round(total_elapsed, 2)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk-load Phase 1 JSONL outputs into PostgreSQL.")
    parser.add_argument(
        "--corpora",
        type=str,
        default="all",
        help="Comma-separated list of: all, concordance, statutes, bd, in",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="Rows per COPY staging batch (default: 5000).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing Phase 1 JSONL files (default: data/chunks).",
    )
    args = parser.parse_args()
    ingest_corpora(corpora=args.corpora, data_dir=args.data_dir, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
