"""The signed-in user's own account."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from psycopg.rows import dict_row
from pydantic import BaseModel

from backend.api import accounts, security
from backend.api.audit import audit
from backend.api.config import get_settings
from backend.api.errors import ApiError
from backend.api.fields import Code, NewPassword, Password
from backend.api.routes.auth import TwoFactorProof
from backend.api.session import (
    CurrentUser,
    current_user,
    session_user,
    set_session_cookies,
    start_session,
)
from backend.db.connection import db_session

router = APIRouter()


class ChangePassword(BaseModel):
    current_password: Password
    new_password: NewPassword
    code: Code


@router.get("/me")
def me(user: CurrentUser = Depends(session_user)) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "must_reenroll_2fa": user.must_reenroll_2fa,
        "auth_bypass": get_settings().auth_bypass_senior,
    }


def _replace_sessions(cur, request: Request, user_id: str) -> str:
    """End every session of this user and start a new one for this browser."""
    cur.execute(
        "UPDATE users SET session_version = session_version + 1 WHERE id = %s RETURNING session_version",
        (user_id,),
    )
    return start_session(cur, request, user_id, cur.fetchone()["session_version"])


@router.post("/me/password", status_code=204)
def change_password(
    request: Request, response: Response, body: ChangePassword, user: CurrentUser = Depends(current_user)
) -> None:
    failure: ApiError | None = None
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        row = accounts.lock_user(cur, "id", user.id)
        # Failures here count toward the same lock: a stolen session must not become a
        # way to guess the password.
        if row["is_locked"]:
            failure = accounts.LOCKED
        elif not security.verify_secret(row["password_hash"], body.current_password):
            locked = accounts.record_failure(cur, request, row, "account.change_password")
            failure = accounts.LOCKED if locked else ApiError(
                422, "wrong_password", "Your current password is not right.", "current_password"
            )
        elif not accounts.accept_code(cur, row, body.code):
            locked = accounts.record_failure(cur, request, row, "account.change_password")
            failure = accounts.LOCKED if locked else accounts.WRONG_CODE
        else:
            cur.execute(
                "UPDATE users SET password_hash = %s, password_changed_at = now(), failed_logins = 0 WHERE id = %s",
                (security.hash_secret(body.new_password), user.id),
            )
            token = _replace_sessions(cur, request, user.id)
            audit(cur, request, "account.change_password", actor_id=user.id, target_type="user", target_id=user.id)
    if failure is not None:
        raise failure
    set_session_cookies(response, token)


def _flagged_user(user: CurrentUser = Depends(session_user)) -> CurrentUser:
    if not user.must_reenroll_2fa:
        raise ApiError(403, "forbidden", "Your authenticator is already set up.")
    return user


@router.post("/me/2fa/setup")
def setup_two_factor(user: CurrentUser = Depends(_flagged_user)) -> dict:
    return security.new_two_factor("reenroll", user.id, user.email)


@router.post("/me/2fa/confirm", status_code=204)
def confirm_two_factor(
    request: Request, response: Response, body: TwoFactorProof, user: CurrentUser = Depends(_flagged_user)
) -> None:
    setup, step = accounts.check_setup("reenroll", user.id, body.setup_token, body.code)
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE users
            SET totp_secret_enc = %s, totp_last_step = %s, recovery_key_hash = %s, must_reenroll_2fa = FALSE
            WHERE id = %s
            """,
            (security.encrypt_totp_secret(setup["secret"], user.id), step,
             security.hash_secret(setup["recovery_key"]), user.id),
        )
        token = _replace_sessions(cur, request, user.id)
        audit(cur, request, "account.reenroll_2fa", actor_id=user.id, target_type="user", target_id=user.id)
    set_session_cookies(response, token)
