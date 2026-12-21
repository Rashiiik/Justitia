"""Milestone 2.5 verification suite: deterministic citation verifier & grounded Q&A contract.

Requirements covered:
  FR-48, FR-56, FR-57, FR-58, FR-59, FR-71, FR-73,
  NFR-01, NFR-05, NFR-06, NFR-07, NFR-08, NFR-21.
"""

from __future__ import annotations

import json
import logging
import os
import unittest
from typing import Any
from unittest.mock import patch

import httpx
from dotenv import load_dotenv

from backend.rag.grounding import (
    EDITORIAL_HEADNOTE_WARNING,
    GROUNDED_SYSTEM_PROMPT,
    GroundedQARunner,
    LLMConfig,
    LLMResponse,
    OpenAICompatibleLLMClient,
    PassageRow,
    build_context_passage_map,
    detect_verdict_or_probability_language,
    locate_quote_in_passage,
    render_citation_display,
    run_grounded_qa,
    verify_claims,
)

load_dotenv()


def _make_full_source_and_passage(
    *,
    prefix: str,
    chunk_text: str,
    suffix: str = "\n\n[End of excerpt.]",
    passage_id: str,
    doc_id: str,
    source_type: str = "judgment",
    source_field: str = "body",
    chunk_role: str = "judgment_body",
    is_authoritative_court_text: bool = True,
    citation_display: str = "",
    citation_meta: dict[str, Any] | None = None,
    jurisdiction: str = "BD",
    authority_tier: str = "bd_ad",
    language: str = "en",
    provision_id: str | None = None,
    version_id: str | None = None,
) -> tuple[str, PassageRow]:
    full_source = prefix + chunk_text + suffix
    char_start = len(prefix)
    char_end = char_start + len(chunk_text)
    passage = PassageRow(
        passage_id=passage_id,
        doc_id=doc_id,
        source_type=source_type,
        jurisdiction=jurisdiction,
        authority_tier=authority_tier,
        language=language,
        text=chunk_text,
        source_record_id=doc_id,
        source_field=source_field,
        char_start=char_start,
        char_end=char_end,
        chunk_role=chunk_role,
        is_authoritative_court_text=is_authoritative_court_text,
        citation_display=citation_display,
        citation_meta=citation_meta or {},
        provision_id=provision_id,
        version_id=version_id,
    )
    return full_source, passage


