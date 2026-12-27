"""Pluggable GPU PaddleOCR-VL 1.6 backend and OCR post-processing (FR-26, FR-28).

Supports swappable OCR backends via the `OCRBackend` protocol so unit tests can
inject deterministic mocks while production/GPU runs use `PaddlePaddle/PaddleOCR-VL-1.6`
(plus an optional LoRA/PEFT adapter via `OCR_ADAPTER_PATH`).
"""

from __future__ import annotations

import base64
import gc
import io
import math
import os
import re
import time
from pathlib import Path
from typing import Any, Literal, Protocol, Sequence, runtime_checkable

import httpx
import numpy as np
from dotenv import load_dotenv
from PIL import Image
from pydantic import BaseModel, Field

from backend.cases.schemas import PageLanguage
from backend.rag.chunking.normalize import detect_language

load_dotenv()

# Keep Hugging Face cache off C:\ (which has limited free space) by defaulting to data/.hf_cache.
if not os.getenv("HF_HOME"):
    os.environ["HF_HOME"] = str(Path("data/.hf_cache").resolve())
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

DEFAULT_OCR_MODEL_ID = os.getenv("OCR_MODEL_ID", "PaddlePaddle/PaddleOCR-VL-1.6").strip() or "PaddlePaddle/PaddleOCR-VL-1.6"
DEFAULT_OCR_DEVICE = os.getenv("OCR_DEVICE", "cuda:0").strip() or "cuda:0"
DEFAULT_OCR_TASK = os.getenv("OCR_TASK", "spotting").strip().lower() or "spotting"
DEFAULT_OCR_CONFIDENCE_THRESHOLD = float(os.getenv("OCR_CONFIDENCE_THRESHOLD", "0.75"))
DEFAULT_OCR_BATCH_SIZE = max(1, int(os.getenv("OCR_BATCH_SIZE", "4")))
DEFAULT_MODAL_OCR_REQUEST_BATCH_SIZE = max(1, int(os.getenv("OCR_MODAL_REQUEST_BATCH_SIZE", "8")))
DEFAULT_MODAL_OCR_TIMEOUT_SECONDS = float(os.getenv("OCR_MODAL_TIMEOUT_SECONDS", "300.0"))
DEFAULT_MODAL_OCR_MAX_RETRIES = max(0, int(os.getenv("OCR_MODAL_MAX_RETRIES", "2")))

_RETRYABLE_STATUS_CODES = (429, 500, 502, 503, 504)

_TASK_PROMPTS: dict[str, str] = {
    "spotting": "Spotting:",
    "ocr": "OCR:",
    "table": "Table Recognition:",
    "formula": "Formula Recognition:",
    "chart": "Chart Recognition:",
    "seal": "Seal Recognition:",
}

_LOC_TOKEN_RE = re.compile(r"<\|LOC_(\d+)\|>")
_LOC_GROUP_RE = re.compile(r"(?:<\|LOC_\d+\|>\s*){8}")
_SPECIAL_TOKEN_RE = re.compile(r"<\|[^|>]+?\|>")
_HANDWRITING_TAG_RE = re.compile(r"\[?\b(?:handwritten|handwriting|illegible|signature)\b\]?", re.IGNORECASE)


class OCRWordBox(BaseModel):
    """Normalized [0..1] text-line/word localization box."""

    text: str
    bbox: list[float]  # [x0, y0, x1, y1] normalized to 0..1
    polygon: list[list[float]] | None = None  # [[x, y], ...] normalized to 0..1
    confidence: float | None = None


class OCRPageResult(BaseModel):
    """Result returned by an OCRBackend for a single rendered document page."""

    page_number: int
    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_handwritten: bool = False
    language: PageLanguage = "en"
    word_boxes: list[OCRWordBox] = Field(default_factory=list)
    backend_name: str = ""


