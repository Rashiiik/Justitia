"""BAAI/bge-m3 embedder with native fp16 default and optional 8-bit/4-bit NF4 quantization.

Benchmark on RTX 4060 Laptop GPU (8 GB VRAM, 200 BD judgment passages):
  - fp16 : 69.2 p/s | 1.26 GB peak VRAM | exact 1.0000 fidelity (default)
  - 4bit : 38.9 p/s | 1.51 GB peak VRAM | 0.9581 mean cosine vs fp16
  - 8bit : 23.7 p/s | 1.72 GB peak VRAM | 0.9977 mean cosine vs fp16

Outputs L2-normalized 1024-dim unit vectors (CLS pooling) with length-sorted batching.
"""

from __future__ import annotations

import gc
import os
from pathlib import Path
from typing import Sequence

import numpy as np
from dotenv import load_dotenv

load_dotenv()

# Keep Hugging Face cache off C:\ (which has limited free space) by defaulting to data/.hf_cache.
if not os.getenv("HF_HOME"):
    os.environ["HF_HOME"] = str(Path("data/.hf_cache").resolve())
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer, BitsAndBytesConfig

DEFAULT_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
DEFAULT_DEVICE = os.getenv("EMBEDDING_DEVICE", "cuda:0")
VALID_PRECISIONS = ("fp16", "8bit", "4bit")
EMBEDDING_DIM = 1024


def _resolve_default_precision() -> str:
    env_prec = os.getenv("EMBEDDING_PRECISION", "").strip().lower()
    if env_prec in VALID_PRECISIONS:
        return env_prec
    if os.getenv("EMBEDDING_QUANT_4BIT", "false").strip().lower() in ("1", "true", "yes"):
        return "4bit"
    return "fp16"


DEFAULT_PRECISION = _resolve_default_precision()


class BGEM3Embedder:
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        device: str = DEFAULT_DEVICE,
        precision: str | None = None,
        quantize_4bit: bool | None = None,
        max_length: int = 1024,
        max_tokens_per_batch: int = 16384,
        max_batch_size: int = 64,
    ) -> None:
        if precision is not None:
            resolved = precision.strip().lower()
        elif quantize_4bit is True:
            resolved = "4bit"
        elif quantize_4bit is False:
            resolved = "fp16"
        else:
            resolved = DEFAULT_PRECISION

        if resolved not in VALID_PRECISIONS:
            raise ValueError(f"Unsupported precision {resolved!r}; expected one of {VALID_PRECISIONS}")

        self.model_name = model_name
        self.device = device
        self.precision = resolved
        self.quantize_4bit = resolved == "4bit"
        self.max_length = max_length
        self.max_tokens_per_batch = max_tokens_per_batch
        self.max_batch_size = max_batch_size
        self._is_cuda = device.startswith("cuda") and torch.cuda.is_available()

        self.tokenizer = self._load_tokenizer(model_name)
        self.model = self._load_model(model_name, resolved, device)
        self.model.eval()

    @staticmethod
    def _load_tokenizer(model_name: str):
        try:
            return AutoTokenizer.from_pretrained(model_name, local_files_only=True)
        except Exception:
            return AutoTokenizer.from_pretrained(model_name)

    def _load_model(self, model_name: str, precision: str, device: str):
        if precision in ("4bit", "8bit") and not self._is_cuda:
            raise RuntimeError(f"{precision} quantization via bitsandbytes requires CUDA.")

        for local_only in (True, False):
            try:
                if precision == "4bit":
                    bnb_cfg = BitsAndBytesConfig(
                        load_in_4bit=True,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_use_double_quant=True,
                        bnb_4bit_compute_dtype=torch.bfloat16,
                    )
                    return AutoModel.from_pretrained(
                        model_name,
                        quantization_config=bnb_cfg,
                        device_map={"": device},
                        local_files_only=local_only,
                    )
                if precision == "8bit":
                    bnb_cfg = BitsAndBytesConfig(load_in_8bit=True)
                    return AutoModel.from_pretrained(
                        model_name,
                        quantization_config=bnb_cfg,
                        device_map={"": device},
                        local_files_only=local_only,
                    )
                dtype = torch.float16 if self._is_cuda else torch.float32
                model = AutoModel.from_pretrained(
                    model_name,
                    dtype=dtype,
                    local_files_only=local_only,
                )
                return model.to(device)
            except OSError:
                if not local_only:
                    raise

    def _pack_batches(self, input_ids_list: list[list[int]]) -> list[list[int]]:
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
                (len(current) + 1) * new_max > self.max_tokens_per_batch
                or len(current) >= self.max_batch_size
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

        enc = self.tokenizer(
            list(texts),
            add_special_tokens=True,
            truncation=True,
            max_length=self.max_length,
            padding=False,
            return_attention_mask=False,
        )
        input_ids_list: list[list[int]] = enc["input_ids"]
        batches = self._pack_batches(input_ids_list)

        result = np.empty((n, EMBEDDING_DIM), dtype=out_dtype)
        done = 0

        with torch.inference_mode():
            for b_idx, indices in enumerate(batches):
                features = [{"input_ids": input_ids_list[i]} for i in indices]
                batch = self.tokenizer.pad(
                    features,
                    padding=True,
                    pad_to_multiple_of=8,
                    return_tensors="pt",
                )
                batch = {k: v.to(self.device, non_blocking=True) for k, v in batch.items()}
                outputs = self.model(**batch)
                cls = outputs.last_hidden_state[:, 0].to(torch.float32)
                normed = F.normalize(cls, p=2, dim=-1)
                if not return_fp32:
                    normed = normed.to(torch.float16)
                arr = normed.cpu().numpy()
                for row_pos, orig_idx in enumerate(indices):
                    result[orig_idx] = arr[row_pos]

                done += len(indices)
                if show_progress and (b_idx == 0 or (b_idx + 1) % 25 == 0 or done == n):
                    print(
                        f"    [embed] {done}/{n} passages encoded (batch {b_idx + 1}/{len(batches)})",
                        flush=True,
                    )

        return result

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a single query into a 1D (1024,) float32 unit vector."""
        return self.encode([text], return_fp32=True)[0]

    def peak_vram_gb(self) -> float:
        if not self._is_cuda:
            return 0.0
        return float(torch.cuda.max_memory_allocated(self.device) / (1024 ** 3))

    def reset_peak_vram(self) -> None:
        if self._is_cuda:
            torch.cuda.reset_peak_memory_stats(self.device)

    def clear_cache(self) -> None:
        if self._is_cuda:
            torch.cuda.empty_cache()

    def unload(self) -> None:
        if hasattr(self, "model"):
            del self.model
        if hasattr(self, "tokenizer"):
            del self.tokenizer
        gc.collect()
        if self._is_cuda:
            torch.cuda.empty_cache()
