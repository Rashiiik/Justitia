import json
import re
from collections import Counter
from typing import Any

from .config import ChunkingConfig
from .normalize import (
    ACT_KEY_TO_CANONICAL,
    clean_for_embedding,
    detect_language,
    estimate_tokens_bge_m3,
    sha256_text,
    trim_span,
)
from .schemas import PassageChunk, ProvisionRecord, QuarantineRecord

# Human-readable Act display names
_ACT_DISPLAY: dict[str, str] = {
    "penal_code_1860": "Penal Code, 1860 (BD)",
    "crpc_1898": "Code of Criminal Procedure, 1898 (BD)",
    "evidence_act_1872": "Evidence Act, 1872 (BD)",
    "in_bns_2023": "Bharatiya Nyaya Sanhita, 2023 (IN)",
    "in_bnss_2023": "Bharatiya Nagarik Suraksha Sanhita, 2023 (IN)",
    "in_bsa_2023": "Bharatiya Sakshya Adhiniyam, 2023 (IN)",
    "pk_ppc_1860": "Pakistan Penal Code, 1860 (PK)",
    "pk_crpc_1898": "Code of Criminal Procedure, 1898 (PK)",
    "pk_qso_1984": "Qanun-e-Shahadat Order, 1984 (PK)",
}

_EFFECTIVE_FROM: dict[str, str | None] = {
    "in_bns_2023": "2024-07-01",
    "in_bnss_2023": "2024-07-01",
    "in_bsa_2023": "2024-07-01",
}

_ROLE_SHORT: dict[str, str] = {
    "statute_main": "main",
    "statute_exception": "exc",
    "statute_explanation": "exp",
    "statute_illustration": "ill",
    "statute_proviso": "prov",
    "statute_subsection": "sub",
    "statute_schedule": "sch",
    "statute_continuation": "cont",
    "statute_omitted": "omit",
}

# Structural legal split markers
_SCHEDULE_START_RE = re.compile(r"\b(THE\s+(?:FIRST|SECOND|THIRD)\s+SCHEDULE)\b")
_MAJOR_MARKER_RE = re.compile(
    r"(?:^|\n|\s{1,})(?=(?:Exception\s+\d*\s*[\.\-\u2014:]|Explanation\s*\d*\s*[\.\-\u2014:]|Illustrations?\s*[\.\-\u2014:]?))",
    re.IGNORECASE,
)
_PROVISO_MARKER_RE = re.compile(r"(?:^|\n|\s{1,})(?=Provided\s+(?:also\s+|further\s+)?that\b)", re.IGNORECASE)
_SUBSEC_MARKER_RE = re.compile(r"(?:^|\n|\s+)(?=\(\d+[A-Za-z]?\)\s)")
_CLAUSE_MARKER_RE = re.compile(r"(?:^|\n|\s+)(?=\([a-z]{1,3}\)\s|\([ivx]+\)\s)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[\.\?\!\u0964;])\s+")


def _classify_marker(snippet: str, default_role: str) -> str:
    head = snippet.lstrip()[:30].lower()
    if head.startswith("exception"):
        return "statute_exception"
    if head.startswith("explanation"):
        return "statute_explanation"
    if head.startswith("illustration"):
        return "statute_illustration"
    if head.startswith("provided"):
        return "statute_proviso"
    if re.match(r"^\(\d+[a-z]?\)\s", head):
        return "statute_subsection"
    return default_role


def _split_by_pattern(
    source: str, start: int, end: int, pattern: re.Pattern[str]
) -> list[tuple[int, int]]:
    segment = source[start:end]
    points = [0]
    for m in pattern.finditer(segment):
        pos = m.end()
        if pos > points[-1] and pos < len(segment):
            points.append(pos)
    points.append(len(segment))
    out: list[tuple[int, int]] = []
    for a, b in zip(points, points[1:]):
        s, e = trim_span(source, start + a, start + b)
        if e > s:
            out.append((s, e))
    return out


