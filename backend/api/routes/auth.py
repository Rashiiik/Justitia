"""Sign-in, sign-out, and the public invitation and login-reset links."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, model_validator
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.api import accounts, security
from backend.api.audit import audit
from backend.api.config import get_settings
from backend.api.errors import ApiError
from backend.api.fields import Code, Email, Name, NewPassword, Password, RecoverySaved
from backend.api.session import (
    CurrentUser,
    clear_session_cookies,
    session_user,
    set_session_cookies,
    start_session,
)
from backend.db.connection import db_session

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)
PREAUTH_COOKIE = "justitia_preauth"
_PREAUTH_PATH = "/api/auth"

# The same answer for an unknown email, a wrong password and a locked account, so the
# sign-in form never reveals who has an account.
WRONG_LOGIN = ApiError(
    401,
    "wrong_login",
    "Email or password is not right. Five failed attempts lock an account for 15 minutes; "
    "your administrator can unlock it sooner.",
)
PREAUTH_EXPIRED = ApiError(401, "preauth_expired", "That took too long. Enter your password again.")


def _auth_limit() -> str:
    return get_settings().auth_rate_limit


class Login(BaseModel):
    email: Email
    password: Password


class SecondFactor(BaseModel):
    code: Code | None = None
    recovery_key: Annotated[str, Field(max_length=100)] | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> SecondFactor:
        if (self.code is None) == (self.recovery_key is None):
            raise ValueError("Enter either a code or your recovery key.")
        return self


class TwoFactorProof(BaseModel):
    code: Code
    setup_token: str
    recovery_saved: RecoverySaved


class AcceptInvite(TwoFactorProof):
    name: Name
    password: NewPassword


class CompleteReset(TwoFactorProof):
    password: NewPassword


@router.post("/auth/login")
@limiter.limit(_auth_limit)
def login(request: Request, response: Response, body: Login) -> dict:
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        user = accounts.lock_user(cur, "email", body.email)
        usable = user is not None and user["status"] == "active" and not user["is_locked"]
        ok = security.verify_secret(user["password_hash"] if usable else None, body.password)
        if not ok:
            if usable:
                accounts.record_failure(cur, request, user, "auth.password")
            else:
                known = user["id"] if user else None
                audit(cur, request, "auth.password", actor_id=known, target_type="user",
                      target_id=known, result="refused")
    if not ok:
        raise WRONG_LOGIN
    token = security.seal("preauth", {"user": user["id"], "version": user["session_version"]})
    response.set_cookie(
        PREAUTH_COOKIE, token, max_age=security.PREAUTH_TTL, httponly=True,
        secure=get_settings().cookie_secure, samesite="strict", path=_PREAUTH_PATH,
    )
    return {"next": "2fa"}


@router.post("/auth/2fa")
@limiter.limit(_auth_limit)
def second_factor(request: Request, response: Response, body: SecondFactor) -> dict:
    pre = security.unseal(
        "preauth", request.cookies.get(PREAUTH_COOKIE, ""), security.PREAUTH_TTL
    )
    if pre is None:
        raise PREAUTH_EXPIRED
    failure: ApiError | None = None
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        user = accounts.lock_user(cur, "id", pre["user"])
        if user is None or user["status"] != "active" or user["session_version"] != pre["version"]:
            failure = PREAUTH_EXPIRED
        elif user["is_locked"]:
            failure = accounts.LOCKED
        elif body.code is not None:
            if not accounts.accept_code(cur, user, body.code):
                locked = accounts.record_failure(cur, request, user, "auth.code")
                failure = accounts.LOCKED if locked else accounts.WRONG_CODE
        elif not security.verify_secret(
            user["recovery_key_hash"], security.normalize_recovery_key(body.recovery_key)
        ):
            locked = accounts.record_failure(cur, request, user, "auth.recovery_key")
            failure = accounts.LOCKED if locked else ApiError(
                422, "wrong_recovery_key", "That recovery key is not right or was already used.",
                "recovery_key",
            )
        if failure is None:
            recovered = body.recovery_key is not None
            cur.execute(
                """
                UPDATE users
                SET failed_logins = 0, locked_until = NULL,
                    recovery_key_hash = CASE WHEN %(rec)s THEN NULL ELSE recovery_key_hash END,
                    must_reenroll_2fa = must_reenroll_2fa OR %(rec)s
                WHERE id = %(id)s
                """,
                {"rec": recovered, "id": user["id"]},
            )
            token = start_session(cur, request, user["id"], user["session_version"])
            audit(cur, request, "auth.sign_in_recovery" if recovered else "auth.sign_in",
                  actor_id=user["id"], target_type="user", target_id=user["id"])
    if failure is not None:
        raise failure
    response.delete_cookie(PREAUTH_COOKIE, path=_PREAUTH_PATH)
    set_session_cookies(response, token)
    return {"next": "setup-2fa" if recovered or user["must_reenroll_2fa"] else "dashboard"}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, user: CurrentUser = Depends(session_user)) -> None:
    with db_session() as conn, conn.cursor() as cur:
        cur.execute("UPDATE sessions SET revoked_at = now() WHERE id = %s", (user.session_id,))
        audit(cur, request, "auth.sign_out", actor_id=user.id)
    clear_session_cookies(response)


@router.post("/auth/logout-all", status_code=204)
def logout_all(request: Request, response: Response, user: CurrentUser = Depends(session_user)) -> None:
    with db_session() as conn, conn.cursor() as cur:
        cur.execute("UPDATE users SET session_version = session_version + 1 WHERE id = %s", (user.id,))
        audit(cur, request, "auth.sign_out_all", actor_id=user.id)
    clear_session_cookies(response)


# --- Invitation links -------------------------------------------------------------


@router.get("/invites/{token}")
@limiter.limit(_auth_limit)
def view_invite(request: Request, token: str) -> dict:
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        link = accounts.open_link(cur, "invite", token)
    return {
        "email": link["email"],
        "role": link["role"],
        "expires_at": link["expires_at"],
        "two_factor": security.new_two_factor("invite", link["id"], link["email"]),
    }


@router.post("/invites/{token}/accept", status_code=201)
@limiter.limit(_auth_limit)
def accept_invite(request: Request, token: str, body: AcceptInvite) -> dict:
    password_hash = security.hash_secret(body.password)
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        link = accounts.open_link(cur, "invite", token, for_update=True)
        setup, step = accounts.check_setup("invite", link["id"], body.setup_token, body.code)
        cur.execute("SELECT gen_random_uuid()::text AS id")
        user_id = cur.fetchone()["id"]
        try:
            cur.execute(
                """
                INSERT INTO users (id, email, name, role, password_hash, totp_secret_enc,
                                   totp_last_step, recovery_key_hash)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, link["email"], body.name, link["role"], password_hash,
                 security.encrypt_totp_secret(setup["secret"], user_id), step,
                 security.hash_secret(setup["recovery_key"])),
            )
        except UniqueViolation:
            raise ApiError(409, "account_exists", "This email already has an account. Sign in instead.")
        cur.execute(
            "UPDATE invitations SET status = 'accepted', user_id = %s WHERE id = %s", (user_id, link["id"])
        )
        cur.execute("SELECT apply_invitation_cases(%s)", (link["id"],))
        audit(cur, request, "invite.accept", actor_id=user_id, target_type="invitation", target_id=link["id"])
    return {"email": link["email"]}


