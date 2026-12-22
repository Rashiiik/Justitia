"""Phase 3: recovery key, login reset, unlock, own password, case access and transfer."""

from __future__ import annotations

import threading

import pytest

from tests.api.people import Browser, code_for, wrong_code_for


def _error(response):
    return response.json()["error"]["code"]


def _use_recovery_key(someone, browser=None):
    browser = browser or Browser()
    someone.enter_password(browser)
    return browser, browser.post("/api/auth/2fa", json={"recovery_key": someone.recovery_key.lower().replace("-", " ")})


def _proof(setup):
    return {"code": code_for(setup["secret"]), "setup_token": setup["setup_token"], "recovery_saved": True}


def test_recovery_key_works_once_and_forces_new_2fa(signed_in):
    junior = signed_in("junior")
    browser, response = _use_recovery_key(junior)
    assert response.json() == {"next": "setup-2fa"}
    for path in ("/api/dashboard", "/api/cases", "/api/notifications"):
        assert _error(browser.get(path)) == "reenroll_2fa"
    assert browser.get("/api/me").json()["must_reenroll_2fa"] is True
    assert _error(_use_recovery_key(junior)[1]) == "wrong_recovery_key"

    # Signing in again with the old authenticator does not get around the setup.
    assert junior.sign_in(Browser()).get("/api/dashboard").status_code == 403

    setup = browser.post("/api/me/2fa/setup").json()
    assert browser.post("/api/me/2fa/confirm", json=_proof(setup) | {"recovery_saved": False}).status_code == 422
    assert browser.post("/api/me/2fa/confirm", json=_proof(setup)).status_code == 204
    assert browser.get("/api/dashboard").status_code == 200
    assert junior.browser.get("/api/me").status_code == 401  # sessions from before are over
    assert browser.post("/api/me/2fa/setup").status_code == 403

    old_secret, junior.secret, junior.recovery_key = junior.secret, setup["secret"], setup["recovery_key"]
    junior.sign_in(Browser())
    stale = Browser()
    junior.enter_password(stale)
    assert _error(stale.post("/api/auth/2fa", json={"code": code_for(old_secret)})) == "wrong_code"
    assert _use_recovery_key(junior)[1].status_code == 200


def test_wrong_recovery_keys_count_toward_the_lock(person):
    junior = person("junior")
    junior.enter_password()
    codes = [_error(junior.browser.post("/api/auth/2fa", json={"recovery_key": "WRONG"})) for _ in range(5)]
    assert codes == ["wrong_recovery_key"] * 4 + ["locked"]


def test_login_reset_replaces_everything_and_ends_all_sessions(signed_in, outbox, db):
    admin, junior = signed_in("admin"), signed_in("junior")
    db.execute("UPDATE users SET locked_until = now() + interval '5 minutes' WHERE id = %s", (junior.id,))
    response = admin.browser.post(f"/api/admin/users/{junior.id}/reset-link")
    assert response.status_code == 201 and response.json()["email_error"] is None
    token = outbox.token()
    assert token not in response.text
    assert Browser().get(f"/api/invites/{token}").status_code == 404  # not an invitation

    setup = Browser().get(f"/api/reset/{token}").json()["two_factor"]
    body = _proof(setup) | {"password": "a brand new password"}
    assert junior.browser.get("/api/me").status_code == 200
    assert Browser().post(f"/api/reset/{token}/complete", json=body).status_code == 200
    assert junior.browser.get("/api/me").status_code == 401
    assert _error(Browser().post(f"/api/reset/{token}/complete", json=body)) == "link_used"
    assert junior.enter_password(Browser()).status_code == 401
    junior.password, junior.secret = "a brand new password", setup["secret"]
    junior.sign_in()


def test_deactivation_cancels_a_pending_reset(signed_in, outbox):
    admin, junior = signed_in("admin"), signed_in("junior")
    admin.browser.post(f"/api/admin/users/{junior.id}/reset-link")
    admin.browser.patch(f"/api/admin/users/{junior.id}", json={"status": "deactivated"})
    assert _error(Browser().get(f"/api/reset/{outbox.token()}")) == "link_revoked"
    assert _error(admin.browser.post(f"/api/admin/users/{junior.id}/reset-link")) == "deactivated"


def test_admin_unlocks_early(signed_in, person):
    admin, junior = signed_in("admin"), person("junior")
    for _ in range(5):
        junior.enter_password(password="wrong")
    assert junior.enter_password().status_code == 401
    listed = {u["id"]: u for u in admin.browser.get("/api/admin/users").json()}
    assert listed[junior.id]["locked_until"]
    assert admin.browser.post(f"/api/admin/users/{junior.id}/unlock").status_code == 204
    junior.sign_in()


def test_change_own_password(person):
    junior = person("junior")
    here, elsewhere = junior.sign_in(Browser()), junior.sign_in(Browser())

    def change(**fields):
        body = {"current_password": junior.password, "new_password": "another good password", "code": junior.code()}
        return here.post("/api/me/password", json=body | fields)

    assert change(current_password="wrong").json()["error"]["field"] == "current_password"
    assert change(code=wrong_code_for(junior.secret)).json()["error"]["field"] == "code"
    assert change(new_password="short").json()["error"]["field"] == "new_password"
    assert change().status_code == 204
    assert here.get("/api/me").status_code == 200
    assert elsewhere.get("/api/me").status_code == 401
    assert junior.enter_password(Browser()).status_code == 401
    junior.password = "another good password"
    junior.sign_in()


