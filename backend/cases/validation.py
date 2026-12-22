"""Upload file type, magic-byte, and size validation (FR-24)."""

from __future__ import annotations

import os
from pathlib import PurePath

from dotenv import load_dotenv

from backend.cases.errors import DocumentValidationError

load_dotenv()

ALLOWED_MIME_TYPES: tuple[str, ...] = (
    "application/pdf",
    "image/jpeg",
    "image/png",
)

_EXT_TO_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

_MIME_TO_EXT: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}

_MIME_ALIASES: dict[str, str] = {
    "image/jpg": "image/jpeg",
}

_PDF_MAGIC = b"%PDF-"
_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

DEFAULT_MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB (FR-24)


def get_max_upload_bytes() -> int:
    raw = os.getenv("MAX_UPLOAD_SIZE_MB", "").strip()
    if not raw:
        return DEFAULT_MAX_UPLOAD_BYTES
    try:
        mb = float(raw)
    except ValueError:
        return DEFAULT_MAX_UPLOAD_BYTES
    if mb <= 0:
        return DEFAULT_MAX_UPLOAD_BYTES
    return int(mb * 1024 * 1024)


def _sniff_mime_from_magic(content: bytes) -> str | None:
    if content.startswith(_PDF_MAGIC):
        return "application/pdf"
    if content.startswith(_JPEG_MAGIC):
        return "image/jpeg"
    if content.startswith(_PNG_MAGIC):
        return "image/png"
    return None


def validate_upload_file(
    filename: str,
    content: bytes,
    *,
    mime_type: str | None = None,
    max_bytes: int | None = None,
) -> tuple[str, str]:
    """Validate uploaded bytes and return `(canonical_mime_type, canonical_ext)`.

    Rejects empty payloads, files exceeding `max_bytes` (default 100 MB), unsupported
    MIME types or extensions, and files whose magic bytes do not match PDF/JPEG/PNG.
    """
    if not filename or not filename.strip():
        raise DocumentValidationError("Filename must not be empty.")

    if not content:
        raise DocumentValidationError("Uploaded file is empty (0 bytes).")

    limit = get_max_upload_bytes() if max_bytes is None else int(max_bytes)
    if limit <= 0:
        raise DocumentValidationError("Configured upload size limit must be positive.")
    if len(content) > limit:
        limit_mb = limit / (1024 * 1024)
        actual_mb = len(content) / (1024 * 1024)
        raise DocumentValidationError(
            f"File exceeds the maximum allowed size ({actual_mb:.2f} MB > {limit_mb:.2f} MB)."
        )

    declared_mime: str | None = None
    if mime_type is not None and mime_type.strip():
        normalized = mime_type.strip().split(";", 1)[0].strip().lower()
        normalized = _MIME_ALIASES.get(normalized, normalized)
        if normalized not in ALLOWED_MIME_TYPES:
            raise DocumentValidationError(
                f"Unsupported file MIME type {normalized!r}. Only PDF, JPEG, and PNG are allowed."
            )
        declared_mime = normalized

    ext = PurePath(filename.strip()).suffix.lower()
    ext_mime = _EXT_TO_MIME.get(ext)
    if ext and ext_mime is None:
        raise DocumentValidationError(
            f"Unsupported file extension {ext!r}. Only PDF (.pdf), JPEG (.jpg/.jpeg), and PNG (.png) are allowed."
        )

    detected_mime = _sniff_mime_from_magic(content)
    if detected_mime is None:
        raise DocumentValidationError(
            "File contents do not match a valid PDF, JPEG, or PNG header."
        )

    if declared_mime is not None and declared_mime != detected_mime:
        raise DocumentValidationError(
            f"File content ({detected_mime}) does not match declared MIME type ({declared_mime})."
        )

    if ext_mime is not None and ext_mime != detected_mime:
        raise DocumentValidationError(
            f"File content ({detected_mime}) does not match file extension ({ext})."
        )

    return detected_mime, _MIME_TO_EXT[detected_mime]
