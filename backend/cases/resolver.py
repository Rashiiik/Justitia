"""Deterministic cross-passage person & event resolution (FR-36, FR-34, NFR-17).

Pure Python, zero database or LLM calls. Conservatively merges aliases, ranks,
witness codes, and minor South Asian spelling variants without collapsing distinct
individuals (e.g. 'Abdullah Al Mahmud' vs 'Abdullah Al Mamun').
"""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, Field

from backend.cases.extraction_schemas import (
    DatePrecision,
    VerifiedEventMention,
    VerifiedPersonMention,
)

_TITLE_TOKENS = frozenset(
    {
        "major",
        "maj",
        "retd",
        "retired",
        "capt",
        "captain",
        "col",
        "colonel",
        "lt",
        "brig",
        "gen",
        "inspector",
        "insp",
        "oc",
        "officer",
        "in",
        "charge",
        "si",
        "asi",
        "const",
        "constable",
        "sub",
        "dr",
        "doctor",
        "prof",
        "professor",
        "adv",
        "advocate",
        "barrister",
        "mr",
        "mrs",
        "ms",
        "miss",
        "md",
        "mohammad",
        "mohammed",
        "muhammad",
        "muhammed",
        "mst",
        "late",
        "deceased",
        "shri",
        "sri",
        "hon",
        "justice",
        "magistrate",
        "judge",
        "rmo",
        "apbn",
        "rab",
        "sp",
        "asp",
        "dig",
        "র‍্যাব",
        "মেজর",
        "অব",
        "ওসি",
        "ইন্সপেক্টর",
        "এসআই",
        "এএসআই",
        "কনস্টেবল",
        "মোঃ",
        "মোহাম্মদ",
        "ডাঃ",
        "অ্যাডভোকেট",
    }
)

_COMMON_SHARED_NAME_TOKENS = frozenset(
    {
        "islam",
        "uddin",
        "rahman",
        "ahmed",
        "ahmad",
        "hossain",
        "husain",
        "hussain",
        "ali",
        "kumar",
        "das",
        "khan",
        "abdullah",
        "al",
        "alam",
        "mia",
        "miah",
        "begum",
        "khatun",
        "sheikh",
        "chowdhury",
        "sarkar",
        "roy",
        "dev",
        "sharma",
        "singh",
        "hasan",
        "karim",
        "rahim",
        "akter",
        "akhter",
        "bibi",
        "nur",
        "noor",
        "saiful",
        "shah",
    }
)

_EVENT_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "from",
        "by",
        "with",
        "and",
        "or",
        "as",
        "is",
        "was",
        "were",
        "been",
        "be",
        "his",
        "her",
        "their",
        "its",
        "that",
        "this",
        "these",
        "those",
        "into",
        "over",
        "under",
        "about",
        "during",
        "after",
        "before",
        "near",
        "alleged",
        "allegedly",
        "incident",
        "event",
    }
)

