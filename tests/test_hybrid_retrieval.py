"""Milestone 2.4 verification suite: query parser + hybrid retrieval engine."""

from __future__ import annotations

import unittest

import numpy as np
from pgvector import HalfVector
from pgvector.psycopg import register_vector

from backend.db.connection import admin_connection, close_pool
from backend.rag.embedding.bge_m3 import BGEM3Embedder
from backend.rag.retrieval.hybrid import (
    ADVERSE_OUTCOME_TAGS,
    EDITORIAL_HEADNOTE_WARNING,
    RELIEF_OUTCOME_TAGS,
    HybridRetriever,
)
from backend.rag.retrieval.query_parser import expand_concordance_keys, parse_query

from tests.case_fixtures import create_cases_with_member, member_id, remove_cases_with_member


class TestQueryParser(unittest.TestCase):
    def test_english_section_and_act_patterns(self) -> None:
        q1 = parse_query("Section 300 of the Penal Code, 1860", use_db_concordance=False)
        self.assertIn("penal_code:300", q1.section_keys)
        self.assertIn("bns:101", q1.concordance_keys)
        self.assertEqual(q1.language, "en")

        q2 = parse_query("u/s 302 IPC and Penal Code s. 34", use_db_concordance=False)
        self.assertIn("penal_code:302", q2.section_keys)
        self.assertIn("penal_code:34", q2.section_keys)
        self.assertIn("bns:103", q2.concordance_keys)
        self.assertIn("bns:3", q2.concordance_keys)

        q3 = parse_query("ss. 299 and 304 of the Penal Code", use_db_concordance=False)
        self.assertIn("penal_code:299", q3.section_keys)
        self.assertIn("penal_code:304", q3.section_keys)

        q4 = parse_query("Cr.P.C. s. 164 and Evidence Act s. 27", use_db_concordance=False)
        self.assertIn("crpc:164", q4.section_keys)
        self.assertIn("evidence_act:27", q4.section_keys)
        self.assertIn("bnss:183", q4.concordance_keys)
        self.assertIn("bsa:23", q4.concordance_keys)

        q5 = parse_query("Explain penal_code_1860:s300 exceptions", use_db_concordance=False)
        self.assertIn("penal_code_1860:s300", q5.provision_ids)
        self.assertIn("penal_code:300", q5.section_keys)

    def test_enactment_years_not_treated_as_sections(self) -> None:
        q = parse_query(
            "Overview of Penal Code, 1860 and Evidence Act 1872 and CrPC 1898",
            use_db_concordance=False,
        )
        self.assertEqual(q.section_keys, [])
        self.assertEqual(q.concordance_keys, [])

    def test_bidirectional_concordance(self) -> None:
        self.assertIn("bns:103", expand_concordance_keys(["penal_code:302"], use_db=False))
        self.assertIn("penal_code:302", expand_concordance_keys(["bns:103"], use_db=False))
        self.assertIn("crpc:164", expand_concordance_keys(["bnss:183"], use_db=False))
        self.assertIn("evidence_act:27", expand_concordance_keys(["bsa:23"], use_db=False))

    def test_case_citation_extraction(self) -> None:
        samples = [
            ("[2023] 8 S.C.R. 152", "SCR"),
            ("(2013) 5 SCC 722", "SCC"),
            ("2023 INSC 561", "INSC"),
            ("AIR 1977 SC 1759", "AIR"),
            ("16 BLD (AD) 261", "BLD"),
            ("59 DLR (AD) 36", "DLR"),
            ("15 SCOB [2021] AD 76", "SCOB"),
            ("Death Reference No. 10 of 2019", "Death Reference"),
            ("Criminal Appeal No. 92 of 2023", "Criminal Appeal"),
        ]
        for text, expected_reporter in samples:
            parsed = parse_query(f"Cite {text} please", use_db_concordance=False)
            reporters = [c.reporter for c in parsed.case_citations]
            self.assertIn(expected_reporter, reporters, f"Failed for {text!r}: {parsed.case_citations}")

    def test_bangla_and_mixed_language(self) -> None:
        q_bn = parse_query(
            "ফৌজদারি কার্যবিধির ১৬৪ ধারায় স্বীকারোক্তিমূলক জবানবন্দি",
            use_db_concordance=False,
        )
        self.assertEqual(q_bn.language, "bn")
        self.assertIn("crpc:164", q_bn.section_keys)
        self.assertIn("bnss:183", q_bn.concordance_keys)

        q_bn2 = parse_query("দণ্ডবিধির ৩০২ ধারা অনুযায়ী খুনের শাস্তি", use_db_concordance=False)
        self.assertEqual(q_bn2.language, "bn")
        self.assertIn("penal_code:302", q_bn2.section_keys)

        q_mix = parse_query(
            "পুলিশ হেফাজতে আসামির তথ্যে আলামত উদ্ধার Evidence Act section 27",
            use_db_concordance=False,
        )
        self.assertEqual(q_mix.language, "mixed")
        self.assertIn("evidence_act:27", q_mix.section_keys)
        self.assertTrue(q_mix.lexical_query)


