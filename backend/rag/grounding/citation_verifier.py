"""Deterministic Citation Verifier (FR-48, FR-56, FR-57, FR-58, FR-59, NFR-07, NFR-08).

Enforces hard code-level citation grounding against the exact passages supplied
to the model. Makes zero database or network calls.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

EDITORIAL_HEADNOTE_WARNING = (
    "Editorial headnote — not authoritative court text. Cite attached judgment_body passages."
)

SupportLabel = Literal["supports", "partially_supports", "does_not_support"]
ClaimType = Literal[
    "legal_holding",
    "statutory_rule",
    "procedural",
    "factual",
    "editorial_summary",
]
MatchMode = Literal["exact", "whitespace_normalized"]

_WS_RUN_RE = re.compile(r"\s+")

_SUPPORT_LABEL_MAP: dict[str, SupportLabel] = {
    "supports": "supports",
    "support": "supports",
    "supported": "supports",
    "strongly_supports": "supports",
    "partially_supports": "partially_supports",
    "partial_support": "partially_supports",
    "partially_supported": "partially_supports",
    "partial": "partially_supports",
    "weak": "partially_supports",
    "weak_support": "partially_supports",
    "does_not_support": "does_not_support",
    "unsupported": "does_not_support",
    "not_supported": "does_not_support",
    "no_support": "does_not_support",
    "refutes": "does_not_support",
}

_NFR08_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "outcome_probability",
        re.compile(
            r"\b\d{1,3}(?:\.\d+)?\s*%\s*(?:chance|probability|likelihood)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "outcome_probability",
        re.compile(
            r"\b(?:probability|likelihood|chance)\s+of\s+(?:conviction|acquittal|guilt|winning|losing|success)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "verdict_pronouncement",
        re.compile(r"\bverdict\s*:\s*(?:guilty|not\s+guilty)\b", re.IGNORECASE),
    ),
    (
        "verdict_pronouncement",
        re.compile(
            r"\bthe\s+accused\s+is\s+(?:definitely|certainly|clearly|undoubtedly)\s+(?:guilty|innocent)\b",
            re.IGNORECASE,
        ),
    ),
)


class PassageRow(BaseModel):
    """Canonical in-memory representation of a DB passage sent to the model."""

    model_config = ConfigDict(extra="allow")

    passage_id: str
    doc_id: str = ""
    source_type: str = "judgment"
    jurisdiction: str = ""
    authority_tier: str = ""
    language: str = "en"
    text: str
    source_record_id: str = ""
    source_field: str = "body"
    char_start: int = 0
    char_end: int | None = None
    text_sha256: str = ""
    chunk_index: int = 0
    chunk_role: str = ""
    is_authoritative_court_text: bool = True
    is_disposition: bool = False
    citation_display: str = ""
    citation_meta: dict[str, Any] = Field(default_factory=dict)
    provision_id: str | None = None
    version_id: str | None = None
    year: int | None = None


class ModelCitation(BaseModel):
    """Structured citation emitted by the model.

    `extra="ignore"` guarantees any citation display string written by the model
    is dropped before verification (FR-56).
    """

    model_config = ConfigDict(extra="ignore")

    passage_id: str
    quote: str
    support_label: str | None = None


class ModelClaim(BaseModel):
    """Structured claim emitted by the model."""

    model_config = ConfigDict(extra="ignore")

    claim_text: str
    support_label: str = "supports"
    claim_type: str | None = None
    citations: list[ModelCitation] = Field(default_factory=list)


class VerifiedCitation(BaseModel):
    """A citation verified verbatim against an in-context passage."""

    passage_id: str
    doc_id: str
    source_record_id: str
    source_field: str
    source_type: str
    jurisdiction: str
    authority_tier: str
    chunk_role: str
    is_authoritative_court_text: bool
    is_headnote: bool
    editorial_warning: str | None = None
    citation_display: str
    citation_meta: dict[str, Any] = Field(default_factory=dict)
    page: int | str | None = None
    para_start: int | None = None
    para_end: int | None = None
    provision_id: str | None = None
    version_id: str | None = None
    quote: str
    model_quote: str
    match_mode: MatchMode
    passage_char_start: int
    passage_char_end: int
    quote_char_start: int
    quote_char_end: int
    support_label: SupportLabel
    weak_support: bool


class RejectedCitation(BaseModel):
    """A citation blocked by deterministic verification."""

    passage_id: str
    model_quote: str
    rejection_reason: str
    detail: str
    citation_display: str | None = None
    is_authoritative_court_text: bool | None = None


class VerifiedClaim(BaseModel):
    """Verification outcome for a single model claim."""

    claim_text: str
    claim_type: str
    model_support_label: SupportLabel
    support_label: SupportLabel
    is_supported: bool
    unsupported: bool
    weak_support: bool
    has_authoritative_support: bool
    headnote_only: bool
    flags: list[str] = Field(default_factory=list)
    verified_citations: list[VerifiedCitation] = Field(default_factory=list)
    rejected_citations: list[RejectedCitation] = Field(default_factory=list)


class VerificationResult(BaseModel):
    """Aggregate deterministic verification result for a full answer."""

    claims: list[VerifiedClaim] = Field(default_factory=list)
    total_claims: int = 0
    supported_claims: int = 0
    partially_supported_claims: int = 0
    unsupported_claims: int = 0
    total_citations_submitted: int = 0
    verified_citation_count: int = 0
    rejected_citation_count: int = 0
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
    has_unverified_displayed_citations: bool = False
    insufficient_support: bool = True


def coerce_passage_row(obj: PassageRow | BaseModel | Mapping[str, Any]) -> PassageRow:
    """Coerce a PassageRow, PassageChunk, or DB dict row into a PassageRow."""
    if isinstance(obj, PassageRow):
        return obj
    if isinstance(obj, BaseModel):
        data = obj.model_dump()
    elif isinstance(obj, Mapping):
        data = dict(obj)
    else:
        raise TypeError(f"Cannot coerce {type(obj).__name__} into PassageRow")

    if data.get("citation_meta") is None:
        data["citation_meta"] = {}
    if data.get("citation_display") is None:
        data["citation_display"] = ""
    if data.get("char_start") is None:
        data["char_start"] = 0
    if data.get("char_end") is None and isinstance(data.get("text"), str):
        data["char_end"] = int(data["char_start"]) + len(data["text"])
    if data.get("is_authoritative_court_text") is None:
        data["is_authoritative_court_text"] = True
    return PassageRow.model_validate(data)


def build_context_passage_map(
    passages: Iterable[PassageRow | BaseModel | Mapping[str, Any]],
) -> dict[str, PassageRow]:
    """Build a `{passage_id: PassageRow}` dictionary from an iterable of passages."""
    context_map: dict[str, PassageRow] = {}
    for item in passages:
        row = coerce_passage_row(item)
        context_map[row.passage_id] = row
    return context_map


def normalize_whitespace(text: str) -> str:
    """Collapse all Unicode whitespace runs into single spaces and strip ends."""
    return _WS_RUN_RE.sub(" ", text.strip())


def _normalize_support_label(raw: str | None) -> SupportLabel:
    if not raw:
        return "supports"
    key = re.sub(r"[\s\-]+", "_", raw.strip().lower())
    return _SUPPORT_LABEL_MAP.get(key, "partially_supports")


def _coerce_optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def locate_quote_in_passage(
    passage_text: str,
    quote: str,
    *,
    min_quote_chars: int = 3,
) -> tuple[int, int, MatchMode] | None:
    """Locate `quote` inside `passage_text` verbatim.

    Attempts exact substring match first, then falls back to whitespace-normalized
    matching mapped back to exact verbatim `(local_start, local_end)` offsets inside
    `passage_text`. Never performs fuzzy matching.
    """
    if not passage_text or not isinstance(quote, str):
        return None

    norm_quote = normalize_whitespace(quote)
    if len(norm_quote) < min_quote_chars:
        return None
    if not any(ch.isalnum() for ch in norm_quote):
        return None

    # 1. Exact match first
    exact_idx = passage_text.find(quote)
    if exact_idx != -1:
        return (exact_idx, exact_idx + len(quote), "exact")

    # 2. Whitespace-normalized fallback mapped back to exact verbatim offsets
    norm_chars: list[str] = []
    norm_to_orig_start: list[int] = []
    norm_to_orig_end: list[int] = []
    in_space = False

    for i, ch in enumerate(passage_text):
        if ch.isspace():
            if norm_chars and not in_space:
                norm_chars.append(" ")
                norm_to_orig_start.append(i)
                norm_to_orig_end.append(i + 1)
                in_space = True
        else:
            norm_chars.append(ch)
            norm_to_orig_start.append(i)
            norm_to_orig_end.append(i + 1)
            in_space = False

    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        norm_to_orig_start.pop()
        norm_to_orig_end.pop()

    norm_text = "".join(norm_chars)
    match_idx = norm_text.find(norm_quote)
    if match_idx == -1:
        return None

    local_start = norm_to_orig_start[match_idx]
    local_end = norm_to_orig_end[match_idx + len(norm_quote) - 1]
    if normalize_whitespace(passage_text[local_start:local_end]) != norm_quote:
        return None

    return (local_start, local_end, "whitespace_normalized")


def render_citation_display(passage: PassageRow) -> str:
    """Render visible citation strictly from stored DB metadata (FR-56)."""
    meta = passage.citation_meta or {}
    is_auth = bool(passage.is_authoritative_court_text)
    base = (passage.citation_display or "").strip()

    if not base:
        if passage.source_type == "statute":
            act = str(meta.get("act_title") or meta.get("act_key") or "").strip()
            sec = str(meta.get("section") or "").strip()
            title = str(meta.get("title") or "").strip()
            unit = str(meta.get("unit") or "Section").strip().capitalize()
            parts: list[str] = []
            if act:
                parts.append(act)
            if sec:
                parts.append(f"{unit} {sec}")
            if title:
                parts.append(title)
            base = ", ".join(parts)
        else:
            case_title = str(meta.get("case_title") or "").strip()
            citation = str(meta.get("citation") or "").strip()
            neutral = str(meta.get("neutral_citation") or "").strip()
            court = str(meta.get("court") or "").strip()
            division = str(meta.get("division") or "").strip()
            year = meta.get("year") or passage.year
            para_start = _coerce_optional_int(meta.get("para_start"))
            para_end = _coerce_optional_int(meta.get("para_end"))
            page = meta.get("page")

            bits: list[str] = []
            if case_title:
                bits.append(case_title)
            if citation:
                bits.append(citation)
            if neutral:
                bits.append(f"[{neutral}]")
            court_bits: list[str] = []
            if court:
                court_bits.append(f"{court} ({division})" if division else court)
            elif division:
                court_bits.append(division)
            if year:
                court_bits.append(str(year))
            if court_bits:
                bits.append(f"({', '.join(court_bits)})")
            base = ", ".join(bits)

            if para_start is not None and para_end is not None:
                if para_start == para_end:
                    base = f"{base}, para. {para_start}" if base else f"para. {para_start}"
                else:
                    base = (
                        f"{base}, paras. {para_start}-{para_end}"
                        if base
                        else f"paras. {para_start}-{para_end}"
                    )
            if page is not None:
                base = f"{base}, p. {page}" if base else f"p. {page}"

    if not base:
        base = passage.doc_id or passage.passage_id

    if not is_auth and "headnote" not in base.lower():
        base = f"{base} [Editorial Headnote — not court text]"

    return base


def is_legal_holding_claim(claim_text: str, claim_type: str | None) -> bool:
    """Return True unless the claim is explicitly an editorial summary.

    Conservative default ensures omitted/unspecified `claim_type` cannot bypass
    the editorial headnote restriction on binding legal holdings.
    """
    _ = claim_text  # Reserved for future claim classification hooks
    if not claim_type:
        return True
    normalized = re.sub(r"[\s\-]+", "_", claim_type.strip().lower())
    if normalized == "editorial_summary":
        return False
    return True


def detect_verdict_or_probability_language(text: str) -> list[str]:
    """Detect forbidden verdict pronouncements or outcome probabilities (NFR-08)."""
    if not text:
        return []
    flags: list[str] = []
    seen: set[str] = set()
    for flag_name, pattern in _NFR08_PATTERNS:
        if flag_name in seen:
            continue
        if pattern.search(text):
            flags.append(flag_name)
            seen.add(flag_name)
    return flags


def _coerce_model_claim(claim: ModelClaim | Mapping[str, Any]) -> ModelClaim:
    if isinstance(claim, ModelClaim):
        return claim
    if isinstance(claim, Mapping):
        return ModelClaim.model_validate(dict(claim))
    raise TypeError(f"Cannot coerce {type(claim).__name__} into ModelClaim")


def _build_rejected(
    passage_id: str,
    model_quote: str,
    rejection_reason: str,
    detail: str,
    *,
    passage: PassageRow | None = None,
) -> RejectedCitation:
    return RejectedCitation(
        passage_id=passage_id,
        model_quote=model_quote,
        rejection_reason=rejection_reason,
        detail=detail,
        citation_display=render_citation_display(passage) if passage is not None else None,
        is_authoritative_court_text=(
            bool(passage.is_authoritative_court_text) if passage is not None else None
        ),
    )


def verify_claims(
    claims: Sequence[ModelClaim | Mapping[str, Any]],
    context_passages: Mapping[str, PassageRow | BaseModel | Mapping[str, Any]],
    *,
    min_quote_chars: int = 3,
    reject_headnote_only_holdings: bool = True,
) -> VerificationResult:
    """Deterministically verify structured model claims against exact context passages.

    Hard code-enforced rules (NFR-07):
      1. Reject if `passage_id` is NOT in `context_passages`.
      2. Reject if `quote` is empty or not a verbatim substring of the passage text
         (exact match first, whitespace-normalized fallback mapped back to exact
         verbatim `(quote_char_start, quote_char_end)` in the source record).
      3. Reject/flag if a legal-holding claim relies solely on non-authoritative
         editorial headnote text (`is_authoritative_court_text == False`).
      4. Render visible `citation_display` exclusively from DB metadata (FR-56).
      5. Flag claims with zero surviving verified citations as unsupported (FR-48/FR-58).
    """
    context_map: dict[str, PassageRow] = {
        pid: coerce_passage_row(p) for pid, p in context_passages.items()
    }

    verified_claims: list[VerifiedClaim] = []
    rejection_reasons: dict[str, int] = {}
    total_submitted = 0
    total_verified_citations = 0
    total_rejected_citations = 0
    supported_claims = 0
    partially_supported_claims = 0
    unsupported_claims = 0

    def _record_rejection(rej: RejectedCitation) -> None:
        nonlocal total_rejected_citations
        total_rejected_citations += 1
        rejection_reasons[rej.rejection_reason] = (
            rejection_reasons.get(rej.rejection_reason, 0) + 1
        )

    for raw_claim in claims:
        model_claim = _coerce_model_claim(raw_claim)
        model_label = _normalize_support_label(model_claim.support_label)
        claim_type = (model_claim.claim_type or "legal_holding").strip() or "legal_holding"

        surviving: list[VerifiedCitation] = []
        rejected: list[RejectedCitation] = []
        seen_spans: set[tuple[str, int, int]] = set()
        flags: list[str] = []

        for cit in model_claim.citations:
            total_submitted += 1
            pid = (cit.passage_id or "").strip()
            model_quote = cit.quote if isinstance(cit.quote, str) else ""

            if not pid or pid not in context_map:
                rej = _build_rejected(
                    pid,
                    model_quote,
                    "passage_not_in_context",
                    "Citation passage_id was not present in the context sent to the model.",
                )
                rejected.append(rej)
                _record_rejection(rej)
                continue

            passage = context_map[pid]
            norm_quote = normalize_whitespace(model_quote)
            if not norm_quote or len(norm_quote) < min_quote_chars or not any(
                ch.isalnum() for ch in norm_quote
            ):
                rej = _build_rejected(
                    pid,
                    model_quote,
                    "empty_quote",
                    "Quote is empty or too short to verify verbatim.",
                    passage=passage,
                )
                rejected.append(rej)
                _record_rejection(rej)
                continue

            located = locate_quote_in_passage(
                passage.text,
                model_quote,
                min_quote_chars=min_quote_chars,
            )
            if located is None:
                rej = _build_rejected(
                    pid,
                    model_quote,
                    "quote_not_found_in_passage",
                    "Quote is not a verbatim substring of the referenced context passage.",
                    passage=passage,
                )
                rejected.append(rej)
                _record_rejection(rej)
                continue

            local_start, local_end, match_mode = located
            quote_char_start = int(passage.char_start) + local_start
            quote_char_end = int(passage.char_start) + local_end

            span_key = (pid, quote_char_start, quote_char_end)
            if span_key in seen_spans:
                continue
            seen_spans.add(span_key)

            verbatim_quote = passage.text[local_start:local_end]
            is_auth = bool(passage.is_authoritative_court_text)
            is_headnote = (not is_auth) or passage.source_field == "headnote"
            pair_label = _normalize_support_label(cit.support_label or model_label)
            pair_weak = (not is_auth) or (pair_label != "supports")
            meta = dict(passage.citation_meta or {})

            surviving.append(
                VerifiedCitation(
                    passage_id=passage.passage_id,
                    doc_id=passage.doc_id,
                    source_record_id=passage.source_record_id,
                    source_field=passage.source_field,
                    source_type=passage.source_type,
                    jurisdiction=passage.jurisdiction,
                    authority_tier=passage.authority_tier,
                    chunk_role=passage.chunk_role,
                    is_authoritative_court_text=is_auth,
                    is_headnote=is_headnote,
                    editorial_warning=EDITORIAL_HEADNOTE_WARNING if not is_auth else None,
                    citation_display=render_citation_display(passage),
                    citation_meta=meta,
                    page=meta.get("page"),
                    para_start=_coerce_optional_int(meta.get("para_start")),
                    para_end=_coerce_optional_int(meta.get("para_end")),
                    provision_id=passage.provision_id,
                    version_id=passage.version_id,
                    quote=verbatim_quote,
                    model_quote=model_quote,
                    match_mode=match_mode,
                    passage_char_start=local_start,
                    passage_char_end=local_end,
                    quote_char_start=quote_char_start,
                    quote_char_end=quote_char_end,
                    support_label=pair_label,
                    weak_support=pair_weak,
                )
            )

        # Headnote-only authority enforcement
        headnote_only = False
        if surviving and all(not c.is_authoritative_court_text for c in surviving):
            headnote_only = True
            if is_legal_holding_claim(model_claim.claim_text, model_claim.claim_type):
                flags.extend(["headnote_only_authority", "weak_support"])
                if reject_headnote_only_holdings:
                    for c in surviving:
                        rej = RejectedCitation(
                            passage_id=c.passage_id,
                            model_quote=c.model_quote,
                            rejection_reason="editorial_headnote_sole_authority",
                            detail=(
                                "Legal-holding claim cannot rely solely on an editorial "
                                "headnote (is_authoritative_court_text=False)."
                            ),
                            citation_display=c.citation_display,
                            is_authoritative_court_text=False,
                        )
                        rejected.append(rej)
                        _record_rejection(rej)
                    surviving = []
            else:
                flags.extend(["editorial_headnote_only", "weak_support"])

        # Compute claim-level support & flags (FR-48 / FR-58)
        has_authoritative = any(c.is_authoritative_court_text for c in surviving)
        if not surviving:
            effective_label: SupportLabel = "does_not_support"
            is_supported = False
            unsupported = True
            weak_support = True
            flags.append("unsupported_no_verified_citations")
        else:
            auth_labels = [
                c.support_label for c in surviving if c.is_authoritative_court_text
            ]
            all_labels = [c.support_label for c in surviving]
            if any(lbl == "supports" for lbl in auth_labels):
                effective_label = "supports"
                is_supported = True
                unsupported = False
                weak_support = False
            elif all(lbl == "does_not_support" for lbl in all_labels):
                effective_label = "does_not_support"
                is_supported = False
                unsupported = True
                weak_support = True
                flags.append("weak_support")
            else:
                effective_label = "partially_supports"
                is_supported = True
                unsupported = False
                weak_support = True
                if "weak_support" not in flags:
                    flags.append("weak_support")

            if any(c.is_headnote for c in surviving) and not headnote_only:
                flags.append("includes_editorial_headnote")

        # Deduplicate flags while preserving order
        deduped_flags = list(dict.fromkeys(flags))
        total_verified_citations += len(surviving)

        if effective_label == "supports" and is_supported:
            supported_claims += 1
        elif effective_label == "partially_supports" and is_supported:
            partially_supported_claims += 1
        else:
            unsupported_claims += 1

        verified_claims.append(
            VerifiedClaim(
                claim_text=model_claim.claim_text,
                claim_type=claim_type,
                model_support_label=model_label,
                support_label=effective_label,
                is_supported=is_supported,
                unsupported=unsupported,
                weak_support=weak_support,
                has_authoritative_support=has_authoritative,
                headnote_only=headnote_only,
                flags=deduped_flags,
                verified_citations=surviving,
                rejected_citations=rejected,
            )
        )

    insufficient_support = (supported_claims + partially_supported_claims) == 0

    return VerificationResult(
        claims=verified_claims,
        total_claims=len(verified_claims),
        supported_claims=supported_claims,
        partially_supported_claims=partially_supported_claims,
        unsupported_claims=unsupported_claims,
        total_citations_submitted=total_submitted,
        verified_citation_count=total_verified_citations,
        rejected_citation_count=total_rejected_citations,
        rejection_reasons=rejection_reasons,
        has_unverified_displayed_citations=False,
        insufficient_support=insufficient_support,
    )
