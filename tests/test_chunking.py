import json
import tempfile
import unittest
from pathlib import Path

from backend.rag.chunking.concordance import process_concordance
from backend.rag.chunking.config import ChunkingConfig
from backend.rag.chunking.judgments import process_judgments, validate_paragraph_spans
from backend.rag.chunking.normalize import (
    detect_language,
    estimate_tokens_bge_m3,
    is_bijoy_ansi,
    normalize_statute_refs,
    sha256_text,
)
from backend.rag.chunking.statutes import process_statutes


def _load_record(path: str, target_id: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("id") == target_id:
                return r
    raise AssertionError(f"Record {target_id} not found in {path}")


class TestNormalization(unittest.TestCase):
    def test_token_estimation_and_language(self):
        en = "The prosecution must prove guilt beyond reasonable doubt."
        bn = "অভিযোগকারীর বক্তব্য অনুযায়ী আসামি ঘটনাস্থলে উপস্থিত ছিলেন।"
        mixed = "Section 302 of Penal Code অনুযায়ী আসামির বিরুদ্ধে অভিযোগ প্রমাণিত হয়েছে।"
        self.assertEqual(detect_language(en), "en")
        self.assertEqual(detect_language(bn), "bn")
        self.assertEqual(detect_language(mixed), "mixed")
        self.assertGreater(estimate_tokens_bge_m3(bn), len(bn) // 3)
        self.assertEqual(estimate_tokens_bge_m3(""), 0)

    def test_bijoy_detection_on_real_bd_records(self):
        b1 = _load_record("data/judgments_enriched/BD.jsonl", "jdg:27021bb9757a829b")
        b2 = _load_record("data/judgments_enriched/BD.jsonl", "jdg:72d2b2cd94845eeb")
        b3 = _load_record("data/judgments_enriched/BD.jsonl", "jdg:a8bb74cc0d03f7fb")
        self.assertTrue(is_bijoy_ansi(b1["body"]))
        self.assertTrue(is_bijoy_ansi(b2["body"]))
        self.assertTrue(is_bijoy_ansi(b3["body"]))

        # Ensure zero false positives on Unicode Bangla/mixed and English BD records
        known_bijoy = {"jdg:27021bb9757a829b", "jdg:72d2b2cd94845eeb", "jdg:a8bb74cc0d03f7fb"}
        with open("data/judgments_enriched/BD.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r["id"] in known_bijoy:
                    continue
                self.assertFalse(
                    is_bijoy_ansi(r["body"]),
                    f"False positive Bijoy detection on {r['id']} ({r.get('file')})",
                )

    def test_normalize_statute_refs_compound(self):
        refs = [
            "s.302/34 Penal Code",
            "s.302, 376, 377 and 201 Penal Code (IN)",
            "s.164 Code of Criminal Procedure",
            "s.27 Evidence Act, 1872",
            "Art.103 Constitution",
            "s.138 NI Act",
        ]
        got = normalize_statute_refs(refs)
        expected_subset = {
            "penal_code:302",
            "penal_code:34",
            "penal_code:376",
            "penal_code:377",
            "penal_code:201",
            "crpc:164",
            "evidence_act:27",
            "constitution:103",
            "ni_act:138",
        }
        self.assertTrue(expected_subset.issubset(set(got)), f"Missing keys: {expected_subset - set(got)}")


class TestSpanValidator(unittest.TestCase):
    def test_tricky_real_judgment_spans(self):
        # False-positive injury lists -> must reject enriched_spans
        inj1 = _load_record("data/judgments_enriched/BD.jsonl", "jdg:a989233074c4e3e7")
        inj2 = _load_record("data/judgments_enriched/BD.jsonl", "jdg:8df58d0bb216f6cb")
        self.assertFalse(validate_paragraph_spans(inj1["body"], inj1.get("paragraph_spans")))
        self.assertFalse(validate_paragraph_spans(inj2["body"], inj2.get("paragraph_spans")))

        # Well-formed BD judgment -> must accept enriched_spans
        good_bd = _load_record("data/judgments_enriched/BD.jsonl", "jdg:5e5b9d6636880243")
        self.assertTrue(validate_paragraph_spans(good_bd["body"], good_bd.get("paragraph_spans")))

        # Unnumbered BD judgment -> must reject
        unnum = _load_record("data/judgments_enriched/BD.jsonl", "jdg:1597a13bc24d60af")
        self.assertFalse(validate_paragraph_spans(unnum["body"], unnum.get("paragraph_spans")))


class TestPipelineEndToEnd(unittest.TestCase):
    def test_statutes_bd_and_in_sample_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = ChunkingConfig(out_dir=Path(tmp))
            by_sid, by_canon, c_stats = process_concordance(cfg)
            self.assertEqual(c_stats["total_edges"], 1376)
            self.assertGreater(c_stats["bd_linked_edges"], 1000)

            q_stat, s_stats = process_statutes(cfg, by_sid, by_canon)
            self.assertEqual(s_stats["continuations_stitched"], 111)

            # Index original statute texts by source_record_id
            orig_stat: dict[str, str] = {}
            for p in cfg.active_statute_files():
                with p.open("r", encoding="utf-8") as f:
                    for line in f:
                        r = json.loads(line)
                        orig_stat[r["id"]] = r.get("text") or ""

            # Verify 100% verbatim slice + sha256 + unique IDs + key provisions
            seen_ids: set[str] = set()
            s300_roles: set[str] = set()
            s300_has_exception_text = False
            s23_has_wrongful_loss = False
            ea4_has_shall_presume = False
            ea4_has_conclusive = False
            bnss531_roles: set[str] = set()

            with (cfg.out_dir / "statute_chunks.jsonl").open("r", encoding="utf-8") as f:
                for line in f:
                    ch = json.loads(line)
                    pid = ch["passage_id"]
                    self.assertNotIn(pid, seen_ids, f"Duplicate passage_id: {pid}")
                    seen_ids.add(pid)
                    self.assertTrue(ch["text"].strip())
                    self.assertTrue(ch["embed_text"].strip())
                    src = orig_stat[ch["source_record_id"]]
                    self.assertEqual(src[ch["char_start"] : ch["char_end"]], ch["text"])
                    self.assertEqual(sha256_text(ch["text"]), ch["text_sha256"])
                    self.assertLessEqual(ch["token_count_est"], cfg.max_tokens + 80)

                    if ch["provision_id"] == "penal_code_1860:s300":
                        s300_roles.add(ch["chunk_role"])
                        if "Exception 1" in ch["text"]:
                            s300_has_exception_text = True
                    elif ch["provision_id"] == "penal_code_1860:s23":
                        if "Wrongful loss" in ch["text"]:
                            s23_has_wrongful_loss = True
                    elif ch["provision_id"] == "evidence_act_1872:s4":
                        if "Shall presume" in ch["text"]:
                            ea4_has_shall_presume = True
                        if "Conclusive proof" in ch["text"]:
                            ea4_has_conclusive = True
                    elif ch["provision_id"] == "in_bnss_2023:s531":
                        bnss531_roles.add(ch["chunk_role"])

            self.assertIn("statute_main", s300_roles)
            self.assertIn("statute_exception", s300_roles)
            self.assertTrue(s300_has_exception_text)
            self.assertTrue(s23_has_wrongful_loss)
            self.assertTrue(ea4_has_shall_presume)
            self.assertTrue(ea4_has_conclusive)
            self.assertIn("statute_schedule", bnss531_roles)
            self.assertIn("statute_main", bnss531_roles)

            # BD judgments full check
            q_bd, bd_stats = process_judgments(cfg, "BD")
            q_bd_ids = {q.doc_id for q in q_bd}
            self.assertIn("jdg:27021bb9757a829b", q_bd_ids)
            self.assertIn("jdg:72d2b2cd94845eeb", q_bd_ids)

            orig_bd: dict[str, dict] = {}
            with open("data/judgments_enriched/BD.jsonl", "r", encoding="utf-8") as f:
                for line in f:
                    r = json.loads(line)
                    orig_bd[r["id"]] = r

            with (cfg.out_dir / "judgment_chunks_bd.jsonl").open("r", encoding="utf-8") as f:
                for line in f:
                    ch = json.loads(line)
                    pid = ch["passage_id"]
                    self.assertNotIn(pid, seen_ids, f"Duplicate passage_id: {pid}")
                    seen_ids.add(pid)
                    src = orig_bd[ch["doc_id"]][ch["source_field"]]
                    self.assertEqual(src[ch["char_start"] : ch["char_end"]], ch["text"])
                    self.assertEqual(sha256_text(ch["text"]), ch["text_sha256"])
                    self.assertLessEqual(ch["token_count_est"], cfg.max_tokens + 80)

            # IN judgments sample check (first 15 docs + explicit tricky docs)
            q_in, in_stats = process_judgments(cfg, "IN", limit=25)
            orig_in: dict[str, dict] = {}
            with open("data/judgments_enriched/IN.jsonl", "r", encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if i >= 25:
                        break
                    r = json.loads(line)
                    orig_in[r["id"]] = r

            hn_seen = 0
            with (cfg.out_dir / "judgment_chunks_in.jsonl").open("r", encoding="utf-8") as f:
                for line in f:
                    ch = json.loads(line)
                    pid = ch["passage_id"]
                    self.assertNotIn(pid, seen_ids, f"Duplicate passage_id: {pid}")
                    seen_ids.add(pid)
                    src = orig_in[ch["doc_id"]][ch["source_field"]]
                    self.assertEqual(src[ch["char_start"] : ch["char_end"]], ch["text"])
                    self.assertEqual(sha256_text(ch["text"]), ch["text_sha256"])
                    if ch["source_field"] == "headnote":
                        hn_seen += 1
                        self.assertFalse(ch["is_authoritative_court_text"])
                        self.assertEqual(ch["chunk_role"], "judgment_headnote")
                    else:
                        self.assertTrue(ch["is_authoritative_court_text"])
            self.assertGreater(hn_seen, 0)

            # Verify parenthesized (1) IN judgment jdgs:756b84c7cf85e872 strategy
            paren_doc = _load_record("data/judgments_enriched/IN.jsonl", "jdg:756b84c7cf85e872")
            self.assertFalse(validate_paragraph_spans(paren_doc["body"], paren_doc.get("paragraph_spans")))


if __name__ == "__main__":
    unittest.main()
