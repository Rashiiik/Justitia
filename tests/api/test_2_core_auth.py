"""Phase 2: invite, accept, sign in, lockout, sign out and user administration."""

from __future__ import annotations

import smtplib

import pytest

from backend.api.routes.auth import limiter
from tests.api.people import PASSWORD, Browser, code_for, wrong_code_for


def _invite(admin, email="new@firm.example", role="junior", **extra):
    return admin.browser.post("/api/admin/invitations", json={"email": email, "role": role, **extra})


def _accept(token, setup, **changes):
    body = {
        "name": "New Person",
        "password": PASSWORD,
        "code": code_for(setup["secret"]),
        "setup_token": setup["setup_token"],
        "recovery_saved": True,
    } | changes
    return Browser().post(f"/api/invites/{token}/accept", json=body)


def _open(token):
    response = Browser().get(f"/api/invites/{token}")
    assert response.status_code == 200, response.text
    return response.json()["two_factor"]


def _count(db, table="users"):
    return db.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def _error(response):
    return response.json()["error"]["code"]


def test_invite_to_accept_to_sign_in(signed_in, person, make_case, outbox, db):
    admin, senior = signed_in("admin"), person("senior")
    case_id = make_case(senior)
    response = _invite(admin, " New@Firm.example ", case_ids=[case_id], expiry_hours=24)
    assert response.status_code == 201
    assert response.json()["emailed_at"] and not response.json()["email_error"]
    token = outbox.token()
    assert outbox[-1][0] == "new@firm.example"
    # The link reaches the invited person only: not the Admin, and not the database.
    assert token not in response.text
    assert token not in str(db.execute("SELECT * FROM invitations").fetchall())

    setup = _open(token)
    assert _accept(token, setup).status_code == 201
    user = db.execute("SELECT * FROM users WHERE email = 'new@firm.example'").fetchone()
    assert (user["role"], user["name"]) == ("junior", "New Person")
    assert setup["secret"].encode() not in bytes(user["totp_secret_enc"])
    assert "m=65536,t=3" in user["password_hash"]
    member = db.execute("SELECT access FROM case_members WHERE user_id = %s", (user["id"],)).fetchone()
    assert member["access"] == "edit"

    db.execute("UPDATE users SET totp_last_step = 0 WHERE id = %s", (user["id"],))
    browser = Browser()
    assert browser.get("/api/me").status_code == 401
    assert browser.post("/api/auth/login", json={"email": "NEW@firm.example", "password": PASSWORD}).json() == {"next": "2fa"}
    assert browser.get("/api/me").status_code == 401  # a password alone opens nothing
    response = browser.post("/api/auth/2fa", json={"code": code_for(setup["secret"])})
    assert response.json() == {"next": "dashboard"}
    cookie = next(c for c in response.headers.get_list("set-cookie") if c.startswith("justitia_session="))
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=strict"))
    assert browser.get("/api/me").json()["role"] == "junior"
    assert [c["case_id"] for c in browser.get("/api/cases").json()] == [case_id]


@pytest.mark.parametrize("how,code", [("expired", "link_expired"), ("revoked", "link_revoked"), ("used", "link_used"), ("resent", "link_revoked")])
def test_dead_links_create_nothing(how, code, signed_in, outbox, db):
    admin = signed_in("admin")
    invitation = _invite(admin).json()
    token = outbox.token()
    setup = _open(token)
    if how == "expired":
        db.execute("UPDATE invitations SET expires_at = now() - interval '1 second'")
    elif how == "revoked":
        assert admin.browser.delete(f"/api/admin/invitations/{invitation['id']}").status_code == 204
    elif how == "resent":
        assert admin.browser.post(f"/api/admin/invitations/{invitation['id']}/resend").status_code == 201
    else:
        assert _accept(token, setup).status_code == 201
    before = _count(db)
    for response in (Browser().get(f"/api/invites/{token}"), _accept(token, setup)):
        assert (response.status_code, _error(response)) == (410, code)
    assert _count(db) == before
    if how == "resent":
        assert _accept(outbox.token(), _open(outbox.token())).status_code == 201


def test_unknown_link(outbox):
    assert Browser().get("/api/invites/nonsense").status_code == 404


