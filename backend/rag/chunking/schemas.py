from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class ConcordanceEdge(BaseModel):
    id: str
    table: str
    jurisdiction: str = "IN"
    status: str  # mapped | deleted | new | unclear
    old_act: Optional[str] = None
    old_section: Optional[str] = None
    old_provision: Optional[str] = None
    old_title: Optional[str] = None
    old_statute_id: Optional[str] = None
    old_chapter: Optional[str] = None
    new_act: Optional[str] = None
    new_section: Optional[str] = None
    new_provision: Optional[str] = None
    new_title: Optional[str] = None
    new_statute_id: Optional[str] = None
    new_chapter: Optional[str] = None
    canonical_section_key: Optional[str] = None
    bd_equivalent_provision_id: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[str] = None
    provenance: Optional[str] = None


class ProvisionRecord(BaseModel):
    provision_id: str
    version_id: str
    act_key: str
    act_title: str
    canonical_act: str
    canonical_section_key: Optional[str] = None
    jurisdiction: str
    authority_tier: str
    unit: str = "section"
    section: Optional[str] = None
    title: Optional[str] = None
    chapter: Optional[str] = None
    status: str  # in_force | omitted | repealed
    act_status: Optional[str] = None
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    retrieved_at: Optional[str] = None
    version_note: Optional[str] = None
    source_url: Optional[str] = None
    sha256: Optional[str] = None
    parse_ok: bool = True
    has_text: bool = True
    amendment_footnotes: list[dict[str, Any]] = Field(default_factory=list)
    amended_text_markers: list[Any] = Field(default_factory=list)
    concordance_ids: list[str] = Field(default_factory=list)
    continuation_urls: list[str] = Field(default_factory=list)
    continuation_ids: list[str] = Field(default_factory=list)
    chunk_count: int = 0
    library_scope: Literal["shared_base", "org_private", "case"] = "shared_base"


class DocumentRecord(BaseModel):
    doc_id: str
    source_type: Literal["judgment", "statute", "case_doc"] = "judgment"
    library_scope: Literal["shared_base", "org_private", "case"] = "shared_base"
    case_id: Optional[str] = None
    jurisdiction: str
    authority_tier: str
    court: Optional[str] = None
    division: Optional[str] = None
    file: Optional[str] = None
    case_title: str
    case_number: Optional[str] = None
    case_numbers: list[str] = Field(default_factory=list)
    citation: Optional[str] = None
    neutral_citation: Optional[str] = None
    citation_display: str
    cnr: Optional[str] = None
    judgment_date: Optional[str] = None
    year: Optional[int] = None
    bench: list[str] = Field(default_factory=list)
    author_judge: Optional[str] = None
    concurring_judges: list[str] = Field(default_factory=list)
    parties: list[dict[str, Any]] = Field(default_factory=list)
    lower_court: Optional[dict[str, Any]] = None
    outcome_line: Optional[str] = None
    disposal_nature: Optional[str] = None
    disposition: Optional[str] = None
    outcome_tags: list[str] = Field(default_factory=list)
    statute_refs_raw: list[str] = Field(default_factory=list)
    statute_refs_canonical: list[str] = Field(default_factory=list)
    cited_cases: list[dict[str, Any]] = Field(default_factory=list)
    language: str = "en"
    pages: Optional[int] = None
    ocr_quality: Optional[float] = None
    has_headnote: bool = False
    span_strategy: str = "none"
    source_url: Optional[str] = None
    sha256: Optional[str] = None
    provenance: Optional[str] = None
    license: Optional[str] = None
    attribution: Optional[str] = None
    body_chunk_count: int = 0
    headnote_chunk_count: int = 0


class PassageChunk(BaseModel):
    passage_id: str
    doc_id: str
    source_type: Literal["statute", "judgment", "case_doc"]
    library_scope: Literal["shared_base", "org_private", "case"] = "shared_base"
    case_id: Optional[str] = None
    jurisdiction: str
    authority_tier: str
    language: Literal["en", "bn", "mixed"] = "en"

    # Content separation (FR-56/57/59)
    text: str
    embed_text: str
    source_record_id: str
    source_field: Literal["text", "body", "headnote"]
    char_start: int
    char_end: int
    text_sha256: str
    chunk_index: int
    token_count_est: int

    # Legal & retrieval metadata
    chunk_role: str
    is_authoritative_court_text: bool = True
    is_disposition: bool = False
    citation_display: str
    citation_meta: dict[str, Any] = Field(default_factory=dict)
    provision_id: Optional[str] = None
    version_id: Optional[str] = None
    canonical_section_keys: list[str] = Field(default_factory=list)
    doc_statute_keys: list[str] = Field(default_factory=list)
    cited_cases_chunk: list[str] = Field(default_factory=list)
    outcome_tags: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    ocr_quality: Optional[float] = None


class QuarantineRecord(BaseModel):
    doc_id: str
    source_file: str
    jurisdiction: str
    reason: str
    ocr_quality: Optional[float] = None
    details: dict[str, Any] = Field(default_factory=dict)
