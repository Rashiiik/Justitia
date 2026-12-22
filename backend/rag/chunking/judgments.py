import json
import re
from collections import Counter
from typing import Any, Optional

from .config import ChunkingConfig
from .normalize import (
    clean_for_embedding,
    detect_language,
    estimate_tokens_bge_m3,
    extract_chunk_cited_cases,
    extract_chunk_statute_keys,
    extract_year,
    is_bijoy_ansi,
    normalize_statute_refs,
    sha256_text,
    trim_span,
)
from .schemas import DocumentRecord, PassageChunk, QuarantineRecord

# Secondary paragraph & sentence splitters
_PAREN_PARA_RE = re.compile(r"(?:^|\n)\s*\((\d{1,3})\)\s+")
_NUM_PARA_RE = re.compile(r"(?:^|\n)\s*(\d{1,3})\.\s+(?=[A-Z\u0980-\u09FF\"'\(\[])")
_BLANK_LINE_RE = re.compile(r"\n\s*\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[\.\?\!\u0964])\s+")


def _authority_tier(jur: str, division: Optional[str]) -> str:
    if jur == "BD":
        if division == "AD":
            return "bd_ad"
        if division == "HCD":
            return "bd_hcd"
        return "bd_sc"
    return "in_sc_persuasive"


def _build_case_title(r: dict[str, Any]) -> str:
    title = (r.get("title") or "").strip()
    if title:
        return re.sub(r"\s+", " ", title)
    parties = r.get("parties") or []
    if len(parties) >= 2:
        p0 = (parties[0].get("name") or "").strip()
        p1 = (parties[1].get("name") or "").strip()
        if p0 and p1:
            return f"{p0} v. {p1}"
    cn = (r.get("case_number") or "").strip()
    if cn:
        return cn
    return r.get("file") or r["id"]


def _build_doc_citation(
    r: dict[str, Any], case_title: str, jur: str, division: Optional[str], year: Optional[int]
) -> str:
    cit = (r.get("citation") or "").strip()
    nc = (r.get("neutral_citation") or "").strip()
    cn = (r.get("case_number") or "").strip()
    if jur == "BD":
        court_tag = f"BD SC-{division}" if division else "BD SC"
        ref_part = cn or (r.get("judgment_date") or "")
        yr_part = f", {year}" if year else ""
        if ref_part:
            return f"{case_title}, {ref_part} ({court_tag}{yr_part})"
        return f"{case_title} ({court_tag}{yr_part})"
    # IN
    bits = [case_title]
    if cit:
        bits.append(cit)
    if nc:
        bits.append(f"[{nc}]")
    court_tag = "IN SC"
    if year and not cit and not nc:
        court_tag = f"IN SC, {year}"
    return f"{', '.join(bits)} ({court_tag})"


def _chunk_citation_display(
    doc_citation: str,
    para_start: Optional[int],
    para_end: Optional[int],
    is_headnote: bool = False,
) -> str:
    if is_headnote:
        return f"{doc_citation} [Editorial Headnote — not court text]"
    if para_start is not None and para_end is not None:
        if para_start == para_end:
            return f"{doc_citation}, para. {para_start}"
        return f"{doc_citation}, paras. {para_start}-{para_end}"
    return doc_citation


def _find_disposition_span(body: str, disposition: Optional[str]) -> Optional[tuple[int, int]]:
    if not body or not disposition:
        return None
    disp = disposition.strip()
    if len(disp) < 20:
        return None
    probe = disp[:80]
    idx = body.rfind(probe, max(0, len(body) - max(6000, len(disp) * 3)))
    if idx == -1:
        # Try normalized whitespace probe from last 200 chars of disp
        tail_probe = disp[-60:]
        idx_tail = body.rfind(tail_probe, max(0, len(body) - 8000))
        if idx_tail == -1:
            return None
        return (max(0, idx_tail - len(disp)), min(len(body), idx_tail + len(tail_probe)))
    return (idx, min(len(body), idx + len(disp)))


