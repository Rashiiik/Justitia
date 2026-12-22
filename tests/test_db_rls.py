"""Milestone 2.1 verification gate: PostgreSQL schema, halfvec, FTS, and RLS (NFR-02)."""

from __future__ import annotations

import hashlib
import unittest

import psycopg
from pgvector import HalfVector
from pgvector.psycopg import register_vector

from backend.db.connection import admin_connection, close_pool, db_session
from tests.case_fixtures import create_cases_with_member, member_id, remove_cases_with_member

TEST_PREFIX = "test_rls:"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _make_doc_params(doc_id: str, library_scope: str, case_id: str | None) -> tuple:
    source_type = "case_doc" if library_scope == "case" else "judgment"
    return (
        doc_id,
        source_type,
        library_scope,
        case_id,
        "BD",
        "bd_hcd",
        f"Synthetic Title ({doc_id})",
        f"Synthetic Citation ({doc_id})",
    )


def _make_passage_params(
    passage_id: str,
    doc_id: str,
    library_scope: str,
    case_id: str | None,
    text: str = "Synthetic passage text for RLS verification.",
    embed_text: str | None = None,
    language: str = "en",
    embedding: HalfVector | None = None,
) -> tuple:
    source_type = "case_doc" if library_scope == "case" else "judgment"
    et = embed_text if embed_text is not None else text
    return (
        passage_id,
        doc_id,
        source_type,
        library_scope,
        case_id,
        "BD",
        "bd_hcd",
        language,
        text,
        et,
        doc_id,
        "body",
        0,
        len(text),
        _sha256(text),
        0,
        10,
        "judgment_body",
        True,
        False,
        f"Synthetic Citation ({doc_id})",
        embedding,
    )


_INSERT_DOC_SQL = """
    INSERT INTO legal_documents (
        doc_id, source_type, library_scope, case_id,
        jurisdiction, authority_tier, case_title, citation_display
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

_INSERT_PASSAGE_SQL = """
    INSERT INTO passages (
        passage_id, doc_id, source_type, library_scope, case_id,
        jurisdiction, authority_tier, language, text, embed_text,
        source_record_id, source_field, char_start, char_end, text_sha256,
        chunk_index, token_count_est, chunk_role, is_authoritative_court_text,
        is_disposition, citation_display, embedding
    ) VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s,
        %s, %s, %s
    )
