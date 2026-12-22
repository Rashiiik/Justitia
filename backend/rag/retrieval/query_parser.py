"""Deterministic legal query parser for Justitia hybrid retrieval.

Extracts:
  - Explicit statutory section/act references (reusing `normalize_statute_refs`
    plus inline EN/BN patterns) mapped to canonical keys and provision IDs.
  - Bidirectional concordance expansion (e.g., penal_code:302 <-> bns:103,
    crpc:164 <-> bnss:183, evidence_act:27 <-> bsa:23).
  - Explicit case citations (SCR, SCC, INSC, AIR, BLD, DLR, SCOB, BLC, BLT,
    MLR, CriLJ, PLD, SCMR, ADC, Death Reference, Criminal Appeal/Revision).
  - Query language classification: 'en' | 'bn' | 'mixed'.
  - Stopword-cleaned lexical search queries compatible with PostgreSQL's
    'simple' tsvector configuration.
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from backend.rag.chunking.normalize import (
    ACT_KEY_TO_CANONICAL,
    _INLINE_REF_RE,
    canonicalize_act_name,
    detect_language,
    normalize_statute_refs,
)

# ---------------------------------------------------------------------------
# Constants & pre-compiled patterns
# ---------------------------------------------------------------------------

_CONCORDANCE_JSONL_PATH = Path("data/chunks/concordance_edges.jsonl")

_BN_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_WS_RE = re.compile(r"\s+")
_SEC_NUM_RE = re.compile(r"\b(\d+[A-Za-z]?)\b")
_ENACTMENT_YEARS = frozenset({"1860", "1872", "1898", "1973", "1984", "2023"})

# Known provision ID prefixes (e.g., penal_code_1860:s300, in_bns_2023:s103)
_PROVISION_ID_RE = re.compile(
    r"\b((?:penal_code_1860|crpc_1898|evidence_act_1872|"
    r"in_bns_2023|in_bnss_2023|in_bsa_2023):s(\d+[A-Za-z]?))\b",
    re.IGNORECASE,
)
_PROV_PREFIX_CANONICAL: dict[str, str] = {
    k.lower(): v for k, v in ACT_KEY_TO_CANONICAL.items()
}

# Direct canonical keys (e.g., penal_code:302, bns:103, crpc:164)
_CANON_KEY_RE = re.compile(
    r"\b((?:penal_code|crpc|evidence_act|bns|bnss|bsa|constitution|qso):(\d+[A-Za-z]?))\b",
    re.IGNORECASE,
)

_ACT_PATTERN_STR = (
    r"(?:Bharatiya\s+Nyaya\s+Sanhita(?:\s*,?\s*2023)?|BNS(?:\s*,?\s*2023)?|"
    r"Bharatiya\s+Nagarik\s+Suraksha\s+Sanhita(?:\s*,?\s*2023)?|BNSS(?:\s*,?\s*2023)?|"
    r"Bharatiya\s+Sakshya\s+Adhiniyam(?:\s*,?\s*2023)?|BSA(?:\s*,?\s*2023)?|"
    r"Pakistan\s+Penal\s+Code(?:\s*,?\s*1860)?|PPC(?:\s*,?\s*1860)?|"
    r"Penal\s+Code(?:\s*,?\s*1860)?|I\.?\s*P\.?\s*C\.?(?:\s*,?\s*1860)?|"
    r"Code\s+of\s+Criminal\s+Procedure(?:\s*,?\s*(?:1898|1973))?|"
    r"Criminal\s+Procedure\s+Code(?:\s*,?\s*(?:1898|1973))?|"
    r"Cr\.?\s*P\.?\s*C\.?(?:\s*,?\s*(?:1898|1973))?|"
    r"Indian\s+Evidence\s+Act(?:\s*,?\s*1872)?|"
    r"Evidence\s+Act(?:\s*,?\s*1872)?|I\.?\s*E\.?\s*A\.?(?:\s*,?\s*1872)?|"
    r"Qanun[\-\s]e[\-\s]Shahadat(?:\s+Order)?(?:\s*,?\s*1984)?|QSO(?:\s*,?\s*1984)?|"
    r"Constitution(?:\s+of\s+(?:Bangladesh|India))?)"
)

# Section-then-act inline phrases: "u/s 302 IPC", "sections 299 and 304 of the Penal Code, 1860"
_SEC_THEN_ACT_RE = re.compile(
    r"(?:(?<!\w)u/s\.?\s*|\b(?:sections?|secs?\.|ss?\.|articles?|arts?\.)\s*)"
    r"(\d+[A-Za-z]?(?:\s*\([0-9A-Za-z]+\))*"
    r"(?:\s*(?:,|/|and|&)\s*\d+[A-Za-z]?(?:\s*\([0-9A-Za-z]+\))*){0,6})"
    r"\s+(?:of\s+(?:the\s+)?|under\s+(?:the\s+)?|in\s+(?:the\s+)?)?"
    rf"({_ACT_PATTERN_STR})\b",
    re.IGNORECASE,
)

# Act-then-section WITH explicit section keyword: "Penal Code s. 300", "CrPC section 164"
_ACT_THEN_SEC_EXPLICIT_RE = re.compile(
    rf"\b({_ACT_PATTERN_STR})\s*,?\s+"
    r"(?:sections?|secs?\.|ss?\.|u/s\.?|articles?|arts?\.)\s*"
    r"(\d+[A-Za-z]?(?:\s*\([0-9A-Za-z]+\))*"
    r"(?:\s*(?:,|/|and|&)\s*\d+[A-Za-z]?(?:\s*\([0-9A-Za-z]+\))*){0,6})",
    re.IGNORECASE,
)

# Act-then-bare-number: "IPC 302", "CrPC 164", "BNS 103", "Penal Code 302"
# Guarded against bare enactment years (1860, 1872, 1898, 1973, 1984, 2023)
_ACT_THEN_SEC_BARE_RE = re.compile(
    rf"\b({_ACT_PATTERN_STR})\s+"
    r"(\d+[A-Za-z]?)(?!\d)",
    re.IGNORECASE,
)

# Loose bare section reference (inherits nearest following or sole act in query)
_BARE_SEC_REF_RE = re.compile(
    r"(?:(?<!\w)u/s\.?\s*|\b(?:sections?|secs?\.|ss?\.)\s*)(\d+[A-Za-z]?)\b",
    re.IGNORECASE,
)

# Bangla statute mentions (matched on digit-normalized shadow string)
_BN_ACT_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"দণ্ডবিধি|দন্ডবিধি|পেনাল\s*কোড"), "penal_code"),
    (re.compile(r"ফৌজদার[িী]\s*কার্যবিধি"), "crpc"),
    (re.compile(r"সাক্ষ্য\s*আইন"), "evidence_act"),
]
_BN_ACT_PATTERN = r"(?:দণ্ডবিধি(?:র)?|দন্ডবিধি(?:র)?|পেনাল\s*কোড(?:ের)?|ফৌজদার[িী]\s*কার্যবিধি(?:র)?|সাক্ষ্য\s*আইন(?:ের)?)"
_BN_ACT_THEN_SEC_RE = re.compile(
    rf"({_BN_ACT_PATTERN})\s*(?:এর\s*)?(?:ধারা\s*)?(\d+[A-Za-z]?)(?:\s*(?:,|ও|এবং|/|&)\s*(\d+[A-Za-z]?))*\s*ধারা(?:য়|য়|র|তে|সমূহ|মতে|নুযায়ী|নুযায়ী)?"
)
_BN_ACT_DHARA_NUM_RE = re.compile(
    rf"({_BN_ACT_PATTERN})\s*(?:এর\s*)?ধারা\s*(\d+[A-Za-z]?)"
)
_BN_SEC_THEN_ACT_RE = re.compile(
    rf"ধারা\s*(\d+[A-Za-z]?)\s*(?:,\s*)?({_BN_ACT_PATTERN})"
)

# Case citation patterns (ordered roughly specific -> general)
_CITATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "SCR",
        re.compile(
            r"(?:\[\d{4}\]|\(\d{4}\))\s*(?:\d+\s*)?S\.?\s*C\.?\s*R\.?\s*\d+",
            re.IGNORECASE,
        ),
    ),
    (
        "SCC",
        re.compile(
            r"\(\d{4}\)\s*\d+\s*S\.?\s*C\.?\s*C\.?(?:\s*\(Cri\))?\s*\d+",
            re.IGNORECASE,
        ),
    ),
    ("INSC", re.compile(r"\b(?:19|20)\d{2}\s+INSC\s+\d+\b", re.IGNORECASE)),
    (
        "AIR",
        re.compile(r"\bAIR\s+(?:19|20)\d{2}\s+[A-Z]{2,8}\s+\d+\b", re.IGNORECASE),
    ),
    (
        "BLD",
        re.compile(r"\b\d{1,3}\s+BLD\s*(?:\((?:AD|HCD)\))?\s*\d+\b", re.IGNORECASE),
    ),
    (
        "DLR",
        re.compile(r"\b\d{1,3}\s+DLR\s*(?:\((?:AD|HCD)\))?\s*\d+\b", re.IGNORECASE),
    ),
    (
        "SCOB",
        re.compile(
            r"\b\d{1,3}\s+SCOB\s*(?:\[\d{4}\]|\(\d{4}\))?\s*(?:AD|HCD)?\s*\d+\b",
            re.IGNORECASE,
        ),
    ),
    (
        "BLC",
        re.compile(r"\b\d{1,3}\s+BLC\s*(?:\((?:AD|HCD)\))?\s*\d+\b", re.IGNORECASE),
    ),
    (
        "BLT",
        re.compile(r"\b\d{1,3}\s+BLT\s*(?:\((?:AD|HCD)\))?\s*\d+\b", re.IGNORECASE),
    ),
    (
        "MLR",
        re.compile(r"\b\d{1,3}\s+MLR\s*(?:\((?:AD|HCD)\))?\s*\d+\b", re.IGNORECASE),
    ),
    ("CriLJ", re.compile(r"\b(?:19|20)\d{2}\s*CRILJ\s*\d+\b", re.IGNORECASE)),
    ("PLD", re.compile(r"\bPLD\s+(?:19|20)\d{2}\s+[A-Z]{2,8}\s+\d+\b", re.IGNORECASE)),
    ("SCMR", re.compile(r"\b(?:19|20)\d{2}\s+SCMR\s+\d+\b", re.IGNORECASE)),
    ("ADC", re.compile(r"\b\d{1,3}\s+ADC\s+\d+\b", re.IGNORECASE)),
    (
        "Death Reference",
        re.compile(
            r"\bDeath\s+Reference\s+(?:No\.?\s*)?\d+\s+of\s+(?:19|20)\d{2}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Criminal Appeal",
        re.compile(
            r"\b(?:Criminal\s+(?:Appeal|Revision|Petition\s+for\s+Leave\s+to\s+Appeal|Review\s+Petition)"
            r"|Crl\.?\s*A\.?)\s+(?:No\.?\s*)?\d+\s+of\s+(?:19|20)\d{2}\b",
            re.IGNORECASE,
        ),
    ),
]

# Stop words for PostgreSQL 'simple' FTS config (which has NO built-in stop words)
_EN_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "between",
        "both", "but", "by", "can", "could", "did", "do", "does", "done",
        "during", "each", "for", "from", "had", "has", "have", "having", "he",
        "her", "here", "him", "his", "how", "i", "if", "in", "into", "is", "it",
        "its", "may", "might", "more", "most", "must", "no", "not", "of", "on",
        "only", "or", "other", "our", "out", "over", "s", "same", "shall",
        "she", "should", "so", "some", "such", "than", "that", "the", "their",
        "them", "then", "there", "these", "they", "this", "those", "through",
        "to", "under", "up", "upon", "us", "vs", "v", "was", "were", "what",
        "when", "where", "which", "while", "who", "whom", "whose", "why",
        "will", "with", "without", "would", "you", "your",
        # Generic query/citation fillers that hurt AND-based FTS
        "section", "sections", "sec", "ss", "act", "code", "law", "bangladesh",
        "india", "indian", "explain", "describe", "tell", "me", "about", "find",
        "show", "give", "cases", "case", "judgment", "judgments", "provision",
        "provisions", "applicable", "regarding", "relating", "related", "effect",
        "rule", "rules", "against", "offence", "offences", "crime", "court",
        "supreme", "high", "division", "appellate", "penal", "crpc", "bns",
        "bnss", "bsa", "ipc", "evidence", "equivalent", "corresponding",
        "cross", "reference", "compare", "difference", "between", "whether",
        "person", "accused", "amounting", "made", "make", "take", "taken",
        "based", "held", "also", "even", "any", "all", "one", "two", "new",
    }
)

_BN_STOPWORDS = frozenset(
    {
        "ও", "এবং", "বা", "কিংবা", "যদি", "তবে", "কিন্তু", "যে", "যা", "যার",
        "যাদের", "তা", "তার", "তাদের", "এই", "ওই", "সে", "সেই", "এটি", "কোন",
        "কোনো", "কি", "কী", "কেন", "কখন", "কোথায়", "কোথায়", "কিভাবে", "কীভাবে",
        "কত", "করে", "করা", "হয়", "হয়", "হলে", "হয়েছে", "হয়েছে", "হবে", "ছিল",
        "থাকে", "থাকা", "জন্য", "দ্বারা", "দিয়ে", "দিয়ে", "থেকে", "সাথে", "সঙ্গে",
        "মধ্যে", "উপর", "নিচে", "সম্পর্কে", "বিষয়ে", "বিষয়ে", "অনুযায়ী", "অনুযায়ী",
        "অনুসারে", "ক্ষেত্রে", "ধারা", "ধারায়", "ধারায়", "ধারার", "আইন", "আইনে",
        "আইনের", "বিধান", "সকল", "সব", "একটি", "দুই", "এক", "নাকি", "না", "নয়",
        "নয়", "আর", "এর", "এ", "তে", "কে",
    }
)

# High-value legal terms prioritized in lexical queries
_PRIORITY_LEGAL_TERMS = frozenset(
    {
        "provocation", "murder", "culpable", "homicide", "intention", "common",
        "retracted", "confession", "confessional", "voluntary", "corroboration",
        "discovery", "recovery", "custody", "disclosure", "dying", "declaration",
        "circumstantial", "last", "seen", "chain", "fir", "delay", "lodging",
        "bail", "non-bailable", "bailable", "examination", "accused", "magistrate",
        "police", "statement", "statements", "witness", "private", "defence",
        "defense", "unlawful", "assembly", "object", "burden", "proof",
        "special", "knowledge", "presumption", "abduction", "kidnapping",
        "conspiracy", "abetment", "exception", "exceptions", "proviso",
        "inducement", "threat", "promise", "dna", "post", "mortem", "alibi",
        "cheating", "rape", "attempt", "punishment", "death", "commuted",
        "acquitted", "conviction", "appeal", "reference", "motive",
        "খুনের", "খুন", "হত্যা", "ব্যতিক্রম", "আকস্মিক", "উত্তেজনা",
        "স্বীকারোক্তিমূলক", "স্বীকারোক্তি", "জবানবন্দি", "জামিন", "জামিনযোগ্য",
        "অযোগ্য", "উদ্ধার", "আলামত", "হেফাজতে", "মৃত্যুকালীন", "প্ররোচনা",
    }
)

_TOKEN_EXTRACT_RE = re.compile(r"[\u0980-\u09FF]+|[A-Za-z][A-Za-z\-]{1,}")
_BN_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
_QUOTED_PHRASE_RE = re.compile(r'"([^"]{3,60})"')


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CaseCitationRef:
    raw: str
    normalized: str
    reporter: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ParsedQuery:
    raw_query: str
    normalized_query: str
    language: Literal["en", "bn", "mixed"]
    section_keys: list[str] = field(default_factory=list)
    concordance_keys: list[str] = field(default_factory=list)
    all_section_keys: list[str] = field(default_factory=list)
    provision_ids: list[str] = field(default_factory=list)
    case_citations: list[CaseCitationRef] = field(default_factory=list)
    lexical_query: str = ""
    lexical_fallback_queries: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_query": self.raw_query,
            "normalized_query": self.normalized_query,
            "language": self.language,
            "section_keys": list(self.section_keys),
            "concordance_keys": list(self.concordance_keys),
            "all_section_keys": list(self.all_section_keys),
            "provision_ids": list(self.provision_ids),
            "case_citations": [c.to_dict() for c in self.case_citations],
            "lexical_query": self.lexical_query,
            "lexical_fallback_queries": list(self.lexical_fallback_queries),
        }


# ---------------------------------------------------------------------------
# Cached bidirectional concordance map
# ---------------------------------------------------------------------------

_concordance_lock = threading.Lock()
_concordance_map: dict[str, list[str]] | None = None


def _clean_section_token(raw_sec: str | None) -> str | None:
    if not raw_sec:
        return None
    s = str(raw_sec).strip()
    if not s:
        return None
    # Strip subsection parentheticals like "103(1)" -> "103"
    s = re.sub(r"\([^)]*\)", "", s).strip()
    m = re.match(r"^(\d+[A-Za-z]?)$", s)
    return m.group(1) if m else None


def _build_concordance_map_from_rows(
    rows: list[tuple[str | None, str | None, str | None, str | None]],
) -> dict[str, list[str]]:
    adj: dict[str, set[str]] = {}
    for old_act, old_sec, new_act, new_sec in rows:
        if not old_act or not new_act:
            continue
        old_canon_act = ACT_KEY_TO_CANONICAL.get(old_act)
        new_canon_act = ACT_KEY_TO_CANONICAL.get(new_act)
        old_s = _clean_section_token(old_sec)
        new_s = _clean_section_token(new_sec)
        if not old_canon_act or not new_canon_act or not old_s or not new_s:
            continue
        old_key = f"{old_canon_act}:{old_s}"
        new_key = f"{new_canon_act}:{new_s}"
        if old_key != new_key:
            adj.setdefault(old_key, set()).add(new_key)
            adj.setdefault(new_key, set()).add(old_key)
    return {k: sorted(v) for k, v in adj.items()}


def _load_concordance_map(use_db: bool = True, conn: Any = None) -> dict[str, list[str]]:
    global _concordance_map
    if _concordance_map is not None:
        return _concordance_map

    with _concordance_lock:
        if _concordance_map is not None:
            return _concordance_map

        rows: list[tuple[str | None, str | None, str | None, str | None]] = []
        loaded_from_db = False

        if use_db:
            try:
                if conn is not None:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT old_act, old_section, new_act, new_section
                            FROM concordance_edges
                            WHERE status = 'mapped'
                              AND old_act IS NOT NULL AND old_section IS NOT NULL
                              AND new_act IS NOT NULL AND new_section IS NOT NULL
                            """
                        )
                        rows = cur.fetchall()
                        loaded_from_db = bool(rows)
                else:
                    from backend.db.connection import db_session

                    with db_session(case_id=None) as db_conn:
                        with db_conn.cursor() as cur:
                            cur.execute(
                                """
                                SELECT old_act, old_section, new_act, new_section
                                FROM concordance_edges
                                WHERE status = 'mapped'
                                  AND old_act IS NOT NULL AND old_section IS NOT NULL
                                  AND new_act IS NOT NULL AND new_section IS NOT NULL
                                """
                            )
                            rows = cur.fetchall()
                            loaded_from_db = bool(rows)
            except Exception:
                loaded_from_db = False

        if not loaded_from_db and _CONCORDANCE_JSONL_PATH.exists():
            with _CONCORDANCE_JSONL_PATH.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    r = json.loads(line)
                    if r.get("status") != "mapped":
                        continue
                    rows.append(
                        (
                            r.get("old_act"),
                            r.get("old_section"),
                            r.get("new_act"),
                            r.get("new_section"),
                        )
                    )

        _concordance_map = _build_concordance_map_from_rows(rows)
        return _concordance_map


