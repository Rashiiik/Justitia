"""Strict Pydantic schemas & FR-34 date guard for per-passage case extraction (FR-32-FR-34)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.rag.grounding.citation_verifier import MatchMode

DatePrecision = Literal["exact", "approximate", "range", "uncertain"]
ClaimPolarity = Literal["affirms", "denies"]
ClaimBasis = Literal["direct", "hearsay", "belief"]
PersonRole = Literal[
    "victim",
    "accused",
    "informant",
    "witness",
    "investigating_officer",
    "magistrate",
    "doctor",
    "counsel",
    "official",
    "other",
    "unknown",
]
PartySide = Literal["prosecution", "defence", "neutral", "court", "unknown"]
EvidenceType = Literal[
    "document",
    "physical_item",
    "forensic_report",
    "medical_report",
    "digital_record",
    "video_audio",
    "cdr",
    "register_entry",
    "confession",
    "statement",
    "other",
]
ExtractionEntityType = Literal["person", "event", "claim", "evidence", "legal_ref"]

_APPROX_OR_UNCERTAIN_RE = re.compile(
    r"\b(?:mid(?:dle)?|early|late|around|approx(?:imately)?|about|circa|ca\.?|sometime|roughly|"
    r"unknown|unclear|unconfirmed|unspecified|estimated|probably|allegedly|later|earlier|"
    r"several|few\s+days)\b"
    r"|প্রায়|আনুমানিক|মাঝামাঝি|অজ্ঞাত|অস্পষ্ট|সম্ভবত|নির্দিষ্ট\s*নয়",
    re.IGNORECASE,
)

_RANGE_RE = re.compile(
    r"\bbetween\b.+\band\b"
    r"|\bfrom\b.+\bto\b"
    r"|\b\d{1,2}\s*[-–—/]\s*\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"|\b\d{4}\s*[-–—]\s*\d{4}\b"
    r"|\b\d{1,2}\s+to\s+\d{1,2}\b"
    r"|থেকে",
    re.IGNORECASE,
)

_YEAR_ONLY_RE = re.compile(r"^\s*\d{4}\s*$")
_MONTH_YEAR_RE = re.compile(
    r"^\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"[\s,.-]+\d{4}\s*$",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})\s*$")
_EXACT_DAY_INDICATOR_RE = re.compile(
    r"\b\d{1,2}(?:st|nd|rd|th)?\b|[\u09e6-\u09ef]{1,2}",
)

_DATE_PRECISION_VALUES = frozenset({"exact", "approximate", "range", "uncertain"})
_POLARITY_MAP: dict[str, ClaimPolarity] = {
    "affirms": "affirms",
    "affirm": "affirms",
    "positive": "affirms",
    "asserts": "affirms",
    "confirms": "affirms",
    "denies": "denies",
    "deny": "denies",
    "negative": "denies",
    "refutes": "denies",
    "disputes": "denies",
}
_BASIS_MAP: dict[str, ClaimBasis] = {
    "direct": "direct",
    "eyewitness": "direct",
    "firsthand": "direct",
    "observed": "direct",
    "hearsay": "hearsay",
    "secondhand": "hearsay",
    "reported": "hearsay",
    "told": "hearsay",
    "belief": "belief",
    "opinion": "belief",
    "inference": "belief",
    "allegation": "belief",
    "suspicion": "belief",
}


def sanitize_event_date(
    date_raw: str | None,
    date_normalized: str | None,
    date_precision: str | None,
) -> tuple[str | None, DatePrecision]:
    """Enforce FR-34: never fabricate or retain an exact date when the text is uncertain.

    Returns `(safe_iso_date_or_none, resolved_date_precision)`.
    """
    raw = (date_raw or "").strip()
    norm_prec = (date_precision or "uncertain").strip().lower()
    if norm_prec not in _DATE_PRECISION_VALUES:
        norm_prec = "uncertain"

    if not raw:
        return None, "uncertain"

    # Range cues always stay a range with no fabricated single day.
    if _RANGE_RE.search(raw):
        return None, "range"

    # Vague/approximate/uncertain cues (English & Bangla) strip any normalized date.
    if _APPROX_OR_UNCERTAIN_RE.search(raw):
        resolved: DatePrecision = "uncertain" if re.search(r"unknown|unclear|অজ্ঞাত|অস্পষ্ট|unspecified", raw, re.I) else "approximate"
        return None, resolved

    # Year-only or Month-Year expressions lack a specific day.
    if _YEAR_ONLY_RE.match(raw) or _MONTH_YEAR_RE.match(raw):
        return None, "approximate"

    # If the model itself marked the date non-exact, do not store an exact ISO date.
    if norm_prec != "exact":
        return None, norm_prec  # type: ignore[return-value]

    # Ensure there is a day number present in raw text before accepting an exact date.
    if not _EXACT_DAY_INDICATOR_RE.search(raw):
        return None, "uncertain"

    if not date_normalized:
        return None, "uncertain"

    m = _ISO_DATE_RE.match(str(date_normalized))
    if not m:
        return None, "uncertain"

    iso_str = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    try:
        date.fromisoformat(iso_str)
    except ValueError:
        return None, "uncertain"

    return iso_str, "exact"


def normalize_polarity(raw: str | None) -> ClaimPolarity:
    key = (raw or "").strip().lower()
    return _POLARITY_MAP.get(key, "affirms")


def normalize_basis(raw: str | None) -> ClaimBasis:
    key = (raw or "").strip().lower()
    return _BASIS_MAP.get(key, "belief")


# =============================================================================
# Raw LLM Output Schemas (extra="ignore" drops model-written citation strings)
# =============================================================================

class RawPersonMention(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    aliases: list[str] = Field(default_factory=list)
    role: str = "unknown"
    party_side: str = "unknown"
    designation: str | None = None
    passage_id: str = ""
    quote: str = ""


class RawEventMention(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str
    event_type: str = "other"
    date_raw: str | None = None
    date_normalized: str | None = None
    date_precision: str = "uncertain"
    time_raw: str | None = None
    time_uncertain: bool = True
    location: str | None = None
    actors: list[str] = Field(default_factory=list)
    passage_id: str = ""
    quote: str = ""


class RawClaimMention(BaseModel):
    model_config = ConfigDict(extra="ignore")

    speaker_name: str | None = None
    about_event_label: str | None = None
    claim_text: str
    polarity: str = "affirms"
    basis: str = "belief"
    passage_id: str = ""
    quote: str = ""


class RawEvidenceMention(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    evidence_type: str = "other"
    is_referenced_only: bool = False
    reference_identifier: str | None = None
    description: str | None = None
    passage_id: str = ""
    quote: str = ""


class RawLegalRefMention(BaseModel):
    model_config = ConfigDict(extra="ignore")

    raw_ref: str
    act_name: str | None = None
    section: str | None = None
    passage_id: str = ""
    quote: str = ""


class RawPassageExtraction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    persons: list[RawPersonMention] = Field(default_factory=list)
    events: list[RawEventMention] = Field(default_factory=list)
    claims: list[RawClaimMention] = Field(default_factory=list)
    evidence_items: list[RawEvidenceMention] = Field(default_factory=list)
    legal_refs: list[RawLegalRefMention] = Field(default_factory=list)


# =============================================================================
# Verified Output Schemas (citation_display strictly from stored DB metadata)
# =============================================================================

class _VerifiedCitationSpan(BaseModel):
    passage_id: str
    doc_id: str
    page_number: int | None = None
    quote: str
    match_mode: MatchMode
    quote_char_start: int
    quote_char_end: int
    citation_display: str


class VerifiedPersonMention(_VerifiedCitationSpan):
    name: str
    aliases: list[str] = Field(default_factory=list)
    role: str = "unknown"
    party_side: str = "unknown"
    designation: str | None = None


class VerifiedEventMention(_VerifiedCitationSpan):
    label: str
    event_type: str = "other"
    date_raw: str | None = None
    date_normalized: str | None = None
    date_precision: DatePrecision = "uncertain"
    time_raw: str | None = None
    time_uncertain: bool = True
    location: str | None = None
    actors: list[str] = Field(default_factory=list)


class VerifiedClaimMention(_VerifiedCitationSpan):
    speaker_name: str | None = None
    about_event_label: str | None = None
    claim_text: str
    polarity: ClaimPolarity
    basis: ClaimBasis
    nfr08_flags: list[str] = Field(default_factory=list)


class VerifiedEvidenceMention(_VerifiedCitationSpan):
    name: str
    evidence_type: str = "other"
    is_referenced_only: bool = False
    reference_identifier: str | None = None
    description: str | None = None


class VerifiedLegalRefMention(_VerifiedCitationSpan):
    raw_ref: str
    canonical_section_key: str | None = None
    act_name: str | None = None
    section: str | None = None


class RejectedExtractionItem(BaseModel):
    entity_type: ExtractionEntityType
    passage_id: str
    model_quote: str
    rejection_reason: str
    detail: str


class VerifiedPassageExtraction(BaseModel):
    case_id: str
    doc_id: str
    passage_id: str
    persons: list[VerifiedPersonMention] = Field(default_factory=list)
    events: list[VerifiedEventMention] = Field(default_factory=list)
    claims: list[VerifiedClaimMention] = Field(default_factory=list)
    evidence_items: list[VerifiedEvidenceMention] = Field(default_factory=list)
    legal_refs: list[VerifiedLegalRefMention] = Field(default_factory=list)
    rejected_items: list[RejectedExtractionItem] = Field(default_factory=list)
    items_submitted: int = 0
    items_verified: int = 0
    items_rejected: int = 0


# =============================================================================
# Snapshot (FR-71), Zero-Case-Text Telemetry (FR-73 / NFR-05), and Run Summary
# =============================================================================

class ExtractionContextSnapshot(BaseModel):
    """Exact 'what the AI saw' snapshot for one per-passage extraction call (FR-71)."""

    snapshot_version: str = "1.0"
    case_id: str
    doc_id: str
    passage_id: str
    prompt_version: str
    system_prompt_sha256: str
    system_prompt: str
    rendered_user_prompt: str
    passage_text_sha256: str
    passage_text: str


class ExtractionTelemetryRecord(BaseModel):
    """Zero-case-text telemetry emitted per extraction call/run (FR-73, NFR-05)."""

    run_id: str
    case_id: str
    doc_id: str | None = None
    passage_id: str | None = None
    model: str
    provider_host: str
    prompt_version: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    retries: int = 0
    stop_reason: str = "unknown"
    items_submitted: int = 0
    items_verified: int = 0
    items_rejected: int = 0
    status: str = "completed"


class ExtractionRunSummary(BaseModel):
    """Aggregate result returned by CaseExtractor.extract_case."""

    run_id: str
    case_id: str
    model: str
    prompt_version: str
    status: Literal["completed", "partial", "failed"]
    stop_reason: str
    total_passages: int = 0
    completed_passages: int = 0
    resumed_passages: int = 0
    failed_passages: int = 0
    skipped_local_only: int = 0
    items_submitted: int = 0
    items_verified: int = 0
    items_rejected: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_latency_ms: float = 0.0
    started_at: datetime | None = None
    completed_at: datetime | None = None
