"""Optional live LLM extraction runner for an ingested case workspace (Milestone 3.3).

Requires `LLM_API_KEY` (OpenRouter ZDR) or a local OpenAI-compatible `LLM_BASE_URL`.
Emits metadata-only summary counts (zero case text, NFR-05).

Usage:
    python -m backend.cases.run_demo_extraction --case-id demo_m32_major_sinha --user-id USER_ID
"""

from __future__ import annotations

import argparse
import json

from psycopg.rows import dict_row

from backend.cases.extractor import CaseExtractor
from backend.cases.summary import CaseAnalyzer
from backend.db.connection import admin_connection, close_pool


def _resolve_user_id(case_id: str, user_id: str | None) -> str:
    if user_id:
        return user_id
    with admin_connection(autocommit=True) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT owner_user_id FROM cases WHERE case_id = %s", (case_id,))
        crow = cur.fetchone()
        if crow is None:
            raise RuntimeError(f"Case not found in Postgres: {case_id}")
        uid = crow.get("owner_user_id")
        if not uid:
            cur.execute(
                "SELECT user_id FROM case_members WHERE case_id = %s AND access IN ('owner', 'edit') LIMIT 1",
                (case_id,),
            )
            mrow = cur.fetchone()
            uid = mrow["user_id"] if mrow else None
        if not uid:
            raise RuntimeError(f"No advocate user_id found for case {case_id}; pass --user-id.")
        return str(uid)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live per-passage LLM extraction.")
    parser.add_argument("--case-id", required=True, help="Target case_id already ingested in Postgres.")
    parser.add_argument("--user-id", default=None, help="Advocate user_id for RLS scoping.")
    parser.add_argument("--max-passages", type=int, default=None, help="Optional step limit.")
    parser.add_argument("--max-tokens", type=int, default=None, help="Optional token budget.")
    parser.add_argument("--force", action="store_true", help="Re-extract even completed passages.")
    parser.add_argument("--skip-analysis", action="store_true", help="Skip Phase 3 deterministic analysis.")
    args = parser.parse_args()

    try:
        uid = _resolve_user_id(args.case_id, args.user_id)
        extractor = CaseExtractor(
            max_passages_per_run=args.max_passages,
            max_tokens_budget=args.max_tokens,
            user_id=uid,
        )
        summary = extractor.extract_case(
            args.case_id,
            resume=not args.force,
            force=args.force,
        )
        payload = summary.model_dump(mode="json")
        if not args.skip_analysis:
            analysis = CaseAnalyzer(user_id=uid).run_analysis(args.case_id)
            payload["analysis_stats"] = analysis["stats"]
        print(json.dumps(payload, indent=2))
    finally:
        close_pool()


if __name__ == "__main__":
    main()