def expand_concordance_keys(
    section_keys: list[str],
    *,
    use_db: bool = True,
    conn: Any = None,
) -> list[str]:
    """Return bidirectional concordance counterparts excluding inputs."""
    if not section_keys:
        return []
    cmap = _load_concordance_map(use_db=use_db, conn=conn)
    base = set(section_keys)
    expanded: list[str] = []
    seen: set[str] = set()
    for key in section_keys:
        for alt in cmap.get(key, ()):
            if alt not in base and alt not in seen:
                seen.add(alt)
                expanded.append(alt)
    return expanded


def reset_concordance_cache() -> None:
    """Clear cached concordance map (useful for tests)."""
    global _concordance_map
    with _concordance_lock:
        _concordance_map = None


# ---------------------------------------------------------------------------
# Statute extraction helpers
# ---------------------------------------------------------------------------

def _append_unique(target: list[str], seen: set[str], value: str) -> None:
    if value and value not in seen:
        seen.add(value)
        target.append(value)


def _strip_subsections(nums_str: str) -> str:
    return re.sub(r"\([0-9A-Za-z]+\)", "", nums_str)


def _extract_bangla_act_key(raw_bn_act: str) -> str | None:
    for pat, canon in _BN_ACT_MAP:
        if pat.search(raw_bn_act):
            return canon
    return None


