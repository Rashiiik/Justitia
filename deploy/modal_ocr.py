"""Self-contained Modal app serving batched PaddleOCR-VL 1.6 on an NVIDIA T4 (16 GB VRAM).

Deploy:
    modal deploy deploy/modal_ocr.py

Optional bearer-token authentication (create secret first):
    modal secret create justitia-ocr-secret MODAL_OCR_AUTH_TOKEN=<strong-random-token>
    MODAL_OCR_SECRET_NAME=justitia-ocr-secret modal deploy deploy/modal_ocr.py

Smoke test (batched inference on an image):
    modal run deploy/modal_ocr.py --image-path path/to/page.png --repeat 2

Note: Intentionally does NOT import `backend.*` so the GPU container stays lean
without database/S3/PyMuPDF dependencies.
"""

from __future__ import annotations

import base64
import hmac
import io
import math
import os
import re
import time
from typing import Any, Sequence

import modal

MODEL_DIR = "/models"
MODEL_ID = os.environ.get("OCR_MODEL_ID", "PaddlePaddle/PaddleOCR-VL-1.6").strip() or "PaddlePaddle/PaddleOCR-VL-1.6"
SECRET_NAME = os.environ.get("MODAL_OCR_SECRET_NAME", "").strip()
_SECRETS = [modal.Secret.from_name(SECRET_NAME)] if SECRET_NAME else []

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "fastapi[standard]>=0.115",
        "pydantic>=2.7",
        "numpy>=1.26",
        "Pillow>=10.4",
        "torch>=2.6",
        "torchvision>=0.21",
        "transformers>=5.0",
        "accelerate>=1.2",
        "einops>=0.8",
        "sentencepiece>=0.2",
    )
    .env(
        {
            "HF_HOME": MODEL_DIR,
            "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        }
    )
)

app = modal.App("justitia-ocr")
model_volume = modal.Volume.from_name("justitia-ocr-models", create_if_missing=True)

with image.imports():
    from fastapi import HTTPException, Request

_TASK_PROMPTS: dict[str, str] = {
    "spotting": "Spotting:",
    "ocr": "OCR:",
    "table": "Table Recognition:",
    "formula": "Formula Recognition:",
    "chart": "Chart Recognition:",
    "seal": "Seal Recognition:",
}

