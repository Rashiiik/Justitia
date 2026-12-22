import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from .concordance import process_concordance
from .config import ChunkingConfig
from .judgments import process_judgments
from .schemas import QuarantineRecord
from .statutes import process_statutes


def main() -> None:
    parser = argparse.ArgumentParser(description="Justitia Phase 1 Legal Corpus Chunker")
    parser.add_argument(
        "--corpora",
        choices=["all", "concordance", "statutes", "bd", "in"],
        default="all",
        help="Which corpora to process (default: all)",
    )
    parser.add_argument(
        "--limit-in",
        type=int,
        default=None,
        help="Optional limit on number of IN judgments to process",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/chunks"),
        help="Output directory for JSONL chunk artifacts",
    )
    args = parser.parse_args()

    cfg = ChunkingConfig(out_dir=args.out_dir)
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    all_quarantine: list[QuarantineRecord] = []
    report: dict[str, Any] = {
        "config": {
            "include_jurisdictions": list(cfg.include_jurisdictions),
            "target_tokens": cfg.target_tokens,
            "max_tokens": cfg.max_tokens,
            "min_tokens": cfg.min_tokens,
            "overlap_para_max_tokens": cfg.overlap_para_max_tokens,
            "ocr_quality_min": cfg.ocr_quality_min,
            "out_dir": str(cfg.out_dir),
        },
        "corpora": {},
    }

    conc_by_sid: dict[str, list[str]] = {}
    conc_by_canon: dict[str, list[str]] = {}

    if args.corpora in ("all", "concordance", "statutes"):
        ts = time.perf_counter()
        conc_by_sid, conc_by_canon, conc_stats = process_concordance(cfg)
        conc_stats["elapsed_sec"] = round(time.perf_counter() - ts, 2)
        report["corpora"]["concordance"] = conc_stats
        print(f"[concordance] {conc_stats['total_edges']} edges ({conc_stats['bd_linked_edges']} BD-linked) in {conc_stats['elapsed_sec']}s")

    if args.corpora in ("all", "statutes"):
        ts = time.perf_counter()
        q_stat, stat_stats = process_statutes(cfg, conc_by_sid, conc_by_canon)
        all_quarantine.extend(q_stat)
        stat_stats["elapsed_sec"] = round(time.perf_counter() - ts, 2)
        report["corpora"]["statutes"] = stat_stats
        print(
            f"[statutes] {stat_stats['total_provisions']} provisions, "
            f"{stat_stats['total_chunks']} chunks, "
            f"{stat_stats['continuations_stitched']} continuations stitched, "
            f"{len(q_stat)} quarantined in {stat_stats['elapsed_sec']}s"
        )

    if args.corpora in ("all", "bd"):
        ts = time.perf_counter()
        q_bd, bd_stats = process_judgments(cfg, "BD")
        all_quarantine.extend(q_bd)
        bd_stats["elapsed_sec"] = round(time.perf_counter() - ts, 2)
        report["corpora"]["judgments_bd"] = bd_stats
        print(
            f"[judgments_bd] {bd_stats['docs_indexed']}/{bd_stats['docs_seen']} docs, "
            f"{bd_stats['total_chunks']} chunks, "
            f"{len(q_bd)} quarantined in {bd_stats['elapsed_sec']}s"
        )

    if args.corpora in ("all", "in"):
        ts = time.perf_counter()
        q_in, in_stats = process_judgments(cfg, "IN", limit=args.limit_in)
        all_quarantine.extend(q_in)
        in_stats["elapsed_sec"] = round(time.perf_counter() - ts, 2)
        report["corpora"]["judgments_in"] = in_stats
        print(
            f"[judgments_in] {in_stats['docs_indexed']}/{in_stats['docs_seen']} docs, "
            f"{in_stats['total_body_chunks']} body + {in_stats['total_headnote_chunks']} headnote = {in_stats['total_chunks']} chunks, "
            f"{len(q_in)} quarantined in {in_stats['elapsed_sec']}s"
        )

    # Write quarantine log
    q_path = cfg.out_dir / "quarantine.jsonl"
    q_reasons = Counter(q.reason for q in all_quarantine)
    with q_path.open("w", encoding="utf-8") as qf:
        for q in all_quarantine:
            qf.write(q.model_dump_json() + "\n")

    report["quarantine_summary"] = {
        "total": len(all_quarantine),
        "by_reason": dict(q_reasons),
        "file": str(q_path),
    }
    report["total_elapsed_sec"] = round(time.perf_counter() - t0, 2)

    report_path = cfg.out_dir / "chunking_report.json"
    with report_path.open("w", encoding="utf-8") as rf:
        json.dump(report, rf, indent=2, ensure_ascii=False)

    print(f"[done] Report written to {report_path} (total {report['total_elapsed_sec']}s)")


if __name__ == "__main__":
    main()
