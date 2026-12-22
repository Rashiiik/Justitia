"""Milestone 2.4 evaluation harness: Dense vs Lexical vs Hybrid (RRF + Exact/Graph).

Usage:
    python -m tests.eval.run_retrieval_eval
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from backend.db.connection import close_pool
from backend.rag.embedding.bge_m3 import BGEM3Embedder
from backend.rag.retrieval.hybrid import HybridRetriever

BENCH_PATH = Path("tests/eval/legal_retrieval_bench.json")
TOP_K = 10
MODES = ("dense", "lexical", "hybrid")


def _score_query(case: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any]:
    exp_provs: list[str] = list(case.get("expected_provision_ids") or [])
    exp_docs: list[str] = list(case.get("expected_doc_ids") or [])
    exp_terms: list[str] = [t.lower() for t in (case.get("expected_terms") or [])]
    exp_roles: list[str] = list(case.get("expected_roles") or [])

    def _hit_matches_target(item: dict[str, Any], kind: str, target: str) -> bool:
        if kind == "prov":
            return item.get("provision_id") == target
        if kind == "doc":
            return item.get("doc_id") == target
        if kind == "term":
            return target in (item.get("text") or "").lower()
        return False

    targets: list[tuple[str, str]] = []
    if exp_provs:
        targets.extend(("prov", p) for p in exp_provs)
    elif exp_docs:
        targets.extend(("doc", d) for d in exp_docs)
    elif exp_terms:
        targets.extend(("term", t) for t in exp_terms)

    if not targets:
        return {
            "recall_at_5": 0.0,
            "recall_at_10": 0.0,
            "mrr": 0.0,
            "first_rank": None,
            "missing_at_10": [],
            "role_ok": True,
        }

    def _recall_at(k: int) -> float:
        window = results[:k]
        found = 0
        for kind, target in targets:
            if any(_hit_matches_target(it, kind, target) for it in window):
                found += 1
        return found / len(targets)

    # First rank matching ANY expected target
    first_rank: int | None = None
    for idx, it in enumerate(results[:TOP_K], start=1):
        if any(_hit_matches_target(it, kind, target) for kind, target in targets):
            first_rank = idx
            break
    mrr = (1.0 / first_rank) if first_rank is not None else 0.0

    missing_at_10 = [
        target
        for kind, target in targets
        if not any(_hit_matches_target(it, kind, target) for it in results[:TOP_K])
    ]

    role_ok = True
    if exp_roles:
        present_roles = {it.get("chunk_role") for it in results[:TOP_K]}
        role_ok = all(r in present_roles for r in exp_roles)

    return {
        "recall_at_5": _recall_at(5),
        "recall_at_10": _recall_at(10),
        "mrr": mrr,
        "first_rank": first_rank,
        "missing_at_10": missing_at_10,
        "role_ok": role_ok,
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    return float(np.percentile(np.array(values, dtype=np.float64), pct))


def evaluate(bench_path: Path = BENCH_PATH) -> tuple[dict[str, dict[str, Any]], bool]:
    cases: list[dict[str, Any]] = json.loads(bench_path.read_text(encoding="utf-8"))
    print(f"[eval] Loaded {len(cases)} benchmark queries from {bench_path}")

    embedder = BGEM3Embedder()
    retriever = HybridRetriever(embedder=embedder)

    metrics: dict[str, dict[str, Any]] = {}
    misses_by_mode: dict[str, list[tuple[str, str, list[str], bool]]] = {}

    try:
        # Warm up GPU kernels, PostgreSQL pool, and concordance cache before timing
        for wq in ("Section 300 Penal Code murder", "খুনের ব্যতিক্রম"):
            retriever.search(wq, top_k=TOP_K, mode="hybrid")

        for mode in MODES:
            r5_list: list[float] = []
            r10_list: list[float] = []
            mrr_list: list[float] = []
            lat_list: list[float] = []
            misses: list[tuple[str, str, list[str], bool]] = []
            role_hits = 0
            role_total = 0

            for case in cases:
                out = retriever.search(case["query"], top_k=TOP_K, mode=mode)
                scored = _score_query(case, out["results"])
                r5_list.append(scored["recall_at_5"])
                r10_list.append(scored["recall_at_10"])
                mrr_list.append(scored["mrr"])
                lat_list.append(float(out["timings_ms"]["total_ms"]))
                if case.get("expected_roles"):
                    role_total += 1
                    if scored["role_ok"]:
                        role_hits += 1
                if scored["missing_at_10"] or not scored["role_ok"]:
                    misses.append(
                        (
                            case["id"],
                            case["category"],
                            scored["missing_at_10"],
                            scored["role_ok"],
                        )
                    )

            metrics[mode] = {
                "recall_at_5": float(np.mean(r5_list)),
                "recall_at_10": float(np.mean(r10_list)),
                "mrr": float(np.mean(mrr_list)),
                "p50_ms": _percentile(lat_list, 50),
                "p95_ms": _percentile(lat_list, 95),
                "mean_ms": float(np.mean(lat_list)),
                "role_hits": role_hits,
                "role_total": role_total,
            }
            misses_by_mode[mode] = misses
    finally:
        embedder.unload()
        close_pool()

    # Print comparison table
    print("\n=== Retrieval Evaluation Summary (N={} queries, top_k={}) ===".format(len(cases), TOP_K))
    header = f"{'Mode':<10} {'Recall@5':>9} {'Recall@10':>10} {'MRR':>8} {'p50 ms':>9} {'p95 ms':>9} {'mean ms':>9}"
    print(header)
    print("-" * len(header))
    for mode in MODES:
        m = metrics[mode]
        print(
            f"{mode:<10} {m['recall_at_5']:>9.4f} {m['recall_at_10']:>10.4f} "
            f"{m['mrr']:>8.4f} {m['p50_ms']:>9.1f} {m['p95_ms']:>9.1f} {m['mean_ms']:>9.1f}"
        )

    for mode in MODES:
        m = metrics[mode]
        if m["role_total"] > 0:
            print(f"  [{mode}] required chunk_role hit rate: {m['role_hits']}/{m['role_total']}")
        if misses_by_mode[mode]:
            print(f"  [{mode}] misses/incomplete ({len(misses_by_mode[mode])}):")
            for qid, cat, missing, role_ok in misses_by_mode[mode]:
                role_note = "" if role_ok else " [missing expected chunk_role]"
                print(f"    - {qid} ({cat}): missing={missing}{role_note}")

    # Verification gate checks
    d = metrics["dense"]
    lx = metrics["lexical"]
    h = metrics["hybrid"]

    checks = [
        ("Hybrid Recall@5 >= Dense", h["recall_at_5"] >= d["recall_at_5"]),
        ("Hybrid Recall@5 >= Lexical", h["recall_at_5"] >= lx["recall_at_5"]),
        (
            "Hybrid Recall@5 beats best baseline (or ties at 1.0)",
            h["recall_at_5"] > max(d["recall_at_5"], lx["recall_at_5"])
            or h["recall_at_5"] == 1.0,
        ),
        ("Hybrid Recall@10 >= Dense", h["recall_at_10"] >= d["recall_at_10"]),
        ("Hybrid Recall@10 >= Lexical", h["recall_at_10"] >= lx["recall_at_10"]),
        ("Hybrid MRR >= Dense", h["mrr"] >= d["mrr"]),
        ("Hybrid MRR >= Lexical", h["mrr"] >= lx["mrr"]),
        ("Hybrid p95 latency < 300 ms", h["p95_ms"] < 300.0),
    ]

    print("\n=== Verification Gate 2.4 ===")
    all_ok = True
    for label, ok in checks:
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {label}")
        if not ok:
            all_ok = False

    return metrics, all_ok


def main() -> None:
    _, ok = evaluate()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