"""


class TestDatabaseRLS(unittest.TestCase):
    def setUp(self) -> None:
        self._cleanup()
        create_cases_with_member("case_A", "case_B")

    def tearDown(self) -> None:
        self._cleanup()
        remove_cases_with_member("case_A", "case_B")

    @classmethod
    def tearDownClass(cls) -> None:
        close_pool()

    def _cleanup(self) -> None:
        like_pat = f"{TEST_PREFIX}%"
        with admin_connection(autocommit=False) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM passages WHERE passage_id LIKE %s", (like_pat,))
                    cur.execute("DELETE FROM legal_documents WHERE doc_id LIKE %s", (like_pat,))

    def test_app_role_is_non_superuser_without_bypassrls(self) -> None:
        with db_session(case_id=None) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
                row = cur.fetchone()
        self.assertIsNotNone(row)
        role_name, rolsuper, rolbypassrls = row
        self.assertFalse(rolsuper, f"App role {role_name} must not be superuser")
        self.assertFalse(rolbypassrls, f"App role {role_name} must not have BYPASSRLS")

    def test_rls_enabled_and_forced(self) -> None:
        with db_session(case_id=None) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname IN ('passages', 'legal_documents')
                    ORDER BY c.relname
                    """
                )
                rows = cur.fetchall()
        self.assertEqual(len(rows), 2)
        for relname, enabled, forced in rows:
            self.assertTrue(enabled, f"RLS must be enabled on {relname}")
            self.assertTrue(forced, f"RLS must be forced on {relname}")

    def test_passage_and_document_rls_isolation(self) -> None:
        shared_doc = f"{TEST_PREFIX}doc_shared"
        case_a_doc = f"{TEST_PREFIX}doc_case_a"
        case_b_doc = f"{TEST_PREFIX}doc_case_b"

        shared_p = f"{TEST_PREFIX}p_shared"
        case_a_p = f"{TEST_PREFIX}p_case_a"
        case_b_p = f"{TEST_PREFIX}p_case_b"

        with admin_connection(autocommit=False) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(_INSERT_DOC_SQL, _make_doc_params(shared_doc, "shared_base", None))
                    cur.execute(_INSERT_DOC_SQL, _make_doc_params(case_a_doc, "case", "case_A"))
                    cur.execute(_INSERT_DOC_SQL, _make_doc_params(case_b_doc, "case", "case_B"))
                    cur.execute(_INSERT_PASSAGE_SQL, _make_passage_params(shared_p, shared_doc, "shared_base", None))
                    cur.execute(_INSERT_PASSAGE_SQL, _make_passage_params(case_a_p, case_a_doc, "case", "case_A"))
                    cur.execute(_INSERT_PASSAGE_SQL, _make_passage_params(case_b_p, case_b_doc, "case", "case_B"))

        like_pat = f"{TEST_PREFIX}%"

        # case_A session sees shared_base + case_A only (0 rows from case_B)
        with db_session(case_id="case_A", user_id=member_id("case_A")) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT passage_id FROM passages WHERE passage_id LIKE %s ORDER BY passage_id",
                    (like_pat,),
                )
                p_ids = {r[0] for r in cur.fetchall()}
                cur.execute(
                    "SELECT doc_id FROM legal_documents WHERE doc_id LIKE %s ORDER BY doc_id",
                    (like_pat,),
                )
                d_ids = {r[0] for r in cur.fetchall()}
        self.assertEqual(p_ids, {shared_p, case_a_p})
        self.assertEqual(d_ids, {shared_doc, case_a_doc})

        # case_B session sees shared_base + case_B only (0 rows from case_A)
        with db_session(case_id="case_B", user_id=member_id("case_B")) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT passage_id FROM passages WHERE passage_id LIKE %s ORDER BY passage_id",
                    (like_pat,),
                )
                p_ids = {r[0] for r in cur.fetchall()}
                cur.execute(
                    "SELECT doc_id FROM legal_documents WHERE doc_id LIKE %s ORDER BY doc_id",
                    (like_pat,),
                )
                d_ids = {r[0] for r in cur.fetchall()}
        self.assertEqual(p_ids, {shared_p, case_b_p})
        self.assertEqual(d_ids, {shared_doc, case_b_doc})

        # None session (also checks pooled connection does not retain case_A/case_B)
        with db_session(case_id=None) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT passage_id FROM passages WHERE passage_id LIKE %s ORDER BY passage_id",
                    (like_pat,),
                )
                p_ids = {r[0] for r in cur.fetchall()}
                cur.execute(
                    "SELECT doc_id FROM legal_documents WHERE doc_id LIKE %s ORDER BY doc_id",
                    (like_pat,),
                )
                d_ids = {r[0] for r in cur.fetchall()}
        self.assertEqual(p_ids, {shared_p})
        self.assertEqual(d_ids, {shared_doc})

        # Naming a case is not enough: a non-member, or no user at all, sees shared rows only
        for user_id in (member_id("case_B"), None):
            with db_session(case_id="case_A", user_id=user_id) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE passage_id LIKE %s", (like_pat,)
                    )
                    self.assertEqual({r[0] for r in cur.fetchall()}, {shared_p})

    def test_rls_blocks_cross_case_insert(self) -> None:
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with db_session(case_id="case_A", user_id=member_id("case_A")) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        _INSERT_PASSAGE_SQL,
                        _make_passage_params(
                            f"{TEST_PREFIX}p_illegal",
                            f"{TEST_PREFIX}doc_illegal",
                            "case",
                            "case_B",
                        ),
                    )

    def test_halfvec_and_bilingual_tsv(self) -> None:
        p_id = f"{TEST_PREFIX}p_bilingual"
        d_id = f"{TEST_PREFIX}doc_bilingual"
        vec_vals = [0.0] * 1024
        vec_vals[0] = 1.0
        query_vals = [0.0] * 1024
        query_vals[0] = 1.0
        embed_text = "Penal Code s.302 খুনের ব্যতিক্রম"

        with admin_connection(autocommit=False) as conn:
            register_vector(conn)
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        _INSERT_PASSAGE_SQL,
                        _make_passage_params(
                            p_id,
                            d_id,
                            "shared_base",
                            None,
                            text=embed_text,
                            embed_text=embed_text,
                            language="mixed",
                            embedding=HalfVector(vec_vals),
                        ),
                    )

        with db_session(case_id=None) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT passage_id, embedding <=> %s::halfvec(1024) AS cosine_dist
                    FROM passages
                    WHERE passage_id = %s
                      AND tsv @@ websearch_to_tsquery('simple', %s)
                      AND tsv @@ websearch_to_tsquery('simple', %s)
                    """,
                    (HalfVector(query_vals), p_id, "খুনের", "s.302"),
                )
                row = cur.fetchone()

        self.assertIsNotNone(row, "Bilingual simple FTS + halfvec query should match")
        self.assertEqual(row[0], p_id)
        self.assertAlmostEqual(float(row[1]), 0.0, places=4)


if __name__ == "__main__":
    unittest.main()
