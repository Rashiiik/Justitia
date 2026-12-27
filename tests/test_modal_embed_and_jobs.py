"""Unit tests for ModalEmbedder client, get_embedder(), job dispatcher, and S3 region config."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import numpy as np
from fastapi import BackgroundTasks

from backend.api import jobs
from backend.rag.embedding.client import EMBEDDING_DIM, ModalEmbedder, get_embedder


def _unit_vec(seed: int, dim: int = EMBEDDING_DIM) -> list[float]:
    v = np.zeros(dim, dtype=np.float32)
    v[seed % dim] = 3.0
    v[(seed + 1) % dim] = 4.0
    return v.tolist()  # intentionally unnormalized to verify client normalization


class TestModalEmbedder(unittest.TestCase):
    def test_encode_batches_auth_and_dtypes(self) -> None:
        seen_requests: list[tuple[str | None, list[str], int]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            texts = body["texts"]
            seen_requests.append(
                (request.headers.get("authorization"), texts, body["max_length"])
            )
            vectors = [_unit_vec(i) for i in range(len(texts))]
            return httpx.Response(200, json={"embeddings": vectors, "dim": EMBEDDING_DIM})

        transport = httpx.MockTransport(handler)
        embedder = ModalEmbedder(
            "https://example.modal.run",
            auth_token="secret-token",
            batch_size=2,
            max_length=512,
            transport=transport,
        )

        texts = ["a", "b", "c", "d", "e"]
        fp16 = embedder.encode(texts, return_fp32=False)
        self.assertEqual(fp16.shape, (5, EMBEDDING_DIM))
        self.assertEqual(fp16.dtype, np.float16)
        self.assertEqual(len(seen_requests), 3)
        self.assertEqual([len(r[1]) for r in seen_requests], [2, 2, 1])
        self.assertTrue(all(r[0] == "Bearer secret-token" for r in seen_requests))
        self.assertTrue(all(r[2] == 512 for r in seen_requests))
        np.testing.assert_allclose(np.linalg.norm(fp16.astype(np.float32), axis=1), 1.0, atol=1e-3)

        fp32 = embedder.encode(["one", "two"], return_fp32=True)
        self.assertEqual(fp32.shape, (2, EMBEDDING_DIM))
        self.assertEqual(fp32.dtype, np.float32)

        q = embedder.encode_query("Section 302")
        self.assertEqual(q.shape, (EMBEDDING_DIM,))
        self.assertEqual(q.dtype, np.float32)
        self.assertAlmostEqual(float(np.linalg.norm(q)), 1.0, places=5)

    def test_encode_empty_returns_empty_array(self) -> None:
        embedder = ModalEmbedder("")
        arr16 = embedder.encode([], return_fp32=False)
        arr32 = embedder.encode([], return_fp32=True)
        self.assertEqual(arr16.shape, (0, EMBEDDING_DIM))
        self.assertEqual(arr16.dtype, np.float16)
        self.assertEqual(arr32.shape, (0, EMBEDDING_DIM))
        self.assertEqual(arr32.dtype, np.float32)

    def test_encode_requires_url_for_non_empty(self) -> None:
        embedder = ModalEmbedder("")
        with self.assertRaises(ValueError):
            embedder.encode(["hello"])

    def test_retries_on_503_and_timeout(self) -> None:
        attempts = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise httpx.ReadTimeout("timeout", request=request)
            if attempts["count"] == 2:
                return httpx.Response(503, text="temporarily unavailable")
            return httpx.Response(200, json={"embeddings": [_unit_vec(7)], "dim": EMBEDDING_DIM})

        embedder = ModalEmbedder(
            "https://example.modal.run",
            max_retries=2,
            transport=httpx.MockTransport(handler),
        )
        out = embedder.encode(["retry me"], return_fp32=True)
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(out.shape, (1, EMBEDDING_DIM))

    def test_errors_on_401_wrong_count_and_wrong_dim(self) -> None:
        e_401 = ModalEmbedder(
            "https://example.modal.run",
            max_retries=2,
            transport=httpx.MockTransport(lambda _: httpx.Response(401, text="unauth")),
        )
        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            e_401.encode(["x"])

        e_count = ModalEmbedder(
            "https://example.modal.run",
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json={"embeddings": [_unit_vec(0)]})
            ),
        )
        with self.assertRaisesRegex(RuntimeError, "returned 1 vector"):
            e_count.encode(["x", "y"])

        e_dim = ModalEmbedder(
            "https://example.modal.run",
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json={"embeddings": [[1.0, 2.0, 3.0]]})
            ),
        )
        with self.assertRaisesRegex(RuntimeError, "invalid vector dimension"):
            e_dim.encode(["x"])

    def test_get_embedder_selection_and_torch_free_import(self) -> None:
        with patch.dict(
            os.environ,
            {"EMBEDDING_BACKEND": "modal", "MODAL_EMBED_URL": "https://embed.modal.run"},
            clear=False,
        ):
            self.assertIsInstance(get_embedder(), ModalEmbedder)

        with patch.dict(
            os.environ,
            {"EMBEDDING_BACKEND": "", "MODAL_EMBED_URL": "https://auto.modal.run"},
            clear=False,
        ):
            self.assertIsInstance(get_embedder(), ModalEmbedder)

        with patch.dict(
            os.environ,
            {"EMBEDDING_BACKEND": "pinecone", "MODAL_EMBED_URL": ""},
            clear=False,
        ):
            with self.assertRaisesRegex(ValueError, "Unsupported EMBEDDING_BACKEND"):
                get_embedder()

        # Verify importing client.py does not import torch.
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import backend.rag.embedding.client; assert 'torch' not in sys.modules",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(check.returncode, 0, msg=check.stderr)


class TestJobDispatcher(unittest.TestCase):
    def tearDown(self) -> None:
        jobs.reset_job_dispatcher()

    def test_default_fallback(self) -> None:
        jobs.reset_job_dispatcher()
        self.assertFalse(jobs.dispatch_document_ingestion())

        calls: list[tuple[str, dict]] = []
        runner = SimpleNamespace(
            execute_task=lambda **kw: calls.append(("execute", kw)),
            resume_task=lambda **kw: calls.append(("resume", kw)),
        )
        bg = BackgroundTasks()
        jobs.dispatch_research_execute(
            bg, runner, case_id="c1", task_id="t1", user_id="u1", charged_sections=["302"]
        )
        jobs.dispatch_research_resume(bg, runner, case_id="c1", task_id="t1", user_id="u1")
        self.assertEqual(len(bg.tasks), 2)
        self.assertEqual(bg.tasks[0].func, runner.execute_task)
        self.assertEqual(bg.tasks[1].func, runner.resume_task)

    def test_custom_dispatcher_and_error_swallowing(self) -> None:
        events: list[tuple[str, dict]] = []
        jobs.set_job_dispatcher(
            on_document_queued=lambda: events.append(("doc", {})),
            on_research_execute=lambda **kw: events.append(("exec", kw)),
            on_research_resume=lambda **kw: events.append(("resume", kw)),
        )
        runner = SimpleNamespace(execute_task=lambda **_: None, resume_task=lambda **_: None)
        bg = BackgroundTasks()

        self.assertTrue(jobs.dispatch_document_ingestion())
        jobs.dispatch_research_execute(bg, runner, case_id="c2", task_id="t2", user_id="u2")
        jobs.dispatch_research_resume(bg, runner, case_id="c2", task_id="t2", user_id="u2")

        self.assertEqual(len(bg.tasks), 0)
        self.assertEqual([e[0] for e in events], ["doc", "exec", "resume"])
        self.assertEqual(events[1][1]["case_id"], "c2")
        self.assertEqual(events[2][1]["task_id"], "t2")

        def boom() -> None:
            raise RuntimeError("modal temporarily unreachable")

        jobs.set_job_dispatcher(on_document_queued=boom)
        self.assertFalse(jobs.dispatch_document_ingestion())


class TestGarageRegion(unittest.TestCase):
    def _load_garage_module(self):
        try:
            return importlib.import_module("backend.storage.garage"), None
        except ModuleNotFoundError:
            fake_boto3 = types.ModuleType("boto3")
            fake_boto3.client = lambda *args, **kwargs: None
            fake_botocore = types.ModuleType("botocore")
            fake_config = types.ModuleType("botocore.config")
            fake_config.Config = lambda **kwargs: kwargs
            fake_exceptions = types.ModuleType("botocore.exceptions")
            fake_exceptions.BotoCoreError = type("BotoCoreError", (Exception,), {})
            fake_exceptions.ClientError = type("ClientError", (Exception,), {})
            ctx = patch.dict(
                sys.modules,
                {
                    "boto3": fake_boto3,
                    "botocore": fake_botocore,
                    "botocore.config": fake_config,
                    "botocore.exceptions": fake_exceptions,
                },
            )
            ctx.start()
            mod = importlib.import_module("backend.storage.garage")
            return mod, ctx

    def test_garage_region_defaults_and_env_override(self) -> None:
        garage, ctx = self._load_garage_module()
        try:
            garage._client.cache_clear()
            with (
                patch.object(garage.boto3, "client") as mock_boto,
                patch.dict(
                    os.environ,
                    {
                        "GARAGE_ACCESS_KEY": "ak",
                        "GARAGE_SECRET_KEY": "sk",
                        "GARAGE_ENDPOINT": "https://s3.example.com",
                        "GARAGE_REGION": "",
                    },
                    clear=False,
                ),
            ):
                store = garage.GarageFileStorage()
                self.assertEqual(store.region, "garage")
                self.assertEqual(mock_boto.call_args.kwargs["region_name"], "garage")

            garage._client.cache_clear()
            with (
                patch.object(garage.boto3, "client") as mock_boto,
                patch.dict(
                    os.environ,
                    {
                        "GARAGE_ACCESS_KEY": "ak",
                        "GARAGE_SECRET_KEY": "sk",
                        "GARAGE_ENDPOINT": "https://acct.r2.cloudflarestorage.com",
                        "GARAGE_REGION": "auto",
                    },
                    clear=False,
                ),
            ):
                store = garage.GarageFileStorage()
                self.assertEqual(store.region, "auto")
                self.assertEqual(mock_boto.call_args.kwargs["region_name"], "auto")
            garage._client.cache_clear()
        finally:
            if ctx is not None:
                sys.modules.pop("backend.storage.garage", None)
                ctx.stop()