def validate_paragraph_spans(
    body: str, spans: list[dict[str, Any]] | None
) -> bool:
    """
    Accept enriched paragraph_spans ONLY when reliable:
    - at least 3 spans
    - all valid [start, end] inside body and monotonic
    - first span starts near the top (<= max(2000, 25% of body))
    - total covered chars >= 70% of body
    """
    if not spans or len(spans) < 3 or not body:
        return False
    n = len(body)
    first_start = spans[0].get("start")
    if not isinstance(first_start, int) or first_start < 0 or first_start > max(2000, int(0.25 * n)):
        return False
    prev_end = -1
    covered = 0
    for sp in spans:
        s = sp.get("start")
        e = sp.get("end")
        if not isinstance(s, int) or not isinstance(e, int):
            return False
        if s < 0 or e > n or e <= s:
            return False
        if s < prev_end - 5:
            return False
        covered += e - max(s, prev_end)
        prev_end = max(prev_end, e)
    return (covered / n) >= 0.70


def _split_oversized_unit(
    text: str, start: int, end: int, para_num: Optional[int], cfg: ChunkingConfig
) -> list[tuple[int, int, Optional[int]]]:
    """Split a single paragraph/unit exceeding max_tokens while keeping para_num."""
    s, e = trim_span(text, start, end)
    if e <= s:
        return []
    if estimate_tokens_bge_m3(text[s:e]) <= cfg.max_tokens:
        return [(s, e, para_num)]

    # Try blank lines -> sentences -> single newlines -> hard split
    sub_spans: list[tuple[int, int]] = []
    for pat in (_BLANK_LINE_RE, _SENTENCE_SPLIT_RE, re.compile(r"\n+")):
        pts = [0]
        seg = text[s:e]
        for m in pat.finditer(seg):
            pos = m.end()
            if pos > pts[-1] and pos < len(seg):
                pts.append(pos)
        pts.append(len(seg))
        if len(pts) > 2:
            tmp: list[tuple[int, int]] = []
            for a, b in zip(pts, pts[1:]):
                ts, te = trim_span(text, s + a, s + b)
                if te > ts:
                    tmp.append((ts, te))
            if tmp and all(estimate_tokens_bge_m3(text[ts:te]) <= cfg.max_tokens for ts, te in tmp):
                sub_spans = tmp
                break
            if pat is _SENTENCE_SPLIT_RE and len(tmp) > 1:
                sub_spans = tmp
                break

    if not sub_spans:
        sub_spans = [(s, e)]

    # Recursively hard-split any still-oversized sub-span
    final_subs: list[tuple[int, int]] = []
    for ts, te in sub_spans:
        if estimate_tokens_bge_m3(text[ts:te]) <= cfg.max_tokens:
            final_subs.append((ts, te))
        else:
            cur = ts
            while cur < te:
                cur, te_t = trim_span(text, cur, te)
                if cur >= te_t:
                    break
                toks = estimate_tokens_bge_m3(text[cur:te_t])
                if toks <= cfg.max_tokens:
                    final_subs.append((cur, te_t))
                    break
                approx = max(200, int((te_t - cur) * (cfg.max_tokens * 0.90) / max(1, toks)))
                cut = min(te_t, cur + approx)
                sp = max(text.rfind("\n", cur + approx // 2, cut), text.rfind(" ", cur + approx // 2, cut))
                if sp > cur:
                    cut = sp
                while cut > cur + 100 and estimate_tokens_bge_m3(text[cur:cut]) > cfg.max_tokens:
                    cut = cur + int((cut - cur) * 0.85)
                    sp2 = text.rfind(" ", cur + 50, cut)
                    if sp2 > cur:
                        cut = sp2
                hs, he = trim_span(text, cur, cut)
                if he > hs:
                    final_subs.append((hs, he))
                    cur = he
                else:
                    nxt = min(te_t, cur + 400)
                    final_subs.append((cur, nxt))
                    cur = nxt

    return [(fs, fe, para_num) for fs, fe in final_subs]


def _extract_body_units(
    body: str, raw_spans: list[dict[str, Any]] | None, cfg: ChunkingConfig
) -> tuple[list[tuple[int, int, Optional[int]]], str]:
    """
    Build ordered atomic units (start, end, para_num) covering body.
    Returns (units, strategy_name).
    """
    n = len(body)
    atomic: list[tuple[int, int, Optional[int]]] = []

    if validate_paragraph_spans(body, raw_spans):
        strategy = "enriched_spans"
        cursor = 0
        for sp in raw_spans or []:
            s, e = sp["start"], sp["end"]
            pnum = sp.get("n")
            if isinstance(pnum, str) and pnum.isdigit():
                pnum = int(pnum)
            elif not isinstance(pnum, int):
                pnum = None
            # Preserve meaningful preamble or inter-span gaps
            if s - cursor > 80:
                gs, ge = trim_span(body, cursor, s)
                if ge > gs:
                    atomic.extend(_split_oversized_unit(body, gs, ge, None, cfg))
            us, ue = trim_span(body, s, e)
            if ue > us:
                atomic.extend(_split_oversized_unit(body, us, ue, pnum, cfg))
            cursor = max(cursor, e)
        if n - cursor > 80:
            ts, te = trim_span(body, cursor, n)
            if te > ts:
                atomic.extend(_split_oversized_unit(body, ts, te, None, cfg))
        return atomic, strategy

    # Fallback 1: parenthesized numbered paragraphs (1), (2), ...
    matches = list(_PAREN_PARA_RE.finditer(body))
    if len(matches) >= 3:
        strategy = "paren_para_regex"
        if matches[0].start() > 80:
            gs, ge = trim_span(body, 0, matches[0].start())
            if ge > gs:
                atomic.extend(_split_oversized_unit(body, gs, ge, None, cfg))
        for i, m in enumerate(matches):
            seg_end = matches[i + 1].start() if i + 1 < len(matches) else n
            pnum = int(m.group(1))
            us, ue = trim_span(body, m.start(), seg_end)
            if ue > us:
                atomic.extend(_split_oversized_unit(body, us, ue, pnum, cfg))
        return atomic, strategy

    # Fallback 2: blank-line paragraph splits
    pts = [0]
    for m in _BLANK_LINE_RE.finditer(body):
        pos = m.end()
        if pos > pts[-1] and pos < n:
            pts.append(pos)
    pts.append(n)
    if len(pts) >= 3:
        strategy = "blank_line_split"
        for a, b in zip(pts, pts[1:]):
            us, ue = trim_span(body, a, b)
            if ue > us:
                atomic.extend(_split_oversized_unit(body, us, ue, None, cfg))
        return atomic, strategy

    # Fallback 3: sentence/newline recursive split
    strategy = "sentence_fallback"
    atomic.extend(_split_oversized_unit(body, 0, n, None, cfg))
    return atomic, strategy


def _pack_units_contiguous(
    source: str,
    units: list[tuple[int, int, Optional[int]]],
    cfg: ChunkingConfig,
    enable_overlap: bool = True,
) -> list[tuple[int, int, Optional[int], Optional[int]]]:
    """
    Greedily pack consecutive atomic units (s, e, para_num) into contiguous
    windows so source[chunk_s:chunk_e] is ALWAYS an exact verbatim slice.
    Uses 1 short trailing unit overlap (<= overlap_para_max_tokens) when possible.
    """
    if not units:
        return []
    chunks: list[tuple[int, int, Optional[int], Optional[int]]] = []
    i = 0
    total = len(units)
    while i < total:
        win_start = i
        win_end = i
        cs = units[win_start][0]
        ce = units[win_end][1]
        while win_end + 1 < total:
            nxt_e = units[win_end + 1][1]
            cand_toks = estimate_tokens_bge_m3(source[cs:nxt_e])
            if cand_toks <= cfg.target_tokens:
                win_end += 1
                ce = nxt_e
            elif cand_toks <= cfg.max_tokens and estimate_tokens_bge_m3(source[cs:ce]) < cfg.min_tokens:
                win_end += 1
                ce = nxt_e
            else:
                break

        s, e = trim_span(source, cs, ce)
        if e > s:
            pnums = [u[2] for u in units[win_start : win_end + 1] if u[2] is not None]
            p_start = min(pnums) if pnums else None
            p_end = max(pnums) if pnums else None
            chunks.append((s, e, p_start, p_end))

        # Advance index with optional 1-unit trailing overlap
        nxt_i = win_end + 1
        if (
            enable_overlap
            and nxt_i < total
            and win_end > win_start
        ):
            last_u = units[win_end]
            last_toks = estimate_tokens_bge_m3(source[last_u[0] : last_u[1]])
            if last_toks <= cfg.overlap_para_max_tokens:
                nxt_cs = last_u[0]
                nxt_ce = units[nxt_i][1]
                if estimate_tokens_bge_m3(source[nxt_cs:nxt_ce]) <= cfg.max_tokens:
                    nxt_i = win_end
        i = nxt_i
    return chunks


def _chunk_headnote(
    headnote: str, cfg: ChunkingConfig
) -> list[tuple[int, int, Optional[int], Optional[int]]]:
    units = _extract_body_units(headnote, None, cfg)[0]
    return _pack_units_contiguous(headnote, units, cfg, enable_overlap=True)


def process_judgments(
    cfg: ChunkingConfig,
    jurisdiction: str,
    limit: Optional[int] = None,
) -> tuple[list[QuarantineRecord], dict[str, Any]]:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    in_path = cfg.judgments_enriched_dir / f"{jurisdiction}.jsonl"
    jur_low = jurisdiction.lower()
    docs_path = cfg.out_dir / f"judgment_docs_{jur_low}.jsonl"
    chunks_path = cfg.out_dir / f"judgment_chunks_{jur_low}.jsonl"

    quarantine: list[QuarantineRecord] = []
    strategy_counts: Counter[str] = Counter()
    role_counts: Counter[str] = Counter()
    tier_counts: Counter[str] = Counter()
    lang_counts: Counter[str] = Counter()
    token_counts: list[int] = []
    total_docs = 0
    total_body_chunks = 0
    total_headnote_chunks = 0
    total_disposition_chunks = 0
    total_seen = 0

    with in_path.open("r", encoding="utf-8") as in_f, docs_path.open(
        "w", encoding="utf-8"
    ) as doc_f, chunks_path.open("w", encoding="utf-8") as chunk_f:
        for line in in_f:
            if limit is not None and total_seen >= limit:
                break
            total_seen += 1
            r = json.loads(line)
            doc_id = r["id"]
            src_file = r.get("file") or ""
            oq = r.get("ocr_quality")
            body = r.get("body") or ""
            headnote = r.get("headnote") or ""

            # Quality gate
            if not body.strip():
                quarantine.append(
                    QuarantineRecord(
                        doc_id=doc_id,
                        source_file=src_file,
                        jurisdiction=jurisdiction,
                        reason="empty_body",
                        ocr_quality=oq,
                    )
                )
                continue
            if is_bijoy_ansi(body):
                quarantine.append(
                    QuarantineRecord(
                        doc_id=doc_id,
                        source_file=src_file,
                        jurisdiction=jurisdiction,
                        reason="bijoy_ansi_encoding",
                        ocr_quality=oq,
                        details={"declared_language": r.get("language")},
                    )
                )
                continue
            if oq is not None and oq < cfg.ocr_quality_min:
                quarantine.append(
                    QuarantineRecord(
                        doc_id=doc_id,
                        source_file=src_file,
                        jurisdiction=jurisdiction,
                        reason="low_ocr_quality",
                        ocr_quality=oq,
                        details={"threshold": cfg.ocr_quality_min},
                    )
                )
                continue

            division = r.get("division")
            tier = _authority_tier(jurisdiction, division)
            case_title = _build_case_title(r)
            year = extract_year(r.get("year"), r.get("judgment_date"), r.get("case_numbers"))
            doc_cit = _build_doc_citation(r, case_title, jurisdiction, division, year)
            doc_statute_keys = normalize_statute_refs(r.get("statute_refs"))
            cited_cases = r.get("cited_cases") or []
            outcome_tags = r.get("outcome_tags") or []
            disp_text = r.get("disposition")
            disp_span = _find_disposition_span(body, disp_text)
            doc_lang = detect_language(body[:6000])

            # 1. Headnote chunks (non-authoritative editorial text)
            hn_chunks_emitted = 0
            if headnote.strip():
                hn_windows = _chunk_headnote(headnote, cfg)
                for h_idx, (cs, ce, _, _) in enumerate(hn_windows):
                    verbatim = headnote[cs:ce]
                    toks = estimate_tokens_bge_m3(verbatim)
                    lang = detect_language(verbatim)
                    pid = f"jdg:{doc_id.split(':', 1)[-1]}:hn:{h_idx:03d}"
                    cit_disp = _chunk_citation_display(doc_cit, None, None, is_headnote=True)
                    embed_text = (
                        f"{cit_disp} | Editorial Headnote (not court words)\n"
                        + clean_for_embedding(verbatim)
                    )
                    chunk = PassageChunk(
                        passage_id=pid,
                        doc_id=doc_id,
                        source_type="judgment",
                        library_scope="shared_base",
                        case_id=None,
                        jurisdiction=jurisdiction,
                        authority_tier=tier,
                        language=lang,
                        text=verbatim,
                        embed_text=embed_text,
                        source_record_id=doc_id,
                        source_field="headnote",
                        char_start=cs,
                        char_end=ce,
                        text_sha256=sha256_text(verbatim),
                        chunk_index=h_idx,
                        token_count_est=toks,
                        chunk_role="judgment_headnote",
                        is_authoritative_court_text=False,
                        is_disposition=False,
                        citation_display=cit_disp,
                        citation_meta={
                            "case_title": case_title,
                            "court": r.get("court"),
                            "division": division,
                            "case_number": r.get("case_number"),
                            "citation": r.get("citation"),
                            "neutral_citation": r.get("neutral_citation"),
                            "judgment_date": r.get("judgment_date"),
                            "year": year,
                            "headnote_note": r.get("headnote_note"),
                            "source_url": r.get("source_url"),
                        },
                        canonical_section_keys=extract_chunk_statute_keys(verbatim, doc_statute_keys),
                        doc_statute_keys=doc_statute_keys,
                        cited_cases_chunk=extract_chunk_cited_cases(verbatim, cited_cases),
                        outcome_tags=outcome_tags,
                        year=year,
                        ocr_quality=oq,
                    )
                    chunk_f.write(chunk.model_dump_json() + "\n")
                    hn_chunks_emitted += 1
                    total_headnote_chunks += 1
                    role_counts["judgment_headnote"] += 1
                    tier_counts[tier] += 1
                    lang_counts[lang] += 1
                    token_counts.append(toks)

            # 2. Body chunks (authoritative court text)
            units, strategy = _extract_body_units(body, r.get("paragraph_spans"), cfg)
            body_windows = _pack_units_contiguous(body, units, cfg, enable_overlap=True)
            strategy_counts[strategy] += 1
            body_chunks_emitted = 0
            for b_idx, (cs, ce, p_start, p_end) in enumerate(body_windows):
                verbatim = body[cs:ce]
                toks = estimate_tokens_bge_m3(verbatim)
                lang = detect_language(verbatim)
                is_disp = False
                if disp_span is not None:
                    ds, de = disp_span
                    if cs < de and ce > ds:
                        is_disp = True
                pid = f"jdg:{doc_id.split(':', 1)[-1]}:body:{b_idx:04d}"
                cit_disp = _chunk_citation_display(doc_cit, p_start, p_end, is_headnote=False)
                header = cit_disp
                if outcome_tags:
                    header += f" | Outcome: {', '.join(outcome_tags[:4])}"
                embed_text = header + "\n" + clean_for_embedding(verbatim)

                chunk = PassageChunk(
                    passage_id=pid,
                    doc_id=doc_id,
                    source_type="judgment",
                    library_scope="shared_base",
                    case_id=None,
                    jurisdiction=jurisdiction,
                    authority_tier=tier,
                    language=lang,
                    text=verbatim,
                    embed_text=embed_text,
                    source_record_id=doc_id,
                    source_field="body",
                    char_start=cs,
                    char_end=ce,
                    text_sha256=sha256_text(verbatim),
                    chunk_index=b_idx,
                    token_count_est=toks,
                    chunk_role="judgment_body",
                    is_authoritative_court_text=True,
                    is_disposition=is_disp,
                    citation_display=cit_disp,
                    citation_meta={
                        "case_title": case_title,
                        "court": r.get("court"),
                        "division": division,
                        "case_number": r.get("case_number"),
                        "citation": r.get("citation"),
                        "neutral_citation": r.get("neutral_citation"),
                        "judgment_date": r.get("judgment_date"),
                        "year": year,
                        "para_start": p_start,
                        "para_end": p_end,
                        "author_judge": r.get("author_judge"),
                        "source_url": r.get("source_url"),
                    },
                    canonical_section_keys=extract_chunk_statute_keys(verbatim, doc_statute_keys),
                    doc_statute_keys=doc_statute_keys,
                    cited_cases_chunk=extract_chunk_cited_cases(verbatim, cited_cases),
                    outcome_tags=outcome_tags,
                    year=year,
                    ocr_quality=oq,
                )
                chunk_f.write(chunk.model_dump_json() + "\n")
                body_chunks_emitted += 1
                total_body_chunks += 1
                if is_disp:
                    total_disposition_chunks += 1
                role_counts["judgment_body"] += 1
                tier_counts[tier] += 1
                lang_counts[lang] += 1
                token_counts.append(toks)

            doc_rec = DocumentRecord(
                doc_id=doc_id,
                source_type="judgment",
                library_scope="shared_base",
                case_id=None,
                jurisdiction=jurisdiction,
                authority_tier=tier,
                court=r.get("court"),
                division=division,
                file=src_file,
                case_title=case_title,
                case_number=r.get("case_number"),
                case_numbers=r.get("case_numbers") or [],
                citation=r.get("citation"),
                neutral_citation=r.get("neutral_citation"),
                citation_display=doc_cit,
                cnr=r.get("cnr"),
                judgment_date=r.get("judgment_date"),
                year=year,
                bench=r.get("bench") or [],
                author_judge=r.get("author_judge"),
                concurring_judges=r.get("concurring_judges") or [],
                parties=r.get("parties") or [],
                lower_court=r.get("lower_court"),
                outcome_line=r.get("outcome_line"),
                disposal_nature=r.get("disposal_nature"),
                disposition=disp_text,
                outcome_tags=outcome_tags,
                statute_refs_raw=r.get("statute_refs") or [],
                statute_refs_canonical=doc_statute_keys,
                cited_cases=cited_cases,
                language=doc_lang,
                pages=r.get("pages"),
                ocr_quality=oq,
                has_headnote=bool(headnote.strip()),
                span_strategy=strategy,
                source_url=r.get("source_url"),
                sha256=r.get("sha256"),
                provenance=r.get("provenance"),
                license=r.get("license"),
                attribution=r.get("attribution"),
                body_chunk_count=body_chunks_emitted,
                headnote_chunk_count=hn_chunks_emitted,
            )
            doc_f.write(doc_rec.model_dump_json() + "\n")
            total_docs += 1

    stats = {
        "jurisdiction": jurisdiction,
        "docs_seen": total_seen,
        "docs_indexed": total_docs,
        "docs_quarantined": len(quarantine),
        "total_body_chunks": total_body_chunks,
        "total_headnote_chunks": total_headnote_chunks,
        "total_chunks": total_body_chunks + total_headnote_chunks,
        "total_disposition_chunks": total_disposition_chunks,
        "span_strategies": dict(strategy_counts),
        "by_role": dict(role_counts),
        "by_authority_tier": dict(tier_counts),
        "by_language": dict(lang_counts),
        "token_stats": _token_stats(token_counts),
        "docs_file": str(docs_path),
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