def _extract_statute_refs(
    text: str,
) -> tuple[list[str], list[str]]:
    """Return (provision_ids, canonical_section_keys) preserving discovery order."""
    prov_ids: list[str] = []
    prov_seen: set[str] = set()
    sec_keys: list[str] = []
    sec_seen: set[str] = set()

    # Track spans already matched by explicit patterns so bare-number regex won't double-match
    claimed_spans: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= cs or start >= ce) for cs, ce in claimed_spans)

    # 1. Explicit provision IDs (e.g., penal_code_1860:s300, in_bns_2023:s103)
    for m in _PROVISION_ID_RE.finditer(text):
        raw_id, sec_num = m.group(1), m.group(2)
        act_part, _, _ = raw_id.partition(":")
        act_lower = act_part.lower()
        # Normalize canonical case for section suffix (e.g., s120B)
        canon_prov_id = f"{act_lower}:s{sec_num}"
        _append_unique(prov_ids, prov_seen, canon_prov_id)
        canon_act = _PROV_PREFIX_CANONICAL.get(act_lower)
        if canon_act:
            _append_unique(sec_keys, sec_seen, f"{canon_act}:{sec_num}")
        claimed_spans.append((m.start(), m.end()))

    # 2. Direct canonical keys (e.g., penal_code:302, crpc:164)
    for m in _CANON_KEY_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        act_part, sec_num = m.group(1).split(":", 1)
        _append_unique(sec_keys, sec_seen, f"{act_part.lower()}:{sec_num}")
        claimed_spans.append((m.start(), m.end()))

    # 3. Section-then-act inline phrases -> reuse normalize_statute_refs
    sec_then_act_phrases: list[str] = []
    for m in _SEC_THEN_ACT_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        nums_str, act_str = m.group(1), m.group(2)
        # Convert u/s prefix to "section " so normalize_statute_refs accepts it directly
        sec_then_act_phrases.append(f"section {nums_str} {act_str}")
        claimed_spans.append((m.start(), m.end()))

    if sec_then_act_phrases:
        for k in normalize_statute_refs(sec_then_act_phrases):
            _append_unique(sec_keys, sec_seen, k)

    # Also run upstream _INLINE_REF_RE as safety net for any edge formatting
    for m in _INLINE_REF_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        nums_str, act_str = m.group(1), m.group(2)
        canon_act = canonicalize_act_name(act_str)
        if not canon_act:
            continue
        for tok in _SEC_NUM_RE.findall(_strip_subsections(nums_str)):
            _append_unique(sec_keys, sec_seen, f"{canon_act}:{tok}")
        claimed_spans.append((m.start(), m.end()))

    # 4. Act-then-section WITH explicit keyword: "Penal Code s. 300", "CrPC section 164"
    for m in _ACT_THEN_SEC_EXPLICIT_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        act_str, nums_str = m.group(1), m.group(2)
        canon_act = canonicalize_act_name(act_str)
        if not canon_act:
            continue
        for tok in _SEC_NUM_RE.findall(_strip_subsections(nums_str)):
            _append_unique(sec_keys, sec_seen, f"{canon_act}:{tok}")
        claimed_spans.append((m.start(), m.end()))

    # 5. Act-then-bare-number: "IPC 302", "CrPC 164", "BNS 103", "BSA 23"
    # Never treat enactment years (1860, 1872, 1898, 1973, 1984, 2023) as sections.
    for m in _ACT_THEN_SEC_BARE_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        act_str, sec_num = m.group(1), m.group(2)
        if sec_num in _ENACTMENT_YEARS:
            continue
        canon_act = canonicalize_act_name(act_str)
        if not canon_act:
            continue
        _append_unique(sec_keys, sec_seen, f"{canon_act}:{sec_num}")
        claimed_spans.append((m.start(), m.end()))

    # 5b. Bare section refs like "section 299 and punishment under section 304 of the Penal Code"
    # Inherit the nearest following act mention (or sole act mentioned in the query).
    act_positions: list[tuple[int, str]] = []
    for am in re.finditer(_ACT_PATTERN_STR, text, re.IGNORECASE):
        c_act = canonicalize_act_name(am.group(0))
        if c_act:
            act_positions.append((am.start(), c_act))
    if act_positions:
        distinct_acts = {a for _, a in act_positions}
        sole_act = next(iter(distinct_acts)) if len(distinct_acts) == 1 else None
        for bm in _BARE_SEC_REF_RE.finditer(text):
            if _overlaps(bm.start(), bm.end()):
                continue
            sec_num = bm.group(1)
            if sec_num in _ENACTMENT_YEARS:
                continue
            following = [a for pos, a in act_positions if pos >= bm.end()]
            chosen_act = following[0] if following else sole_act
            if chosen_act:
                _append_unique(sec_keys, sec_seen, f"{chosen_act}:{sec_num}")
                claimed_spans.append((bm.start(), bm.end()))

    # 6. Bangla statute patterns (digit-normalized shadow string)
    bn_shadow = text.translate(_BN_DIGIT_TRANS)
    for pat in (_BN_ACT_THEN_SEC_RE, _BN_ACT_DHARA_NUM_RE):
        for m in pat.finditer(bn_shadow):
            act_str = m.group(1)
            canon_act = _extract_bangla_act_key(act_str)
            if not canon_act:
                continue
            for tok in _SEC_NUM_RE.findall(m.group(0)):
                if tok in _ENACTMENT_YEARS:
                    continue
                _append_unique(sec_keys, sec_seen, f"{canon_act}:{tok}")

    for m in _BN_SEC_THEN_ACT_RE.finditer(bn_shadow):
        sec_num, act_str = m.group(1), m.group(2)
        if sec_num in _ENACTMENT_YEARS:
            continue
        canon_act = _extract_bangla_act_key(act_str)
        if not canon_act:
            continue
        _append_unique(sec_keys, sec_seen, f"{canon_act}:{sec_num}")

    return prov_ids, sec_keys


