"""Milestone 2.2 verification gate: bulk ingestion counts, exact lookup, graph, and FTS."""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path

from backend.db.connection import admin_connection, close_pool, db_session
from tests.case_fixtures import create_cases_with_member, member_id, remove_cases_with_member
from backend.rag.retrieval.exact_and_graph import (
    expand_judgment_citations,
    expand_statute_to_judgments,
    lexical_search,
    lookup_citation,
    lookup_provision,
)

REPORT_PATH = Path("data/chunks/chunking_report.json")


class TestIngestAndGraph(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        close_pool()

    def test_row_count_reconciliation(self) -> None:
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        exp_conc = report["corpora"]["concordance"]["total_edges"]
        exp_prov = report["corpora"]["statutes"]["total_provisions"]
        exp_stat_chunks = report["corpora"]["statutes"]["total_chunks"]
        exp_bd_docs = report["corpora"]["judgments_bd"]["docs_indexed"]
        exp_bd_chunks = report["corpora"]["judgments_bd"]["total_chunks"]
        exp_in_docs = report["corpora"]["judgments_in"]["docs_indexed"]
        exp_in_chunks = report["corpora"]["judgments_in"]["total_chunks"]

        with db_session(case_id=None) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM concordance_edges")
                conc_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM legal_provisions")
                prov_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM provision_versions")
                ver_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM legal_documents")
                doc_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM passages")
                p_total = cur.fetchone()[0]
                cur.execute(
                    """
                    SELECT source_type, jurisdiction, count(*)
                    FROM passages
                    GROUP BY source_type, jurisdiction
                    """
                )
                breakdown = {(r[0], r[1]): r[2] for r in cur.fetchall()}
                cur.execute("SELECT count(*) FROM passage_statute_refs")
                sref_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM passage_cited_cases")
                cited_cnt = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM provision_relations")
                rel_cnt = cur.fetchone()[0]

        self.assertEqual(conc_cnt, exp_conc)
        self.assertEqual(prov_cnt, exp_prov)
        self.assertEqual(ver_cnt, exp_prov)
        self.assertEqual(doc_cnt, exp_bd_docs + exp_in_docs)
        self.assertEqual(p_total, exp_stat_chunks + exp_bd_chunks + exp_in_chunks)

        stat_actual = breakdown.get(("statute", "BD"), 0) + breakdown.get(("statute", "IN"), 0)
        self.assertEqual(stat_actual, exp_stat_chunks)
        self.assertEqual(breakdown.get(("judgment", "BD"), 0), exp_bd_chunks)
        self.assertEqual(breakdown.get(("judgment", "IN"), 0), exp_in_chunks)

        self.assertGreater(sref_cnt, 190_000)
        self.assertGreater(cited_cnt, 60_000)
        self.assertGreater(rel_cnt, 2_000)

    def test_lookup_provision_penal_code_300(self) -> None:
        res = lookup_provision("penal_code:300", jurisdiction="BD")
        self.assertTrue(res["found"])
        self.assertEqual(res["provision"]["provision_id"], "penal_code_1860:s300")
        self.assertIsNotNone(res["version"])

        roles = {role: len(items) for role, items in res["chunks_by_role"].items()}
        self.assertEqual(roles.get("statute_main", 0), 1)
        self.assertEqual(roles.get("statute_exception", 0), 4)
        self.assertEqual(roles.get("statute_illustration", 0), 2)
        self.assertEqual(len(res["chunks"]), 7)

        new_ids = {c["new_statute_id"] for c in res["concordance"]}
        self.assertIn("in_bns_2023:s101", new_ids)

        rel_types = {r["rel_type"] for r in res["relations"]}
        self.assertIn("CONCORDANCE_OF", rel_types)
        self.assertIn("HAS_EXCEPTION", rel_types)

    def test_lookup_provision_evidence_27_and_crpc_164(self) -> None:
        ev = lookup_provision("evidence_act:27", jurisdiction="BD")
        self.assertTrue(ev["found"])
        self.assertEqual(ev["provision"]["provision_id"], "evidence_act_1872:s27")
        self.assertGreaterEqual(len(ev["chunks"]), 1)

        crpc = lookup_provision("crpc:164", jurisdiction="BD")
        self.assertTrue(crpc["found"])
        self.assertEqual(crpc["provision"]["provision_id"], "crpc_1898:s164")
        self.assertGreaterEqual(len(crpc["chunks"]), 1)

        # Expand to citing BD and IN judgments
        for key in ("evidence_act:27", "crpc:164"):
            bd_hits = expand_statute_to_judgments(key, jurisdiction="BD", limit=10)
            in_hits = expand_statute_to_judgments(key, jurisdiction="IN", limit=10)
            self.assertGreater(len(bd_hits), 0, f"Expected BD judgments citing {key}")
            self.assertGreater(len(in_hits), 0, f"Expected IN judgments citing {key}")
            self.assertTrue(all(h["is_authoritative_court_text"] for h in bd_hits + in_hits))

            combined = expand_statute_to_judgments(key, jurisdiction=None, limit=20)
            self.assertGreater(len(combined), 0)
            # Chunk-level BD hits should appear ahead of in_sc_persuasive within the same tier
            chunk_level_hits = [h for h in combined if h["is_chunk_level"]]
            if chunk_level_hits:
                tiers = [h["authority_tier"] for h in chunk_level_hits]
                if "in_sc_persuasive" in tiers:
                    first_in = tiers.index("in_sc_persuasive")
                    bd_after_in = [t for t in tiers[first_in:] if t.startswith("bd_")]
                    self.assertEqual(bd_after_in, [], f"BD tiers should precede IN in {key}")

    def test_lookup_citation(self) -> None:
        in_hits = lookup_citation("[2023] 8 S.C.R. 152")
        self.assertGreater(len(in_hits), 0)
        self.assertEqual(in_hits[0]["doc_id"], "jdg:2a3d6182c76d53a7")
        self.assertEqual(in_hits[0]["match_type"], "exact")

        bd_hits = lookup_citation("Death Reference No. 10 of 2019")
        self.assertGreater(len(bd_hits), 0)
        self.assertEqual(bd_hits[0]["doc_id"], "jdg:5e5b9d6636880243")
        self.assertEqual(bd_hits[0]["match_type"], "exact")

        fuzzy_hits = lookup_citation("Prakash Nishad State of Maharashtra")
        self.assertGreater(len(fuzzy_hits), 0)
        self.assertEqual(fuzzy_hits[0]["doc_id"], "jdg:2a3d6182c76d53a7")

    def test_expand_judgment_citations(self) -> None:
        for doc_id in ("jdg:2a3d6182c76d53a7", "jdg:5e5b9d6636880243"):
            res = expand_judgment_citations(doc_id)
            self.assertTrue(res["found"])
            self.assertEqual(res["document"]["doc_id"], doc_id)
            self.assertGreater(len(res["cited_cases"]), 0, f"Expected cited cases for {doc_id}")
            self.assertGreater(
                len(res["linked_provisions"]), 0, f"Expected linked provisions for {doc_id}"
            )

    def test_lexical_search_relevance_and_latency(self) -> None:
        # Warm-up query
        _ = lexical_search("murder provocation", limit=10)

        t0 = time.perf_counter()
        en_hits = lexical_search("grave and sudden provocation", limit=20)
        en_ms = (time.perf_counter() - t0) * 1000.0
        print(f"  [latency] en lexical_search: {en_ms:.1f} ms ({len(en_hits)} hits)")
        self.assertGreater(len(en_hits), 0)
        self.assertTrue(all(h["is_authoritative_court_text"] for h in en_hits))
        self.assertLess(en_ms, 100.0, f"English lexical search took {en_ms:.1f} ms (> 100 ms)")

        t1 = time.perf_counter()
        bn_hits = lexical_search("আমার", filters={"jurisdiction": "BD"}, limit=20)
        bn_ms = (time.perf_counter() - t1) * 1000.0
        print(f"  [latency] bn lexical_search: {bn_ms:.1f} ms ({len(bn_hits)} hits)")
        self.assertGreater(len(bn_hits), 0)
        self.assertTrue(all(h["jurisdiction"] == "BD" for h in bn_hits))
        self.assertTrue(all(h["is_authoritative_court_text"] for h in bn_hits))
        self.assertLess(bn_ms, 100.0, f"Bangla lexical search took {bn_ms:.1f} ms (> 100 ms)")

    def test_lexical_and_citation_search_enforce_case_rls(self) -> None:
        prefix = "test_search_rls:"
        doc_a = f"{prefix}doc_a"
        doc_b = f"{prefix}doc_b"
        p_a = f"{prefix}p_a"
        p_b = f"{prefix}p_b"
        sentinel = "justitia_rls_sentinel_token_xyz"
        create_cases_with_member("case_A", "case_B")
        try:
            with admin_connection(autocommit=False) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        for doc_id, case_id, title in (
                            (doc_a, "case_A", "Justitia RLS Sentinel Case A"),
                            (doc_b, "case_B", "Justitia RLS Sentinel Case B"),
                        ):
                            cur.execute(
                                """
                                INSERT INTO legal_documents (
                                    doc_id, source_type, library_scope, case_id,
                                    jurisdiction, authority_tier, case_title, citation_display
                                ) VALUES (%s, 'case_doc', 'case', %s, 'BD', 'bd_hcd', %s, %s)
                                """,
                                (doc_id, case_id, title, title),
                            )
                        for p_id, doc_id, case_id in (
                            (p_a, doc_a, "case_A"),
                            (p_b, doc_b, "case_B"),
                        ):
                            cur.execute(
                                """
                                INSERT INTO passages (
                                    passage_id, doc_id, source_type, library_scope, case_id,
                                    jurisdiction, authority_tier, language, text, embed_text,
                                    source_record_id, source_field, char_start, char_end,
                                    text_sha256, chunk_index, token_count_est, chunk_role,
                                    is_authoritative_court_text, is_disposition, citation_display
                                ) VALUES (
                                    %s, %s, 'case_doc', 'case', %s,
                                    'BD', 'bd_hcd', 'en', %s, %s,
                                    %s, 'body', 0, %s,
                                    %s, 0, 5, 'judgment_body',
                                    TRUE, FALSE, 'Synthetic Case Doc'
                                )
                                """,
                                (
                                    p_id, doc_id, case_id,
                                    sentinel, sentinel,
                                    doc_id, len(sentinel),
                                    f"sha_{case_id}",
                                ),
                            )

            # Lexical search via SECURITY DEFINER function must enforce case isolation
            hits_a = lexical_search(sentinel, case_id="case_A", user_id=member_id("case_A"), limit=10)
            self.assertEqual({h["passage_id"] for h in hits_a}, {p_a})

            hits_outsider = lexical_search(
                sentinel, case_id="case_A", user_id=member_id("case_B"), limit=10
            )
            self.assertEqual(hits_outsider, [])

            hits_none = lexical_search(sentinel, case_id=None, limit=10)
            self.assertEqual(hits_none, [])

            # Trigram citation search via SECURITY DEFINER function must enforce case isolation
            cit_a_looking_for_b = lookup_citation("Justitia RLS Sentinel Case B", case_id="case_A", user_id=member_id("case_A"))
            self.assertEqual(
                [h for h in cit_a_looking_for_b if h["doc_id"] == doc_b],
                [],
            )
            cit_b_looking_for_b = lookup_citation("Justitia RLS Sentinel Case B", case_id="case_B", user_id=member_id("case_B"))
            self.assertIn(doc_b, {h["doc_id"] for h in cit_b_looking_for_b})
        finally:
            with admin_connection(autocommit=False) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM passages WHERE passage_id LIKE %s", (f"{prefix}%",))
                        cur.execute("DELETE FROM legal_documents WHERE doc_id LIKE %s", (f"{prefix}%",))
            remove_cases_with_member("case_A", "case_B")


if __name__ == "__main__":
    unittest.main()
