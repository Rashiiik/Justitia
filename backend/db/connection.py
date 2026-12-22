"""Pooled psycopg3 connection management with RLS session context (NFR-02)."""

from __future__ import annotations

import atexit
import os
import threading
from contextlib import contextmanager
from typing import Iterator

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

load_dotenv()

_DEFAULT_APP_URL = "postgresql://justitia_app:justitia_app_dev@127.0.0.1:5432/justitia"
_DEFAULT_ADMIN_URL = "postgresql://postgres:justitia_dev_admin@127.0.0.1:5432/justitia"

_pool_lock = threading.Lock()
_pool: ConnectionPool | None = None


def get_database_url() -> str:
    """Return the non-superuser application database URL (subject to RLS)."""
    return os.getenv("DATABASE_URL", _DEFAULT_APP_URL)


def get_admin_database_url() -> str:
    """Return the admin/migration database URL (used only for DDL and test cleanup)."""
    return os.getenv("DATABASE_ADMIN_URL", _DEFAULT_ADMIN_URL)


def get_pool(min_size: int = 1, max_size: int = 10) -> ConnectionPool:
    """Return a lazy, thread-safe singleton connection pool for the app role."""
    global _pool
    if _pool is None or _pool.closed:
        with _pool_lock:
            if _pool is None or _pool.closed:
                _pool = ConnectionPool(
                    conninfo=get_database_url(),
                    min_size=min_size,
                    max_size=max_size,
                    configure=register_vector,
                    open=True,
                )
    return _pool


def close_pool() -> None:
    """Close the global connection pool if open."""
    global _pool
    with _pool_lock:
        if _pool is not None and not _pool.closed:
            _pool.close()
        _pool = None


atexit.register(close_pool)


@contextmanager
def db_session(
    case_id: str | None = None, user_id: str | None = None
) -> Iterator[psycopg.Connection]:
    """Yield a pooled app-role connection inside a transaction scoped to `user_id` and `case_id`.

    `user_id` is the signed-in user. Without it, row-level security hides every case row,
    whatever `case_id` says. Both settings are strictly transaction-local (equivalent to
    `SET LOCAL`) and reset automatically when the transaction ends, preventing
    cross-request leakage on pooled connections.
    """
    pool = get_pool()
    with pool.connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT set_config('app.current_case_id', %s, true), set_config('app.user_id', %s, true)",
                    (case_id or "", user_id or ""),
                )
            yield conn


@contextmanager
def admin_connection(autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Yield a direct admin connection (no pool, no register_vector prerequisite)."""
    conn = psycopg.connect(get_admin_database_url(), autocommit=autocommit)
    try:
        yield conn
    finally:
        conn.close()
