"""Account rules shared by the sign-in, link and admin routes."""

from __future__ import annotations

from fastapi import Request

from backend.api import security
from backend.api.audit import audit
from backend.api.errors import ApiError
from backend.api.mail import send_link
from backend.db.connection import db_session

MAX_FAILURES = 5
LOCK_MINUTES = 15

LOCKED = ApiError(
    423,
    "locked",
    f"This account is locked for {LOCK_MINUTES} minutes after {MAX_FAILURES} failed attempts. "
    "Your administrator can unlock it sooner.",
)
WRONG_CODE = ApiError(
    422, "wrong_code", "That code is not right or was already used. Wait for the next one.", "code"
)


def lock_user(cur, column: str, value: str) -> dict | None:
    """Fetch one user and hold the row, so parallel guesses are counted one at a time."""
    assert column in ("id", "email")
    cur.execute(
        f"SELECT *, COALESCE(locked_until > now(), FALSE) AS is_locked "
        f"FROM users WHERE {column} = %s FOR UPDATE",
        (value,),
    )
    return cur.fetchone()


def record_failure(cur, request: Request, user: dict, action: str) -> bool:
    """Count one wrong password or code. Returns True when this one locked the account."""
    locks = user["failed_logins"] + 1 >= MAX_FAILURES
    cur.execute(
        """
        UPDATE users
        SET failed_logins = CASE WHEN %(locks)s THEN 0 ELSE failed_logins + 1 END,
            locked_until = CASE WHEN %(locks)s THEN now() + make_interval(mins => %(mins)s)
                                ELSE locked_until END
        WHERE id = %(id)s
        """,
        {"locks": locks, "mins": LOCK_MINUTES, "id": user["id"]},
    )
    audit(
        cur, request, action, actor_id=user["id"], target_type="user", target_id=user["id"],
        result="locked" if locks else "failed",
    )
    return locks


def accept_code(cur, user: dict, code: str) -> bool:
    """Check an authenticator code and burn its time step."""
    secret = security.decrypt_totp_secret(user["totp_secret_enc"], user["id"])
    step = security.match_totp(secret, code, user["totp_last_step"])
    if step is None:
        return False
    cur.execute("UPDATE users SET totp_last_step = %s WHERE id = %s", (step, user["id"]))
    return True


def check_setup(purpose: str, subject: str, setup_token: str, code: str) -> tuple[dict, int]:
    """Prove a new authenticator. Returns its sealed secrets and the time step used."""
    setup = security.open_setup_token(purpose, subject, setup_token)
    if setup is None:
        raise ApiError(409, "setup_expired", "This setup page has expired. Reload it to start again.")
    step = security.match_totp(setup["secret"], code, 0)
    if step is None:
        raise WRONG_CODE
    return setup, step


# --- Single-use links -------------------------------------------------------------


def issue_link(
    cur,
    *,
    purpose: str,
    email: str,
    role: str,
    expiry_hours: int,
    invited_by: str | None,
    user_id: str | None = None,
    case_ids: list[str] | None = None,
) -> tuple[str, str]:
    """Replace any pending link of this kind for this address. Returns (id, raw token)."""
    cur.execute(
        "UPDATE invitations SET status = CASE WHEN expires_at <= now() THEN 'expired' ELSE 'revoked' END "
        "WHERE email = %s AND purpose = %s AND status = 'pending'",
        (email, purpose),
    )
    token = security.new_token()
    cur.execute(
        """
        INSERT INTO invitations (purpose, email, role, user_id, token_hash, case_ids,
                                 expiry_hours, expires_at, invited_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, now() + make_interval(hours => %s), %s)
        RETURNING id
        """,
        (purpose, email, role, user_id, security.hash_token(token), case_ids or [],
         expiry_hours, expiry_hours, invited_by),
    )
    return cur.fetchone()["id"], token


def deliver_link(invitation_id: str, purpose: str, email: str, token: str, expiry_hours: int) -> str | None:
    """Email a committed link and record the outcome, outside any open transaction."""
    error = send_link(purpose, email, token, expiry_hours)
    with db_session() as conn:
        conn.execute(
            "UPDATE invitations SET emailed_at = CASE WHEN %s::text IS NULL THEN now() END, "
            "email_error = %s WHERE id = %s",
            (error, error, invitation_id),
        )
    return error


_LINK_PROBLEM = {
    "accepted": ApiError(410, "link_used", "This link has already been used."),
    "revoked": ApiError(410, "link_revoked", "This link was replaced or withdrawn. Look for a newer email or ask your administrator."),
    "expired": ApiError(410, "link_expired", "This link has expired. Ask your administrator for a new one."),
}


def open_link(cur, purpose: str, token: str, *, for_update: bool = False) -> dict:
    """Find a usable link by its raw token, or say why it cannot be used (FR-06)."""
    cur.execute(
        "SELECT *, expires_at <= now() AS is_expired FROM invitations "
        "WHERE token_hash = %s AND purpose = %s" + (" FOR UPDATE" if for_update else ""),
        (security.hash_token(token), purpose),
    )
    link = cur.fetchone()
    if link is None:
        raise ApiError(404, "link_unknown", "This link is not valid. Check that you copied all of it.")
    status = "expired" if link["status"] == "pending" and link["is_expired"] else link["status"]
    if status != "pending":
        raise _LINK_PROBLEM[status]
    return link
