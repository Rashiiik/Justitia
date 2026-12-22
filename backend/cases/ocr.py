"""Pluggable GPU PaddleOCR-VL 1.6 backend and OCR post-processing (FR-26, FR-28).

Supports swappable OCR backends via the `OCRBackend` protocol so unit tests can
inject deterministic mocks while production/GPU runs use `PaddlePaddle/PaddleOCR-VL-1.6`
(plus an optional LoRA/PEFT adapter via `OCR_ADAPTER_PATH`).
"""

from __future__ import annotations

import gc
import math
import os
import re
import time
from pathlib import Path
from typing import Any, Literal, Protocol, Sequence, runtime_checkable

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
    ) -> None:
        self.model_id = (model_id or os.getenv("OCR_MODEL_ID") or DEFAULT_OCR_MODEL_ID).strip()
        raw_adapter = adapter_path if adapter_path is not None else os.getenv("OCR_ADAPTER_PATH", "")
        self.adapter_path = raw_adapter.strip() or None
        self.device = (device or os.getenv("OCR_DEVICE") or DEFAULT_OCR_DEVICE).strip()
        resolved_task = (task or os.getenv("OCR_TASK") or DEFAULT_OCR_TASK).strip().lower()
        self.task = resolved_task if resolved_task in _TASK_PROMPTS else "spotting"
        self.max_new_tokens = max(64, int(max_new_tokens))
        self.max_image_side = max(512, int(max_image_side))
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
        dtype = torch.bfloat16 if self._is_cuda else torch.float32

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

    def _run_prompt(self, image: Image.Image, prompt_text: str) -> tuple[str, float, int, float]:
        from transformers import LogitsProcessor, LogitsProcessorList

        torch = self._torch
        processor = self._processor
        model = self._model
        assert torch is not None and processor is not None and model is not None

        class _ConfidenceRecorder(LogitsProcessor):
            def __init__(self) -> None:
                self.probs: list[float] = []

            def __call__(self, input_ids, scores):  # type: ignore[override]
                del input_ids
                # Record only the scalar max softmax prob (avoids retaining [1, vocab] tensors on GPU).
                step_max = float(torch.softmax(scores[0].float(), dim=-1).max().item())
                if math.isfinite(step_max):
                    self.probs.append(step_max)
                return scores

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": prompt_text},
                ],
            }
        ]
        chat_text = processor.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = processor(
            text=[chat_text],
            images=[image],
            return_tensors="pt",
        )
        inputs = {
            k: v.to(self._target_device) if hasattr(v, "to") else v
            for k, v in inputs.items()
        }

        recorder = _ConfidenceRecorder()
        t0 = time.perf_counter()
        with torch.inference_mode():
            sequences = model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
                use_cache=True,
                repetition_penalty=1.05,
                logits_processor=LogitsProcessorList([recorder]),
            )
        elapsed_sec = time.perf_counter() - t0

        input_len = int(inputs["input_ids"].shape[-1])
        gen_ids = sequences[:, input_len:]
        num_tokens = int(gen_ids.shape[-1])
        raw_text = processor.batch_decode(
            gen_ids,
            skip_special_tokens=False,
            clean_up_tokenization_spaces=False,
        )[0]

        confidence = _clamp01(sum(recorder.probs) / len(recorder.probs)) if recorder.probs else 0.5
        return raw_text, confidence, num_tokens, elapsed_sec

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult:
        self._ensure_loaded()
        prepared = _resize_for_vlm(image, max_side=self.max_image_side)
        prompt_text = _TASK_PROMPTS[self.task]

        raw_text, confidence, num_tokens, elapsed_sec = self._run_prompt(prepared, prompt_text)
        print(
            f"[ocr] page={page_number} task={self.task} tokens={num_tokens} "
            f"confidence={confidence:.4f} elapsed={elapsed_sec:.2f}s",
            flush=True,
        )
        clean_text, word_boxes = parse_spotting_output(
            raw_text,
            prepared.width,
            prepared.height,
        )

        # Fallback: if spotting produced no text on a non-blank page, retry once with OCR:.
        if self.task == "spotting" and not clean_text and compute_image_ink_ratio(prepared) > 0.005:
            raw_text, confidence, num_tokens, elapsed_sec = self._run_prompt(prepared, _TASK_PROMPTS["ocr"])
            print(
                f"[ocr] page={page_number} task=ocr_fallback tokens={num_tokens} "
                f"confidence={confidence:.4f} elapsed={elapsed_sec:.2f}s",
                flush=True,
            )
            clean_text, word_boxes = parse_spotting_output(
                raw_text,
                prepared.width,
                prepared.height,
            )

        is_hw = detect_handwriting_heuristic(prepared, clean_text, confidence, word_boxes)
        lang_raw = detect_language(clean_text)
        language: PageLanguage = lang_raw if lang_raw in ("en", "bn", "mixed") else "en"

        return OCRPageResult(
            page_number=page_number,
            text=clean_text,
            confidence=round(_clamp01(confidence), 4),
            is_handwritten=is_hw,
            language=language,
            word_boxes=word_boxes,
            backend_name=self.backend_name,
        )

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
