"""Pluggable background job dispatcher for FastAPI routes.

By default (local/Docker deployments), document ingestion is left queued for
`python -m backend.cases.run_worker`, and research jobs run via FastAPI `BackgroundTasks`.
Serverless deployments (e.g. `deploy/modal_app.py`) register Modal `.spawn()` callbacks
via `set_job_dispatcher(...)`.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from fastapi import BackgroundTasks

logger = logging.getLogger("justitia.api.jobs")

_on_document_queued: Callable[[], Any] | None = None
_on_research_execute: Callable[..., Any] | None = None
_on_research_resume: Callable[..., Any] | None = None


def set_job_dispatcher(
    *,
    on_document_queued: Callable[[], Any] | None = None,
    on_research_execute: Callable[..., Any] | None = None,
    on_research_resume: Callable[..., Any] | None = None,
) -> None:
    """Register custom async job triggers (e.g. Modal Function.spawn)."""
    global _on_document_queued, _on_research_execute, _on_research_resume
    _on_document_queued = on_document_queued
    _on_research_execute = on_research_execute
    _on_research_resume = on_research_resume


def reset_job_dispatcher() -> None:
    """Clear any registered dispatcher callbacks, restoring default behavior."""
    set_job_dispatcher(
        on_document_queued=None,
        on_research_execute=None,
        on_research_resume=None,
    )


def dispatch_document_ingestion() -> bool:
    """Notify the registered worker dispatcher that a document is queued.

    Returns True if a custom dispatcher was invoked successfully, False otherwise.
    Never raises so already-committed DB writes cannot fail due to trigger errors.
    """
    if _on_document_queued is None:
        return False
    try:
        _on_document_queued()
        return True
    except Exception as exc:
        logger.warning("document_dispatch_failed err=%s", type(exc).__name__)
        return False


def dispatch_research_execute(
    background_tasks: BackgroundTasks,
    runner: Any,
    *,
    case_id: str,
    task_id: str,
    user_id: str,
    charged_sections: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    run_synthesis: bool = True,
    run_review: bool = True,
) -> None:
    """Run a newly queued research task via the registered dispatcher or BackgroundTasks."""
    kwargs = {
        "case_id": case_id,
        "task_id": task_id,
        "user_id": user_id,
        "charged_sections": charged_sections,
        "filters": filters,
        "run_synthesis": run_synthesis,
        "run_review": run_review,
    }
    if _on_research_execute is not None:
        _on_research_execute(**kwargs)
        return
    background_tasks.add_task(runner.execute_task, **kwargs)


def dispatch_research_resume(
    background_tasks: BackgroundTasks,
    runner: Any,
    *,
    case_id: str,
    task_id: str,
    user_id: str,
    filters: dict[str, Any] | None = None,
    run_synthesis: bool = True,
    run_review: bool = True,
) -> None:
    """Resume a stopped/failed research task via the registered dispatcher or BackgroundTasks."""
    kwargs = {
        "case_id": case_id,
        "task_id": task_id,
        "user_id": user_id,
        "filters": filters,
        "run_synthesis": run_synthesis,
        "run_review": run_review,
    }
    if _on_research_resume is not None:
        _on_research_resume(**kwargs)
        return
    background_tasks.add_task(runner.resume_task, **kwargs)
