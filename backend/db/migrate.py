"""Idempotent SQL migration runner for Justitia PostgreSQL schema & RLS."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg import sql

from backend.db.connection import admin_connection

load_dotenv()

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _has_marker(content: str, marker: str) -> bool:
    for line in content.splitlines()[:20]:
        if line.strip().lower() == f"-- migrate: {marker}":
            return True
    return False


def _ensure_migrations_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename   TEXT PRIMARY KEY,
                sha256     TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )


def _ensure_app_role(conn, app_user: str, app_password: str) -> None:
    role_ident = sql.Identifier(app_user)
    pwd_literal = sql.Literal(app_password)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_user,))
        exists = cur.fetchone() is not None
        if not exists:
            cur.execute(
                sql.SQL(
                    "CREATE ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD {pwd}"
                ).format(role=role_ident, pwd=pwd_literal)
            )
            print(f"[migrate] created app role: {app_user}")
        else:
            cur.execute(
                sql.SQL(
                    "ALTER ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD {pwd}"
                ).format(role=role_ident, pwd=pwd_literal)
            )
            print(f"[migrate] verified app role: {app_user}")


def _grant_app_permissions(conn, app_user: str) -> None:
    role_ident = sql.Identifier(app_user)
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("GRANT USAGE ON SCHEMA public TO {role}").format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT USAGE, SELECT ON SEQUENCES TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO {role}").format(
                role=role_ident
            )
        )
        cur.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT EXECUTE ON FUNCTIONS TO {role}"
            ).format(role=role_ident)
        )


def _enforce_access_rules(conn, app_user: str) -> None:
    """Re-apply what the blanket grant above, or a migration merged later, would undo."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT to_regclass('public.audit_log') IS NOT NULL, "
            "to_regprocedure('enforce_search_membership()') IS NOT NULL"
        )
        has_audit_log, has_membership_check = cur.fetchone()
        if has_audit_log:  # append-only for the application (NFR-05)
            cur.execute(
                sql.SQL("REVOKE UPDATE, DELETE ON audit_log FROM {role}").format(
                    role=sql.Identifier(app_user)
                )
            )
        if has_membership_check:  # search stays limited to members (NFR-02)
            cur.execute("SELECT enforce_search_membership()")


def _get_applied(conn) -> dict[str, str]:
    with conn.cursor() as cur:
        cur.execute("SELECT filename, sha256 FROM schema_migrations")
        return {row[0]: row[1] for row in cur.fetchall()}


def run_migrations(
    include_deferred: bool = False,
    target: str | None = None,
) -> dict[str, list[str]]:
    app_user = os.getenv("JUSTITIA_APP_USER", "justitia_app")
    app_password = os.getenv("JUSTITIA_APP_PASSWORD", "justitia_app_dev")

    if not MIGRATIONS_DIR.exists():
        raise FileNotFoundError(f"Migrations directory not found: {MIGRATIONS_DIR}")

    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    applied_list: list[str] = []
    skipped_list: list[str] = []
    deferred_list: list[str] = []

    with admin_connection(autocommit=False) as conn:
        _ensure_migrations_table(conn)
        _ensure_app_role(conn, app_user, app_password)
        conn.commit()

        existing = _get_applied(conn)

    for path in sql_files:
        name = path.name
        if target is not None and name != target:
            continue

        content = path.read_text(encoding="utf-8")
        digest = _sha256_text(content)
        is_deferred = _has_marker(content, "deferred")
        no_tx = _has_marker(content, "no-transaction")

        if name in existing:
            if existing[name] != digest:
                raise RuntimeError(
                    f"Migration {name} checksum mismatch: "
                    f"recorded={existing[name]}, current={digest}. "
                    "Create a new migration file instead of modifying an applied one."
                )
            print(f"[migrate] skipped (already applied): {name}")
            skipped_list.append(name)
            continue

        if is_deferred and not include_deferred and target != name:
            print(f"[migrate] skipped (deferred): {name}")
            deferred_list.append(name)
            continue

        print(f"[migrate] applying ({'autocommit' if no_tx else 'transaction'}): {name}")
        if no_tx:
            with admin_connection(autocommit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute(content)
                    cur.execute(
                        "INSERT INTO schema_migrations (filename, sha256) VALUES (%s, %s)",
                        (name, digest),
                    )
        else:
            with admin_connection(autocommit=False) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute(content)
                        cur.execute(
                            "INSERT INTO schema_migrations (filename, sha256) VALUES (%s, %s)",
                            (name, digest),
                        )
        applied_list.append(name)

    with admin_connection(autocommit=False) as conn:
        with conn.transaction():
            _grant_app_permissions(conn, app_user)
            _enforce_access_rules(conn, app_user)

    print(
        f"[migrate] done — applied={len(applied_list)}, "
        f"skipped={len(skipped_list)}, deferred={len(deferred_list)}"
    )
    return {
        "applied": applied_list,
        "skipped": skipped_list,
        "deferred": deferred_list,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Justitia PostgreSQL migrations.")
    parser.add_argument(
        "--include-deferred",
        action="store_true",
        help="Also apply deferred migrations (e.g., 002_vector_hnsw_index.sql).",
    )
    parser.add_argument(
        "--target",
        type=str,
        default=None,
        help="Apply only the specified migration filename.",
    )
    args = parser.parse_args()
    run_migrations(include_deferred=args.include_deferred, target=args.target)


if __name__ == "__main__":
    main()
