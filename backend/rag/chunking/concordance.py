import json
from pathlib import Path
from typing import Any

from .config import ChunkingConfig
from .normalize import ACT_KEY_TO_CANONICAL
from .schemas import ConcordanceEdge

# Map Indian legacy act keys to their closest BD counterpart
_IN_OLD_TO_BD_ACT: dict[str, str] = {
    "in_ipc_1860": "penal_code_1860",
    "in_crpc_1973": "crpc_1898",
    "in_evidence_1872": "evidence_act_1872",
}


def _load_bd_sections(cfg: ChunkingConfig) -> dict[str, dict[str, str]]:
    """Map act_key -> {section_str: provision_id} for BD statutes."""
    mapping: dict[str, dict[str, str]] = {}
    for filename in cfg.statute_files_by_jurisdiction.get("BD", ()):
        path = cfg.statutes_dir / filename
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                act_key = r.get("act_key")
                sec = r.get("section")
                if act_key and sec:
                    mapping.setdefault(act_key, {})[str(sec).strip()] = r["id"]
    return mapping


def process_concordance(
    cfg: ChunkingConfig,
) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, Any]]:
    """
    Build normalized concordance edges linking IN legacy acts <-> IN 2023 acts
    and cross-linking BD equivalent provisions where sections match.

    Returns:
        by_statute_id: {statute_id: [concordance_edge_ids]}
        by_canonical_key: {canonical_section_key: [concordance_edge_ids]}
        stats: summary dict
    """
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    out_path = cfg.out_dir / "concordance_edges.jsonl"
    bd_sections = _load_bd_sections(cfg)

    by_statute_id: dict[str, list[str]] = {}
    by_canonical_key: dict[str, list[str]] = {}
    counts_by_table: dict[str, int] = {}
    counts_by_status: dict[str, int] = {}
    bd_linked = 0
    total = 0

    with out_path.open("w", encoding="utf-8") as out_f:
        for filename in cfg.concordance_files:
            path = cfg.concordance_dir / filename
            if not path.exists():
                continue
            with path.open("r", encoding="utf-8") as in_f:
                for line in in_f:
                    r = json.loads(line)
                    total += 1
                    tbl = r.get("table", path.stem)
                    st = r.get("status", "unclear")
                    counts_by_table[tbl] = counts_by_table.get(tbl, 0) + 1
                    counts_by_status[st] = counts_by_status.get(st, 0) + 1

                    old_act = r.get("old_act")
                    old_sec = r.get("old_section")
                    new_act = r.get("new_act")
                    new_sec = r.get("new_section")
                    old_sid = r.get("old_statute_id")
                    new_sid = r.get("new_statute_id")

                    canon_key: str | None = None
                    if old_act and old_sec and old_act in ACT_KEY_TO_CANONICAL:
                        canon_key = f"{ACT_KEY_TO_CANONICAL[old_act]}:{old_sec}"
                    elif new_act and new_sec and new_act in ACT_KEY_TO_CANONICAL:
                        canon_key = f"{ACT_KEY_TO_CANONICAL[new_act]}:{new_sec}"

                    bd_equiv_id: str | None = None
                    if old_act in _IN_OLD_TO_BD_ACT and old_sec:
                        bd_act = _IN_OLD_TO_BD_ACT[old_act]
                        bd_equiv_id = bd_sections.get(bd_act, {}).get(str(old_sec).strip())
                        if bd_equiv_id:
                            bd_linked += 1

                    edge = ConcordanceEdge(
                        id=r["id"],
                        table=tbl,
                        jurisdiction=r.get("jurisdiction", "IN"),
                        status=st,
                        old_act=old_act,
                        old_section=str(old_sec) if old_sec is not None else None,
                        old_provision=r.get("old_provision"),
                        old_title=r.get("old_title"),
                        old_statute_id=old_sid,
                        old_chapter=r.get("old_chapter"),
                        new_act=new_act,
                        new_section=str(new_sec) if new_sec is not None else None,
                        new_provision=r.get("new_provision"),
                        new_title=r.get("new_title"),
                        new_statute_id=new_sid,
                        new_chapter=r.get("new_chapter"),
                        canonical_section_key=canon_key,
                        bd_equivalent_provision_id=bd_equiv_id,
                        source_url=r.get("source_url"),
                        retrieved_at=r.get("retrieved_at"),
                        provenance=r.get("provenance"),
                    )
                    out_f.write(edge.model_dump_json() + "\n")

                    edge_id = edge.id
                    if new_sid:
                        by_statute_id.setdefault(new_sid, []).append(edge_id)
                    if old_sid:
                        by_statute_id.setdefault(old_sid, []).append(edge_id)
                    if bd_equiv_id:
                        by_statute_id.setdefault(bd_equiv_id, []).append(edge_id)
                    if canon_key:
                        by_canonical_key.setdefault(canon_key, []).append(edge_id)

    stats = {
        "total_edges": total,
        "bd_linked_edges": bd_linked,
        "by_table": counts_by_table,
        "by_status": counts_by_status,
        "output_file": str(out_path),
    }
    return by_statute_id, by_canonical_key, stats