# ---------------------------------------------------------------------------
# Case citation extraction
# ---------------------------------------------------------------------------

def _normalize_citation(raw: str) -> str:
    return _WS_RE.sub(" ", raw).strip(" ,;.")


def _extract_case_citations(text: str) -> list[CaseCitationRef]:
    candidates: list[tuple[int, int, str, str]] = []
    for reporter, pat in _CITATION_PATTERNS:
        for m in pat.finditer(text):
            raw = m.group(0)
            candidates.append((m.start(), m.end(), reporter, raw))

    if not candidates:
        return []

    # Sort longest span first so overlapping matches keep the most complete citation
    candidates.sort(key=lambda item: (-(item[1] - item[0]), item[0]))
    accepted: list[tuple[int, int, CaseCitationRef]] = []
    seen_norm: set[str] = set()

    for start, end, reporter, raw in candidates:
        if any(not (end <= as_ or start >= ae) for as_, ae, _ in accepted):
            continue
        norm = _normalize_citation(raw)
        key = norm.lower()
        if key in seen_norm:
            continue
        seen_norm.add(key)
        accepted.append((start, end, CaseCitationRef(raw=raw, normalized=norm, reporter=reporter)))

    accepted.sort(key=lambda item: item[0])
    return [ref for _, _, ref in accepted]


