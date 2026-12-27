"""Self-contained Modal app serving BAAI/bge-m3 embeddings on an NVIDIA T4 (16 GB VRAM).

Deploy:
    modal deploy deploy/modal_embed.py

Optional bearer-token authentication (create secret first):
    modal secret create justitia-embed-secret MODAL_EMBED_AUTH_TOKEN=<strong-random-token>
    MODAL_EMBED_SECRET_NAME=justitia-embed-secret modal deploy deploy/modal_embed.py

Smoke test:
    modal run deploy/modal_embed.py --text "Section 302 Penal Code murder punishment"

Note: Intentionally does NOT import `backend.*` so the GPU container stays lean
without database/S3/PyMuPDF dependencies.
"""

from __future__ import annotations

import hmac
import math
import os
import time
from typing import Any, Sequence

import modal

MODEL_DIR = "/models"
MODEL_ID = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3").strip() or "BAAI/bge-m3"
SECRET_NAME = os.environ.get("MODAL_EMBED_SECRET_NAME", "").strip()
_SECRETS = [modal.Secret.from_name(SECRET_NAME)] if SECRET_NAME else []

EMBEDDING_DIM = 1024
MAX_TEXTS_PER_REQUEST = 256
DEFAULT_MAX_LENGTH = 1024
DEFAULT_MAX_TOKENS_PER_BATCH = 16384
DEFAULT_MAX_BATCH_SIZE = 64

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "fastapi[standard]>=0.115",
        "pydantic>=2.7",
        "numpy>=1.26",
        "torch>=2.6",
        "transformers>=5.0",
        "accelerate>=1.2",
        "sentencepiece>=0.2",
    )
    .env(
        {
            "HF_HOME": MODEL_DIR,
            "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        }
    )
)

app = modal.App("justitia-embed")
model_volume = modal.Volume.from_name("justitia-embed-models", create_if_missing=True)

with image.imports():
    from fastapi import HTTPException, Request