class TestHybridRetrieval(unittest.TestCase):
    embedder: BGEM3Embedder
    retriever: HybridRetriever

    @classmethod
    def setUpClass(cls) -> None:
        cls.embedder = BGEM3Embedder()
        cls.retriever = HybridRetriever(embedder=cls.embedder)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.embedder.unload()
        close_pool()

    def test_rls_isolation_across_all_channels(self) -> None:
        prefix = "test_hybrid_rls:"
        doc_a = f"{prefix}doc_a"
        doc_b = f"{prefix}doc_b"
        p_a = f"{prefix}p_a"
        p_b = f"{prefix}p_b"
        sentinel = "justitia_hybrid_rls_sentinel_q9x"
        create_cases_with_member("case_A", "case_B")
        vec_a = self.embedder.encode_query(sentinel)
        vec_b = vec_a.copy()

        try:
            with admin_connection(autocommit=False) as conn:
                register_vector(conn)
                with conn.transaction():
                    with conn.cursor() as cur:
                        for doc_id, case_id, title, outcomes in (
                            (doc_a, "case_A", "Hybrid RLS Case A", ["dismissed"]),
                            (doc_b, "case_B", "Hybrid RLS Case B", ["acquitted"]),
                        ):
                            cur.execute(
                                """
                                INSERT INTO legal_documents (
                                    doc_id, source_type, library_scope, case_id,
                                    jurisdiction, authority_tier, case_title,
                                    citation_display, outcome_tags
                                ) VALUES (%s, 'case_doc', 'case', %s, 'BD', 'bd_hcd', %s, %s, %s)
                                """,
                                (doc_id, case_id, title, title, outcomes),
                            )
                        for pid, doc_id, case_id, vec, outcomes in (
                            (p_a, doc_a, "case_A", vec_a, ["dismissed"]),
                            (p_b, doc_b, "case_B", vec_b, ["acquitted"]),
                        ):
                            cur.execute(
                                """
                                INSERT INTO passages (
                                    passage_id, doc_id, source_type, library_scope, case_id,
                                    jurisdiction, authority_tier, language, text, embed_text,
                                    source_record_id, source_field, char_start, char_end,
                                    text_sha256, chunk_index, token_count_est, chunk_role,
                                    is_authoritative_court_text, is_disposition,
                                    citation_display, outcome_tags, embedding
                                ) VALUES (
                                    %s, %s, 'case_doc', 'case', %s,
                                    'BD', 'bd_hcd', 'en', %s, %s,
                                    %s, 'body', 0, %s,
                                    %s, 0, 8, 'judgment_body',
                                    TRUE, FALSE, 'Synthetic Case Doc', %s, %s
                                )
                                """,
                                (
                                    pid,
                                    doc_id,
                                    case_id,
                                    sentinel,
                                    sentinel,
                                    doc_id,
                                    len(sentinel),
                                    f"sha_{case_id}_hybrid",
                                    outcomes,
                                    HalfVector(vec),
                                ),
                            )

            # case_A must see p_a and NEVER p_b (including contrary authorities)
            res_a = self.retriever.search(
                sentinel, case_id="case_A", user_id=member_id("case_A"), top_k=15, include_contrary=True
            )
            ids_a = {r["passage_id"] for r in res_a["results"]}
            contrary_a = {r["passage_id"] for r in res_a["contrary_authorities"]}
            self.assertIn(p_a, ids_a)
            self.assertNotIn(p_b, ids_a)
            self.assertNotIn(p_b, contrary_a)

            # case_B must see p_b and NEVER p_a
            res_b = self.retriever.search(
                sentinel, case_id="case_B", user_id=member_id("case_B"), top_k=15, include_contrary=True
            )
            ids_b = {r["passage_id"] for r in res_b["results"]}
            contrary_b = {r["passage_id"] for r in res_b["contrary_authorities"]}
            self.assertIn(p_b, ids_b)
            self.assertNotIn(p_a, ids_b)
            self.assertNotIn(p_a, contrary_b)

            # Unscoped session (case_id=None) must see NEITHER private case doc
            res_none = self.retriever.search(
                sentinel, case_id=None, top_k=15, include_contrary=True
            )
            ids_none = {r["passage_id"] for r in res_none["results"]}
            contrary_none = {r["passage_id"] for r in res_none["contrary_authorities"]}
            self.assertNotIn(p_a, ids_none)
            self.assertNotIn(p_b, ids_none)
            self.assertNotIn(p_a, contrary_none)
            self.assertNotIn(p_b, contrary_none)
        finally:
            with admin_connection(autocommit=False) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM passages WHERE passage_id LIKE %s", (f"{prefix}%",))
                        cur.execute("DELETE FROM legal_documents WHERE doc_id LIKE %s", (f"{prefix}%",))
            remove_cases_with_member("case_A", "case_B")

    def test_s300_automatic_exception_attachment(self) -> None:
        for query, require_main in (
            ("Section 300 Penal Code murder", True),
            ("grave and sudden provocation reducing murder to culpable homicide", False),
        ):
            res = self.retriever.search(query, top_k=15)
            results = res["results"]
            s300_hits = [r for r in results if r.get("provision_id") == "penal_code_1860:s300"]
            self.assertGreater(len(s300_hits), 0, f"Expected s.300 for query={query!r}")
            exc_hits = [r for r in s300_hits if r.get("chunk_role") == "statute_exception"]
            self.assertGreater(
                len(exc_hits),
                0,
                f"Expected statute_exception chunks in results for query={query!r}",
            )
            parent_candidates = (
                [r for r in s300_hits if r.get("chunk_role") == "statute_main"]
                if require_main
                else [r for r in s300_hits if r.get("chunk_role") != "statute_exception"]
            )
            self.assertGreater(
                len(parent_candidates),
                0,
                f"Expected parent s.300 chunk for query={query!r}",
            )
            has_attached_sibs = any(
                bool(r.get("attached_siblings"))
                and all(s["chunk_role"] == "statute_exception" for s in r["attached_siblings"])
                for r in parent_candidates
            )
            self.assertTrue(
                has_attached_sibs,
                f"Expected attached_siblings on s.300 parent chunk for query={query!r}",
            )

    def test_bns_concordance_retrieval(self) -> None:
        res = self.retriever.search("Section 103 BNS punishment for murder", top_k=15)
        prov_ids = {r.get("provision_id") for r in res["results"]}
        self.assertIn("in_bns_2023:s103", prov_ids)
        self.assertIn("penal_code_1860:s302", prov_ids)

    def test_headnote_to_body_resolution(self) -> None:
        # Target an Indian SC judgment with editorial headnotes (PraKash Nishad s.53A CrPC)
        res = self.retriever.search(
            "DNA profiling examination of accused person by medical practitioner section 53A CrPC",
            filters={"jurisdiction": "IN", "source_type": "judgment"},
            top_k=15,
        )
        results = res["results"]
        hn_hits = [r for r in results if not r.get("is_authoritative_court_text", True)]
        if not hn_hits:
            # Verify via explicit editorial headnote trigger on the same judgment corpus
            res = self.retriever.search(
                "Prakash Nishad Kewat Zinak Nishad Maharashtra DNA",
                filters={"jurisdiction": "IN", "source_type": "judgment"},
                top_k=15,
            )
            results = res["results"]
            hn_hits = [r for r in results if not r.get("is_authoritative_court_text", True)]

        self.assertGreater(
            len(hn_hits),
            0,
            "Expected at least one editorial headnote to surface for headnote->body resolution check",
        )
        result_auth_body_docs = {
            r["doc_id"]
            for r in results
            if r.get("is_authoritative_court_text", True) and r.get("source_field") == "body"
        }
        for hn in hn_hits:
            self.assertTrue(hn.get("is_headnote"))
            self.assertFalse(hn.get("is_authoritative_court_text"))
            self.assertEqual(hn.get("editorial_warning"), EDITORIAL_HEADNOTE_WARNING)
            attached = hn.get("attached_body_passages") or []
            self.assertGreater(len(attached), 0, f"Headnote {hn['passage_id']} missing attached body")
            for b in attached:
                self.assertEqual(b["doc_id"], hn["doc_id"])
                self.assertEqual(b["source_field"], "body")
                self.assertTrue(b["is_authoritative_court_text"])
            self.assertIn(
                hn["doc_id"],
                result_auth_body_docs,
                f"Expected authoritative judgment_body from {hn['doc_id']} promoted into results",
            )

    def test_contrary_authority_mode(self) -> None:
        res = self.retriever.search(
            "Section 302 Penal Code murder conviction circumstantial evidence",
            top_k=15,
            include_contrary=True,
            contrary_k=5,
        )
        contrary = res["contrary_authorities"]
        meta = res["contrary_meta"]
        self.assertIsNotNone(meta)
        self.assertGreater(len(contrary), 0, "Expected contrary authorities")

        primary_doc_ids = {
            r["doc_id"] for r in res["results"] if r.get("source_type") == "judgment"
        }
        target_tags = set(meta["target_outcome_tags"])
        if meta["dominant_polarity"] == "adverse":
            self.assertEqual(target_tags, set(RELIEF_OUTCOME_TAGS))
        else:
            self.assertEqual(target_tags, set(ADVERSE_OUTCOME_TAGS))

        for hit in contrary:
            self.assertEqual(hit["source_type"], "judgment")
            self.assertTrue(hit["is_authoritative_court_text"])
            self.assertNotIn(hit["doc_id"], primary_doc_ids)
            hit_tags = set(hit.get("outcome_tags") or [])
            self.assertTrue(
                bool(hit_tags & target_tags),
                f"Contrary hit {hit['doc_id']} tags={hit_tags} did not intersect {target_tags}",
            )

    def test_as_of_date_version_filter(self) -> None:
        res = self.retriever.search(
            "Section 103 BNS punishment for murder",
            filters={"as_of_date": "2020-01-01"},
            top_k=15,
        )
        prov_ids = {r.get("provision_id") for r in res["results"] if r.get("provision_id")}
        self.assertIn("penal_code_1860:s302", prov_ids)
        self.assertFalse(
            any(pid.startswith("in_bns_2023:") for pid in prov_ids),
            f"in_bns_2023 must be excluded as of 2020-01-01, got {prov_ids}",
        )


if __name__ == "__main__":
    unittest.main()