# --- Login-reset links ------------------------------------------------------------


@router.get("/reset/{token}")
@limiter.limit(_auth_limit)
def view_reset(request: Request, token: str) -> dict:
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        link = accounts.open_link(cur, "login_reset", token)
    return {
        "email": link["email"],
        "expires_at": link["expires_at"],
        "two_factor": security.new_two_factor("reset", link["id"], link["email"]),
    }


@router.post("/reset/{token}/complete")
@limiter.limit(_auth_limit)
def complete_reset(request: Request, token: str, body: CompleteReset) -> dict:
    password_hash = security.hash_secret(body.password)
    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        link = accounts.open_link(cur, "login_reset", token, for_update=True)
        setup, step = accounts.check_setup("reset", link["id"], body.setup_token, body.code)
        user_id = link["user_id"]
        cur.execute(
            """
            UPDATE users
            SET password_hash = %s, password_changed_at = now(), totp_secret_enc = %s,
                totp_last_step = %s, recovery_key_hash = %s, must_reenroll_2fa = FALSE,
                failed_logins = 0, locked_until = NULL, session_version = session_version + 1
            WHERE id = %s AND status = 'active'
            """,
            (password_hash, security.encrypt_totp_secret(setup["secret"], user_id), step,
             security.hash_secret(setup["recovery_key"]), user_id),
        )
        if cur.rowcount == 0:
            raise ApiError(403, "deactivated", "This account is deactivated. Ask your administrator.")
        cur.execute("UPDATE invitations SET status = 'accepted' WHERE id = %s", (link["id"],))
        audit(cur, request, "reset.complete", actor_id=user_id, target_type="user", target_id=user_id)
    return {"email": link["email"]}