def _pack_batches(
    input_ids_list: list[list[int]],
    max_tokens_per_batch: int = DEFAULT_MAX_TOKENS_PER_BATCH,
    max_batch_size: int = DEFAULT_MAX_BATCH_SIZE,
) -> list[list[int]]:
    """Sort indices descending by length and pack under max_tokens_per_batch."""
    order = sorted(range(len(input_ids_list)), key=lambda i: len(input_ids_list[i]), reverse=True)
    batches: list[list[int]] = []
    current: list[int] = []
    current_max_len = 0

    for idx in order:
        seq_len = max(1, len(input_ids_list[idx]))
        padded_len = ((seq_len + 7) // 8) * 8
        new_max = max(current_max_len, padded_len)
        if current and (
            (len(current) + 1) * new_max > max_tokens_per_batch
            or len(current) >= max_batch_size
        ):
            batches.append(current)
            current = [idx]
            current_max_len = padded_len
        else:
            current.append(idx)
            current_max_len = new_max

    if current:
        batches.append(current)
    return batches


@app.cls(
    image=image,
    gpu="T4",
    volumes={MODEL_DIR: model_volume},
    secrets=_SECRETS,
    scaledown_window=60,
    timeout=300,
    max_containers=4,
)
class BGEM3Service:
    @modal.enter()
    def load_model(self) -> None:
        import torch
        import torch.nn.functional as F
        from transformers import AutoModel, AutoTokenizer

        self._torch = torch
        self._F = F
        self._is_cuda = bool(torch.cuda.is_available())
        self._device = "cuda:0" if self._is_cuda else "cpu"
        dtype = torch.float16 if self._is_cuda else torch.float32

        tokenizer = None
        model = None
        downloaded = False
        last_err: Exception | None = None

        for local_only in (True, False):
            try:
                tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, local_files_only=local_only)
                model = AutoModel.from_pretrained(
                    MODEL_ID,
                    dtype=dtype,
                    local_files_only=local_only,
                )
                downloaded = not local_only
                break
            except OSError as exc:
                last_err = exc
                if not local_only:
                    raise

        if tokenizer is None or model is None:
            raise RuntimeError(f"Failed to load embedding model {MODEL_ID!r}: {last_err}")

        if downloaded:
            model_volume.commit()

        model = model.to(self._device)
        model.eval()
        self._tokenizer = tokenizer
        self._model = model
        print(
            f"[modal-embed] loaded model={MODEL_ID} device={self._device} dtype={dtype}",
            flush=True,
        )

    def _encode_texts(
        self,
        texts: Sequence[str],
        max_length: int = DEFAULT_MAX_LENGTH,
    ) -> list[list[float]]:
        if not texts:
            return []

        clamped_max_len = max(64, min(8192, int(max_length)))
        torch = self._torch
        F = self._F
        tokenizer = self._tokenizer
        model = self._model

        enc = tokenizer(
            list(texts),
            add_special_tokens=True,
            truncation=True,
            max_length=clamped_max_len,
            padding=False,
            return_attention_mask=False,
        )
        input_ids_list: list[list[int]] = enc["input_ids"]
        batches = _pack_batches(input_ids_list)

        result: list[list[float] | None] = [None] * len(texts)

        with torch.inference_mode():
            for indices in batches:
                features = [{"input_ids": input_ids_list[i]} for i in indices]
                batch = tokenizer.pad(
                    features,
                    padding=True,
                    pad_to_multiple_of=8,
                    return_tensors="pt",
                )
                batch = {k: v.to(self._device, non_blocking=True) for k, v in batch.items()}
                outputs = model(**batch)
                cls = outputs.last_hidden_state[:, 0].to(torch.float32)
                normed = F.normalize(cls, p=2, dim=-1)
                rows = normed.cpu().tolist()
                for row_pos, orig_idx in enumerate(indices):
                    result[orig_idx] = rows[row_pos]

        return [row if row is not None else [0.0] * EMBEDDING_DIM for row in result]

    @modal.method()
    def embed_texts_rpc(
        self,
        texts: list[str],
        max_length: int = DEFAULT_MAX_LENGTH,
    ) -> list[list[float]]:
        return self._encode_texts(texts, max_length=max_length)

    @modal.fastapi_endpoint(method="POST", docs=True)
    def embed_endpoint(self, payload: dict[str, Any], request: Request):
        expected_token = (os.environ.get("MODAL_EMBED_AUTH_TOKEN") or "").strip()
        if expected_token:
            auth_header = request.headers.get("authorization") or ""
            supplied = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(supplied, expected_token):
                raise HTTPException(status_code=401, detail="Unauthorized")

        raw_texts = payload.get("texts") if isinstance(payload, dict) else None
        if not isinstance(raw_texts, list) or not raw_texts:
            raise HTTPException(
                status_code=400, detail="Payload must include non-empty 'texts' list"
            )
        if len(raw_texts) > MAX_TEXTS_PER_REQUEST:
            raise HTTPException(
                status_code=400,
                detail=f"At most {MAX_TEXTS_PER_REQUEST} texts allowed per request",
            )
        if not all(isinstance(item, str) for item in raw_texts):
            raise HTTPException(status_code=400, detail="Every item in 'texts' must be a string")

        raw_max_len = payload.get("max_length", DEFAULT_MAX_LENGTH)
        try:
            max_length = max(64, min(8192, int(raw_max_len)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="'max_length' must be an integer") from None

        t0 = time.perf_counter()
        vectors = self._encode_texts(raw_texts, max_length=max_length)
        elapsed_sec = round(time.perf_counter() - t0, 3)
        print(
            f"[modal-embed] count={len(vectors)} max_length={max_length} elapsed={elapsed_sec:.3f}s",
            flush=True,
        )
        return {
            "embeddings": vectors,
            "dim": EMBEDDING_DIM,
            "model_id": MODEL_ID,
            "gpu": "T4",
            "elapsed_sec": elapsed_sec,
        }


@app.local_entrypoint()
def main(text: str = "Section 302 Penal Code murder punishment") -> None:
    service = BGEM3Service()
    vectors = service.embed_texts_rpc.remote([text])
    vec = vectors[0]
    norm = math.sqrt(sum(float(v) * float(v) for v in vec))
    print(f"Embedded 1 text: dim={len(vec)} l2_norm={norm:.6f}")
