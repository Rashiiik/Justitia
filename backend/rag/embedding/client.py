"""Torch-free embedding client factory supporting remote Modal BGE-M3 and local GPU fallback.

CRITICAL: This module intentionally does NOT import `backend.rag.embedding.bge_m3` at top level
so CPU-only API/worker containers can resolve `ModalEmbedder` without `torch` or `transformers`.
"""

from __future__ import annotations

import os
import time
from typing import Any, Sequence

import httpx
import numpy as np

EMBEDDING_DIM = 1024
DEFAULT_EMBED_MODEL = "BAAI/bge-m3"
DEFAULT_MODAL_EMBED_BATCH_SIZE = 64
DEFAULT_MODAL_EMBED_TIMEOUT_SECONDS = 120.0
DEFAULT_MODAL_EMBED_MAX_RETRIES = 2
_RETRYABLE_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})


class ModalEmbedder:
    """Remote BAAI/bge-m3 HTTP client backed by the Modal service in `deploy/modal_embed.py`."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        *,
        auth_token: str | None = None,
        batch_size: int | None = None,
        max_length: int = 1024,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.endpoint_url = (
            endpoint_url if endpoint_url is not None else os.getenv("MODAL_EMBED_URL", "")
        ).strip()
        raw_token = (
            auth_token if auth_token is not None else os.getenv("MODAL_EMBED_AUTH_TOKEN", "")
        )
        self.auth_token = raw_token.strip() or None
        self.max_length = max(64, min(8192, int(max_length)))
        if batch_size is not None:
            self.batch_size = max(1, int(batch_size))
        else:
            self.batch_size = max(
                1, int(os.getenv("EMBED_MODAL_BATCH_SIZE", str(DEFAULT_MODAL_EMBED_BATCH_SIZE)))
            )
        if timeout_seconds is not None:
            self.timeout_seconds = float(timeout_seconds)
        else:
            self.timeout_seconds = float(
                os.getenv(
                    "EMBED_MODAL_TIMEOUT_SECONDS",
                    str(DEFAULT_MODAL_EMBED_TIMEOUT_SECONDS),
                )
            )
        if max_retries is not None:
            self.max_retries = max(0, int(max_retries))
        else:
            self.max_retries = max(
                0, int(os.getenv("EMBED_MODAL_MAX_RETRIES", str(DEFAULT_MODAL_EMBED_MAX_RETRIES)))
            )
        self.model_name = (
            os.getenv("EMBEDDING_MODEL", DEFAULT_EMBED_MODEL).strip() or DEFAULT_EMBED_MODEL
        )
        self._transport = transport

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _post_chunk(self, client: httpx.Client, texts: Sequence[str]) -> np.ndarray:
        payload = {
            "texts": list(texts),
            "max_length": self.max_length,
        }
        headers = self._build_headers()
        max_attempts = self.max_retries + 1
        last_err = "unknown"

        for attempt in range(max_attempts):
            try:
                resp = client.post(self.endpoint_url, headers=headers, json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = type(exc).__name__
                if attempt + 1 < max_attempts:
                    if self._transport is None:
                        time.sleep(min(10.0, 1.0 * (2 ** attempt)))
                    continue
                raise RuntimeError(
                    f"Modal embed request failed after {attempt + 1} attempt(s): {last_err}"
                ) from None

            if resp.status_code in _RETRYABLE_STATUS_CODES:
                last_err = f"HTTP {resp.status_code}"
                if attempt + 1 < max_attempts:
                    if self._transport is None:
                        time.sleep(min(10.0, 1.0 * (2 ** attempt)))
                    continue
                raise RuntimeError(
                    f"Modal embed endpoint returned HTTP {resp.status_code} "
                    f"after {attempt + 1} attempt(s)"
                )

            if resp.status_code >= 400:
                raise RuntimeError(f"Modal embed endpoint returned HTTP {resp.status_code}")

            try:
                data = resp.json()
            except ValueError:
                raise RuntimeError("Modal embed endpoint returned invalid JSON") from None

            raw_vectors = data.get("embeddings") if isinstance(data, dict) else None
            if not isinstance(raw_vectors, list):
                raise RuntimeError("Modal embed endpoint response missing 'embeddings' list")
            if len(raw_vectors) != len(texts):
                raise RuntimeError(
                    f"Modal embed endpoint returned {len(raw_vectors)} vector(s) "
                    f"for {len(texts)} text(s)"
                )

            arr = np.empty((len(texts), EMBEDDING_DIM), dtype=np.float32)
            for idx, vec in enumerate(raw_vectors):
                if not isinstance(vec, list) or len(vec) != EMBEDDING_DIM:
                    actual_dim = len(vec) if isinstance(vec, list) else type(vec).__name__
                    raise RuntimeError(
                        f"Modal embed endpoint returned invalid vector dimension: "
                        f"expected {EMBEDDING_DIM}, got {actual_dim}"
                    )
                row = np.asarray(vec, dtype=np.float32)
                if not np.all(np.isfinite(row)):
                    raise RuntimeError("Modal embed endpoint returned non-finite vector values")
                norm = float(np.linalg.norm(row))
                if norm > 0.0:
                    row = row / norm
                arr[idx] = row
            return arr

        raise RuntimeError(f"Modal embed request failed: {last_err}")

    def encode(
        self,
        texts: Sequence[str],
        return_fp32: bool = False,
        show_progress: bool = False,
    ) -> np.ndarray:
        """Encode texts to L2-normalized (N, 1024) embeddings."""
        out_dtype = np.float32 if return_fp32 else np.float16
        n = len(texts)
        if n == 0:
            return np.empty((0, EMBEDDING_DIM), dtype=out_dtype)
        if not self.endpoint_url:
            raise ValueError("MODAL_EMBED_URL is required when using ModalEmbedder.")

        result = np.empty((n, EMBEDDING_DIM), dtype=out_dtype)
        step = max(1, self.batch_size)
        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            for start in range(0, n, step):
                chunk = texts[start : start + step]
                arr = self._post_chunk(client, chunk)
                result[start : start + len(chunk)] = arr if return_fp32 else arr.astype(np.float16)
                if show_progress:
                    done = min(n, start + len(chunk))
                    print(f"    [modal-embed] {done}/{n} texts encoded", flush=True)
        return result

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a single query into a 1D (1024,) float32 unit vector."""
        return self.encode([text], return_fp32=True)[0]

    def unload(self) -> None:
        return None


def get_embedder() -> Any:
    """Resolve the active embedder from environment (`EMBEDDING_BACKEND`, `MODAL_EMBED_URL`)."""
    mode = (os.getenv("EMBEDDING_BACKEND") or "").strip().lower()
    modal_url = (os.getenv("MODAL_EMBED_URL") or "").strip()
    if mode == "modal" or (mode == "" and modal_url):
        return ModalEmbedder()
    if mode in ("", "local"):
        from backend.rag.embedding.bge_m3 import BGEM3Embedder

        return BGEM3Embedder()
    raise ValueError(f"Unsupported EMBEDDING_BACKEND={mode!r}; expected 'modal' or 'local'.")