_BN_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
_LOC_TOKEN_RE = re.compile(r"<\|LOC_(\d+)\|>")
_LOC_GROUP_RE = re.compile(r"(?:<\|LOC_\d+\|>\s*){8}")
_SPECIAL_TOKEN_RE = re.compile(r"<\|[^|>]+?\|>")
_HANDWRITING_TAG_RE = re.compile(
    r"\[?\b(?:handwritten|handwriting|illegible|signature)\b\]?",
    re.IGNORECASE,
)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _strip_special_tokens(text: str) -> str:
    cleaned = _SPECIAL_TOKEN_RE.sub("", text or "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def detect_language(text: str) -> str:
    """Match backend.rag.chunking.normalize.detect_language."""
    if not text:
        return "en"
    non_ws = sum(1 for ch in text if not ch.isspace())
    if non_ws == 0:
        return "en"
    bn_chars = len(_BN_CHAR_RE.findall(text))
    ratio = bn_chars / non_ws
    if ratio > 0.70:
        return "bn"
    if ratio > 0.05:
        return "mixed"
    return "en"


def parse_spotting_output(
    raw_text: str,
    image_width: int,
    image_height: int,
) -> tuple[str, list[dict[str, Any]]]:
    """Parse PaddleOCR-VL `<|LOC_n|>` spotting output into clean text + normalized boxes."""
    del image_width, image_height
    raw = raw_text or ""
    matches = list(_LOC_GROUP_RE.finditer(raw))
    if not matches:
        return _strip_special_tokens(raw), []

    boxes: list[dict[str, Any]] = []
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
            trailing = _strip_special_tokens(raw[match.end() :])
            if trailing:
                seg_text = trailing
        if seg_text:
            lines.append(seg_text)
            boxes.append(
                {
                    "text": seg_text,
                    "bbox": bbox,
                    "polygon": polygon or None,
                    "confidence": None,
                }
            )
        cursor = match.end()

    if cursor < len(raw):
        tail = _strip_special_tokens(raw[cursor:])
        if tail and (not lines or lines[-1] != tail):
            lines.append(tail)

    clean_text = "\n".join(lines).strip()
    if not clean_text:
        clean_text = _strip_special_tokens(raw)
    return clean_text, boxes


def compute_image_ink_ratio(image: Any) -> float:
    import numpy as np

    gray = image.convert("L")
    arr = np.asarray(gray, dtype=np.uint8)
    if arr.size == 0:
        return 0.0
    dark_pixels = int(np.count_nonzero(arr < 220))
    return float(dark_pixels / arr.size)


def detect_handwriting_heuristic(
    image: Any,
    text: str,
    confidence: float,
    word_boxes: Sequence[dict[str, Any]],
) -> bool:
    import numpy as np

    if _HANDWRITING_TAG_RE.search(text or ""):
        return True

    if confidence < 0.65 and len(word_boxes) >= 4:
        heights = []
        for box in word_boxes:
            bbox = box.get("bbox") or []
            if len(bbox) == 4:
                h = max(0.0, float(bbox[3]) - float(bbox[1]))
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
        if compute_image_ink_ratio(image) > 0.015:
            return True

    return False


def _resize_for_vlm(image: Any, max_side: int = 1536) -> Any:
    from PIL import Image

    rgb = image.convert("RGB")
    w, h = rgb.size
    longest = max(w, h)
    if longest <= max_side or longest <= 0:
        return rgb
    scale = max_side / float(longest)
    new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    return rgb.resize(new_size, Image.Resampling.LANCZOS)


def _select_torch_dtype(torch_mod: Any, is_cuda: bool) -> Any:
    """Use float16 on T4/Turing GPUs without native bf16 tensor cores."""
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


@app.cls(
    image=image,
    gpu="T4",
    volumes={MODEL_DIR: model_volume},
    secrets=_SECRETS,
    scaledown_window=60,
    timeout=600,
    max_containers=4,
)
class PaddleOCRVLService:
    @modal.enter()
    def load_model(self) -> None:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self._torch = torch
        self._is_cuda = bool(torch.cuda.is_available())
        self._device = "cuda:0" if self._is_cuda else "cpu"
        dtype = _select_torch_dtype(torch, self._is_cuda)

        processor = None
        model = None
        downloaded = False
        last_err: Exception | None = None

        for local_only in (True, False):
            try:
                processor = AutoProcessor.from_pretrained(
                    MODEL_ID,
                    trust_remote_code=True,
                    local_files_only=local_only,
                )
                try:
                    model = AutoModelForImageTextToText.from_pretrained(
                        MODEL_ID,
                        dtype=dtype,
                        attn_implementation="sdpa",
                        trust_remote_code=True,
                        local_files_only=local_only,
                    )
                except (TypeError, ValueError):
                    model = AutoModelForImageTextToText.from_pretrained(
                        MODEL_ID,
                        dtype=dtype,
                        trust_remote_code=True,
                        local_files_only=local_only,
                    )
                downloaded = not local_only
                break
            except OSError as exc:
                last_err = exc
                if not local_only:
                    raise

        if model is None or processor is None:
            raise RuntimeError(f"Failed to load OCR model {MODEL_ID!r}: {last_err}")

        if downloaded:
            model_volume.commit()

        # Batched autoregressive VLM generation requires left-padding and a defined pad token.
        tokenizer = getattr(processor, "tokenizer", None)
        if tokenizer is not None:
            tokenizer.padding_side = "left"
            if tokenizer.pad_token is None and tokenizer.eos_token is not None:
                tokenizer.pad_token = tokenizer.eos_token

        if hasattr(model, "config") and hasattr(model.config, "use_cache"):
            model.config.use_cache = True
        if hasattr(model, "generation_config") and hasattr(model.generation_config, "use_cache"):
            model.generation_config.use_cache = True

        model = model.to(self._device)
        model.eval()
        self._processor = processor
        self._model = model
        self._backend_name = f"modal:{MODEL_ID}"
        print(
            f"[modal-ocr] loaded model={MODEL_ID} device={self._device} dtype={dtype}",
            flush=True,
        )

    def _run_prompt_batch(
        self,
        images: Sequence[Any],
        prompt_text: str,
        max_new_tokens: int,
    ) -> list[tuple[str, float, int, float]]:
        from transformers import LogitsProcessor, LogitsProcessorList

        if not images:
            return []

        torch = self._torch
        processor = self._processor
        model = self._model

        class _BatchConfidenceRecorder(LogitsProcessor):
            def __init__(self) -> None:
                self.step_probs: list[list[float]] = []

            def __call__(self, input_ids, scores):  # type: ignore[override]
                del input_ids
                step_max = torch.softmax(scores.float(), dim=-1).max(dim=-1).values
                self.step_probs.append([float(v) for v in step_max.tolist()])
                return scores

        chat_texts: list[str] = []
        for img in images:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": img},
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
            k: v.to(self._device) if hasattr(v, "to") else v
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
            "max_new_tokens": max_new_tokens,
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
        per_page_elapsed = elapsed_sec / max(1, len(images))
        results: list[tuple[str, float, int, float]] = []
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
        images: Sequence[Any],
        prompt_text: str,
        max_new_tokens: int,
        batch_size: int,
    ) -> list[tuple[str, float, int, float]]:
        if not images:
            return []

        def _run_chunk(chunk: Sequence[Any]) -> list[tuple[str, float, int, float]]:
            try:
                return self._run_prompt_batch(chunk, prompt_text, max_new_tokens)
            except Exception as exc:
                if len(chunk) <= 1 or not _is_cuda_oom(exc, self._torch):
                    raise
                if self._is_cuda:
                    self._torch.cuda.empty_cache()
                mid = max(1, len(chunk) // 2)
                print(
                    f"[modal-ocr] CUDA OOM at batch_size={len(chunk)}, retrying as {mid}+{len(chunk) - mid}",
                    flush=True,
                )
                return _run_chunk(chunk[:mid]) + _run_chunk(chunk[mid:])

        out: list[tuple[str, float, int, float]] = []
        step = max(1, batch_size)
        for start in range(0, len(images), step):
            out.extend(_run_chunk(images[start : start + step]))
        return out

    def _ocr_batch(
        self,
        pages: Sequence[tuple[int, Any]],
        *,
        task: str = "spotting",
        max_new_tokens: int = 1536,
        max_image_side: int = 1536,
        batch_size: int = 4,
    ) -> list[dict[str, Any]]:
        if not pages:
            return []
        resolved_task = task.strip().lower()
        if resolved_task not in _TASK_PROMPTS:
            resolved_task = "spotting"
        clamped_batch = max(1, min(8, int(batch_size)))
        clamped_tokens = max(64, min(4096, int(max_new_tokens)))
        clamped_side = max(512, min(2048, int(max_image_side)))

        page_nums = [int(pnum) for pnum, _ in pages]
        prepared = [_resize_for_vlm(img, max_side=clamped_side) for _, img in pages]
        prompt_text = _TASK_PROMPTS[resolved_task]

        raw_outputs = self._run_prompt_batch_safe(
            prepared,
            prompt_text,
            clamped_tokens,
            clamped_batch,
        )
        parsed: list[tuple[str, list[dict[str, Any]], float]] = []
        fallback_indices: list[int] = []

        for idx, (raw_text, confidence, num_tokens, elapsed_sec) in enumerate(raw_outputs):
            print(
                f"[modal-ocr] page={page_nums[idx]} task={resolved_task} tokens={num_tokens} "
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
                resolved_task == "spotting"
                and not clean_text
                and compute_image_ink_ratio(prepared[idx]) > 0.005
            ):
                fallback_indices.append(idx)

        if fallback_indices:
            fb_images = [prepared[i] for i in fallback_indices]
            fb_outputs = self._run_prompt_batch_safe(
                fb_images,
                _TASK_PROMPTS["ocr"],
                clamped_tokens,
                clamped_batch,
            )
            for idx, (raw_text, confidence, num_tokens, elapsed_sec) in zip(fallback_indices, fb_outputs):
                print(
                    f"[modal-ocr] page={page_nums[idx]} task=ocr_fallback tokens={num_tokens} "
                    f"confidence={confidence:.4f} elapsed={elapsed_sec:.2f}s",
                    flush=True,
                )
                clean_text, word_boxes = parse_spotting_output(
                    raw_text,
                    prepared[idx].width,
                    prepared[idx].height,
                )
                parsed[idx] = (clean_text, word_boxes, confidence)

        results: list[dict[str, Any]] = []
        for idx, (clean_text, word_boxes, confidence) in enumerate(parsed):
            is_hw = detect_handwriting_heuristic(prepared[idx], clean_text, confidence, word_boxes)
            lang_raw = detect_language(clean_text)
            language = lang_raw if lang_raw in ("en", "bn", "mixed") else "en"
            results.append(
                {
                    "page_number": page_nums[idx],
                    "text": clean_text,
                    "confidence": round(_clamp01(confidence), 4),
                    "is_handwritten": bool(is_hw),
                    "language": language,
                    "word_boxes": word_boxes,
                    "backend_name": self._backend_name,
                }
            )
        return results

    @modal.method()
    def ocr_pages_rpc(
        self,
        pages: list[dict[str, Any]],
        task: str = "spotting",
        max_new_tokens: int = 1536,
        max_image_side: int = 1536,
        batch_size: int = 4,
    ) -> list[dict[str, Any]]:
        from PIL import Image

        decoded: list[tuple[int, Any]] = []
        for item in pages:
            pnum = int(item["page_number"])
            raw = base64.b64decode(item["image_b64"])
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            decoded.append((pnum, img))
        return self._ocr_batch(
            decoded,
            task=task,
            max_new_tokens=max_new_tokens,
            max_image_side=max_image_side,
            batch_size=batch_size,
        )

    @modal.fastapi_endpoint(method="POST", docs=True)
    def ocr_endpoint(self, payload: dict[str, Any], request: Request):
        from PIL import Image

        expected_token = (os.environ.get("MODAL_OCR_AUTH_TOKEN") or "").strip()
        if expected_token:
            auth_header = request.headers.get("authorization") or ""
            supplied = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(supplied, expected_token):
                raise HTTPException(status_code=401, detail="Unauthorized")

        raw_pages = payload.get("pages") if isinstance(payload, dict) else None
        if not isinstance(raw_pages, list) or not raw_pages:
            raise HTTPException(status_code=400, detail="Payload must include non-empty 'pages' list")

        task = str(payload.get("task") or "spotting").strip().lower()
        max_new_tokens = max(64, min(4096, int(payload.get("max_new_tokens") or 1536)))
        max_image_side = max(512, min(2048, int(payload.get("max_image_side") or 1536)))
        batch_size = max(1, min(8, int(payload.get("batch_size") or 4)))

        decoded: list[tuple[int, Any]] = []
        for item in raw_pages:
            if not isinstance(item, dict) or "image_b64" not in item:
                raise HTTPException(status_code=400, detail="Each page must contain 'image_b64'")
            try:
                pnum = int(item.get("page_number", len(decoded) + 1))
                raw_bytes = base64.b64decode(item["image_b64"], validate=True)
                img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            except Exception:
                raise HTTPException(status_code=400, detail="Invalid page image payload") from None
            decoded.append((pnum, img))

        t0 = time.perf_counter()
        results = self._ocr_batch(
            decoded,
            task=task,
            max_new_tokens=max_new_tokens,
            max_image_side=max_image_side,
            batch_size=batch_size,
        )
        elapsed_sec = round(time.perf_counter() - t0, 3)
        return {
            "results": results,
            "gpu": "T4",
            "model_id": MODEL_ID,
            "batch_size": batch_size,
            "elapsed_sec": elapsed_sec,
        }


@app.local_entrypoint()
def main(image_path: str = "", repeat: int = 2) -> None:
    from PIL import Image

    if image_path:
        img = Image.open(image_path).convert("RGB")
    else:
        img = Image.new("RGB", (600, 200), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    pages = [{"page_number": i + 1, "image_b64": img_b64} for i in range(max(1, repeat))]

    service = PaddleOCRVLService()
    results = service.ocr_pages_rpc.remote(pages, batch_size=min(4, len(pages)))
    print(f"Processed {len(results)} page(s):")
    for r in results:
        print(
            f"  page={r['page_number']} lang={r['language']} conf={r['confidence']:.4f} "
            f"chars={len(r['text'])} hw={r['is_handwritten']}"
        )
