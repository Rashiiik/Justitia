"""Sessions and the dependencies every route uses to say who may call it."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Request, Response
from psycopg.rows import dict_row

from backend.api.audit import client_ip
from backend.api.config import get_settings
from backend.api.errors import ApiError
from backend.api.security import csrf_token, hash_token, new_token
from backend.db.connection import db_session

SESSION_COOKIE = "justitia_session"
CSRF_COOKIE = "justitia_csrf"
IDLE_MINUTES = 30
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str
    name: str
    role: str
    must_reenroll_2fa: bool
    session_id: str


def start_session(cur, request: Request, user_id: str, session_version: int) -> str:
    token = new_token()
    cur.execute(
        """
        INSERT INTO sessions (user_id, token_hash, session_version, user_agent, ip, expires_at)
        VALUES (%s, %s, %s, %s, %s, now() + make_interval(mins => %s))
        """,
        (
            user_id,
            hash_token(token),
            session_version,
            (request.headers.get("user-agent") or "")[:300],
            client_ip(request),
            IDLE_MINUTES,
        ),
    )
    return token


def set_session_cookies(response: Response, token: str) -> None:
    secure = get_settings().cookie_secure
    response.set_cookie(
        SESSION_COOKIE, token, httponly=True, secure=secure, samesite="strict", path="/"
    )
    # Readable by the page, which sends it back as a header. Another site cannot read it.
    response.set_cookie(
        CSRF_COOKIE, csrf_token(token), httponly=False, secure=secure, samesite="strict", path="/"
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def _load_bypass_senior() -> CurrentUser:
    settings = get_settings()
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        row = None
        if settings.auth_bypass_email:
            cur.execute(
                "SELECT id, email, name, role, must_reenroll_2fa "
                "FROM users WHERE email = %s AND role = 'senior' AND status = 'active'",
                (settings.auth_bypass_email,),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute("SELECT role, status FROM users WHERE email = %s", (settings.auth_bypass_email,))
                if cur.fetchone() is not None:
                    raise ApiError(
                        503,
                        "no_senior_profile",
                        f"Configured AUTH_BYPASS_EMAIL ({settings.auth_bypass_email}) is not an active Senior advocate.",
                    )
                cur.execute(
                    """
                    INSERT INTO users (email, name, role, password_hash, totp_secret_enc)
                    VALUES (%s, %s, 'senior', '', %s)
                    ON CONFLICT (email) DO NOTHING
                    RETURNING id, email, name, role, must_reenroll_2fa
                    """,
                    (settings.auth_bypass_email, "Senior Advocate", b""),
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute(
                        "SELECT id, email, name, role, must_reenroll_2fa "
                        "FROM users WHERE email = %s AND role = 'senior' AND status = 'active'",
                        (settings.auth_bypass_email,),
                    )
                    row = cur.fetchone()
        else:
            cur.execute(
                "SELECT id, email, name, role, must_reenroll_2fa "
                "FROM users WHERE role = 'senior' AND status = 'active' "
                "ORDER BY created_at ASC, id ASC"
            )
            seniors = cur.fetchall()
            if len(seniors) == 1:
                row = seniors[0]
            elif len(seniors) > 1:
                best_row = seniors[0]
                best_count = -1
                for candidate in seniors:
                    cur.execute("SELECT set_config('app.user_id', %s, true)", (candidate["id"],))
                    cur.execute("SELECT count(*) AS n FROM cases")
                    count = cur.fetchone()["n"]
                    if count > best_count:
                        best_count = count
                        best_row = candidate
                row = best_row
            else:
                cur.execute(
                    """
                    INSERT INTO users (email, name, role, password_hash, totp_secret_enc)
                    VALUES (%s, %s, 'senior', '', %s)
                    ON CONFLICT (email) DO NOTHING
                    RETURNING id, email, name, role, must_reenroll_2fa
                    """,
                    ("senior@justitia.local", "Senior Advocate", b""),
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute(
                        "SELECT id, email, name, role, must_reenroll_2fa "
                        "FROM users WHERE role = 'senior' AND status = 'active' "
                        "ORDER BY created_at ASC, id ASC LIMIT 1"
                    )
                    row = cur.fetchone()
        if row is None:
            raise ApiError(503, "no_senior_profile", "No active Senior advocate account is available.")
    return CurrentUser(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        role=row["role"],
        must_reenroll_2fa=False,
        session_id="bypass",
    )


def _load(request: Request, *, extend: bool) -> CurrentUser:
    if get_settings().auth_bypass_senior:
        return _load_bypass_senior()
    token = request.cookies.get(SESSION_COOKIE)
    signed_out = ApiError(401, "signed_out", "Sign in to continue.")
    if not token:
        raise signed_out
    if request.method not in _SAFE_METHODS and not hmac.compare_digest(
        request.headers.get("x-csrf-token", "").encode(), csrf_token(token).encode()
    ):
        raise ApiError(403, "csrf", "This request did not come from Justitia. Reload the page.")
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT s.id AS session_id, s.expires_at < now() + make_interval(mins => %s) AS stale,
                   u.id, u.email, u.name, u.role, u.must_reenroll_2fa
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = %s AND s.revoked_at IS NULL AND s.expires_at > now()
              AND s.session_version = u.session_version AND u.status = 'active'
            """,
            (IDLE_MINUTES - 1, hash_token(token)),
        )
        row = cur.fetchone()
        if row is None:
            raise signed_out
        # Written at most once a minute, not on every request.
        if row.pop("stale") and extend:
            cur.execute(
                "UPDATE sessions SET expires_at = now() + make_interval(mins => %s) WHERE id = %s",
                (IDLE_MINUTES, row["session_id"]),
            )
    return CurrentUser(**row)


def session_user(request: Request) -> CurrentUser:
    """Any live session, including one limited to setting up 2FA again."""
    return _load(request, extend=True)


def _require_enrolled(user: CurrentUser) -> CurrentUser:
    if user.must_reenroll_2fa:
        raise ApiError(403, "reenroll_2fa", "Set up your authenticator again to continue.")
    return user


def current_user(user: CurrentUser = Depends(session_user)) -> CurrentUser:
    return _require_enrolled(user)


def polling_user(request: Request) -> CurrentUser:
    """For background polling: must not keep an idle session alive."""
    return _require_enrolled(_load(request, extend=False))


def require_role(*roles: str) -> Callable[..., CurrentUser]:
    def dependency(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise ApiError(403, "forbidden", "Your role does not allow this.")
        return user

    return dependency


require_admin = require_role("admin")