@pytest.mark.parametrize(
    "change,field",
    [({"password": "elevenchars"}, "password"), ({"name": "  "}, "name"),
     ({"recovery_saved": False}, "recovery_saved"), ({"code": "12"}, "code")],
)
def test_incomplete_setup_creates_nothing_and_names_the_field(change, field, signed_in, outbox, db):
    _invite(signed_in("admin"))
    response = _accept(outbox.token(), _open(outbox.token()), **change)
    assert response.status_code == 422
    assert response.json()["error"]["field"] == field
    assert str(change[field]) not in response.text or field != "password"
    assert _count(db) == 1


def test_setup_token_cannot_be_used_on_another_invitation(signed_in, outbox, db):
    admin = signed_in("admin")
    _invite(admin, "a@firm.example")
    setup = _open(outbox.token())
    _invite(admin, "b@firm.example")
    assert _error(_accept(outbox.token(), setup)) == "setup_expired"
    assert _count(db) == 1


def test_wrong_authenticator_code_creates_nothing(signed_in, outbox, db):
    _invite(signed_in("admin"))
    setup = _open(outbox.token())
    assert _error(_accept(outbox.token(), setup, code=wrong_code_for(setup["secret"]))) == "wrong_code"
    assert _count(db) == 1


def test_invite_refuses_duplicates_and_admin_cases(signed_in, person, make_case, outbox):
    admin = signed_in("admin")
    senior = person("senior")
    assert _error(_invite(admin, senior.email)) == "account_exists"
    assert _invite(admin).status_code == 201
    assert _error(_invite(admin)) == "already_invited"
    assert _error(_invite(admin, "c@firm.example", "admin", case_ids=[make_case(senior)])) == "admin_no_cases"
    assert _invite(admin, "d@firm.example", expiry_hours=48).status_code == 422
    assert _error(_invite(admin, "e@firm.example", case_ids=["gone"])) == "unknown_case"


def test_mail_failure_is_shown_and_resend_recovers(signed_in, outbox, db):
    admin = signed_in("admin")
    outbox.error = smtplib.SMTPServerDisconnected("secret detail")
    sent = _invite(admin).json()
    assert sent["emailed_at"] is None and "could not be reached" in sent["email_error"]
    outbox.error = None
    assert admin.browser.post(f"/api/admin/invitations/{sent['id']}/resend").json()["emailed_at"]
    listed = admin.browser.get("/api/admin/invitations").json()
    assert [i["status"] for i in listed] == ["pending", "revoked"]


def test_wrong_email_wrong_password_and_locked_look_the_same(person, db):
    junior = person("junior")
    wrong = junior.enter_password(password="not the password")
    unknown = Browser().post("/api/auth/login", json={"email": "nobody@firm.example", "password": "x"})
    db.execute("UPDATE users SET locked_until = now() + interval '1 minute' WHERE id = %s", (junior.id,))
    locked = junior.enter_password()
    assert wrong.status_code == unknown.status_code == locked.status_code == 401
    assert wrong.json() == unknown.json() == locked.json()


def test_five_failures_of_either_kind_lock_for_15_minutes(person, db):
    junior = person("junior")
    for _ in range(3):
        junior.enter_password(password="wrong")
    assert junior.enter_password().status_code == 200  # a right password does not reset the count
    bad = wrong_code_for(junior.secret)
    assert _error(junior.browser.post("/api/auth/2fa", json={"code": bad})) == "wrong_code"
    assert _error(junior.browser.post("/api/auth/2fa", json={"code": bad})) == "locked"
    left = db.execute("SELECT extract(epoch FROM locked_until - now()) AS s FROM users").fetchone()["s"]
    assert 14 * 60 < left <= 15 * 60
    # Neither step works while locked, even with everything right.
    assert _error(junior.browser.post("/api/auth/2fa", json={"code": junior.code()})) == "locked"
    assert junior.enter_password().status_code == 401
    results = [r["result"] for r in db.execute("SELECT result FROM audit_log ORDER BY id").fetchall()]
    assert results[:5] == ["failed"] * 4 + ["locked"]
    db.execute("UPDATE users SET locked_until = now() - interval '1 second'")
    junior.sign_in()
    assert junior.row()["failed_logins"] == 0


def test_a_used_code_is_rejected(person):
    junior = person("junior")
    code = junior.code()
    junior.enter_password()
    assert junior.browser.post("/api/auth/2fa", json={"code": code}).status_code == 200
    other = Browser()
    junior.enter_password(other)
    assert _error(other.post("/api/auth/2fa", json={"code": code})) == "wrong_code"


