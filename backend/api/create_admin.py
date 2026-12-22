"""Invite the first Admin of a new installation.

    python -m backend.api.create_admin admin@firm.example

There is no public sign-up and only an Admin can invite, so the person installing
Justitia starts here. It refuses once an active Admin exists.
"""

from __future__ import annotations

import argparse
import sys

from psycopg.rows import dict_row
from pydantic import TypeAdapter, ValidationError

from backend.api import accounts
from backend.api.config import get_settings
from backend.api.fields import Email
from backend.db.connection import db_session

EXPIRY_HOURS = 24


def main() -> int:
    parser = argparse.ArgumentParser(description="Invite the first Admin.")
    parser.add_argument("email")
    parser.add_argument(
        "--print-link", action="store_true", help="Show the link here instead of emailing it."
    )
    args = parser.parse_args()
    try:
        email = TypeAdapter(Email).validate_python(args.email)
    except ValidationError:
        print("Enter a valid email address.", file=sys.stderr)
        return 2

    with db_session() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT 1 FROM users WHERE role = 'admin' AND status = 'active'")
        if cur.fetchone():
            print("This installation already has an Admin, who can invite others.", file=sys.stderr)
            return 1
        link_id, token = accounts.issue_link(
            cur, purpose="invite", email=email, role="admin", expiry_hours=EXPIRY_HOURS, invited_by=None
        )
    if args.print_link:
        print(f"{get_settings().app_base_url}/invite/{token}")
        return 0
    error = accounts.deliver_link(link_id, "invite", email, token, EXPIRY_HOURS)
    if error:
        print(f"{error} Fix the mail settings, or run again with --print-link.", file=sys.stderr)
        return 1
    print(f"Invitation sent to {email}. It expires in {EXPIRY_HOURS} hours.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