# ---------------------------------------------------------------------------
# Lexical query builder (stopword-cleaned for PG 'simple' tsvector)
# ---------------------------------------------------------------------------

def _is_bn_token(tok: str) -> bool:
    return bool(_BN_CHAR_RE.search(tok))


def _token_priority(tok: str) -> tuple[int, int]:
    low = tok.lower()
    is_prio = 1 if (tok in _PRIORITY_LEGAL_TERMS or low in _PRIORITY_LEGAL_TERMS) else 0
    return (is_prio, len(tok))


def _build_lexical_queries(
    text: str,
    citations: list[CaseCitationRef],
    language: str,
) -> tuple[str, list[str]]:
    # Remove matched citations before extracting content tokens (citations go to Exact channel)
    stripped = text
    for cit in citations:
        stripped = stripped.replace(cit.raw, " ")

    # Remove explicit provision IDs and canonical keys (handled by Exact channel)
    stripped = _PROVISION_ID_RE.sub(" ", stripped)
    stripped = _CANON_KEY_RE.sub(" ", stripped)

    quoted = [m.group(1).strip() for m in _QUOTED_PHRASE_RE.finditer(stripped)]

    en_tokens: list[str] = []
    bn_tokens: list[str] = []
    seen: set[str] = set()

    for raw_tok in _TOKEN_EXTRACT_RE.findall(stripped):
        tok = raw_tok.strip("-")
        if len(tok) < 2:
            continue
        low = tok.lower()
        if _is_bn_token(tok):
            if tok in _BN_STOPWORDS or tok in seen:
                continue
            seen.add(tok)
            bn_tokens.append(tok)
        else:
            if low in _EN_STOPWORDS or low in seen or tok.isdigit():
                continue
            seen.add(low)
            en_tokens.append(low)

    all_tokens = bn_tokens + en_tokens
    if not all_tokens and not quoted:
        return "", []

    # Rank tokens by legal priority then length (distinctiveness)
    ranked_all = sorted(all_tokens, key=_token_priority, reverse=True)
    ranked_en = sorted(en_tokens, key=_token_priority, reverse=True)
    ranked_bn = sorted(bn_tokens, key=_token_priority, reverse=True)

    # Primary lexical query: top 3-4 informative terms (keep tight for AND semantics)
    primary_terms = ranked_all[:4]
    if quoted:
        primary = f'"{quoted[0]}"'
    else:
        primary = " ".join(primary_terms)

    fallbacks: list[str] = []
    fb_seen: set[str] = {primary}

    def _add_fb(q_str: str) -> None:
        q_clean = _WS_RE.sub(" ", q_str).strip()
        if q_clean and q_clean not in fb_seen:
            fb_seen.add(q_clean)
            fallbacks.append(q_clean)

    # Fallback 1: mixed language -> try English-only content terms first (statutes & most judgments are EN)
    if language == "mixed" and ranked_en:
        _add_fb(" ".join(ranked_en[:4]))
        if len(ranked_en) >= 2:
            _add_fb(" ".join(ranked_en[:2]))

    # Fallback 2: tighter top-2 AND query
    if len(ranked_all) >= 2:
        _add_fb(" ".join(ranked_all[:2]))

    # Fallback 3: for mixed queries, Bangla-only terms
    if language == "mixed" and ranked_bn:
        _add_fb(" ".join(ranked_bn[:3]))

    # Fallback 4: OR-joined top 3 distinctive tokens (broad safety net for rare/BN phrases)
    or_source = ranked_en[:3] if (language == "mixed" and ranked_en) else ranked_all[:3]
    if len(or_source) >= 2:
        _add_fb(" OR ".join(or_source))
    elif or_source:
        _add_fb(or_source[0])

    return primary, fallbacks


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_query(
    query: str,
    *,
    expand_concordance: bool = True,
    use_db_concordance: bool = True,
    conn: Any = None,
) -> ParsedQuery:
    """Deterministically parse a legal search query into structured retrieval signals."""
    raw = query or ""
    norm = _WS_RE.sub(" ", raw).strip()
    language: Literal["en", "bn", "mixed"] = detect_language(norm)  # type: ignore[assignment]

    if not norm:
        return ParsedQuery(raw_query=raw, normalized_query="", language="en")

    provision_ids, section_keys = _extract_statute_refs(norm)
    concordance_keys = (
        expand_concordance_keys(section_keys, use_db=use_db_concordance, conn=conn)
        if expand_concordance and section_keys
        else []
    )
    all_section_keys = list(dict.fromkeys(section_keys + concordance_keys))
    case_citations = _extract_case_citations(norm)
    lexical_query, lexical_fallbacks = _build_lexical_queries(norm, case_citations, language)

    return ParsedQuery(
        raw_query=raw,
        normalized_query=norm,
        language=language,
        section_keys=section_keys,
        concordance_keys=concordance_keys,
        all_section_keys=all_section_keys,
        provision_ids=provision_ids,
        case_citations=case_citations,
        lexical_query=lexical_query,
        lexical_fallback_queries=lexical_fallbacks,
    )