@runtime_checkable
class OCRBackend(Protocol):
    """Minimal protocol for OCR engines."""

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult: ...

    def unload(self) -> None: ...


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _strip_special_tokens(text: str) -> str:
    cleaned = _SPECIAL_TOKEN_RE.sub("", text or "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def parse_spotting_output(
    raw_text: str,
    image_width: int,
    image_height: int,
) -> tuple[str, list[OCRWordBox]]:
    """Parse PaddleOCR-VL `<|LOC_n|>` spotting output into clean text + normalized boxes.

    Coordinate tokens are normalized 0..1000 values ordered TL -> TR -> BR -> BL (8 tokens).
    Falls back cleanly to stripped plain text with empty boxes when no LOC tokens exist.
    """
    del image_width, image_height  # Coordinates are stored normalized to 0..1.
    raw = raw_text or ""
    matches = list(_LOC_GROUP_RE.finditer(raw))
    if not matches:
        return _strip_special_tokens(raw), []

    boxes: list[OCRWordBox] = []
    lines: list[str] = []

    cursor = 0
    for idx, match in enumerate(matches):
        preceding = _strip_special_tokens(raw[cursor : match.start()])
        coords = [int(v) for v in _LOC_TOKEN_RE.findall(match.group(0))]
        polygon: list[list[float]] = []
        if len(coords) == 8:
            polygon = [
                [round(_clamp01(coords[i] / 1000.0), 5), round(_clamp01(coords[i + 1] / 1000.0), 5)]
                for i in range(0, 8, 2)
            ]
            xs = [pt[0] for pt in polygon]
            ys = [pt[1] for pt in polygon]
            bbox = [min(xs), min(ys), max(xs), max(ys)]
        else:
            bbox = [0.0, 0.0, 0.0, 0.0]

        seg_text = preceding
        if not seg_text and idx + 1 == len(matches):
            # Handle rare LOC-before-text ordering on final token group.
            trailing = _strip_special_tokens(raw[match.end() :])
            if trailing:
                seg_text = trailing
        if seg_text:
            lines.append(seg_text)
            boxes.append(
                OCRWordBox(
                    text=seg_text,
                    bbox=bbox,
                    polygon=polygon or None,
                    confidence=None,
                )
            )
        cursor = match.end()

    # Capture any non-LOC trailing line text if boxes already consumed preceding text.
    if cursor < len(raw):
        tail = _strip_special_tokens(raw[cursor:])
        if tail and (not lines or lines[-1] != tail):
            lines.append(tail)

    clean_text = "\n".join(lines).strip()
    if not clean_text:
        clean_text = _strip_special_tokens(raw)
    return clean_text, boxes


def compute_image_ink_ratio(image: Image.Image) -> float:
    """Return fraction of non-white pixels (simple page-blankness indicator)."""
    gray = image.convert("L")
    arr = np.asarray(gray, dtype=np.uint8)
    if arr.size == 0:
        return 0.0
    dark_pixels = int(np.count_nonzero(arr < 220))
    return float(dark_pixels / arr.size)


def detect_handwriting_heuristic(
    image: Image.Image,
    text: str,
    confidence: float,
    word_boxes: Sequence[OCRWordBox],
) -> bool:
    """Lightweight PIL/NumPy heuristic to flag likely handwritten/messy pages (FR-28).

    Avoids false positives on clean printed Bangla/English scans.
    """
    if _HANDWRITING_TAG_RE.search(text or ""):
        return True

    if confidence < 0.65 and len(word_boxes) >= 4:
        heights = []
        for box in word_boxes:
            if len(box.bbox) == 4:
                h = max(0.0, float(box.bbox[3]) - float(box.bbox[1]))
                if h > 0.0:
                    heights.append(h)
        if len(heights) >= 4:
            mean_h = float(np.mean(heights))
            if mean_h > 0.0:
                cv = float(np.std(heights) / mean_h)
                if cv > 0.45:
                    return True

    non_ws_chars = sum(1 for ch in (text or "") if not ch.isspace())
    if confidence < 0.70 and non_ws_chars < 25:
        ink_ratio = compute_image_ink_ratio(image)
        if ink_ratio > 0.015:
            return True

    return False


def _resize_for_vlm(image: Image.Image, max_side: int = 2048) -> Image.Image:
    rgb = image.convert("RGB")
    w, h = rgb.size
    longest = max(w, h)
    if longest <= max_side or longest <= 0:
        return rgb
    scale = max_side / float(longest)
    new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    return rgb.resize(new_size, Image.Resampling.LANCZOS)


