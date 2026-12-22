"""People who can sign in, for the API tests."""

from __future__ import annotations

import itertools
import time

import pyotp
from fastapi.testclient import TestClient

from backend.api import security
from backend.api.app import app

PASSWORD = "correct horse battery"
RECOVERY_KEY = "ABCD-EFGH-JKLM-NPQR-STUV-WXYZ"
# Argon2 is slow on purpose, so everyone shares one hash of the same password.
PASSWORD_HASH = security.hash_secret(PASSWORD)
RECOVERY_KEY_HASH = security.hash_secret(RECOVERY_KEY)
_ids = itertools.count(1)


class Browser(TestClient):
    """A client with its own cookies that sends the CSRF header as the web app does."""

    def __init__(self) -> None:
        super().__init__(app, base_url="https://testserver")

    def request(self, method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        if "justitia_csrf" in self.cookies:
            headers.setdefault("x-csrf-token", self.cookies["justitia_csrf"])
        return super().request(method, url, headers=headers, **kwargs)


class Person:
    def __init__(self, db, role: str, name: str | None = None) -> None:
        self.db = db
        self.role = role
        self.name = name or f"{role.title()} {next(_ids)}"
        self.email = self.name.lower().replace(" ", ".") + "@firm.example"
        self.password = PASSWORD
        self.secret = pyotp.random_base32()
        self.recovery_key = RECOVERY_KEY
        self.id = db.execute("SELECT gen_random_uuid()::text AS id").fetchone()["id"]
        db.execute(
            "INSERT INTO users (id, email, name, role, password_hash, totp_secret_enc, recovery_key_hash) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (self.id, self.email, self.name, role, PASSWORD_HASH,
             security.encrypt_totp_secret(self.secret, self.id), RECOVERY_KEY_HASH),
        )
        self.browser = Browser()

    def code(self) -> str:
        """A code that works now, even if this person just used one."""
        self.db.execute("UPDATE users SET totp_last_step = 0 WHERE id = %s", (self.id,))
        return code_for(self.secret)

    def enter_password(self, browser: Browser | None = None, password: str | None = None):
        return (browser or self.browser).post(
            "/api/auth/login", json={"email": self.email, "password": password or self.password}
        )

    def sign_in(self, browser: Browser | None = None) -> Browser:
        browser = browser or self.browser
        assert self.enter_password(browser).status_code == 200
        response = browser.post("/api/auth/2fa", json={"code": self.code()})
        assert response.status_code == 200, response.text
        return browser

    def row(self) -> dict:
        return self.db.execute("SELECT * FROM users WHERE id = %s", (self.id,)).fetchone()


def code_for(secret: str) -> str:
    return pyotp.TOTP(secret).at(int(time.time()))


def wrong_code_for(secret: str) -> str:
    """Six digits that match none of the three accepted windows."""
    now = int(time.time())
    valid = {pyotp.TOTP(secret).at(now + shift) for shift in (-60, -30, 0, 30, 60)}
    return next(c for c in ("000000", "111111", "222222", "333333", "444444", "555555") if c not in valid)
