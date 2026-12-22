"""Factory returning the configured FileStorage backend."""

from __future__ import annotations

import os

from dotenv import load_dotenv

from backend.storage.base import FileStorage
from backend.storage.local import LocalFileStorage

load_dotenv()


def get_file_storage(backend: str | None = None) -> FileStorage:
    """Instantiate the configured FileStorage implementation.

    Reads `STORAGE_BACKEND` (default: `local`). Swapping to Garage later requires
    adding the S3-compatible GarageFileStorage adapter and setting `STORAGE_BACKEND=garage`.
    """
    selected = (backend if backend is not None else os.getenv("STORAGE_BACKEND", "local")).strip().lower()
    if selected == "local":
        return LocalFileStorage()
    if selected == "garage":
        raise NotImplementedError(
            "Garage storage backend is not yet integrated. "
            "Set STORAGE_BACKEND=local until GarageFileStorage is added."
        )
    raise ValueError(f"Unsupported STORAGE_BACKEND: {selected!r} (expected 'local' or 'garage').")
