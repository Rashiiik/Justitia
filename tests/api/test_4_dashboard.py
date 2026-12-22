"""Phase 4: each role sees its own panels and only its own cases, within the time target."""

from __future__ import annotations

import time

import pytest

PANELS = {
    "admin": {"my_cases", "notifications", "users", "security", "usage", "installation"},
    "senior": {"my_cases", "notifications", "ocr_review", "processing", "research", "arguments"},
    "junior": {"my_cases", "notifications", "ocr_review", "processing", "research", "arguments"},
    "clerk": {"my_cases", "notifications", "ocr_review", "processing"},
}


def _panels(someone):
    response = someone.browser.get("/api/dashboard")
    assert response.status_code == 200
    return response.json()["panels"]


@pytest.mark.parametrize("role", PANELS)
def test_each_role_gets_only_its_panels(role, signed_in):
    assert set(_panels(signed_in(role))) == PANELS[role]


def _research(db, case_id, user_id, **fields):
    row = {"case_id": case_id, "started_by": user_id, "status": "finished", "tokens_in": 100, "tokens_out": 20,
           "cost_usd": 0.5, "latency_ms": 2000, "stop_reason": "budget"} | fields
    return db.execute(
        f"INSERT INTO research_tasks ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))}) RETURNING task_id",
        tuple(row.values()),
    ).fetchone()["task_id"]


def test_panels_hold_only_the_users_own_cases(signed_in, make_case, add_document, db):
    mine, other = signed_in("senior"), signed_in("senior")
    clerk, junior = signed_in("clerk"), signed_in("junior")
    my_case = make_case(mine, clerk, junior, name="Mine")
    their_case = make_case(other, name="Theirs")
    for case_id in (my_case, their_case):
        add_document(case_id, "done")
        add_document(case_id, "failed")
        add_document(case_id, "queued")
        add_document(case_id, "needs_review", review_pages=2)
        _research(db, case_id, mine.id)
    for someone in (mine, clerk, junior):
        panels = _panels(someone)
        assert "Theirs" not in str(panels) and their_case not in str(panels)
        case = panels["my_cases"]["cases"][0]
        assert (case["documents"], case["documents_done"], case["documents_failed"], case["documents_need_review"]) == (4, 1, 1, 1)
        assert [d["status"] for d in panels["processing"]["documents"]] == ["failed", "queued"]
        assert panels["ocr_review"]["documents"][0]["pages"] == [1, 2]
        assert "SECRET CASE TEXT" not in str(panels)
        if someone is not clerk:
            assert len(panels["research"]["tasks"]) == 1
    assert _panels(mine)["my_cases"]["can_create"] and not _panels(junior)["my_cases"]["can_create"]


def test_admin_sees_names_and_members_of_all_cases_but_no_contents(signed_in, make_case, add_document):
    admin, senior = signed_in("admin"), signed_in("senior")
    make_case(senior, name="Case one")
    add_document(make_case(senior, name="Case two"), "needs_review", "private-name.pdf", review_pages=1)
    panels = _panels(admin)
    assert {c["name"] for c in panels["my_cases"]["cases"]} == {"Case one", "Case two"}
    assert panels["my_cases"]["cases"][0]["members"][0]["name"] == senior.name
    assert "private-name.pdf" not in str(panels)


def test_document_status_changes_notify_current_members(signed_in, make_case, add_document, db):
    senior, clerk, outsider = signed_in("senior"), signed_in("clerk"), signed_in("junior")
    case_id = make_case(senior, clerk)
    for status in ("done", "failed", "needs_review"):
        doc = add_document(case_id, "processing")
        db.execute("UPDATE case_documents SET status = %s WHERE doc_id = %s", (status, doc))
    task = _research(db, case_id, senior.id, status="running", stop_reason=None)
    db.execute("UPDATE research_tasks SET status = 'finished' WHERE task_id = %s", (task,))

    def kinds(someone):
        return {n["kind"] for n in someone.browser.get("/api/notifications").json()["items"]}

    documents = {"document_done", "document_failed", "pages_need_review"}
    assert kinds(clerk) == documents
    assert kinds(senior) == documents | {"research_finished"}
    assert kinds(outsider) == set()

    first = clerk.browser.get("/api/notifications").json()["items"][0]["id"]
    assert senior.browser.post(f"/api/notifications/{first}/read").status_code == 404
    assert clerk.browser.post(f"/api/notifications/{first}/read").status_code == 204
    assert clerk.browser.get("/api/notifications").json()["unread"] == 2
    db.execute("DELETE FROM case_members WHERE user_id = %s", (clerk.id,))
    assert clerk.browser.get("/api/notifications").json() == {"items": [], "unread": 0}


