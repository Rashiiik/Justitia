"""Case workspace domain models, intake, OCR, chunking, and RLS-enforced repository."""

from backend.cases.chunker import chunk_case_pages, index_case_document
from backend.cases.errors import (
    CaseClosedError,
    CaseConfirmationError,
    CaseNotFoundError,
    CaseWorkspaceError,
    DocumentNotFoundError,
    DocumentValidationError,
)
from backend.cases.intake import (
    PreExtractedPage,
    extract_document_pages,
    list_document_pages,
    save_page_correction,
)
from backend.cases.ocr import (
    OCRBackend,
    OCRPageResult,
    OCRWordBox,
    PaddleOCRVLBackend,
    detect_handwriting_heuristic,
    parse_spotting_output,
)
from backend.cases.repository import CaseRepository
from backend.cases.schemas import (
    CaseCreate,
    CaseDocumentPageRecord,
    CaseDocumentRecord,
    CaseMemberRecord,
    CaseMemberRole,
    CaseProgressSummary,
    CaseRecord,
    CaseStatus,
    CaseUpdate,
    DocumentStatus,
    DocumentType,
    PageLanguage,
    PageSourceMode,
)
from backend.cases.validation import (
    ALLOWED_MIME_TYPES,
    DEFAULT_MAX_UPLOAD_BYTES,
    get_max_upload_bytes,
    validate_upload_file,
)
from backend.cases.worker import BackgroundIngestionQueue, CaseDocumentProcessor

__all__ = [
    "ALLOWED_MIME_TYPES",
    "BackgroundIngestionQueue",
    "CaseClosedError",
    "CaseConfirmationError",
    "CaseCreate",
    "CaseDocumentPageRecord",
    "CaseDocumentProcessor",
    "CaseDocumentRecord",
    "CaseMemberRecord",
    "CaseMemberRole",
    "CaseNotFoundError",
    "CaseProgressSummary",
    "CaseRecord",
    "CaseRepository",
    "CaseStatus",
    "CaseUpdate",
    "CaseWorkspaceError",
    "DEFAULT_MAX_UPLOAD_BYTES",
    "DocumentNotFoundError",
    "DocumentStatus",
    "DocumentType",
    "DocumentValidationError",
    "OCRBackend",
    "OCRPageResult",
    "OCRWordBox",
    "PaddleOCRVLBackend",
    "PageLanguage",
    "PageSourceMode",
    "PreExtractedPage",
    "chunk_case_pages",
    "detect_handwriting_heuristic",
    "extract_document_pages",
    "get_max_upload_bytes",
    "index_case_document",
    "list_document_pages",
    "parse_spotting_output",
    "save_page_correction",
    "validate_upload_file",
]