def test_sign_in_form_expires_and_ends_with_a_role_change(person, db, monkeypatch):
    junior = person("junior")
    junior.enter_password()
    monkeypatch.setattr("backend.api.security.PREAUTH_TTL", -1)
    assert _error(junior.browser.post("/api/auth/2fa", json={"code": junior.code()})) == "preauth_expired"
    monkeypatch.undo()
    db.execute("UPDATE users SET session_version = session_version + 1")
    assert _error(junior.browser.post("/api/auth/2fa", json={"code": junior.code()})) == "preauth_expired"


def test_sign_out_one_device_and_all_devices(person):
    junior = person("junior")
    laptop, phone, desk = (junior.sign_in(Browser()) for _ in range(3))
    assert laptop.post("/api/auth/logout").status_code == 204
    assert laptop.get("/api/me").status_code == 401
    assert phone.get("/api/me").status_code == 200
    assert phone.post("/api/auth/logout-all").status_code == 204
    assert phone.get("/api/me").status_code == desk.get("/api/me").status_code == 401


def test_idle_session_ends_and_polling_does_not_keep_it_alive(signed_in, db):
    browser = signed_in("junior").browser

    def minutes_left():
        return db.execute("SELECT extract(epoch FROM expires_at - now()) / 60 AS m FROM sessions").fetchone()["m"]

    db.execute("UPDATE sessions SET expires_at = now() + interval '10 minutes'")
    assert browser.get("/api/notifications").status_code == 200
    assert minutes_left() < 11
    assert browser.get("/api/me").status_code == 200
    assert minutes_left() > 29
    db.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert browser.get("/api/me").status_code == 401


@pytest.mark.parametrize("change", [{"status": "deactivated"}, {"role": "clerk"}])
def test_deactivation_and_role_change_end_a_live_session(change, signed_in):
    admin, junior = signed_in("admin"), signed_in("junior")
    assert junior.browser.get("/api/me").status_code == 200
    assert admin.browser.patch(f"/api/admin/users/{junior.id}", json=change).status_code == 200
    assert junior.browser.get("/api/me").status_code == 401
    if "status" in change:
        assert junior.enter_password().status_code == 401
        admin.browser.patch(f"/api/admin/users/{junior.id}", json={"status": "active"})
    junior.sign_in()


def test_last_admin_guard(signed_in, person, db):
    admin = signed_in("admin")
    person("admin")
    db.execute("UPDATE users SET status = 'deactivated' WHERE id <> %s", (admin.id,))
    for change in ({"role": "senior"}, {"status": "deactivated"}):
        assert _error(admin.browser.patch(f"/api/admin/users/{admin.id}", json=change)) == "last_admin"
    assert admin.row()["role"] == "admin" and admin.row()["status"] == "active"
    db.execute("UPDATE users SET status = 'active'")
    assert admin.browser.patch(f"/api/admin/users/{admin.id}", json={"role": "senior"}).status_code == 200


def test_role_change_adjusts_case_access(signed_in, person, make_case, db):
    admin, owner, junior = signed_in("admin"), person("senior"), person("junior")
    case_id = make_case(owner, junior)

    def access():
        row = db.execute("SELECT access FROM case_members WHERE user_id = %s", (junior.id,)).fetchone()
        return row and row["access"]

    url = f"/api/admin/users/{junior.id}"
    admin.browser.patch(url, json={"role": "clerk"})
    assert access() == "upload_only"
    admin.browser.patch(url, json={"role": "admin"})
    assert access() is None
    assert _error(admin.browser.patch(f"/api/admin/users/{owner.id}", json={"role": "junior"})) == "owns_cases"
    assert db.execute("SELECT owner_user_id FROM cases WHERE case_id = %s", (case_id,)).fetchone()["owner_user_id"] == owner.id


def test_actions_write_one_audit_entry_without_emails(signed_in, outbox, db):
    admin = signed_in("admin")
    _invite(admin)
    rows = db.execute("SELECT action FROM audit_log ORDER BY id").fetchall()
    assert [r["action"] for r in rows] == ["auth.sign_in", "invite.send"]
    assert "@" not in str(db.execute("SELECT * FROM audit_log").fetchall())


def test_rate_limit_per_ip():
    limiter.enabled = True
    limiter.reset()
    codes = [Browser().post("/api/auth/login", json={"email": "a@b.example", "password": "x"}).status_code for _ in range(21)]
    limiter.reset()
    assert codes[0] == 401 and codes[-1] == 429
