"""Modal deployment for Justitia's CPU-only FastAPI backend and spawned background jobs.

All heavy ML runs on separate scale-to-zero T4 GPU Modal apps:
  - `deploy/modal_ocr.py`   -> PaddleOCR-VL 1.6  (MODAL_OCR_URL)
  - `deploy/modal_embed.py` -> BAAI/bge-m3       (MODAL_EMBED_URL)

Deployment order:
  1. Deploy GPU services:
       modal deploy deploy/modal_ocr.py
       modal deploy deploy/modal_embed.py
  2. Create backend secret with your DB, storage, LLM, and Modal endpoint env vars:
       modal secret create justitia-backend-secret \\
         DATABASE_URL=... \\
         DATABASE_ADMIN_URL=... \\
         JUSTITIA_APP_USER=justitia_app \\
         JUSTITIA_APP_PASSWORD=... \\
         JUSTITIA_MASTER_KEY=... \\
         APP_BASE_URL=https://<your-frontend>.vercel.app \\
         AUTH_BYPASS_SENIOR=true \\
         COOKIE_SECURE=true \\
         STORAGE_BACKEND=garage \\
         GARAGE_ENDPOINT=https://<account>.r2.cloudflarestorage.com \\
         GARAGE_REGION=auto \\
         GARAGE_BUCKET=justitia-cases \\
         GARAGE_ACCESS_KEY=... \\
         GARAGE_SECRET_KEY=... \\
         OCR_BACKEND=modal \\
         MODAL_OCR_URL=https://<modal-ocr-endpoint> \\
         MODAL_OCR_AUTH_TOKEN=... \\
         EMBEDDING_BACKEND=modal \\
         MODAL_EMBED_URL=https://<modal-embed-endpoint> \\
         MODAL_EMBED_AUTH_TOKEN=... \\
         LLM_BASE_URL=https://openrouter.ai/api/v1 \\
         LLM_MODEL=google/gemini-2.5-flash \\
         LLM_API_KEY=...
  3. Deploy this backend app:
       modal deploy deploy/modal_app.py
  4. Apply database migrations once (and after schema updates):
       modal run deploy/modal_app.py::migrate_db
  5. Set `API_URL` in Vercel (without a trailing slash) to the deployed `fastapi_app` URL
     and redeploy the frontend.

Cost note: All functions here are CPU-only and scale to zero (no `min_containers`,
no infinite polling loop).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_PATH = REPO_ROOT / "backend" / "requirements.txt"
BACKEND_DIR = REPO_ROOT / "backend"

SECRET_NAME = os.environ.get("MODAL_BACKEND_SECRET_NAME", "justitia-backend-secret").strip()
_SECRETS = [modal.Secret.from_name(SECRET_NAME)] if SECRET_NAME else []

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_requirements(str(REQUIREMENTS_PATH))
    .workdir("/srv")
    .env(
        {
            "PYTHONPATH": "/srv",
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    .add_local_dir(
        str(BACKEND_DIR),
        remote_path="/srv/backend",
        ignore=["**/__pycache__", "**/*.pyc", "**/.pytest_cache"],
    )
)

app = modal.App("justitia-backend")


@app.function(
    image=image,
    secrets=_SECRETS,
    cpu=1.0,
    memory=1536,
    timeout=900,
    max_containers=4,
)
def process_queued_documents() -> dict[str, int]:
    """Drain queued document ingestion jobs and pending storage deletions, then exit."""
    from backend.api.config import get_settings
    from backend.cases.repository import CaseRepository
    from backend.cases.worker import IngestionWorker
    from backend.db.connection import close_pool

    get_settings()
    processed = 0
    try:
        worker = IngestionWorker()
        while worker.run_once():
            processed += 1
        CaseRepository().finish_planned_deletions()
        return {"processed": processed}
    finally:
        close_pool()


@app.function(
    image=image,
    secrets=_SECRETS,
    cpu=0.5,
    memory=1024,
    timeout=900,
    max_containers=4,
)
def execute_research_job(
    case_id: str,
    task_id: str,
    user_id: str,
    charged_sections: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    run_synthesis: bool = True,
    run_review: bool = True,
) -> None:
    """Run a research -> dual-side synthesis -> critical review task off the request path."""
    from backend.api.routes.research import ResearchPipelineRunner
    from backend.db.connection import close_pool

    try:
        ResearchPipelineRunner().execute_task(
            case_id=case_id,
            task_id=task_id,
            user_id=user_id,
            charged_sections=charged_sections,
            filters=filters,
            run_synthesis=run_synthesis,
            run_review=run_review,
        )
    finally:
        close_pool()


@app.function(
    image=image,
    secrets=_SECRETS,
    cpu=0.5,
    memory=1024,
    timeout=900,
    max_containers=4,
)
def resume_research_job(
    case_id: str,
    task_id: str,
    user_id: str,
    filters: dict[str, Any] | None = None,
    run_synthesis: bool = True,
    run_review: bool = True,
) -> None:
    """Resume a stopped or failed research task from its last checkpoint."""
    from backend.api.routes.research import ResearchPipelineRunner
    from backend.db.connection import close_pool

    try:
        ResearchPipelineRunner().resume_task(
            case_id=case_id,
            task_id=task_id,
            user_id=user_id,
            filters=filters,
            run_synthesis=run_synthesis,
            run_review=run_review,
        )
    finally:
        close_pool()


@app.function(
    image=image,
    secrets=_SECRETS,
    cpu=0.5,
    memory=1024,
    scaledown_window=120,
    timeout=300,
)
@modal.concurrent(max_inputs=50)
@modal.asgi_app()
def fastapi_app():
    """Serve Justitia's FastAPI backend with Modal `.spawn()` job dispatch."""
    from backend.api.app import create_app
    from backend.api.jobs import set_job_dispatcher

    set_job_dispatcher(
        on_document_queued=lambda: process_queued_documents.spawn(),
        on_research_execute=lambda **kw: execute_research_job.spawn(**kw),
        on_research_resume=lambda **kw: resume_research_job.spawn(**kw),
    )
    return create_app()


@app.function(
    image=image,
    secrets=_SECRETS,
    cpu=0.5,
    memory=512,
    timeout=300,
)
def migrate_db(include_deferred: bool = False) -> dict[str, Any]:
    """Run idempotent PostgreSQL migrations against DATABASE_ADMIN_URL."""
    from backend.db.migrate import run_migrations

    return run_migrations(include_deferred=include_deferred)
