"""Pluggable object/file storage interface for Justitia case documents."""

from backend.storage.base import (
    FileStorage,
    make_doc_storage_key,
    make_page_image_key,
    validate_storage_key,
)
from backend.storage.factory import get_file_storage
from backend.storage.local import LocalFileStorage

__all__ = [
    "FileStorage",
    "LocalFileStorage",
    "get_file_storage",
    "make_doc_storage_key",
    "make_page_image_key",
    "validate_storage_key",
]
