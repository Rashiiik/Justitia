"""Append-only audit entries: ids and results only, never case text (NFR-05)."""

from __future__ import annotations

from fastapi import Request


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def audit(
    cur,
    request: Request,
    action: str,
    *,
    actor_id: str | None,
    target_type: str | None = None,
    target_id: str | None = None,
    case_id: str | None = None,
    result: str = "ok",
) -> None:
    cur.execute(
        """
        INSERT INTO audit_log (actor_id, action, target_type, target_id, case_id, ip, result)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (actor_id, action, target_type, target_id, case_id, client_ip(request), result),
    )
