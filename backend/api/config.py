"""API settings, read from the environment once at start-up."""

from __future__ import annotations

import base64
import binascii
import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    master_key: bytes
    app_base_url: str
    cookie_secure: bool
    auth_rate_limit: str
    auth_bypass_senior: bool
    auth_bypass_email: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_security: str
    mail_from: str


def _master_key() -> bytes:
    raw = os.getenv("JUSTITIA_MASTER_KEY", "")
    try:
        key = base64.b64decode(raw, validate=True)
    except binascii.Error:
        key = b""
    if len(key) != 32:
        raise RuntimeError(
            "JUSTITIA_MASTER_KEY must be 32 random bytes in base64. "
            "Create one with: openssl rand -base64 32"
        )
    return key


@lru_cache
def get_settings() -> Settings:
    security = os.getenv("SMTP_SECURITY", "starttls")
    if security not in ("none", "starttls", "tls"):
        raise RuntimeError("SMTP_SECURITY must be none, starttls or tls.")
    return Settings(
        master_key=_master_key(),
        app_base_url=os.getenv("APP_BASE_URL", "https://localhost").rstrip("/"),
        cookie_secure=os.getenv("COOKIE_SECURE", "true").lower() != "false",
        auth_rate_limit=os.getenv("AUTH_RATE_LIMIT", "20/minute"),
        auth_bypass_senior=os.getenv("AUTH_BYPASS_SENIOR", "true").lower() != "false",
        auth_bypass_email=os.getenv("AUTH_BYPASS_EMAIL", "").strip().lower(),
        smtp_host=os.getenv("SMTP_HOST", "127.0.0.1"),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_user=os.getenv("SMTP_USER", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_security=security,
        mail_from=os.getenv("MAIL_FROM", "Justitia <justitia@localhost>"),
    )