def _select_torch_dtype(torch_mod: Any, is_cuda: bool) -> Any:
    """Choose optimal dtype for CUDA device: bf16 when natively supported, else fp16 (T4/Turing)."""
    if not is_cuda:
        return torch_mod.float32
    is_bf16 = False
    cuda_mod = getattr(torch_mod, "cuda", None)
    if cuda_mod is not None and callable(getattr(cuda_mod, "is_bf16_supported", None)):
        is_bf16 = bool(cuda_mod.is_bf16_supported())
    return torch_mod.bfloat16 if is_bf16 else torch_mod.float16


def _is_cuda_oom(exc: BaseException, torch_mod: Any | None = None) -> bool:
    oom_cls = getattr(getattr(torch_mod, "cuda", None), "OutOfMemoryError", None)
    if oom_cls is not None and isinstance(exc, oom_cls):
        return True
    return isinstance(exc, RuntimeError) and "out of memory" in str(exc).lower()


def _encode_image_png_b64(image: Image.Image, max_side: int) -> str:
    prepared = _resize_for_vlm(image, max_side=max_side)
    buf = io.BytesIO()
    prepared.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def run_ocr_pages(
    backend: OCRBackend,
    images: Sequence[Image.Image],
    *,
    page_numbers: Sequence[int] | None = None,
) -> list[OCRPageResult]:
    """Run OCR on one or more pages, using batched `ocr_pages` when the backend provides it."""
    if not images:
        return []
    nums = list(page_numbers) if page_numbers is not None else list(range(1, len(images) + 1))
    if len(nums) != len(images):
        raise ValueError(
            f"page_numbers length ({len(nums)}) must match images length ({len(images)})."
        )
    batch_fn = getattr(backend, "ocr_pages", None)
    if callable(batch_fn):
        return list(batch_fn(images, page_numbers=nums))
    return [backend.ocr_page(img, page_number=num) for img, num in zip(images, nums)]