def test_password_guessing_from_a_live_session_locks(signed_in):
    junior = signed_in("junior")
    body = {"current_password": "wrong", "new_password": "another good password", "code": "123456"}
    codes = [_error(junior.browser.post("/api/me/password", json=body)) for _ in range(6)]
    assert codes == ["wrong_password"] * 4 + ["locked"] * 2


def test_admin_grants_and_removes_case_access(signed_in, person, make_case):
    admin, owner, clerk = signed_in("admin"), signed_in("senior"), signed_in("clerk")
    case_id = make_case(owner)
    url = f"/api/admin/users/{clerk.id}/cases/{case_id}"
    assert clerk.browser.get(f"/api/cases/{case_id}").status_code == 404
    assert admin.browser.put(url).status_code == 204
    assert clerk.browser.get(f"/api/cases/{case_id}").json()["access"] == "upload_only"
    assert admin.browser.delete(url).status_code == 204
    assert clerk.browser.get(f"/api/cases/{case_id}").status_code == 404
    assert admin.browser.delete(url).status_code == 404
    assert _error(admin.browser.put(f"/api/admin/users/{person('admin').id}/cases/{case_id}")) == "admin_no_cases"
    assert _error(admin.browser.delete(f"/api/admin/users/{owner.id}/cases/{case_id}")) == "is_owner"
    assert admin.browser.put(f"/api/admin/users/{clerk.id}/cases/missing").status_code == 404


@pytest.mark.parametrize("keep", [False, True])
def test_transfer(keep, signed_in, person, make_case):
    admin, old, new = signed_in("admin"), signed_in("senior"), signed_in("senior")
    case_id = make_case(old)
    url = f"/api/admin/cases/{case_id}/transfer"
    assert _error(admin.browser.post(url, json={"new_owner_id": person("junior").id})) == "not_senior"
    assert admin.browser.post(url, json={"new_owner_id": new.id, "keep_previous_owner": keep}).status_code == 204
    assert new.browser.get(f"/api/cases/{case_id}").json()["access"] == "owner"
    before = old.browser.get(f"/api/cases/{case_id}")
    assert before.json().get("access") == "edit" if keep else before.status_code == 404
    assert admin.browser.post("/api/admin/cases/missing/transfer", json={"new_owner_id": new.id}).status_code == 404


def test_owner_manages_juniors_and_clerks_only(signed_in, person, make_case):
    owner, junior, clerk = signed_in("senior"), signed_in("junior"), person("clerk")
    colleague = person("senior")
    case_id = make_case(owner, junior)
    members = f"/api/cases/{case_id}/members"
    assert [c["id"] for c in owner.browser.get(f"/api/cases/{case_id}/member-candidates").json()] == [clerk.id]
    assert owner.browser.put(f"{members}/{clerk.id}").status_code == 204
    assert owner.browser.put(f"{members}/{colleague.id}").status_code == 403
    assert owner.browser.delete(f"{members}/{owner.id}").status_code == 403
    assert junior.browser.put(f"{members}/{clerk.id}").status_code == 403
    assert owner.browser.delete(f"{members}/{junior.id}").status_code == 204
    assert junior.browser.get(f"/api/cases/{case_id}").status_code == 404


def test_only_a_senior_creates_a_case_and_closing_makes_it_read_only(signed_in, person, db):
    senior, clerk = signed_in("senior"), person("clerk")
    for role in ("admin", "junior", "clerk"):
        assert signed_in(role).browser.post("/api/cases", json={"name": "No"}).status_code == 403
    case_id = senior.browser.post(
        "/api/cases", json={"name": "State v. রহিম", "thana": " ", "charged_sections": ["Penal Code s.302"]}
    ).json()["case_id"]
    url = f"/api/cases/{case_id}"
    case = senior.browser.get(url).json()
    assert (case["name"], case["thana"], case["access"]) == ("State v. রহিম", None, "owner")
    assert db.execute("SELECT length(dek_wrapped) AS n FROM cases").fetchone()["n"] == 12 + 32 + 16
    assert senior.browser.patch(url, json={"court": "Sessions Court", "status": "closed"}).status_code == 204
    assert _error(senior.browser.patch(url, json={"court": "Other"})) == "case_closed"
    assert _error(senior.browser.put(f"{url}/members/{clerk.id}")) == "case_closed"
    assert senior.browser.patch(url, json={"status": "open"}).status_code == 204
    assert senior.browser.patch(url, json={"court": "Other"}).status_code == 204


def test_two_admins_demoting_each_other_leave_one(signed_in, db):
    for _ in range(5):
        first, second = signed_in("admin"), signed_in("admin")
        db.execute("UPDATE users SET role = 'senior' WHERE id NOT IN (%s, %s)", (first.id, second.id))
        start = threading.Barrier(2)

        def demote(actor, target):
            start.wait()
            actor.browser.patch(f"/api/admin/users/{target.id}", json={"role": "senior"})

        threads = [threading.Thread(target=demote, args=pair) for pair in ((first, second), (second, first))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        admins = db.execute("SELECT count(*) AS n FROM users WHERE role = 'admin' AND status = 'active'").fetchone()
        assert admins["n"] == 1
