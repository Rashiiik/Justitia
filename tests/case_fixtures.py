"""Users and cases for database tests: case rows are only visible to real members."""

from __future__ import annotations

from backend.db.connection import admin_connection


def member_id(case_id: str) -> str:
    return f"test_member_of_{case_id}"


def create_cases_with_member(*case_ids: str) -> None:
    """Create each case with one Senior advocate as its owner."""
    remove_cases_with_member(*case_ids)
    with admin_connection() as conn, conn.transaction():
        for case_id in case_ids:
            user_id = member_id(case_id)
            conn.execute(
                "INSERT INTO users (id, email, name, role, password_hash, totp_secret_enc) "
                "VALUES (%s, lower(%s) || '@test.invalid', 'Test Member', 'senior', '', '')",
                (user_id, user_id),
            )
            conn.execute(
                "INSERT INTO cases (case_id, name, owner_user_id) VALUES (%s, %s, %s)",
                (case_id, f"Test {case_id}", user_id),
            )


def remove_cases_with_member(*case_ids: str) -> None:
    with admin_connection() as conn, conn.transaction():
        conn.execute("DELETE FROM cases WHERE case_id = ANY(%s)", (list(case_ids),))
        conn.execute("DELETE FROM users WHERE id = ANY(%s)", ([member_id(c) for c in case_ids],))