class PaddleOCRVLBackend:
    """GPU PaddleOCR-VL 1.6 Vision-Language OCR backend via Hugging Face transformers."""

    def __init__(
        self,
        model_id: str | None = None,
        *,
        adapter_path: str | None = None,
        device: str | None = None,
        task: Literal["spotting", "ocr", "table", "formula", "chart", "seal"] | str | None = None,
        max_new_tokens: int = 1536,
        max_image_side: int = 1536,
        batch_size: int | None = None,
    ) -> None:
        self.model_id = (model_id or os.getenv("OCR_MODEL_ID") or DEFAULT_OCR_MODEL_ID).strip()
        raw_adapter = adapter_path if adapter_path is not None else os.getenv("OCR_ADAPTER_PATH", "")
        self.adapter_path = raw_adapter.strip() or None
        self.device = (device or os.getenv("OCR_DEVICE") or DEFAULT_OCR_DEVICE).strip()
        resolved_task = (task or os.getenv("OCR_TASK") or DEFAULT_OCR_TASK).strip().lower()
        self.task = resolved_task if resolved_task in _TASK_PROMPTS else "spotting"
        self.max_new_tokens = max(64, int(max_new_tokens))
        self.max_image_side = max(512, int(max_image_side))
        if batch_size is not None:
            self.batch_size = max(1, int(batch_size))
        else:
            self.batch_size = max(1, int(os.getenv("OCR_BATCH_SIZE", str(DEFAULT_OCR_BATCH_SIZE))))
        self.backend_name = (
            f"{self.model_id}+adapter" if self.adapter_path else self.model_id
        )

        self._processor: Any | None = None
        self._model: Any | None = None
        self._torch: Any | None = None
        self._is_cuda = False
        self._target_device = "cpu"

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._processor is not None:
            return

        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self._torch = torch
        self._is_cuda = self.device.startswith("cuda") and torch.cuda.is_available()
        target_device = self.device if self._is_cuda else "cpu"
        dtype = _select_torch_dtype(torch, self._is_cuda)

        processor = None
        model = None
        last_err: Exception | None = None
        for local_only in (True, False):
            try:
                processor = AutoProcessor.from_pretrained(
                    self.model_id,
                    trust_remote_code=True,
                    local_files_only=local_only,
                )
                try:
                    model = AutoModelForImageTextToText.from_pretrained(
                        self.model_id,
                        dtype=dtype,
                        attn_implementation="sdpa",
                        trust_remote_code=True,
                        local_files_only=local_only,
                    )
                except (TypeError, ValueError):
                    model = AutoModelForImageTextToText.from_pretrained(
                        self.model_id,
                        dtype=dtype,
                        trust_remote_code=True,
                        local_files_only=local_only,
                    )
                break
            except OSError as exc:
                last_err = exc
                if not local_only:
                    raise

        if model is None or processor is None:
            raise RuntimeError(f"Failed to load OCR model {self.model_id!r}: {last_err}")

        # Batched autoregressive VLM generation requires left-padding and a defined pad token.
        tokenizer = getattr(processor, "tokenizer", None)
        if tokenizer is not None:
            tokenizer.padding_side = "left"
            if tokenizer.pad_token is None and tokenizer.eos_token is not None:
                tokenizer.pad_token = tokenizer.eos_token

        # PaddleOCR-VL config.json ships with use_cache=false; force KV cache ON to avoid O(N^2) stalls.
        if hasattr(model, "config") and hasattr(model.config, "use_cache"):
            model.config.use_cache = True
        if hasattr(model, "generation_config") and hasattr(model.generation_config, "use_cache"):
            model.generation_config.use_cache = True

        if self.adapter_path:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, self.adapter_path)

        model = model.to(target_device)
        model.eval()
        self._processor = processor
        self._model = model
        self._target_device = target_device

    def _run_prompt_batch(
        self,
        images: Sequence[Image.Image],
        prompt_text: str,
    ) -> list[tuple[str, float, int, float]]:
        from transformers import LogitsProcessor, LogitsProcessorList

        if not images:
            return []

        torch = self._torch
        processor = self._processor
        model = self._model
        assert torch is not None and processor is not None and model is not None

        class _BatchConfidenceRecorder(LogitsProcessor):
            def __init__(self) -> None:
                self.step_probs: list[list[float]] = []

            def __call__(self, input_ids, scores):  # type: ignore[override]
                del input_ids
                # Record only B scalar max softmax probs per step (no retained GPU tensors).
                step_max = torch.softmax(scores.float(), dim=-1).max(dim=-1).values
                self.step_probs.append([float(v) for v in step_max.tolist()])
                return scores

        chat_texts: list[str] = []
        for image in images:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": image},
                        {"type": "text", "text": prompt_text},
                    ],
                }
            ]
            chat_texts.append(
                processor.apply_chat_template(
                    messages,
                    tokenize=False,
                    add_generation_prompt=True,
                )
            )

        inputs = processor(
            text=chat_texts,
            images=list(images),
            padding=True,
            return_tensors="pt",
        )
        inputs = {
            k: v.to(self._target_device) if hasattr(v, "to") else v
            for k, v in inputs.items()
        }

        tokenizer = getattr(processor, "tokenizer", None)
        pad_token_id = getattr(tokenizer, "pad_token_id", None)
        eos_token_id = getattr(tokenizer, "eos_token_id", None)
        if isinstance(eos_token_id, (list, tuple)):
            eos_ids = {int(t) for t in eos_token_id}
        elif eos_token_id is not None:
            eos_ids = {int(eos_token_id)}
        else:
            eos_ids = set()

        generate_kwargs: dict[str, Any] = {
            "max_new_tokens": self.max_new_tokens,
            "do_sample": False,
            "use_cache": True,
            "repetition_penalty": 1.05,
        }
        if pad_token_id is not None:
            generate_kwargs["pad_token_id"] = pad_token_id

        recorder = _BatchConfidenceRecorder()
        t0 = time.perf_counter()
        with torch.inference_mode():
            sequences = model.generate(
                **inputs,
                logits_processor=LogitsProcessorList([recorder]),
                **generate_kwargs,
            )
        elapsed_sec = time.perf_counter() - t0

        input_len = int(inputs["input_ids"].shape[-1])
        results: list[tuple[str, float, int, float]] = []
        per_page_elapsed = elapsed_sec / max(1, len(images))
        for idx in range(len(images)):
            gen_seq = sequences[idx, input_len:]
            gen_list = gen_seq.tolist()
            real_len = len(gen_list)
            if eos_ids:
                for pos, tok_id in enumerate(gen_list):
                    if int(tok_id) in eos_ids:
                        real_len = pos + 1
                        break
            trimmed = gen_seq[:real_len]
            raw_text = processor.decode(
                trimmed,
                skip_special_tokens=False,
                clean_up_tokenization_spaces=False,
            )
            step_limit = min(real_len, len(recorder.step_probs))
            finite_probs = [
                recorder.step_probs[step][idx]
                for step in range(step_limit)
                if idx < len(recorder.step_probs[step]) and math.isfinite(recorder.step_probs[step][idx])
            ]
            confidence = _clamp01(sum(finite_probs) / len(finite_probs)) if finite_probs else 0.5
            results.append((raw_text, confidence, real_len, per_page_elapsed))
        return results

    def _run_prompt_batch_safe(
        self,
        images: Sequence[Image.Image],
        prompt_text: str,
    ) -> list[tuple[str, float, int, float]]:
        """Run inference in chunks of `self.batch_size`, halving on CUDA OOM down to batch size 1."""
        if not images:
            return []

        def _run_chunk(chunk: Sequence[Image.Image]) -> list[tuple[str, float, int, float]]:
            try:
                return self._run_prompt_batch(chunk, prompt_text)
            except Exception as exc:
                if len(chunk) <= 1 or not _is_cuda_oom(exc, self._torch):
                    raise
                if self._torch is not None and self._is_cuda:
                    self._torch.cuda.empty_cache()
                mid = max(1, len(chunk) // 2)
                print(
                    f"[ocr] CUDA OOM at batch_size={len(chunk)}, retrying as {mid}+{len(chunk) - mid}",
                    flush=True,
                )
                return _run_chunk(chunk[:mid]) + _run_chunk(chunk[mid:])

        out: list[tuple[str, float, int, float]] = []
        step = max(1, self.batch_size)
        for start in range(0, len(images), step):
            out.extend(_run_chunk(images[start : start + step]))
        return out

    def ocr_pages(
        self,
        images: Sequence[Image.Image],
        *,
        page_numbers: Sequence[int] | None = None,
    ) -> list[OCRPageResult]:
        if not images:
            return []
        nums = list(page_numbers) if page_numbers is not None else list(range(1, len(images) + 1))
        if len(nums) != len(images):
            raise ValueError(
                f"page_numbers length ({len(nums)}) must match images length ({len(images)})."
            )

        self._ensure_loaded()
        prepared = [_resize_for_vlm(img, max_side=self.max_image_side) for img in images]
        prompt_text = _TASK_PROMPTS[self.task]

        raw_outputs = self._run_prompt_batch_safe(prepared, prompt_text)
        parsed: list[tuple[str, list[OCRWordBox], float]] = []
        fallback_indices: list[int] = []

        for idx, (raw_text, confidence, num_tokens, elapsed_sec) in enumerate(raw_outputs):
            pnum = nums[idx]
            print(
                f"[ocr] page={pnum} task={self.task} tokens={num_tokens} "
                f"confidence={confidence:.4f} elapsed={elapsed_sec:.2f}s",
                flush=True,
            )
            clean_text, word_boxes = parse_spotting_output(
                raw_text,
                prepared[idx].width,
                prepared[idx].height,
            )
            parsed.append((clean_text, word_boxes, confidence))
            if (
                self.task == "spotting"
                and not clean_text
                and compute_image_ink_ratio(prepared[idx]) > 0.005
            ):
                fallback_indices.append(idx)

        if fallback_indices:
            fb_images = [prepared[i] for i in fallback_indices]
            fb_outputs = self._run_prompt_batch_safe(fb_images, _TASK_PROMPTS["ocr"])
            for idx, (raw_text, confidence, num_tokens, elapsed_sec) in zip(fallback_indices, fb_outputs):
                pnum = nums[idx]
                print(
                    f"[ocr] page={pnum} task=ocr_fallback tokens={num_tokens} "
                    f"confidence={confidence:.4f} elapsed={elapsed_sec:.2f}s",
                    flush=True,
                )
                clean_text, word_boxes = parse_spotting_output(
                    raw_text,
                    prepared[idx].width,
                    prepared[idx].height,
                )
                parsed[idx] = (clean_text, word_boxes, confidence)

        results: list[OCRPageResult] = []
        for idx, (clean_text, word_boxes, confidence) in enumerate(parsed):
            is_hw = detect_handwriting_heuristic(prepared[idx], clean_text, confidence, word_boxes)
            lang_raw = detect_language(clean_text)
            language: PageLanguage = lang_raw if lang_raw in ("en", "bn", "mixed") else "en"
            results.append(
                OCRPageResult(
                    page_number=nums[idx],
                    text=clean_text,
                    confidence=round(_clamp01(confidence), 4),
                    is_handwritten=is_hw,
                    language=language,
                    word_boxes=word_boxes,
                    backend_name=self.backend_name,
                )
            )
        return results

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult:
        return self.ocr_pages([image], page_numbers=[page_number])[0]

    def unload(self) -> None:
        if self._model is not None:
            del self._model
            self._model = None
        if self._processor is not None:
            del self._processor
            self._processor = None
        gc.collect()
        if self._torch is not None and self._is_cuda:
            self._torch.cuda.empty_cache()


class ModalOCRBackend:
    """Remote batched PaddleOCR-VL 1.6 backend hosted on Modal (NVIDIA T4, 16 GB VRAM)."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        *,
        auth_token: str | None = None,
        task: Literal["spotting", "ocr", "table", "formula", "chart", "seal"] | str | None = None,
        batch_size: int | None = None,
        request_batch_size: int | None = None,
        max_new_tokens: int = 1536,
        max_image_side: int = 1536,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.endpoint_url = (
            endpoint_url if endpoint_url is not None else os.getenv("MODAL_OCR_URL", "")
        ).strip()
        raw_token = auth_token if auth_token is not None else os.getenv("MODAL_OCR_AUTH_TOKEN", "")
        self.auth_token = raw_token.strip() or None
        resolved_task = (task or os.getenv("OCR_TASK") or DEFAULT_OCR_TASK).strip().lower()
        self.task = resolved_task if resolved_task in _TASK_PROMPTS else "spotting"
        self.max_new_tokens = max(64, int(max_new_tokens))
        self.max_image_side = max(512, int(max_image_side))
        if batch_size is not None:
            self.batch_size = max(1, int(batch_size))
        else:
            self.batch_size = max(1, int(os.getenv("OCR_BATCH_SIZE", str(DEFAULT_OCR_BATCH_SIZE))))
        if request_batch_size is not None:
            self.request_batch_size = max(1, int(request_batch_size))
        else:
            self.request_batch_size = max(
                1, int(os.getenv("OCR_MODAL_REQUEST_BATCH_SIZE", str(DEFAULT_MODAL_OCR_REQUEST_BATCH_SIZE)))
            )
        if timeout_seconds is not None:
            self.timeout_seconds = float(timeout_seconds)
        else:
            self.timeout_seconds = float(
                os.getenv("OCR_MODAL_TIMEOUT_SECONDS", str(DEFAULT_MODAL_OCR_TIMEOUT_SECONDS))
            )
        if max_retries is not None:
            self.max_retries = max(0, int(max_retries))
        else:
            self.max_retries = max(
                0, int(os.getenv("OCR_MODAL_MAX_RETRIES", str(DEFAULT_MODAL_OCR_MAX_RETRIES)))
            )
        model_id = (os.getenv("OCR_MODEL_ID") or DEFAULT_OCR_MODEL_ID).strip() or DEFAULT_OCR_MODEL_ID
        self.backend_name = f"modal:{model_id}"
        self._transport = transport

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _post_chunk(
        self,
        client: httpx.Client,
        chunk_pages: Sequence[tuple[int, Image.Image]],
    ) -> list[OCRPageResult]:
        payload = {
            "pages": [
                {
                    "page_number": int(pnum),
                    "image_b64": _encode_image_png_b64(img, self.max_image_side),
                }
                for pnum, img in chunk_pages
            ],
            "task": self.task,
            "max_new_tokens": self.max_new_tokens,
            "max_image_side": self.max_image_side,
            "batch_size": self.batch_size,
        }
        headers = self._build_headers()
        max_attempts = self.max_retries + 1
        last_err: str = "unknown"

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
                    f"Modal OCR request failed after {attempt + 1} attempt(s): {last_err}"
                ) from None

            if resp.status_code in _RETRYABLE_STATUS_CODES:
                last_err = f"HTTP {resp.status_code}"
                if attempt + 1 < max_attempts:
                    if self._transport is None:
                        time.sleep(min(10.0, 1.0 * (2 ** attempt)))
                    continue
                raise RuntimeError(
                    f"Modal OCR endpoint returned HTTP {resp.status_code} after {attempt + 1} attempt(s)"
                )

            if resp.status_code >= 400:
                raise RuntimeError(f"Modal OCR endpoint returned HTTP {resp.status_code}")

            try:
                data = resp.json()
            except ValueError:
                raise RuntimeError("Modal OCR endpoint returned invalid JSON") from None

            raw_results = data.get("results") if isinstance(data, dict) else None
            if not isinstance(raw_results, list):
                raise RuntimeError("Modal OCR endpoint response missing 'results' list")
            if len(raw_results) != len(chunk_pages):
                raise RuntimeError(
                    f"Modal OCR endpoint returned {len(raw_results)} result(s) "
                    f"for {len(chunk_pages)} page(s)"
                )

            by_page: dict[int, OCRPageResult] = {}
            for item in raw_results:
                if not isinstance(item, dict):
                    raise RuntimeError("Modal OCR endpoint returned non-object page result")
                parsed = OCRPageResult.model_validate(item)
                if not parsed.backend_name:
                    parsed = parsed.model_copy(update={"backend_name": self.backend_name})
                by_page[parsed.page_number] = parsed

            expected_nums = [int(pnum) for pnum, _ in chunk_pages]
            if set(by_page.keys()) != set(expected_nums):
                raise RuntimeError("Modal OCR endpoint response page numbers did not match request")
            return [by_page[n] for n in expected_nums]

        raise RuntimeError(f"Modal OCR request failed: {last_err}")

    def ocr_pages(
        self,
        images: Sequence[Image.Image],
        *,
        page_numbers: Sequence[int] | None = None,
    ) -> list[OCRPageResult]:
        if not images:
            return []
        if not self.endpoint_url:
            raise ValueError("MODAL_OCR_URL is required when using ModalOCRBackend.")
        nums = list(page_numbers) if page_numbers is not None else list(range(1, len(images) + 1))
        if len(nums) != len(images):
            raise ValueError(
                f"page_numbers length ({len(nums)}) must match images length ({len(images)})."
            )

        pairs = list(zip(nums, images))
        step = max(1, self.request_batch_size)
        results: list[OCRPageResult] = []
        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            for start in range(0, len(pairs), step):
                results.extend(self._post_chunk(client, pairs[start : start + step]))
        return results

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult:
        return self.ocr_pages([image], page_numbers=[page_number])[0]

    def unload(self) -> None:
        return None


def get_ocr_backend() -> OCRBackend:
    """Resolve the active OCR backend from environment (`OCR_BACKEND`, `MODAL_OCR_URL`)."""
    mode = (os.getenv("OCR_BACKEND") or "").strip().lower()
    modal_url = (os.getenv("MODAL_OCR_URL") or "").strip()
    if mode == "modal" or (mode == "" and modal_url):
        return ModalOCRBackend()
    if mode in ("", "local"):
        return PaddleOCRVLBackend()
    raise ValueError(f"Unsupported OCR_BACKEND={mode!r}; expected 'modal' or 'local'.")