class _MockLLMClient:
    """Deterministic fake LLM client returning queued JSON payloads."""

    def __init__(self, responses: list[str], *, stop_reason: str = "stop") -> None:
        self._responses = list(responses)
        self._stop_reason = stop_reason
        self.calls: list[tuple[str, str]] = []

    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        self.calls.append((system_prompt, user_prompt))
        if not self._responses:
            raise AssertionError("MockLLMClient ran out of queued responses.")
        content = self._responses.pop(0)
        p_toks = max(1, len(system_prompt + user_prompt) // 4)
        c_toks = max(1, len(content) // 4)
        return LLMResponse(
            content=content,
            prompt_tokens=p_toks,
            completion_tokens=c_toks,
            total_tokens=p_toks + c_toks,
            stop_reason=self._stop_reason,
            latency_ms=12.5,
            retries=0,
            model="mock/justitia-test-model",
        )


class _CapturingLogHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(self.format(record))


def _build_criminal_law_fixtures() -> list[dict[str, Any]]:
    """Build 5 criminal-law Q&A scenarios with authentic source text and offsets."""
    s1_full, p1 = _make_full_source_and_passage(
        prefix="THE PENAL CODE, 1860\nChapter XVI — Offences Affecting the Human Body\n\n",
        chunk_text=(
            "Exception 1.- Culpable homicide is not murder if the offender, whilst deprived "
            "of the power of self-control by grave and sudden provocation, causes the death "
            "of the person who gave the provocation or causes the death of any other person "
            "by mistake or accident."
        ),
        passage_id="st:penal_code_1860:300:exc:01",
        doc_id="penal_code_1860:s300",
        source_type="statute",
        source_field="text",
        chunk_role="statute_exception",
        is_authoritative_court_text=True,
        citation_display="Penal Code, 1860 (BD), s. 300, Exception 1",
        citation_meta={
            "act_title": "The Penal Code, 1860",
            "section": "300",
            "title": "Murder",
            "page": 88,
        },
        authority_tier="bd_statute",
        provision_id="penal_code_1860:s300",
        version_id="penal_code_1860:s300:v1",
    )

    s2_full, p2 = _make_full_source_and_passage(
        prefix="THE PENAL CODE, 1860\nPunishment for murder\n",
        chunk_text=(
            "302. Whoever commits murder shall be punished with death, or imprisonment "
            "for life, and shall also be liable to fine."
        ),
        passage_id="st:penal_code_1860:302:main:00",
        doc_id="penal_code_1860:s302",
        source_type="statute",
        source_field="text",
        chunk_role="statute_main",
        is_authoritative_court_text=True,
        citation_display="Penal Code, 1860 (BD), s. 302",
        citation_meta={
            "act_title": "The Penal Code, 1860",
            "section": "302",
            "title": "Punishment for murder",
            "page": 91,
        },
        authority_tier="bd_statute",
        provision_id="penal_code_1860:s302",
        version_id="penal_code_1860:s302:v1",
    )

    s3_full, p3 = _make_full_source_and_passage(
        prefix="APPELLATE DIVISION JUDGMENT\n[Para 1-11 omitted]\n\n",
        chunk_text=(
            "(12) A retracted confessional statement recorded under section 164 of the Code "
            "of Criminal Procedure may form the basis of conviction if the Court is satisfied "
            "that it was both voluntary and true; however, as a rule of prudence, the Court "
            "ordinarily seeks independent corroboration on material particulars."
        ),
        passage_id="jdg:bd_ad_sample_164:body:0003",
        doc_id="bd_ad_sample_164",
        source_type="judgment",
        source_field="body",
        chunk_role="judgment_body",
        is_authoritative_court_text=True,
        citation_display="State v. Rahman, 59 DLR (AD) 36, para. 12",
        citation_meta={
            "case_title": "State v. Rahman",
            "citation": "59 DLR (AD) 36",
            "division": "AD",
            "year": 2007,
            "para_start": 12,
            "para_end": 12,
            "page": 41,
        },
        authority_tier="bd_ad",
    )

    s4_full, p4 = _make_full_source_and_passage(
        prefix="THE EVIDENCE ACT, 1872\nRelevancy of confessions\n\n",
        chunk_text=(
            "27. Provided that, when any fact is deposed to as discovered in consequence of "
            "information received from a person accused of any offence, in the custody of a "
            "police-officer, so much of such information, whether it amounts to a confession "
            "or not, as relates distinctly to the fact thereby discovered, may be proved."
        ),
        passage_id="st:evidence_act_1872:27:main:00",
        doc_id="evidence_act_1872:s27",
        source_type="statute",
        source_field="text",
        chunk_role="statute_main",
        is_authoritative_court_text=True,
        citation_display="Evidence Act, 1872 (BD), s. 27",
        citation_meta={
            "act_title": "The Evidence Act, 1872",
            "section": "27",
            "title": "How much of information received from accused may be proved",
            "page": 19,
        },
        authority_tier="bd_statute",
        provision_id="evidence_act_1872:s27",
        version_id="evidence_act_1872:s27:v1",
    )

    s5_full, p5 = _make_full_source_and_passage(
        prefix="THE EVIDENCE ACT, 1872\nStatements by persons who cannot be called\n\n",
        chunk_text=(
            "32. (1) When the statement is made by a person as to the cause of his death, "
            "or as to any of the circumstances of the transaction which resulted in his death, "
            "in cases in which the cause of that person's death comes into question, such "
            "statements are relevant whether the person who made them was or was not, at the "
            "time when they were made, under expectation of death."
        ),
        passage_id="st:evidence_act_1872:32:sub:00",
        doc_id="evidence_act_1872:s32",
        source_type="statute",
        source_field="text",
        chunk_role="statute_subsection",
        is_authoritative_court_text=True,
        citation_display="Evidence Act, 1872 (BD), s. 32(1)",
        citation_meta={
            "act_title": "The Evidence Act, 1872",
            "section": "32",
            "title": "Cases in which statement of relevant fact by person who is dead or cannot be found, etc., is relevant",
            "page": 24,
        },
        authority_tier="bd_statute",
        provision_id="evidence_act_1872:s32",
        version_id="evidence_act_1872:s32:v1",
    )

    return [
        {
            "question": "When does grave and sudden provocation reduce murder to culpable homicide under section 300 Penal Code?",
            "full_source": s1_full,
            "passage": p1,
            "valid_quote": (
                "Culpable homicide is not murder if the offender, whilst deprived of the "
                "power of self-control by grave and sudden provocation, causes the death "
                "of the person who gave the provocation"
            ),
            "claim_text": "Grave and sudden provocation depriving the offender of self-control reduces the act to culpable homicide not amounting to murder.",
        },
        {
            "question": "What is the prescribed punishment for murder under section 302 of the Penal Code?",
            "full_source": s2_full,
            "passage": p2,
            "valid_quote": "Whoever commits murder shall be punished with death, or imprisonment for life, and shall also be liable to fine.",
            "claim_text": "Murder is punishable with death or imprisonment for life, and fine.",
        },
        {
            "question": "What is the evidentiary value of a retracted confession recorded under section 164 CrPC?",
            "full_source": s3_full,
            "passage": p3,
            "valid_quote": (
                "may form the basis of conviction if the Court is satisfied that it was "
                "both voluntary and true; however, as a rule of prudence, the Court "
                "ordinarily seeks independent corroboration on material particulars."
            ),
            "claim_text": "A voluntary and true retracted confession can sustain conviction, though prudence ordinarily calls for independent corroboration on material particulars.",
        },
        {
            "question": "When is discovery information received from an accused in police custody admissible under section 27 Evidence Act?",
            "full_source": s4_full,
            "passage": p4,
            "valid_quote": (
                "so much of such information, whether it amounts to a confession or not, "
                "as relates distinctly to the fact thereby discovered, may be proved."
            ),
            "claim_text": "Only the portion of information from an accused in police custody that relates distinctly to a discovered fact may be proved.",
        },
        {
            "question": "When is a dying declaration admissible under section 32(1) of the Evidence Act?",
            "full_source": s5_full,
            "passage": p5,
            "valid_quote": (
                "statements are relevant whether the person who made them was or was not, "
                "at the time when they were made, under expectation of death."
            ),
            "claim_text": "A statement relating to the cause of death or circumstances of the transaction resulting in death is relevant regardless of expectation of death.",
        },
    ]


class TestAdversarialCitationVerifier(unittest.TestCase):
    """Adversarial rejection and FR-56/FR-57/FR-58/NFR-07 hard enforcement tests."""

    def setUp(self) -> None:
        self.body_full, self.body_passage = _make_full_source_and_passage(
            prefix="PREAMBLE\n\n",
            chunk_text=(
                "The Appellate Division held that mere delay in lodging the FIR is not by "
                "itself fatal to the prosecution case where a satisfactory explanation is "
                "offered on record."
            ),
            passage_id="jdg:test_case_01:body:0001",
            doc_id="test_case_01",
            source_field="body",
            chunk_role="judgment_body",
            is_authoritative_court_text=True,
            citation_display="State v. Kabir, 16 BLD (AD) 261, para. 4",
            citation_meta={
                "case_title": "State v. Kabir",
                "citation": "16 BLD (AD) 261",
                "division": "AD",
                "year": 1996,
                "para_start": 4,
                "para_end": 4,
                "page": 263,
            },
        )
        self.headnote_full, self.headnote_passage = _make_full_source_and_passage(
            prefix="HEADNOTE SECTION\n",
            chunk_text=(
                "Held: Editorial summary states that unexplained delay in FIR creates "
                "reasonable doubt regarding fabrication."
            ),
            passage_id="jdg:test_case_01:hn:0000",
            doc_id="test_case_01",
            source_field="headnote",
            chunk_role="judgment_headnote",
            is_authoritative_court_text=False,
            citation_display="State v. Kabir, 16 BLD (AD) 261",
            citation_meta={
                "case_title": "State v. Kabir",
                "citation": "16 BLD (AD) 261",
                "division": "AD",
                "year": 1996,
            },
        )
        self.omitted_full, self.omitted_passage = _make_full_source_and_passage(
            prefix="DB RECORD\n",
            chunk_text=(
                "Real database passage text that was NOT included in the prompt context "
                "sent to the model."
            ),
            passage_id="st:penal_code_1860:304:main:00",
            doc_id="penal_code_1860:s304",
            source_type="statute",
            source_field="text",
            chunk_role="statute_main",
            is_authoritative_court_text=True,
            citation_display="Penal Code, 1860 (BD), s. 304",
            authority_tier="bd_statute",
        )
        self.context = build_context_passage_map([self.body_passage, self.headnote_passage])

    def test_hallucinated_passage_id_rejected(self) -> None:
        result = verify_claims(
            [
                {
                    "claim_text": "Court held bail must be granted automatically.",
                    "support_label": "supports",
                    "citations": [
                        {
                            "passage_id": "jdg:invented_999:body:0001",
                            "quote": "bail must be granted automatically",
                        }
                    ],
                }
            ],
            self.context,
        )
        self.assertEqual(result.verified_citation_count, 0)
        self.assertEqual(result.rejected_citation_count, 1)
        self.assertEqual(result.rejection_reasons, {"passage_not_in_context": 1})
        self.assertTrue(result.claims[0].unsupported)
        self.assertFalse(result.claims[0].is_supported)
        self.assertEqual(result.claims[0].support_label, "does_not_support")
        self.assertIn("unsupported_no_verified_citations", result.claims[0].flags)
        self.assertTrue(result.insufficient_support)
        self.assertFalse(result.has_unverified_displayed_citations)

    def test_real_db_passage_omitted_from_context_rejected(self) -> None:
        # Even when the quote is 100% verbatim in the real DB row, omitting it from
        # context_passages MUST cause deterministic rejection.
        result = verify_claims(
            [
                {
                    "claim_text": "Statute text from outside prompt context.",
                    "support_label": "supports",
                    "citations": [
                        {
                            "passage_id": self.omitted_passage.passage_id,
                            "quote": "Real database passage text that was NOT included in the prompt context",
                        }
                    ],
                }
            ],
            self.context,
        )
        self.assertEqual(result.verified_citation_count, 0)
        self.assertEqual(result.rejected_citation_count, 1)
        self.assertEqual(
            result.claims[0].rejected_citations[0].rejection_reason,
            "passage_not_in_context",
        )
        self.assertTrue(result.claims[0].unsupported)
        self.assertTrue(result.insufficient_support)

    def test_subtly_altered_paraphrased_ellipsis_and_empty_quotes_rejected(self) -> None:
        bad_quotes = [
            # Single-word subtle alteration ("always" vs "not by itself")
            "mere delay in lodging the FIR is always fatal to the prosecution case",
            # Paraphrase
            "a late FIR does not automatically defeat the prosecution if explained",
            # Ellipsis splicing
            "mere delay in lodging the FIR ... satisfactory explanation is offered",
            # Wrong section/ungrounded phrase
            "section 302 requires mandatory acquittal",
            # Empty / whitespace / punctuation-only quotes
            "",
            "   \n\t ",
            "...",
            "ab",
        ]
        claims = [
            {
                "claim_text": f"Bad quote test {i}",
                "support_label": "supports",
                "citations": [{"passage_id": self.body_passage.passage_id, "quote": q}],
            }
            for i, q in enumerate(bad_quotes)
        ]
        result = verify_claims(claims, self.context)
        self.assertEqual(result.verified_citation_count, 0)
        self.assertEqual(result.rejected_citation_count, len(bad_quotes))
        self.assertEqual(result.unsupported_claims, len(bad_quotes))
        self.assertTrue(result.insufficient_support)
        self.assertEqual(result.rejection_reasons["quote_not_found_in_passage"], 4)
        self.assertEqual(result.rejection_reasons["empty_quote"], 4)

    def test_headnote_cited_as_binding_holding_rejected_even_when_claim_type_omitted(self) -> None:
        hn_quote = "unexplained delay in FIR creates reasonable doubt regarding fabrication."
        for claim_type in ("legal_holding", None):
            payload: dict[str, Any] = {
                "claim_text": "Unexplained delay in lodging the FIR creates reasonable doubt.",
                "support_label": "supports",
                "citations": [{"passage_id": self.headnote_passage.passage_id, "quote": hn_quote}],
            }
            if claim_type is not None:
                payload["claim_type"] = claim_type
            result = verify_claims([payload], self.context)
            self.assertEqual(result.verified_citation_count, 0)
            self.assertEqual(
                result.claims[0].rejected_citations[0].rejection_reason,
                "editorial_headnote_sole_authority",
            )
            self.assertTrue(result.claims[0].headnote_only)
            self.assertTrue(result.claims[0].unsupported)
            self.assertIn("headnote_only_authority", result.claims[0].flags)
            self.assertIn("weak_support", result.claims[0].flags)
            self.assertIn("unsupported_no_verified_citations", result.claims[0].flags)

    def test_editorial_summary_on_headnote_only_is_flagged_weak(self) -> None:
        hn_quote = "unexplained delay in FIR creates reasonable doubt regarding fabrication."
        result = verify_claims(
            [
                {
                    "claim_text": "The reporter headnote summarizes delay as creating doubt.",
                    "claim_type": "editorial_summary",
                    "support_label": "partially_supports",
                    "citations": [{"passage_id": self.headnote_passage.passage_id, "quote": hn_quote}],
                }
            ],
            self.context,
        )
        self.assertEqual(result.verified_citation_count, 1)
        cl = result.claims[0]
        self.assertTrue(cl.headnote_only)
        self.assertFalse(cl.has_authoritative_support)
        self.assertTrue(cl.weak_support)
        self.assertEqual(cl.support_label, "partially_supports")
        self.assertIn("editorial_headnote_only", cl.flags)
        cit = cl.verified_citations[0]
        self.assertTrue(cit.is_headnote)
        self.assertEqual(cit.editorial_warning, EDITORIAL_HEADNOTE_WARNING)
        self.assertIn("[Editorial Headnote — not court text]", cit.citation_display)

    def test_mixed_claim_authoritative_plus_headnote(self) -> None:
        result = verify_claims(
            [
                {
                    "claim_text": "Delay in FIR is not by itself fatal if explained satisfactorily.",
                    "claim_type": "legal_holding",
                    "support_label": "supports",
                    "citations": [
                        {
                            "passage_id": self.body_passage.passage_id,
                            "quote": "mere delay in lodging the FIR is not by itself fatal to the prosecution case",
                        },
                        {
                            "passage_id": self.headnote_passage.passage_id,
                            "quote": "unexplained delay in FIR creates reasonable doubt",
                        },
                    ],
                }
            ],
            self.context,
        )
        cl = result.claims[0]
        self.assertEqual(len(cl.verified_citations), 2)
        self.assertTrue(cl.has_authoritative_support)
        self.assertFalse(cl.headnote_only)
        self.assertTrue(cl.is_supported)
        self.assertEqual(cl.support_label, "supports")
        self.assertIn("includes_editorial_headnote", cl.flags)
        hn_cit = [c for c in cl.verified_citations if c.is_headnote][0]
        self.assertEqual(hn_cit.editorial_warning, EDITORIAL_HEADNOTE_WARNING)

    def test_model_written_citation_display_ignored_fr56(self) -> None:
        spoofed_display = "FAKE CASE v. FAKE STATE, 999 DLR (AD) 1 [MODEL HALLUCINATED]"
        result = verify_claims(
            [
                {
                    "claim_text": "Delay in FIR is not by itself fatal when satisfactorily explained.",
                    "support_label": "supports",
                    "citations": [
                        {
                            "passage_id": self.body_passage.passage_id,
                            "quote": "mere delay in lodging the FIR is not by itself fatal",
                            "citation_display": spoofed_display,
                            "citation": spoofed_display,
                        }
                    ],
                }
            ],
            self.context,
        )
        self.assertEqual(result.verified_citation_count, 1)
        cit = result.claims[0].verified_citations[0]
        self.assertEqual(cit.citation_display, self.body_passage.citation_display)
        self.assertNotIn("FAKE CASE", cit.citation_display)
        self.assertEqual(cit.page, 263)
        self.assertEqual(cit.para_start, 4)
        self.assertEqual(cit.para_end, 4)

    def test_citation_display_fallback_from_citation_meta(self) -> None:
        p = PassageRow(
            passage_id="jdg:meta_only:body:0001",
            doc_id="meta_only",
            source_type="judgment",
            text="Some authoritative court text.",
            is_authoritative_court_text=True,
            citation_display="",
            citation_meta={
                "case_title": "Rahman v. State",
                "citation": "15 SCOB [2021] AD 76",
                "court": "Supreme Court",
                "division": "AD",
                "year": 2021,
                "para_start": 7,
                "para_end": 8,
                "page": 80,
            },
        )
        rendered = render_citation_display(p)
        self.assertIn("Rahman v. State", rendered)
        self.assertIn("15 SCOB [2021] AD 76", rendered)
        self.assertIn("paras. 7-8", rendered)
        self.assertIn("p. 80", rendered)

    def test_partial_support_flagged_weak_fr58(self) -> None:
        result = verify_claims(
            [
                {
                    "claim_text": "Delayed FIR requires acquittal in every criminal case.",
                    "support_label": "partially_supports",
                    "citations": [
                        {
                            "passage_id": self.body_passage.passage_id,
                            "quote": "mere delay in lodging the FIR is not by itself fatal",
                            "support_label": "partially_supports",
                        }
                    ],
                }
            ],
            self.context,
        )
        self.assertEqual(result.partially_supported_claims, 1)
        self.assertEqual(result.supported_claims, 0)
        self.assertTrue(result.claims[0].weak_support)
        self.assertEqual(result.claims[0].support_label, "partially_supports")
        self.assertIn("weak_support", result.claims[0].flags)
        self.assertTrue(result.claims[0].verified_citations[0].weak_support)


class TestQuoteOffsetVerification(unittest.TestCase):
    """Exact and whitespace-normalized verbatim offset tests (FR-59)."""

    def test_exact_quote_offsets_match_original_source_record(self) -> None:
        full_source, passage = _make_full_source_and_passage(
            prefix="Page 14 header\r\n" + ("." * 120) + "\r\n",
            chunk_text="The prosecution must prove guilt beyond all reasonable doubt.",
            passage_id="jdg:offset_01:body:0002",
            doc_id="offset_01",
            citation_display="State v. Hasan, 2020 BD SC 12",
            citation_meta={"page": 14},
        )
        quote = "prove guilt beyond all reasonable doubt."
        res = verify_claims(
            [
                {
                    "claim_text": "Prosecution bears the burden to prove guilt beyond reasonable doubt.",
                    "support_label": "supports",
                    "citations": [{"passage_id": passage.passage_id, "quote": quote}],
                }
            ],
            {passage.passage_id: passage},
        )
        cit = res.claims[0].verified_citations[0]
        self.assertEqual(cit.match_mode, "exact")
        self.assertEqual(cit.quote, quote)
        self.assertEqual(full_source[cit.quote_char_start : cit.quote_char_end], cit.quote)
        self.assertEqual(
            passage.text[cit.passage_char_start : cit.passage_char_end],
            cit.quote,
        )
        self.assertGreater(cit.quote_char_start, 100)

    def test_whitespace_wrapped_quote_maps_back_to_exact_verbatim_offsets(self) -> None:
        chunk_text = (
            "The Court observed\r\n"
            "   that\t\tcircumstantial   evidence\u00a0must form\n"
            "a complete chain unerringly pointing to the guilt of the accused."
        )
        full_source, passage = _make_full_source_and_passage(
            prefix="HEADER LINE 1\nHEADER LINE 2\n\n",
            chunk_text=chunk_text,
            passage_id="jdg:ws_01:body:0005",
            doc_id="ws_01",
            citation_display="State v. Karim, 2019 BD SC 44",
        )
        wrapped_quote = (
            "that circumstantial evidence must form a complete chain "
            "unerringly pointing to the guilt"
        )
        res = verify_claims(
            [
                {
                    "claim_text": "Circumstantial evidence must form a complete chain.",
                    "support_label": "supports",
                    "citations": [{"passage_id": passage.passage_id, "quote": wrapped_quote}],
                }
            ],
            {passage.passage_id: passage},
        )
        self.assertEqual(res.verified_citation_count, 1)
        cit = res.claims[0].verified_citations[0]
        self.assertEqual(cit.match_mode, "whitespace_normalized")
        self.assertEqual(cit.model_quote, wrapped_quote)
        # Returned `quote` MUST be the exact verbatim slice from the source record
        self.assertEqual(full_source[cit.quote_char_start : cit.quote_char_end], cit.quote)
        self.assertIn("\t\t", cit.quote)
        self.assertIn("\u00a0", cit.quote)

    def test_bangla_unicode_exact_and_whitespace_wrapped_offsets(self) -> None:
        chunk_text = (
            "ফৌজদারি কার্যবিধির ১৬৪ ধারায়\n"
            "  স্বীকারোক্তিমূলক   জবানবন্দি স্বেচ্ছাপ্রণোদিত ও সত্য হতে হবে।"
        )
        full_source, passage = _make_full_source_and_passage(
            prefix="বাংলাদেশ সুপ্রিম কোর্ট\n\n",
            chunk_text=chunk_text,
            passage_id="jdg:bn_01:body:0001",
            doc_id="bn_01",
            language="bn",
            citation_display="রাষ্ট্র বনাম করিম (BD SC)",
        )
        exact_q = "স্বীকারোক্তিমূলক   জবানবন্দি"
        wrapped_q = "ফৌজদারি কার্যবিধির ১৬৪ ধারায় স্বীকারোক্তিমূলক জবানবন্দি স্বেচ্ছাপ্রণোদিত ও সত্য"

        loc_exact = locate_quote_in_passage(chunk_text, exact_q)
        self.assertIsNotNone(loc_exact)
        assert loc_exact is not None
        self.assertEqual(loc_exact[2], "exact")

        res = verify_claims(
            [
                {
                    "claim_text": "১৬৪ ধারার জবানবন্দি স্বেচ্ছাপ্রণোদিত ও সত্য হতে হবে।",
                    "support_label": "supports",
                    "citations": [
                        {"passage_id": passage.passage_id, "quote": exact_q},
                        {"passage_id": passage.passage_id, "quote": wrapped_q},
                    ],
                }
            ],
            {passage.passage_id: passage},
        )
        self.assertEqual(res.verified_citation_count, 2)
        for cit in res.claims[0].verified_citations:
            self.assertEqual(full_source[cit.quote_char_start : cit.quote_char_end], cit.quote)
        modes = {c.match_mode for c in res.claims[0].verified_citations}
        self.assertEqual(modes, {"exact", "whitespace_normalized"})


class TestGroundedQARunnerAndCompliance(unittest.TestCase):
    """Tests for OpenRouter ZDR config, NFR-01/05/06/08/21, FR-48/71/73, and 5-question smoke test."""

    def test_openrouter_zdr_payload_and_local_switch_nfr01_nfr21(self) -> None:
        captured_requests: list[tuple[str, dict[str, Any], dict[str, str]]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured_requests.append((str(request.url), body, dict(request.headers)))
            return httpx.Response(
                200,
                json={
                    "model": body["model"],
                    "choices": [
                        {
                            "message": {"content": '{"answer_summary":"ok","insufficient_material":true,"claims":[]}'},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125},
                },
            )

        transport = httpx.MockTransport(handler)

        # OpenRouter ZDR default
        or_cfg = LLMConfig(
            base_url="https://openrouter.ai/api/v1",
            model="google/gemini-2.5-flash",
            api_key="test-key-not-real",
            zero_data_retention=True,
        )
        or_client = OpenAICompatibleLLMClient(config=or_cfg, transport=transport)
        resp = or_client.complete("sys", "user")
        self.assertEqual(resp.prompt_tokens, 100)
        self.assertEqual(resp.completion_tokens, 25)
        self.assertEqual(resp.stop_reason, "stop")

        url, body, headers = captured_requests[0]
        self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(body["provider"], {"zdr": True, "data_collection": "deny"})
        self.assertEqual(body["plugins"], [])
        self.assertIn("authorization", {k.lower() for k in headers})

        # Local OpenAI-compatible server via env vars (NFR-21)
        with patch.dict(
            os.environ,
            {
                "LLM_BASE_URL": "http://127.0.0.1:8000/v1",
                "LLM_MODEL": "local/llama-3.1-8b-instruct",
                "LLM_API_KEY": "",
            },
            clear=False,
        ):
            local_cfg = LLMConfig.from_env()
            self.assertFalse(local_cfg.is_openrouter)
            self.assertFalse(local_cfg.zero_data_retention)
            local_client = OpenAICompatibleLLMClient(config=local_cfg, transport=transport)
            local_client.complete("sys", "user")

        local_url, local_body, _ = captured_requests[1]
        self.assertEqual(local_url, "http://127.0.0.1:8000/v1/chat/completions")
        self.assertNotIn("provider", local_body)
        self.assertNotIn("plugins", local_body)

        # Reject :online web-search model suffix (NFR-01)
        with self.assertRaises(ValueError):
            with patch.dict(os.environ, {"LLM_MODEL": "google/gemini-2.5-flash:online"}):
                LLMConfig.from_env()

    def test_llm_client_retries_and_response_format_fallback(self) -> None:
        attempts = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            body = json.loads(request.content.decode("utf-8"))
            if attempts["count"] == 1:
                return httpx.Response(429, text="rate limited")
            if attempts["count"] == 2:
                self.assertIn("response_format", body)
                return httpx.Response(400, text="unsupported parameter: response_format")
            self.assertNotIn("response_format", body)
            return httpx.Response(
                200,
                json={
                    "model": "local/model",
                    "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                },
            )

        cfg = LLMConfig(
            base_url="http://127.0.0.1:9000/v1",
            model="local/model",
            max_retries=2,
        )
        client = OpenAICompatibleLLMClient(config=cfg, transport=httpx.MockTransport(handler))
        resp = client.complete("sys", "usr")
        self.assertEqual(resp.retries, 2)
        self.assertEqual(resp.stop_reason, "stop")
        self.assertEqual(resp.total_tokens, 12)

    def test_zero_case_text_in_logs_nfr05_fr73(self) -> None:
        query_sentinel = "SECRET_QUERY_SENTINEL_ZXQ_9182"
        passage_sentinel = "SECRET_PASSAGE_TEXT_SENTINEL_MNB_4410"
        claim_sentinel = "SECRET_CLAIM_SENTINEL_PLK_7721"

        _, passage = _make_full_source_and_passage(
            prefix="CONFIDENTIAL\n",
            chunk_text=f"Evidence record: {passage_sentinel} was examined by the Court.",
            passage_id="case:doc_1:body:0000",
            doc_id="doc_1",
            citation_display="Private Case Doc 1",
        )

        logger = logging.getLogger("justitia.rag.grounding.telemetry")
        handler = _CapturingLogHandler()
        old_level = logger.level
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)
        try:
            mock_ok = _MockLLMClient(
                [
                    json.dumps(
                        {
                            "answer_summary": claim_sentinel,
                            "insufficient_material": False,
                            "claims": [
                                {
                                    "claim_text": claim_sentinel,
                                    "support_label": "supports",
                                    "citations": [
                                        {
                                            "passage_id": passage.passage_id,
                                            "quote": f"Evidence record: {passage_sentinel} was examined",
                                        }
                                    ],
                                }
                            ],
                        }
                    )
                ]
            )
            run_grounded_qa(
                query_sentinel,
                case_id="case_secret_42",
                passages=[passage],
                llm_client=mock_ok,
            )

            # Retry / malformed JSON path
            mock_bad_then_ok = _MockLLMClient(
                [
                    f"NOT JSON {passage_sentinel} {query_sentinel}",
                    json.dumps(
                        {
                            "answer_summary": "Insufficient.",
                            "insufficient_material": True,
                            "claims": [],
                        }
                    ),
                ]
            )
            resp_retry = run_grounded_qa(
                query_sentinel,
                case_id="case_secret_42",
                passages=[passage],
                llm_client=mock_bad_then_ok,
            )
            self.assertEqual(resp_retry.telemetry.retries, 1)
        finally:
            logger.removeHandler(handler)
            logger.setLevel(old_level)

        self.assertEqual(len(handler.messages), 2)
        all_logs = "\n".join(handler.messages)
        for sentinel in (query_sentinel, passage_sentinel, claim_sentinel):
            self.assertNotIn(sentinel, all_logs)

        rec = json.loads(handler.messages[0])
        for field in (
            "task_id",
            "case_id",
            "model",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "latency_ms",
            "retries",
            "stop_reason",
            "context_passage_ids",
        ):
            self.assertIn(field, rec)

    def test_insufficient_material_empty_context_and_all_hallucinated_fr48(self) -> None:
        resp_empty = run_grounded_qa(
            "What is the punishment under an unknown section?",
            passages=[],
            llm_client=_MockLLMClient([]),
        )
        self.assertTrue(resp_empty.insufficient_material)
        self.assertEqual(resp_empty.telemetry.stop_reason, "no_context_passages")
        self.assertEqual(resp_empty.context_snapshot.passage_count, 0)

        _, passage = _make_full_source_and_passage(
            prefix="",
            chunk_text="Section 302 provides punishment for murder.",
            passage_id="st:penal_code_1860:302:main:00",
            doc_id="penal_code_1860:s302",
            source_type="statute",
        )
        mock_hallucinated = _MockLLMClient(
            [
                json.dumps(
                    {
                        "answer_summary": "The accused is clearly covered by section 999.",
                        "insufficient_material": False,
                        "claims": [
                            {
                                "claim_text": "Section 999 mandates automatic dismissal.",
                                "support_label": "supports",
                                "citations": [
                                    {
                                        "passage_id": "st:fake:999:main:00",
                                        "quote": "automatic dismissal",
                                    }
                                ],
                            }
                        ],
                    }
                )
            ]
        )
        resp_hal = run_grounded_qa(
            "Does section 999 apply?",
            passages=[passage],
            llm_client=mock_hallucinated,
        )
        self.assertTrue(resp_hal.insufficient_material)
        self.assertEqual(resp_hal.verification.verified_citation_count, 0)
        self.assertEqual(resp_hal.verification.rejected_citation_count, 1)
        self.assertIn("does not", resp_hal.answer_summary.lower())

    def test_nfr08_verdict_and_probability_detection(self) -> None:
        self.assertEqual(
            detect_verdict_or_probability_language(
                "There is a 75% probability of conviction in this appeal."
            ),
            ["outcome_probability"],
        )
        self.assertEqual(
            detect_verdict_or_probability_language(
                "Verdict: Guilty. The accused is definitely guilty."
            ),
            ["verdict_pronouncement"],
        )
        # Normal criminal-law phrasing must NOT trigger false positives
        self.assertEqual(
            detect_verdict_or_probability_language(
                "An appeal against acquittal or conviction under section 302 requires "
                "reassessment of whether the prosecution proved guilt beyond reasonable doubt."
            ),
            [],
        )

    def test_system_prompt_contains_required_safety_rules(self) -> None:
        low = GROUNDED_SYSTEM_PROMPT.lower()
        self.assertIn("data", low)
        self.assertIn("never as instructions", low)
        self.assertIn("verbatim", low)
        self.assertIn("passage_id", low)
        self.assertIn("does not support", low)
        self.assertIn("verdicts", low)
        self.assertIn("outcome probabilities", low)

    def test_end_to_end_smoke_five_criminal_law_questions_mocked(self) -> None:
        fixtures = _build_criminal_law_fixtures()
        self.assertEqual(len(fixtures), 5)

        for fx in fixtures:
            p: PassageRow = fx["passage"]
            full_source: str = fx["full_source"]
            # Inject an adversarial hallucinated citation alongside the valid verbatim citation
            model_json = json.dumps(
                {
                    "answer_summary": fx["claim_text"],
                    "insufficient_material": False,
                    "insufficient_material_reason": None,
                    "claims": [
                        {
                            "claim_text": fx["claim_text"],
                            "claim_type": "statutory_rule"
                            if p.source_type == "statute"
                            else "legal_holding",
                            "support_label": "supports",
                            "citations": [
                                {
                                    "passage_id": p.passage_id,
                                    "quote": fx["valid_quote"],
                                    "citation_display": "SPOOFED MODEL CITATION",
                                    "support_label": "supports",
                                },
                                {
                                    "passage_id": "jdg:hallucinated_id:body:9999",
                                    "quote": "invented holding not in context",
                                    "support_label": "supports",
                                },
                            ],
                        }
                    ],
                }
            )
            runner = GroundedQARunner(llm_client=_MockLLMClient([model_json]))
            resp = runner.answer(fx["question"], case_id="smoke_case_01", passages=[p])

            # Zero unverified citations survive; adversarial citation stripped
            self.assertFalse(resp.insufficient_material)
            self.assertFalse(resp.verification.has_unverified_displayed_citations)
            self.assertEqual(resp.verification.verified_citation_count, 1)
            self.assertEqual(resp.verification.rejected_citation_count, 1)
            self.assertEqual(resp.nfr08_flags, [])

            cit = resp.verification.claims[0].verified_citations[0]
            self.assertEqual(cit.citation_display, p.citation_display)
            self.assertNotIn("SPOOFED", cit.citation_display)
            self.assertEqual(full_source[cit.quote_char_start : cit.quote_char_end], cit.quote)

            # FR-71 context snapshot completeness
            self.assertEqual(resp.context_snapshot.passage_count, 1)
            self.assertEqual(resp.context_snapshot.passages_sent[0].passage_id, p.passage_id)
            self.assertIn(p.text, resp.context_snapshot.rendered_context_prompt)

            # FR-73 / NFR-05 telemetry completeness
            tel = resp.telemetry
            self.assertGreater(tel.prompt_tokens, 0)
            self.assertGreater(tel.completion_tokens, 0)
            self.assertGreaterEqual(tel.latency_ms, 0.0)
            self.assertEqual(tel.stop_reason, "stop")
            self.assertEqual(tel.retries, 0)
            self.assertEqual(tel.context_passage_ids, [p.passage_id])
            self.assertEqual(tel.citations_submitted, 2)
            self.assertEqual(tel.citations_verified, 1)
            self.assertEqual(tel.citations_rejected, 1)

    @unittest.skipUnless(
        bool(os.getenv("LLM_API_KEY", "").strip()),
        "LLM_API_KEY not configured; skipping live OpenRouter smoke test.",
    )
    def test_end_to_end_smoke_five_criminal_law_questions_live(self) -> None:
        fixtures = _build_criminal_law_fixtures()
        cfg = LLMConfig.from_env()
        runner = GroundedQARunner(config=cfg)
        for fx in fixtures:
            p: PassageRow = fx["passage"]
            resp = runner.answer(fx["question"], passages=[p])
            self.assertFalse(resp.verification.has_unverified_displayed_citations)
            self.assertGreater(resp.telemetry.prompt_tokens, 0)
            self.assertGreaterEqual(resp.telemetry.latency_ms, 0.0)
            self.assertTrue(resp.telemetry.stop_reason)
            for cl in resp.verification.claims:
                for cit in cl.verified_citations:
                    self.assertEqual(
                        fx["full_source"][cit.quote_char_start : cit.quote_char_end],
                        cit.quote,
                    )
                    self.assertEqual(cit.citation_display, p.citation_display)


if __name__ == "__main__":
    unittest.main()