_WITNESS_CODE_RE = re.compile(r"\b(pw|dw|cw|a)\s*[-#.]?\s*(\d{1,3})\b", re.IGNORECASE)
_ALIAS_SPLIT_RE = re.compile(r"\s+(?:@|alias|aka|a\.k\.a\.)\s+", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[\w\u0980-\u09ff]+", re.UNICODE)
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_DUP_CHAR_RE = re.compile(r"(.)\1+")

_ROLE_PRIORITY: dict[str, int] = {
    "victim": 1,
    "accused": 2,
    "informant": 3,
    "witness": 4,
    "investigating_officer": 5,
    "magistrate": 6,
    "doctor": 7,
    "counsel": 8,
    "official": 9,
    "other": 10,
    "unknown": 99,
}

_PARTY_PRIORITY: dict[str, int] = {
    "prosecution": 1,
    "defence": 2,
    "court": 3,
    "neutral": 4,
    "unknown": 99,
}

_NON_EXACT_PRECISION_PRIORITY: dict[str, int] = {
    "range": 1,
    "approximate": 2,
    "uncertain": 3,
}


class ResolvedPerson(BaseModel):
    person_id: str
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    role: str = "unknown"
    party_side: str = "unknown"
    designation: str | None = None
    source_mentions: list[dict[str, Any]] = Field(default_factory=list)


class ResolvedEvent(BaseModel):
    event_id: str
    label: str
    event_type: str = "other"
    date_raw: str | None = None
    date_normalized: str | None = None
    date_precision: DatePrecision = "uncertain"
    time_raw: str | None = None
    time_uncertain: bool = True
    location: str | None = None
    actor_person_ids: list[str] = Field(default_factory=list)
    source_mentions: list[dict[str, Any]] = Field(default_factory=list)


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def normalize_person_label(text: str) -> str:
    """Lowercase, collapse punctuation/whitespace, preserve Unicode Bangla."""
    cleaned = re.sub(r"[()\[\].,;:'\"`]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_codes(text: str) -> set[str]:
    return {f"{m.group(1).lower()}-{int(m.group(2))}" for m in _WITNESS_CODE_RE.finditer(text or "")}


def _phonetic_token(tok: str) -> str:
    s = tok.lower()
    s = s.replace("ph", "f").replace("ee", "i").replace("oo", "u")
    s = s.replace("q", "k").replace("z", "s")
    s = _DUP_CHAR_RE.sub(r"\1", s)
    return s


def _tokens_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) >= 5 and len(b) >= 5:
        pa, pb = _phonetic_token(a), _phonetic_token(b)
        if pa == pb:
            return True
        if len(pa) >= 5 and len(pb) >= 5 and SequenceMatcher(None, pa, pb).ratio() >= 0.86:
            return True
    return False


def _core_name_tokens(raw: str) -> list[str]:
    # Strip witness codes before extracting name tokens.
    no_codes = _WITNESS_CODE_RE.sub(" ", raw or "")
    # Split off parenthetical notes like "(Retd.)"
    no_parens = re.sub(r"\([^)]*\)", " ", no_codes)
    tokens: list[str] = []
    for tok in _TOKEN_RE.findall(no_parens.lower()):
        if tok in _TITLE_TOKENS or tok.isdigit():
            continue
        if len(tok) <= 1:
            continue
        tokens.append(tok)
    return tokens


def _mention_name_parts(name: str, aliases: Sequence[str]) -> tuple[set[str], set[str], list[list[str]]]:
    """Return `(exact_norms, witness_codes, core_token_lists)` for a person mention."""
    all_raw: list[str] = []
    for item in [name, *aliases]:
        if not item or not item.strip():
            continue
        all_raw.append(item.strip())
        for part in _ALIAS_SPLIT_RE.split(item.strip()):
            if part.strip():
                all_raw.append(part.strip())

    exact_norms: set[str] = set()
    codes: set[str] = set()
    token_lists: list[list[str]] = []
    for raw in all_raw:
        codes.update(_extract_codes(raw))
        norm = normalize_person_label(raw)
        if norm:
            exact_norms.add(norm)
        ct = _core_name_tokens(raw)
        if ct:
            token_lists.append(ct)
            norm_core = " ".join(ct)
            if norm_core:
                exact_norms.add(norm_core)
    return exact_norms, codes, token_lists


def _token_list_match_score(a: Sequence[str], b: Sequence[str]) -> float:
    if not a or not b:
        return 0.0
    matched_a = 0
    for ta in a:
        if any(_tokens_match(ta, tb) for tb in b):
            matched_a += 1
    matched_b = 0
    for tb in b:
        if any(_tokens_match(tb, ta) for ta in a):
            matched_b += 1
    # Jaccard-like symmetric overlap
    union = len(a) + len(b) - max(matched_a, matched_b)
    if union <= 0:
        return 0.0
    return max(matched_a, matched_b) / float(union)


def _is_multi_token_match(a_lists: Sequence[list[str]], b_lists: Sequence[list[str]]) -> bool:
    for la in a_lists:
        if len(la) < 2:
            continue
        for lb in b_lists:
            if len(lb) < 2:
                continue
            # Require either high symmetric similarity (>= 0.67) or strict subset on >=2 non-common tokens.
            score = _token_list_match_score(la, lb)
            if score >= 0.67:
                return True
            smaller, larger = (la, lb) if len(la) <= len(lb) else (lb, la)
            distinctive_in_smaller = [t for t in smaller if t not in _COMMON_SHARED_NAME_TOKENS]
            if (
                len(distinctive_in_smaller) >= 2
                and all(any(_tokens_match(ts, tl) for tl in larger) for ts in smaller)
            ):
                return True
    return False


def _is_single_token_match(tok: str, multi_lists: Sequence[list[str]]) -> bool:
    if len(tok) < 4 or tok in _COMMON_SHARED_NAME_TOKENS or tok in _TITLE_TOKENS:
        return False
    return any(
        any(_tokens_match(tok, full_tok) for full_tok in full_list)
        for full_list in multi_lists
        if len(full_list) >= 2
    )


def _canonical_person_key(name: str, codes: set[str], core_tokens: list[str]) -> str:
    if core_tokens:
        return " ".join(_phonetic_token(t) for t in sorted(set(core_tokens)))
    if codes:
        return sorted(codes)[0]
    return normalize_person_label(name)


def resolve_persons(
    case_id: str,
    mentions: Sequence[VerifiedPersonMention],
) -> tuple[list[ResolvedPerson], dict[str, str]]:
    """Deterministically merge cross-passage person mentions (FR-36).

    Returns `(resolved_persons, normalized_lookup_to_person_id)`.
    """
    n = len(mentions)
    if n == 0:
        return [], {}

    uf = _UnionFind(n)
    exact_sets: list[set[str]] = []
    code_sets: list[set[str]] = []
    token_lists_per_mention: list[list[list[str]]] = []

    for m in mentions:
        ex, cd, tl = _mention_name_parts(m.name, m.aliases)
        exact_sets.append(ex)
        code_sets.append(cd)
        token_lists_per_mention.append(tl)

    # Pass 1: exact normalized name/alias, witness/accused code, or multi-token match.
    for i in range(n):
        for j in range(i + 1, n):
            if exact_sets[i] & exact_sets[j]:
                uf.union(i, j)
                continue
            if code_sets[i] & code_sets[j]:
                uf.union(i, j)
                continue
            if _is_multi_token_match(token_lists_per_mention[i], token_lists_per_mention[j]):
                uf.union(i, j)

    # Build initial multi-token clusters for Pass 2 unambiguous single-token linking.
    clusters: dict[int, list[int]] = {}
    for idx in range(n):
        clusters.setdefault(uf.find(idx), []).append(idx)

    multi_clusters: dict[int, list[list[str]]] = {}
    single_clusters: dict[int, set[str]] = {}
    for root, idxs in clusters.items():
        multi_tl = [
            tl
            for i in idxs
            for tl in token_lists_per_mention[i]
            if len(tl) >= 2
        ]
        if multi_tl:
            multi_clusters[root] = multi_tl
        else:
            singles = {
                tl[0]
                for i in idxs
                for tl in token_lists_per_mention[i]
                if len(tl) == 1
            }
            if singles:
                single_clusters[root] = singles

    # Pass 2: merge single-token reference ONLY if it uniquely matches one multi-token cluster.
    for s_root, s_tokens in single_clusters.items():
        candidate_roots: set[int] = set()
        for tok in s_tokens:
            for m_root, m_tl in multi_clusters.items():
                if _is_single_token_match(tok, m_tl):
                    candidate_roots.add(m_root)
        if len(candidate_roots) == 1:
            target_root = next(iter(candidate_roots))
            uf.union(s_root, target_root)

    # Finalize clusters
    final_clusters: dict[int, list[int]] = {}
    for idx in range(n):
        final_clusters.setdefault(uf.find(idx), []).append(idx)

    resolved: list[ResolvedPerson] = []
    lookup: dict[str, str] = {}
    short_token_candidates: dict[str, set[str]] = {}

    for idxs in final_clusters.values():
        group = [mentions[i] for i in idxs]

        # Choose richest non-code display name as canonical_name.
        def _name_score(m: VerifiedPersonMention) -> tuple[int, int, int]:
            ct = _core_name_tokens(m.name)
            has_non_code = 1 if ct else 0
            return (has_non_code, len(ct), len(m.name))

        best = max(group, key=_name_score)
        canonical_name = best.name.strip()

        all_aliases: list[str] = []
        seen_alias_low: set[str] = {canonical_name.lower()}
        all_codes: set[str] = set()
        all_exact: set[str] = set()
        all_core_tokens: list[str] = []
        source_mentions: list[dict[str, Any]] = []

        best_role = "unknown"
        best_party = "unknown"
        best_designation: str | None = None

        for m in group:
            all_codes.update(code_sets[idxs[group.index(m)]])
            for raw in [m.name, *m.aliases]:
                cleaned = (raw or "").strip()
                if cleaned and cleaned.lower() not in seen_alias_low:
                    all_aliases.append(cleaned)
                    seen_alias_low.add(cleaned.lower())
            if _ROLE_PRIORITY.get(m.role, 99) < _ROLE_PRIORITY.get(best_role, 99):
                best_role = m.role
            if _PARTY_PRIORITY.get(m.party_side, 99) < _PARTY_PRIORITY.get(best_party, 99):
                best_party = m.party_side
            if m.designation and (
                best_designation is None or len(m.designation) > len(best_designation)
            ):
                best_designation = m.designation
            source_mentions.append(
                {
                    "doc_id": m.doc_id,
                    "passage_id": m.passage_id,
                    "page_number": m.page_number,
                    "quote": m.quote,
                    "quote_char_start": m.quote_char_start,
                    "quote_char_end": m.quote_char_end,
                    "citation_display": m.citation_display,
                }
            )

        for i in idxs:
            all_exact.update(exact_sets[i])
            all_codes.update(code_sets[i])
            for tl in token_lists_per_mention[i]:
                if len(tl) > len(all_core_tokens):
                    all_core_tokens = list(tl)
                for tok in tl:
                    if len(tok) >= 4 and tok not in _COMMON_SHARED_NAME_TOKENS:
                        short_token_candidates.setdefault(tok, set()).add("__PENDING__")

        canon_key = _canonical_person_key(canonical_name, all_codes, all_core_tokens)
        person_id = f"per_{_short_hash(f'{case_id}:{canon_key}')}"

        # Handle rare hash/key collision deterministically.
        existing_ids = {p.person_id for p in resolved}
        if person_id in existing_ids:
            person_id = f"per_{_short_hash(f'{case_id}:{canon_key}:{canonical_name.lower()}')}"

        resolved.append(
            ResolvedPerson(
                person_id=person_id,
                canonical_name=canonical_name,
                aliases=all_aliases,
                role=best_role,
                party_side=best_party,
                designation=best_designation,
                source_mentions=source_mentions,
            )
        )

        for key in all_exact | all_codes:
            if key:
                lookup[key] = person_id
        for i in idxs:
            for tl in token_lists_per_mention[i]:
                for tok in tl:
                    if len(tok) >= 4 and tok not in _COMMON_SHARED_NAME_TOKENS:
                        s = short_token_candidates.setdefault(tok, set())
                        s.discard("__PENDING__")
                        s.add(person_id)

    # Add unambiguous single-token lookups (safe for speaker/actor matching).
    for tok, pids in short_token_candidates.items():
        real_pids = {p for p in pids if p != "__PENDING__"}
        if len(real_pids) == 1:
            lookup.setdefault(tok, next(iter(real_pids)))

    resolved.sort(key=lambda p: (p.canonical_name.lower(), p.person_id))
    return resolved, lookup


def lookup_person_id(raw_name: str | None, person_lookup: Mapping[str, str]) -> str | None:
    """Resolve a free-text speaker or actor name against `person_lookup`."""
    if not raw_name or not raw_name.strip():
        return None
    norm = normalize_person_label(raw_name)
    if norm in person_lookup:
        return person_lookup[norm]
    for code in sorted(_extract_codes(raw_name)):
        if code in person_lookup:
            return person_lookup[code]
    core = _core_name_tokens(raw_name)
    if core:
        core_key = " ".join(core)
        if core_key in person_lookup:
            return person_lookup[core_key]
        if len(core) == 1 and core[0] in person_lookup:
            return person_lookup[core[0]]
        # Phonetic single-token lookup only if unique in lookup keys
        if len(core) == 1 and len(core[0]) >= 5:
            p_tok = _phonetic_token(core[0])
            hits = {
                pid
                for k, pid in person_lookup.items()
                if " " not in k and len(k) >= 5 and _tokens_match(p_tok, k)
            }
            if len(hits) == 1:
                return next(iter(hits))
    return None


def _event_content_tokens(label: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall((label or "").lower())
        if len(tok) >= 3 and tok not in _EVENT_STOPWORDS
    }


def _extract_event_year(ev: VerifiedEventMention) -> int | None:
    if ev.date_normalized and len(ev.date_normalized) >= 4:
        try:
            return int(ev.date_normalized[:4])
        except ValueError:
            pass
    if ev.date_raw:
        m = _YEAR_RE.search(ev.date_raw)
        if m:
            return int(m.group(1))
    return None


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def _dates_compatible(a: VerifiedEventMention, b: VerifiedEventMention) -> bool:
    if a.date_normalized and b.date_normalized:
        return a.date_normalized == b.date_normalized
    ya, yb = _extract_event_year(a), _extract_event_year(b)
    if ya is not None and yb is not None and ya != yb:
        return False
    return True


def _event_types_compatible(a: str, b: str) -> bool:
    ta, tb = (a or "other").lower(), (b or "other").lower()
    return ta == tb or ta == "other" or tb == "other"


def resolve_events(
    case_id: str,
    mentions: Sequence[VerifiedEventMention],
    person_lookup: Mapping[str, str],
) -> tuple[list[ResolvedEvent], list[str]]:
    """Deterministically cluster cross-passage event mentions (FR-36, FR-34).

    Returns `(resolved_events, mention_index_to_event_id)`.
    """
    n = len(mentions)
    if n == 0:
        return [], []

    uf = _UnionFind(n)
    tokens_list = [_event_content_tokens(m.label) for m in mentions]
    actors_list: list[set[str]] = []
    locs_list: list[set[str]] = []
    for m in mentions:
        a_ids = {
            pid
            for actor in m.actors
            if (pid := lookup_person_id(actor, person_lookup)) is not None
        }
        actors_list.append(a_ids)
        locs_list.append(_event_content_tokens(m.location or ""))

    for i in range(n):
        for j in range(i + 1, n):
            mi, mj = mentions[i], mentions[j]
            if not _dates_compatible(mi, mj):
                continue
            if not _event_types_compatible(mi.event_type, mj.event_type):
                continue
            lbl_sim = _jaccard(tokens_list[i], tokens_list[j])
            shared_actor = bool(actors_list[i] & actors_list[j])
            shared_loc = bool(locs_list[i] & locs_list[j])
            same_exact_date = bool(
                mi.date_normalized and mj.date_normalized and mi.date_normalized == mj.date_normalized
            )
            if lbl_sim >= 0.45:
                uf.union(i, j)
            elif (shared_actor or shared_loc or same_exact_date) and lbl_sim >= 0.25:
                uf.union(i, j)

    clusters: dict[int, list[int]] = {}
    for idx in range(n):
        clusters.setdefault(uf.find(idx), []).append(idx)

    resolved: list[ResolvedEvent] = []
    idx_to_event_id: list[str] = [""] * n

    for idxs in clusters.values():
        group = [mentions[i] for i in idxs]
        # Prefer the most descriptive label (longest concise text)
        best_label_mention = max(group, key=lambda m: (len(_event_content_tokens(m.label)), len(m.label)))

        # FR-34 date merge: only assign exact date when at least one mention has verified exact date.
        exact_dates = sorted({m.date_normalized for m in group if m.date_normalized})
        if len(exact_dates) == 1:
            date_normalized = exact_dates[0]
            date_precision: DatePrecision = "exact"
            date_raw = next(
                (m.date_raw for m in group if m.date_normalized == date_normalized and m.date_raw),
                date_normalized,
            )
        else:
            date_normalized = None
            non_exact = min(
                group,
                key=lambda m: _NON_EXACT_PRECISION_PRIORITY.get(m.date_precision, 9),
            )
            date_precision = non_exact.date_precision if non_exact.date_precision != "exact" else "uncertain"
            date_raw = next((m.date_raw for m in group if m.date_raw), None)

        time_raw = next((m.time_raw for m in group if m.time_raw), None)
        time_uncertain = all(m.time_uncertain for m in group) if time_raw else True
        location = max((m.location for m in group if m.location), key=len, default=None)
        event_type = next((m.event_type for m in group if m.event_type and m.event_type != "other"), "other")

        actor_ids = sorted({pid for i in idxs for pid in actors_list[i]})
        source_mentions = [
            {
                "doc_id": m.doc_id,
                "passage_id": m.passage_id,
                "page_number": m.page_number,
                "quote": m.quote,
                "quote_char_start": m.quote_char_start,
                "quote_char_end": m.quote_char_end,
                "citation_display": m.citation_display,
            }
            for m in group
        ]

        key_tokens = sorted(_event_content_tokens(best_label_mention.label))[:6]
        cluster_key = f"{event_type}:{date_normalized or date_raw or 'undated'}:{'_'.join(key_tokens)}"
        event_id = f"evt_{_short_hash(f'{case_id}:{cluster_key}')}"
        existing_ids = {e.event_id for e in resolved}
        if event_id in existing_ids:
            event_id = f"evt_{_short_hash(f'{case_id}:{cluster_key}:{best_label_mention.passage_id}')}"

        resolved.append(
            ResolvedEvent(
                event_id=event_id,
                label=best_label_mention.label,
                event_type=event_type,
                date_raw=date_raw,
                date_normalized=date_normalized,
                date_precision=date_precision,
                time_raw=time_raw,
                time_uncertain=time_uncertain,
                location=location,
                actor_person_ids=actor_ids,
                source_mentions=source_mentions,
            )
        )
        for i in idxs:
            idx_to_event_id[i] = event_id

    resolved.sort(key=lambda e: (e.date_normalized or "9999-99-99", e.label.lower(), e.event_id))
    return resolved, idx_to_event_id
