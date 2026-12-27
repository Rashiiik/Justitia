"""Unit tests for Modal T4 batched OCR backend, dtype selection, and batch intake routing."""

from __future__ import annotations

import base64
import io
import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from PIL import Image

from backend.cases import intake
from backend.cases.ocr import (
    ModalOCRBackend,
    OCRPageResult,
    OCRWordBox,
    PaddleOCRVLBackend,
    _select_torch_dtype,
    get_ocr_backend,
    run_ocr_pages,
)
from backend.cases.schemas import CaseDocumentRecord, PreExtractedPage

DEMO_DIR = Path("data/demo_cases/major_sinha")
FIR_PDF = DEMO_DIR / "01_FIR_BP_Form_27_Bangla_Scanned.pdf"


def _make_image(width: int = 120, height: int = 80, color: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    return Image.new("RGB", (width, height), color)


class _InMemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        del content_type
        self.objects[key] = data

    def get(self, key: str) -> bytes:
        return self.objects[key]


class _FakeRepo:
    def __init__(self, doc: CaseDocumentRecord, storage: _InMemoryStorage) -> None:
        self._doc = doc
        self._storage = storage
        self._user_id = "test_user"

    def get_document(self, case_id: str, doc_id: str, *, user_id: str | None = None):
        del case_id, doc_id, user_id
        return self._doc

    def files(self, user_id: str | None = None):
        del user_id
        return self._storage


class _BatchFakeOCRBackend:
    def __init__(self) -> None:
        self.batch_calls: list[list[int]] = []

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult:
        return self.ocr_pages([image], page_numbers=[page_number])[0]

    def ocr_pages(
        self,
        images: list[Image.Image],
        *,
        page_numbers: list[int] | None = None,
    ) -> list[OCRPageResult]:
        nums = list(page_numbers) if page_numbers is not None else list(range(1, len(images) + 1))
        self.batch_calls.append(nums)
        return [
            OCRPageResult(
                page_number=n,
                text=f"বাংলা এজাহার পৃষ্ঠা {n}",
                confidence=0.93,
                is_handwritten=False,
                language="bn",
                word_boxes=[OCRWordBox(text="এজাহার", bbox=[0.1, 0.1, 0.4, 0.2])],
                backend_name="fake-batch-ocr",
            )
            for n in nums
        ]

    def unload(self) -> None:
        return None


class _SingleOnlyFakeOCRBackend:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def ocr_page(self, image: Image.Image, *, page_number: int = 1) -> OCRPageResult:
        del image
        self.calls.append(page_number)
        return OCRPageResult(
            page_number=page_number,
            text=f"page {page_number}",
            confidence=0.9,
            language="en",
            backend_name="fake-single-ocr",
        )

    def unload(self) -> None:
        return None


class TestModalOCR(unittest.TestCase):
    def test_select_torch_dtype_prefers_fp16_on_t4(self) -> None:
        torch_no_bf16 = SimpleNamespace(
            float32="fp32",
            float16="fp16",
            bfloat16="bf16",
            cuda=SimpleNamespace(is_bf16_supported=lambda: False),
        )
        torch_bf16 = SimpleNamespace(
            float32="fp32",
            float16="fp16",
            bfloat16="bf16",
            cuda=SimpleNamespace(is_bf16_supported=lambda: True),
        )
        self.assertEqual(_select_torch_dtype(torch_no_bf16, True), "fp16")
        self.assertEqual(_select_torch_dtype(torch_bf16, True), "bf16")
        self.assertEqual(_select_torch_dtype(torch_bf16, False), "fp32")

    def test_get_ocr_backend_env_resolution(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsInstance(get_ocr_backend(), PaddleOCRVLBackend)

        with patch.dict(os.environ, {"MODAL_OCR_URL": "https://example.modal.run"}, clear=True):
            backend = get_ocr_backend()
            self.assertIsInstance(backend, ModalOCRBackend)
            self.assertEqual(backend.endpoint_url, "https://example.modal.run")

        with patch.dict(os.environ, {"OCR_BACKEND": "modal", "MODAL_OCR_URL": "https://m.modal.run"}, clear=True):
            self.assertIsInstance(get_ocr_backend(), ModalOCRBackend)

        with patch.dict(os.environ, {"OCR_BACKEND": "local", "MODAL_OCR_URL": "https://m.modal.run"}, clear=True):
            self.assertIsInstance(get_ocr_backend(), PaddleOCRVLBackend)

        with patch.dict(os.environ, {"OCR_BACKEND": "bogus"}, clear=True):
            with self.assertRaises(ValueError):
                get_ocr_backend()

    def test_modal_backend_missing_url_raises(self) -> None:
        backend = ModalOCRBackend(endpoint_url="")
        with self.assertRaises(ValueError):
            backend.ocr_pages([_make_image()], page_numbers=[1])

    def test_modal_backend_chunking_payload_and_ordering(self) -> None:
        recorded_requests: list[tuple[dict[str, str], dict]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            recorded_requests.append((dict(request.headers), body))
            # Return pages in reverse order to verify reordering.
            results = [
                {
                    "page_number": p["page_number"],
                    "text": f"text-{p['page_number']}",
                    "confidence": 0.91,
                    "is_handwritten": False,
                    "language": "en",
                    "word_boxes": [],
                    "backend_name": "",
                }
                for p in reversed(body["pages"])
            ]
            return httpx.Response(200, json={"results": results})

        backend = ModalOCRBackend(
            endpoint_url="https://justitia--ocr.modal.run",
            auth_token="secret-tok",
            task="spotting",
            batch_size=4,
            request_batch_size=2,
            max_image_side=512,
            max_new_tokens=1024,
            transport=httpx.MockTransport(handler),
        )
        # Include an oversized image to confirm resize before PNG base64 encoding.
        images = [_make_image(1024, 512), _make_image(100, 100), _make_image(120, 80)]
        out = backend.ocr_pages(images, page_numbers=[1, 3, 5])

        self.assertEqual([r.page_number for r in out], [1, 3, 5])
        self.assertEqual([r.text for r in out], ["text-1", "text-3", "text-5"])
        self.assertTrue(all(r.backend_name.startswith("modal:") for r in out))
        self.assertEqual(len(recorded_requests), 2)

        headers0, body0 = recorded_requests[0]
        self.assertEqual(headers0.get("authorization"), "Bearer secret-tok")
        self.assertEqual(body0["task"], "spotting")
        self.assertEqual(body0["batch_size"], 4)
        self.assertEqual(body0["max_image_side"], 512)
        self.assertEqual(body0["max_new_tokens"], 1024)
        self.assertEqual([p["page_number"] for p in body0["pages"]], [1, 3])
        self.assertEqual([p["page_number"] for p in recorded_requests[1][1]["pages"]], [5])

        decoded_bytes = base64.b64decode(body0["pages"][0]["image_b64"])
        decoded_img = Image.open(io.BytesIO(decoded_bytes))
        self.assertEqual(decoded_img.format, "PNG")
        self.assertLessEqual(max(decoded_img.size), 512)

        # Single-page delegation and no-op unload.
        single = backend.ocr_page(_make_image(64, 64), page_number=9)
        self.assertEqual(single.page_number, 9)
        self.assertIsNone(backend.unload())

    def test_modal_backend_retries_503_and_fails_401_without_leak(self) -> None:
        attempts = {"count": 0}

        def handler_503(request: httpx.Request) -> httpx.Response:
            del request
            attempts["count"] += 1
            if attempts["count"] == 1:
                return httpx.Response(503, text="overloaded")
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "page_number": 1,
                            "text": "ok",
                            "confidence": 0.9,
                            "language": "en",
                        }
                    ]
                },
            )

        b_ok = ModalOCRBackend(
            endpoint_url="https://justitia--ocr.modal.run",
            max_retries=2,
            transport=httpx.MockTransport(handler_503),
        )
        res = b_ok.ocr_pages([_make_image()], page_numbers=[1])
        self.assertEqual(attempts["count"], 2)
        self.assertEqual(res[0].text, "ok")

        def handler_401(request: httpx.Request) -> httpx.Response:
            del request
            return httpx.Response(401, text="SUPER_SECRET_RAW_BODY_DO_NOT_LEAK")

        b_401 = ModalOCRBackend(
            endpoint_url="https://justitia--ocr.modal.run",
            max_retries=2,
            transport=httpx.MockTransport(handler_401),
        )
        with self.assertRaises(RuntimeError) as ctx:
            b_401.ocr_pages([_make_image()], page_numbers=[1])
        self.assertIn("401", str(ctx.exception))
        self.assertNotIn("SUPER_SECRET_RAW_BODY_DO_NOT_LEAK", str(ctx.exception))

    def test_run_ocr_pages_supports_batch_and_single_backends(self) -> None:
        batch_backend = _BatchFakeOCRBackend()
        res_batch = run_ocr_pages(batch_backend, [_make_image(), _make_image()], page_numbers=[2, 4])
        self.assertEqual(batch_backend.batch_calls, [[2, 4]])
        self.assertEqual([r.page_number for r in res_batch], [2, 4])

        single_backend = _SingleOnlyFakeOCRBackend()
        res_single = run_ocr_pages(single_backend, [_make_image(), _make_image()], page_numbers=[2, 4])
        self.assertEqual(single_backend.calls, [2, 4])
        self.assertEqual([r.page_number for r in res_single], [2, 4])

    def test_extract_document_pages_batches_scanned_and_mixed_pdfs(self) -> None:
        self.assertTrue(FIR_PDF.exists(), f"Missing demo PDF: {FIR_PDF}")
        storage = _InMemoryStorage()
        storage_key = "cases/c1/docs/d1/fir.pdf"
        storage.put(storage_key, FIR_PDF.read_bytes(), content_type="application/pdf")

        doc = CaseDocumentRecord(
            doc_id="d1",
            case_id="c1",
            filename=FIR_PDF.name,
            doc_type="fir",
            mime_type="application/pdf",
            file_size_bytes=len(storage.objects[storage_key]),
            sha256="a" * 64,
            storage_key=storage_key,
            status="queued",
            created_at="2026-12-27T00:00:00Z",
            updated_at="2026-12-27T00:00:00Z",
        )
        repo = _FakeRepo(doc, storage)

        def _capture_persist(case_id, doc_id, page_rows, *, claim_id=None, user_id=None):
            del case_id, doc_id, claim_id, user_id
            return page_rows

        # 1. Fully scanned 2-page PDF -> single batch ocr_pages([1, 2]) call.
        ocr_all = _BatchFakeOCRBackend()
        with patch.object(intake, "_persist_pages", side_effect=_capture_persist):
            rows = intake.extract_document_pages(repo, "c1", "d1", ocr_backend=ocr_all)
        self.assertEqual(ocr_all.batch_calls, [[1, 2]])
        self.assertEqual([r["page_number"] for r in rows], [1, 2])
        self.assertTrue(all(r["source_mode"] == "ocr" for r in rows))
        self.assertTrue(all(r["page_image_key"] in storage.objects for r in rows))

        # 2. Mixed PDF (page 1 text layer, page 2 needs OCR) -> only [2] sent to OCR.
        ocr_mixed = _BatchFakeOCRBackend()
        pre = [
            PreExtractedPage(
                page_number=1,
                text="This page text was extracted directly by pdf.js in the browser with enough characters.",
                needs_ocr=False,
            ),
            PreExtractedPage(page_number=2, text="", needs_ocr=True),
        ]
        with patch.object(intake, "_persist_pages", side_effect=_capture_persist):
            rows_mixed = intake.extract_document_pages(
                repo, "c1", "d1", ocr_backend=ocr_mixed, pre_extracted_pages=pre
            )
        self.assertEqual(ocr_mixed.batch_calls, [[2]])
        self.assertEqual([r["page_number"] for r in rows_mixed], [1, 2])
        self.assertEqual([r["source_mode"] for r in rows_mixed], ["text_layer", "ocr"])


if __name__ == "__main__":
    unittest.main()