def test_audit_filters(signed_in, make_case, db):
    admin, senior = signed_in("admin"), signed_in("senior")
    case_id = make_case(senior, name="Audited")
    senior.browser.get(f"/api/cases/{case_id}")

    def entries(**params):
        return admin.browser.get("/api/admin/audit", params=params).json()["entries"]

    assert [e["action"] for e in entries(case_id=case_id)] == ["case.open"]
    assert entries(case_id=case_id)[0]["case_name"] == "Audited"
    assert {e["actor_id"] for e in entries(action="auth")} == {admin.id, senior.id}
    assert {e["action"] for e in entries(user_id=senior.id)} == {"auth.sign_in", "case.open"}
    assert entries(date_to="2020-01-01") == [] and len(entries(date_from="2020-01-01")) == 3
    db.execute("INSERT INTO audit_log (action) SELECT 'bulk' FROM generate_series(1, 150)")
    page = admin.browser.get("/api/admin/audit").json()
    assert len(page["entries"]) == 100
    assert len(entries(before=page["next_before"])) == 53


def test_usage_report(signed_in, make_case, db):
    admin, senior = signed_in("admin"), signed_in("senior")
    case_id = make_case(senior)
    _research(db, case_id, senior.id)
    _research(db, case_id, senior.id, stop_reason="sufficient", latency_ms=4000)
    _research(db, case_id, senior.id, created_at="2026-01-15")
    report = admin.browser.get("/api/admin/usage").json()
    assert report["totals"] == {"tasks": 2, "tokens": 240, "cost_usd": 1.0, "avg_latency_ms": 3000,
                                "stop_reasons": {"budget": 1, "sufficient": 1}}
    assert _panels(admin)["usage"] == report["totals"]
    january = admin.browser.get("/api/admin/usage", params={"month": "2026-01-31"}).json()
    assert (january["month"], january["totals"]["tasks"]) == ("2026-01", 1)


def test_dashboard_is_fast_on_a_large_firm(signed_in, db):
    """NFR-09 allows 2 s for the whole page, so the server's part must be a small share."""
    admin, senior = signed_in("admin"), signed_in("senior")
    db.execute("INSERT INTO cases (case_id, name, owner_user_id) SELECT 'c' || n, 'Case ' || n, %s FROM generate_series(1, 300) n", (senior.id,))
    db.execute(
        "INSERT INTO case_documents (doc_id, case_id, filename, mime_type, file_size_bytes, sha256, storage_key, status) "
        "SELECT 'd' || n, 'c' || (n %% 300 + 1), 'f.pdf', 'application/pdf', 1, '', '', "
        "(ARRAY['done','failed','queued','needs_review'])[n %% 4 + 1] FROM generate_series(1, 9000) n", ())
    db.execute("INSERT INTO case_document_pages (doc_id, case_id, page_number, needs_review) "
               "SELECT 'd' || n, 'c' || (n %% 300 + 1), 1, TRUE FROM generate_series(1, 9000) n", ())
    db.execute("INSERT INTO audit_log (action, actor_id) SELECT 'auth.sign_in', %s FROM generate_series(1, 50000)", (admin.id,))
    db.execute("INSERT INTO notifications (user_id, case_id, kind) SELECT %s, 'c' || (n %% 300 + 1), 'document_done' FROM generate_series(1, 5000) n", (senior.id,))
    for someone in (admin, senior):
        started = time.perf_counter()
        _panels(someone)
        took = time.perf_counter() - started
        print(f"{someone.role} dashboard: {took * 1000:.0f} ms")
        assert took < 1.0