def _hard_split_span(
    source: str, start: int, end: int, max_tokens: int
) -> list[tuple[int, int]]:
    """Split an oversized span along whitespace/char boundaries strictly <= max_tokens."""
    spans: list[tuple[int, int]] = []
    cur = start
    while cur < end:
        cur, end_t = trim_span(source, cur, end)
        if cur >= end_t:
            break
        if estimate_tokens_bge_m3(source[cur:end_t]) <= max_tokens:
            spans.append((cur, end_t))
            break
        # Estimate char window proportionally
        total_toks = estimate_tokens_bge_m3(source[cur:end_t])
        approx_chars = max(200, int((end_t - cur) * (max_tokens * 0.90) / max(1, total_toks)))
        cut = min(end_t, cur + approx_chars)
        # Prefer breaking on newline or space near cut
        nl = source.rfind("\n", cur + approx_chars // 2, cut)
        sp = source.rfind(" ", cur + approx_chars // 2, cut)
        best = max(nl, sp)
        if best > cur:
            cut = best
        # Shrink slightly if still over max_tokens
        while cut > cur + 100 and estimate_tokens_bge_m3(source[cur:cut]) > max_tokens:
            cut = cur + int((cut - cur) * 0.85)
            sp2 = source.rfind(" ", cur + 50, cut)
            if sp2 > cur:
                cut = sp2
        s, e = trim_span(source, cur, cut)
        if e > s:
            spans.append((s, e))
            cur = e
        else:
            spans.append((cur, min(end_t, cur + 400)))
            cur = min(end_t, cur + 400)
    return spans


def _split_legal_span(
    source: str,
    start: int,
    end: int,
    default_role: str,
    cfg: ChunkingConfig,
    is_schedule: bool = False,
) -> list[tuple[int, int, str]]:
    """
    Recursively split source[start:end] into (s, e, role) tuples using legal
    structural boundaries, packing adjacent small units up to target_tokens.
    """
    s, e = trim_span(source, start, end)
    if e <= s:
        return []
    toks = estimate_tokens_bge_m3(source[s:e])
    if toks <= cfg.max_tokens:
        return [(s, e, "statute_schedule" if is_schedule else default_role)]

    if is_schedule:
        # Schedules are tabular; split by line/paragraph boundaries then pack
        raw_parts = _split_by_pattern(source, s, e, re.compile(r"\n+"))
        if len(raw_parts) <= 1:
            raw_parts = _hard_split_span(source, s, e, cfg.max_tokens)
        return _pack_spans(source, raw_parts, "statute_schedule", cfg, allow_mix=True)

    # Priority 1: Exception / Explanation / Illustration
    parts = _split_by_pattern(source, s, e, _MAJOR_MARKER_RE)
    if len(parts) > 1:
        results: list[tuple[int, int, str]] = []
        for ps, pe in parts:
            role = _classify_marker(source[ps:pe], default_role)
            if estimate_tokens_bge_m3(source[ps:pe]) > cfg.max_tokens:
                results.extend(_split_legal_span(source, ps, pe, role, cfg))
            else:
                results.append((ps, pe, role))
        return _merge_tiny_role_chunks(source, results, cfg)

    # Priority 2: Provided that
    parts = _split_by_pattern(source, s, e, _PROVISO_MARKER_RE)
    if len(parts) > 1:
        results = []
        for ps, pe in parts:
            role = _classify_marker(source[ps:pe], default_role)
            if estimate_tokens_bge_m3(source[ps:pe]) > cfg.max_tokens:
                results.extend(_split_legal_span(source, ps, pe, role, cfg))
            else:
                results.append((ps, pe, role))
        return _merge_tiny_role_chunks(source, results, cfg)

    # Priority 3: Numbered sub-sections (1), (2), ...
    parts = _split_by_pattern(source, s, e, _SUBSEC_MARKER_RE)
    if len(parts) > 1:
        packed = _pack_spans(source, parts, "statute_subsection", cfg, allow_mix=False)
        out: list[tuple[int, int, str]] = []
        for ps, pe, role in packed:
            if estimate_tokens_bge_m3(source[ps:pe]) > cfg.max_tokens:
                out.extend(_split_clauses_or_sentences(source, ps, pe, role, cfg))
            else:
                out.append((ps, pe, role))
        return out

    return _split_clauses_or_sentences(source, s, e, default_role, cfg)


def _split_clauses_or_sentences(
    source: str, start: int, end: int, role: str, cfg: ChunkingConfig
) -> list[tuple[int, int, str]]:
    # Priority 4: Lettered clauses (a), (b), ...
    parts = _split_by_pattern(source, start, end, _CLAUSE_MARKER_RE)
    if len(parts) <= 1:
        parts = _split_by_pattern(source, start, end, _SENTENCE_SPLIT_RE)
    if len(parts) <= 1:
        parts = _hard_split_span(source, start, end, cfg.max_tokens)
        return [(ps, pe, role) for ps, pe in parts]

    packed = _pack_spans(source, parts, role, cfg, allow_mix=True)
    out: list[tuple[int, int, str]] = []
    for ps, pe, r in packed:
        if estimate_tokens_bge_m3(source[ps:pe]) > cfg.max_tokens:
            for hs, he in _hard_split_span(source, ps, pe, cfg.max_tokens):
                out.append((hs, he, r))
        else:
            out.append((ps, pe, r))
    return out


def _pack_spans(
    source: str,
    parts: list[tuple[int, int]],
    role: str,
    cfg: ChunkingConfig,
    allow_mix: bool = False,
) -> list[tuple[int, int, str]]:
    packed: list[tuple[int, int, str]] = []
    cur_s: int | None = None
    cur_e: int | None = None
    for ps, pe in parts:
        if cur_s is None:
            cur_s, cur_e = ps, pe
            continue
        merged_toks = estimate_tokens_bge_m3(source[cur_s:pe])
        if merged_toks <= cfg.target_tokens:
            cur_e = pe
        else:
            s, e = trim_span(source, cur_s, cur_e)
            if e > s:
                packed.append((s, e, role))
            cur_s, cur_e = ps, pe
    if cur_s is not None and cur_e is not None:
        s, e = trim_span(source, cur_s, cur_e)
        if e > s:
            packed.append((s, e, role))
    return packed


def _merge_tiny_role_chunks(
    source: str, items: list[tuple[int, int, str]], cfg: ChunkingConfig
) -> list[tuple[int, int, str]]:
    if not items:
        return []
    merged: list[tuple[int, int, str]] = [items[0]]
    for s, e, role in items[1:]:
        ps, pe, prole = merged[-1]
        cur_toks = estimate_tokens_bge_m3(source[s:e])
        prev_toks = estimate_tokens_bge_m3(source[ps:pe])
        combined_toks = estimate_tokens_bge_m3(source[ps:e])
        # Merge adjacent chunks if one is tiny and combined fits target_tokens
        if (cur_toks < cfg.min_tokens or prev_toks < cfg.min_tokens) and combined_toks <= cfg.target_tokens:
            keep_role = prole if prole != "statute_main" else role
            merged[-1] = (ps, e, keep_role)
        else:
            merged.append((s, e, role))
    return merged


def _split_schedules(text: str) -> list[tuple[int, int, bool, str]]:
    """
    Detect trailing Schedules concatenated into a section (e.g., in_bnss_2023:s531).
    Returns list of (start, end, is_schedule, label).
    """
    matches = list(_SCHEDULE_START_RE.finditer(text))
    if not matches or len(text) < 10000:
        return [(0, len(text), False, "")]
    # Only treat as trailing schedule if first match is past initial text
    if matches[0].start() < 200:
        return [(0, len(text), False, "")]
    parts: list[tuple[int, int, bool, str]] = []
    parts.append((0, matches[0].start(), False, ""))
    for i, m in enumerate(matches):
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        parts.append((m.start(), seg_end, True, m.group(1).title()))
    return parts


def _build_citation_display(
    act_key: str,
    unit: str,
    section: str | None,
    title: str | None,
    role: str,
    cont_title: str | None = None,
    schedule_label: str = "",
) -> str:
    act_disp = _ACT_DISPLAY.get(act_key, act_key)
    unit_abbr = "Art." if unit == "article" else "s."
    sec_part = f"{unit_abbr} {section}" if section else (title or "Unnumbered provision")
    suffix = ""
    if role == "statute_schedule" and schedule_label:
        suffix = f" ({schedule_label})"
    elif role == "statute_exception":
        suffix = " (Exception)"
    elif role == "statute_explanation":
        suffix = " (Explanation)"
    elif role == "statute_illustration":
        suffix = " (Illustration)"
    elif role == "statute_proviso":
        suffix = " (Proviso)"
    elif cont_title:
        suffix = f" [{cont_title}]"
    return f"{act_disp}, {sec_part}{suffix}"


def _section_slug(row: dict[str, Any], section: str | None) -> str:
    if section:
        return re.sub(r"[^A-Za-z0-9]+", "_", str(section)).strip("_")
    rid = row.get("id", "unknown")
    return rid.split(":", 1)[-1].replace("~", "_")


def process_statutes(
    cfg: ChunkingConfig,
    conc_by_statute_id: dict[str, list[str]],
    conc_by_canon_key: dict[str, list[str]],
) -> tuple[list[QuarantineRecord], dict[str, Any]]:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    prov_path = cfg.out_dir / "provisions.jsonl"
    chunks_path = cfg.out_dir / "statute_chunks.jsonl"

    quarantine: list[QuarantineRecord] = []
    role_counts: Counter[str] = Counter()
    jur_counts: Counter[str] = Counter()
    lang_counts: Counter[str] = Counter()
    act_chunk_counts: Counter[str] = Counter()
    token_counts: list[int] = []
    total_provisions = 0
    total_chunks = 0
    continuations_stitched = 0
    omitted_no_text = 0

    with prov_path.open("w", encoding="utf-8") as prov_f, chunks_path.open(
        "w", encoding="utf-8"
    ) as chunk_f:
        for path in cfg.active_statute_files():
            with path.open("r", encoding="utf-8") as f:
                rows = [json.loads(line) for line in f]

            # Separate parent rows and continuation rows
            parents: dict[str, dict[str, Any]] = {}
            by_sec: dict[str, str] = {}
            ordered_parents: list[dict[str, Any]] = []
            continuations: list[tuple[str, dict[str, Any]]] = []

            for r in rows:
                cont_of = r.get("continuation_of")
                if cont_of:
                    continuations.append((str(cont_of), r))
                else:
                    rid = r["id"]
                    parents[rid] = r
                    ordered_parents.append(r)
                    if r.get("section") is not None:
                        by_sec[str(r["section"])] = rid

            # Attach continuation rows to their parent provision_id
            cont_map: dict[str, list[dict[str, Any]]] = {}
            for cont_of, r in continuations:
                parent_id = by_sec.get(cont_of) or (cont_of if cont_of in parents else None)
                if parent_id:
                    cont_map.setdefault(parent_id, []).append(r)
                    continuations_stitched += 1
                else:
                    # Orphan continuation -> treat as standalone parent
                    parents[r["id"]] = r
                    ordered_parents.append(r)

            for r in ordered_parents:
                act_key = r["act_key"]
                jur = r["jurisdiction"]
                unit = r.get("unit", "section")
                sec = str(r["section"]) if r.get("section") is not None else None
                title = (r.get("title") or "").strip() or None
                chapter = (r.get("chapter") or "").strip() or None
                status = r.get("status", "in_force")
                parse_ok = bool(r.get("parse_ok", True))
                retrieved_at = r.get("retrieved_at")
                ret_date = (retrieved_at or "")[:10] or "unknown"
                provision_id = r["id"]
                version_id = f"{provision_id}@{ret_date}"
                canon_act = ACT_KEY_TO_CANONICAL.get(act_key, act_key)
                canon_key = f"{canon_act}:{sec}" if sec else None
                authority_tier = "bd_statute" if jur == "BD" else ("in_statute_2023" if jur == "IN" else "pk_statute")
                cont_rows = cont_map.get(provision_id, [])

                conc_ids: list[str] = list(conc_by_statute_id.get(provision_id, []))
                if not conc_ids and canon_key:
                    conc_ids = list(conc_by_canon_key.get(canon_key, []))

                raw_text = r.get("text") or ""
                has_text = bool(raw_text.strip()) or any((c.get("text") or "").strip() for c in cont_rows)

                # Emit quarantine record only for unexpected parse failure with empty text
                if not has_text and not parse_ok and status != "omitted":
                    quarantine.append(
                        QuarantineRecord(
                            doc_id=provision_id,
                            source_file=path.name,
                            jurisdiction=jur,
                            reason="statute_empty_parse_error",
                            details={"title": title, "status": status},
                        )
                    )

                if status == "omitted" and not has_text:
                    omitted_no_text += 1

                # Build chunks for parent row + any continuation rows
                emitted_chunks: list[PassageChunk] = []
                sec_slug = _section_slug(r, sec)
                global_idx = 0

                def _emit_chunks_for_row(
                    src_row: dict[str, Any],
                    is_cont: bool,
                ) -> None:
                    nonlocal global_idx
                    src_text = src_row.get("text") or ""
                    if not src_text.strip():
                        return
                    src_id = src_row["id"]
                    cont_title = (src_row.get("title") or "").strip() if is_cont else None
                    # Detect embedded schedules in oversized sections
                    schedule_parts = _split_schedules(src_text)
                    for part_s, part_e, is_sched, sched_label in schedule_parts:
                        default_role = (
                            "statute_omitted"
                            if status == "omitted"
                            else ("statute_continuation" if is_cont else "statute_main")
                        )
                        spans = _split_legal_span(
                            src_text,
                            part_s,
                            part_e,
                            default_role=default_role,
                            cfg=cfg,
                            is_schedule=is_sched,
                        )
                        for cs, ce, role in spans:
                            # Refine role for BD continuation rows containing Exceptions/Explanations
                            if is_cont and role == "statute_continuation":
                                head_low = src_text[cs:ce].lstrip()[:40].lower()
                                if "exception 1" in head_low or head_low.startswith("when culpable homicide"):
                                    role = "statute_exception"
                            verbatim = src_text[cs:ce]
                            toks = estimate_tokens_bge_m3(verbatim)
                            lang = detect_language(verbatim)
                            role_short = _ROLE_SHORT.get(role, "part")
                            cont_suffix = f"_{src_id.split('~')[-1]}" if is_cont and "~" in src_id else ""
                            passage_id = f"st:{act_key}:{sec_slug}{cont_suffix}:{role_short}:{global_idx:02d}"
                            cit_disp = _build_citation_display(
                                act_key=act_key,
                                unit=unit,
                                section=sec,
                                title=title,
                                role=role,
                                cont_title=cont_title,
                                schedule_label=sched_label,
                            )
                            header_bits = [cit_disp]
                            if title and (not sec or title not in cit_disp):
                                header_bits.append(title)
                            if chapter:
                                header_bits.append(chapter)
                            if status == "omitted":
                                header_bits.append("[OMITTED]")
                            embed_text = " | ".join(header_bits) + "\n" + clean_for_embedding(verbatim)

                            chunk = PassageChunk(
                                passage_id=passage_id,
                                doc_id=provision_id,
                                source_type="statute",
                                library_scope="shared_base",
                                case_id=None,
                                jurisdiction=jur,
                                authority_tier=authority_tier,
                                language=lang,
                                text=verbatim,
                                embed_text=embed_text,
                                source_record_id=src_id,
                                source_field="text",
                                char_start=cs,
                                char_end=ce,
                                text_sha256=sha256_text(verbatim),
                                chunk_index=global_idx,
                                token_count_est=toks,
                                chunk_role=role,
                                is_authoritative_court_text=True,
                                is_disposition=False,
                                citation_display=cit_disp,
                                citation_meta={
                                    "act_key": act_key,
                                    "act_title": r.get("act_title"),
                                    "unit": unit,
                                    "section": sec,
                                    "title": title,
                                    "chapter": chapter,
                                    "continuation_title": cont_title,
                                    "schedule_label": sched_label or None,
                                    "status": status,
                                    "effective_from": _EFFECTIVE_FROM.get(act_key),
                                    "version_note": r.get("version_note"),
                                    "source_url": src_row.get("source_url"),
                                    "concordance_ids": conc_ids,
                                },
                                provision_id=provision_id,
                                version_id=version_id,
                                canonical_section_keys=[canon_key] if canon_key else [],
                                doc_statute_keys=[canon_key] if canon_key else [],
                                cited_cases_chunk=[],
                                outcome_tags=[],
                                year=None,
                                ocr_quality=None,
                            )
                            emitted_chunks.append(chunk)
                            global_idx += 1

                _emit_chunks_for_row(r, is_cont=False)
                for cr in cont_rows:
                    _emit_chunks_for_row(cr, is_cont=True)

                prov_rec = ProvisionRecord(
                    provision_id=provision_id,
                    version_id=version_id,
                    act_key=act_key,
                    act_title=r.get("act_title", act_key),
                    canonical_act=canon_act,
                    canonical_section_key=canon_key,
                    jurisdiction=jur,
                    authority_tier=authority_tier,
                    unit=unit,
                    section=sec,
                    title=title,
                    chapter=chapter,
                    status=status,
                    act_status=r.get("act_status"),
                    effective_from=_EFFECTIVE_FROM.get(act_key),
                    effective_to=None,
                    retrieved_at=retrieved_at,
                    version_note=r.get("version_note"),
                    source_url=r.get("source_url"),
                    sha256=r.get("sha256"),
                    parse_ok=parse_ok,
                    has_text=has_text,
                    amendment_footnotes=r.get("footnotes") or [],
                    amended_text_markers=r.get("amended_text_markers") or [],
                    concordance_ids=conc_ids,
                    continuation_urls=[c.get("source_url") for c in cont_rows if c.get("source_url")],
                    continuation_ids=[c["id"] for c in cont_rows],
                    chunk_count=len(emitted_chunks),
                )
                prov_f.write(prov_rec.model_dump_json() + "\n")
                total_provisions += 1

                for ch in emitted_chunks:
                    chunk_f.write(ch.model_dump_json() + "\n")
                    total_chunks += 1
                    role_counts[ch.chunk_role] += 1
                    jur_counts[ch.jurisdiction] += 1
                    lang_counts[ch.language] += 1
                    act_chunk_counts[act_key] += 1
                    token_counts.append(ch.token_count_est)

    stats = {
        "total_provisions": total_provisions,
        "total_chunks": total_chunks,
        "continuations_stitched": continuations_stitched,
        "omitted_no_text": omitted_no_text,
        "quarantined": len(quarantine),
        "by_jurisdiction": dict(jur_counts),
        "by_act_chunks": dict(act_chunk_counts),
        "by_role": dict(role_counts),
        "by_language": dict(lang_counts),
        "token_stats": _token_stats(token_counts),
        "provisions_file": str(prov_path),
        "chunks_file": str(chunks_path),
    }
    return quarantine, stats


def _token_stats(vals: list[int]) -> dict[str, int]:
    if not vals:
        return {"min": 0, "p50": 0, "p90": 0, "p99": 0, "max": 0}
    s = sorted(vals)
    n = len(s)
    return {
        "min": s[0],
        "p50": s[int(n * 0.50)],
        "p90": s[min(n - 1, int(n * 0.90))],
        "p99": s[min(n - 1, int(n * 0.99))],
        "max": s[-1],
        "gt_620": sum(1 for x in s if x > 620),
    }
