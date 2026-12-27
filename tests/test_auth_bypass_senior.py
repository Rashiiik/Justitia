"""Unit tests for AUTH_BYPASS_SENIOR review-mode bypass (no live Postgres required)."""

from __future__ import annotations

import base64
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from backend.api import session
from backend.api.config import get_settings
from backend.api.errors import ApiError
from backend.api.routes.me import me

_TEST_KEY = base64.b64encode(b"k" * 32).decode()


class _FakeCursor:
    def __init__(self, handler):
        self._handler = handler
        self._last = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self._last = self._handler(sql, params)

    def fetchone(self):
        return self._last

    def fetchall(self):
        return self._last if isinstance(self._last, list) else ([] if self._last is None else [self._last])


class _FakeConn:
    def __init__(self, handler):
        self._handler = handler

    def cursor(self, row_factory=None):
        return _FakeCursor(self._handler)


def _mock_db(monkeypatch, handler):
    @contextmanager
    def fake_db_session(case_id=None, user_id=None):
        yield _FakeConn(handler)

    monkeypatch.setattr(session, "db_session", fake_db_session)


def _make_request(method: str = "POST", cookies: dict | None = None, headers: dict | None = None):
    return SimpleNamespace(method=method, cookies=cookies or {}, headers=headers or {})


@pytest.fixture(autouse=True)
def _reset_settings(monkeypatch):
    monkeypatch.setenv("JUSTITIA_MASTER_KEY", _TEST_KEY)
    monkeypatch.delenv("AUTH_BYPASS_SENIOR", raising=False)
    monkeypatch.delenv("AUTH_BYPASS_EMAIL", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _senior_row(uid: str, email: str, name: str = "Senior", must_reenroll: bool = True):
    return {
        "id": uid,
        "email": email,
        "name": name,
        "role": "senior",
        "must_reenroll_2fa": must_reenroll,
    }


def test_settings_default_and_override(monkeypatch):
    assert get_settings().auth_bypass_senior is True
    assert get_settings().auth_bypass_email == ""

    monkeypatch.setenv("AUTH_BYPASS_SENIOR", "false")
    monkeypatch.setenv("AUTH_BYPASS_EMAIL", "  Lead@Firm.Example ")
    get_settings.cache_clear()
    assert get_settings().auth_bypass_senior is False
    assert get_settings().auth_bypass_email == "lead@firm.example"


def test_bypass_single_active_senior_skips_cookies_and_csrf(monkeypatch):
    senior = _senior_row("u1", "anisul@firm.example", "Anisul Haque")

    def handler(sql, params):
        if "FROM users WHERE role = 'senior'" in sql:
            return [senior]
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    user = session._load(_make_request(method="POST"), extend=True)
    assert user == session.CurrentUser(
        id="u1",
        email="anisul@firm.example",
        name="Anisul Haque",
        role="senior",
        must_reenroll_2fa=False,
        session_id="bypass",
    )


def test_bypass_multiple_seniors_picks_most_cases(monkeypatch):
    s1 = _senior_row("u1", "one@firm.example", "First Senior")
    s2 = _senior_row("u2", "two@firm.example", "Second Senior")
    state = {"uid": None}

    def handler(sql, params):
        if "FROM users WHERE role = 'senior'" in sql:
            return [s1, s2]
        if "set_config('app.user_id'" in sql:
            state["uid"] = params[0]
            return None
        if "SELECT count(*) AS n FROM cases" in sql:
            return {"n": 5 if state["uid"] == "u2" else 2}
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    user = session._load(_make_request(method="GET"), extend=False)
    assert user.id == "u2"
    assert user.email == "two@firm.example"


def test_bypass_email_selects_configured_senior(monkeypatch):
    monkeypatch.setenv("AUTH_BYPASS_EMAIL", "Pinned@Firm.Example")
    get_settings.cache_clear()
    pinned = _senior_row("u9", "pinned@firm.example", "Pinned Senior")

    def handler(sql, params):
        if "WHERE email = %s AND role = 'senior' AND status = 'active'" in sql:
            assert params == ("pinned@firm.example",)
            return pinned
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    user = session._load(_make_request(), extend=True)
    assert user.id == "u9"
    assert user.email == "pinned@firm.example"


def test_bypass_email_wrong_role_or_deactivated_raises_503(monkeypatch):
    monkeypatch.setenv("AUTH_BYPASS_EMAIL", "junior@firm.example")
    get_settings.cache_clear()

    def handler(sql, params):
        if "WHERE email = %s AND role = 'senior' AND status = 'active'" in sql:
            return None
        if "SELECT role, status FROM users WHERE email = %s" in sql:
            return {"role": "junior", "status": "active"}
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    with pytest.raises(ApiError) as exc_info:
        session._load(_make_request(), extend=True)
    assert exc_info.value.status == 503
    assert exc_info.value.code == "no_senior_profile"


def test_bypass_email_missing_auto_creates_senior(monkeypatch):
    monkeypatch.setenv("AUTH_BYPASS_EMAIL", "new@firm.example")
    get_settings.cache_clear()
    created = _senior_row("u-new", "new@firm.example", "Senior Advocate", must_reenroll=False)

    def handler(sql, params):
        if "WHERE email = %s AND role = 'senior' AND status = 'active'" in sql:
            return None
        if "SELECT role, status FROM users WHERE email = %s" in sql:
            return None
        if "INSERT INTO users" in sql:
            assert params == ("new@firm.example", "Senior Advocate", b"")
            return created
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    user = session._load(_make_request(), extend=True)
    assert user.id == "u-new"
    assert user.email == "new@firm.example"
    assert user.role == "senior"


def test_bypass_no_seniors_auto_creates_default(monkeypatch):
    created = _senior_row("u-def", "senior@justitia.local", "Senior Advocate", must_reenroll=False)

    def handler(sql, params):
        if "FROM users WHERE role = 'senior' AND status = 'active'" in sql:
            return []
        if "INSERT INTO users" in sql:
            assert params == ("senior@justitia.local", "Senior Advocate", b"")
            return created
        raise AssertionError(f"Unexpected SQL: {sql}")

    _mock_db(monkeypatch, handler)
    user = session._load(_make_request(), extend=True)
    assert user.id == "u-def"
    assert user.email == "senior@justitia.local"
    assert user.name == "Senior Advocate"
    assert user.session_id == "bypass"


def test_bypass_disabled_requires_session_cookie(monkeypatch):
    monkeypatch.setenv("AUTH_BYPASS_SENIOR", "false")
    get_settings.cache_clear()
    with pytest.raises(ApiError) as exc_info:
        session._load(_make_request(), extend=True)
    assert exc_info.value.status == 401
    assert exc_info.value.code == "signed_out"


def test_me_includes_auth_bypass_flag(monkeypatch):
    user = session.CurrentUser(
        id="u1",
        email="senior@justitia.local",
        name="Senior Advocate",
        role="senior",
        must_reenroll_2fa=False,
        session_id="bypass",
    )
    assert me(user)["auth_bypass"] is True

    monkeypatch.setenv("AUTH_BYPASS_SENIOR", "false")
    get_settings.cache_clear()
    assert me(user)["auth_bypass"] is False
