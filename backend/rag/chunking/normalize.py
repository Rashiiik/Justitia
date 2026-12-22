import hashlib
import re
from typing import Any, Optional

# Pre-compiled regex patterns
_BN_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
_BIJOY_TOKENS_RE = re.compile(r"(?:evsjv|wefv|Avcxj|wePvicwZ|†KvU©|†dŠR`vix|gvgjv)")
_BIJOY_SYMBOLS_RE = re.compile(r"[\u2020\u2021\u00a9\u00a8\u00ae\u00af]")

# Running header/footer cleanups ONLY for embed_text (never for verbatim text)
_GAZETTE_HEADER_RE = re.compile(
    r"(?:Sec\.\s*1\]\s*)?THE\s+GAZETTE\s+OF\s+INDIA\s+EXTRAORDINARY(?:\s*\[PART\s+[IVX]+[\u2014\-]+SEC\.\s*\d+\])?",
    re.IGNORECASE,
)
_PAGE_FOOTER_RE = re.compile(r"\bPage\s+\d+\s+of\s+\d+\b", re.IGNORECASE)
_BDLAWS_MARKER_RE = re.compile(r"\n\d+\n\[")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")

# Statute ref parsing
_WS_RE = re.compile(r"\s+")
_REF_LEAD_RE = re.compile(
    r"^(?P<prefix>s\.|ss\.|sec\.|section|sections|art\.|arts\.|article|articles)\s*"
    r"(?P<nums>[\dA-Za-z]+(?:\s*\([0-9A-Za-z]+\))?(?:\s*(?:,|/|and|&|-|to)\s*[\dA-Za-z]+(?:\s*\([0-9A-Za-z]+\))?)*)\s+"
    r"(?P<act>.+)$",
    re.IGNORECASE,
)
_SEC_NUM_TOKEN_RE = re.compile(r"\b(\d+[A-Za-z]?)\b")
_YEAR_RE = re.compile(r"\b(19[4-9]\d|20[0-3]\d)\b")

# Canonical act mapping (checked in order)
_ACT_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"bharatiya\s+nyaya\s+sanhita|\bbns\b", re.I), "bns"),
    (re.compile(r"bharatiya\s+nagarik\s+suraksha\s+sanhita|\bbnss\b", re.I), "bnss"),
    (re.compile(r"bharatiya\s+sakshya\s+adhiniyam|\bbsa\b", re.I), "bsa"),
    (re.compile(r"penal\s+code|\bipc\b|\bppc\b", re.I), "penal_code"),
    (re.compile(r"code\s+of\s+criminal\s+procedure|criminal\s+procedure\s+code|\bcr\.?\s*p\.?\s*c\.?\b", re.I), "crpc"),
    (re.compile(r"evidence\s+act|indian\s+evidence|\biea\b", re.I), "evidence_act"),
    (re.compile(r"qanun[\-\s]e[\-\s]shahadat|\bqso\b", re.I), "qso"),
    (re.compile(r"constitution", re.I), "constitution"),
    (re.compile(r"negotiable\s+instruments|\bni\s+act\b", re.I), "ni_act"),
    (re.compile(r"prevention\s+of\s+corruption|\bpc\s+act\b", re.I), "pc_act"),
    (re.compile(r"\bndps\b", re.I), "ndps_act"),
    (re.compile(r"arms\s+act", re.I), "arms_act"),
    (re.compile(r"\btada\b", re.I), "tada_act"),
    (re.compile(r"dowry\s+prohibition", re.I), "dowry_prohibition_act"),
    (re.compile(r"\bpocso\b", re.I), "pocso_act"),
    (re.compile(r"nari[\-\s]?o[\-\s]?shishu", re.I), "nari_o_shishu_act"),
    (re.compile(r"customs\s+act", re.I), "customs_act"),
    (re.compile(r"income[\-\s]?tax", re.I), "income_tax_act"),
    (re.compile(r"information\s+technology|\bit\s+act\b", re.I), "it_act"),
    (re.compile(r"motor\s+vehicles", re.I), "motor_vehicles_act"),
    (re.compile(r"specific\s+relief", re.I), "specific_relief_act"),
    (re.compile(r"transfer\s+of\s+property", re.I), "transfer_of_property_act"),
    (re.compile(r"limitation\s+act", re.I), "limitation_act"),
    (re.compile(r"contract\s+act", re.I), "contract_act"),
]

# Act key -> canonical act name
ACT_KEY_TO_CANONICAL: dict[str, str] = {
    "penal_code_1860": "penal_code",
    "in_ipc_1860": "penal_code",
    "pk_ppc_1860": "penal_code",
    "crpc_1898": "crpc",
    "in_crpc_1973": "crpc",
    "pk_crpc_1898": "crpc",
    "evidence_act_1872": "evidence_act",
    "in_evidence_1872": "evidence_act",
    "in_bns_2023": "bns",
    "in_bnss_2023": "bnss",
    "in_bsa_2023": "bsa",
    "pk_qso_1984": "qso",
}

# Direct in-text section/article detection for chunks
_INLINE_REF_RE = re.compile(
    r"\b(?:sections?|ss?\.|articles?|arts?\.)\s*"
    r"(\d+[A-Za-z]?(?:\s*(?:,|/|and|&)\s*\d+[A-Za-z]?){0,6})"
    r"(?:\s*(?:\([0-9a-zA-Z]+\))*)?"
    r"\s+(?:of\s+the\s+|under\s+the\s+)?"
    r"(Penal\s+Code|I\.?P\.?C\.?|Code\s+of\s+Criminal\s+Procedure|Criminal\s+Procedure\s+Code|Cr\.?\s*P\.?\s*C\.?|"
    r"Indian\s+Evidence\s+Act|Evidence\s+Act|Bharatiya\s+Nyaya\s+Sanhita|BNS|"
    r"Bharatiya\s+Nagarik\s+Suraksha\s+Sanhita|BNSS|Bharatiya\s+Sakshya\s+Adhiniyam|BSA|Constitution)",
    re.IGNORECASE,
)

# Loose section number lookup within a chunk when cross-referencing doc_statute_keys
_CHUNK_SEC_NUM_RE = re.compile(
    r"\b(?:section|sec\.|s\.|ss\.|u/s\.?|article|art\.|arts?\.)\s*"
    r"(\d+[A-Za-z]?(?:\s*(?:,|/|and|&)\s*\d+[A-Za-z]?){0,6})",
    re.IGNORECASE,
)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def estimate_tokens_bge_m3(text: str) -> int:
    if not text:
        return 0
    bn_chars = len(_BN_CHAR_RE.findall(text))
    other_chars = len(text) - bn_chars
    est = int(round((bn_chars / 2.0) + (other_chars / 4.0)))
    return max(1, est)


def detect_language(text: str) -> str:
    if not text:
        return "en"
    non_ws = sum(1 for ch in text if not ch.isspace())
    if non_ws == 0:
        return "en"
    bn_chars = len(_BN_CHAR_RE.findall(text))
    ratio = bn_chars / non_ws
    if ratio > 0.70:
        return "bn"
    if ratio > 0.05:
        return "mixed"
    return "en"


def is_bijoy_ansi(text: str) -> bool:
    if not text:
        return False
    sample = text[:2000]
    non_ws = sum(1 for ch in sample if not ch.isspace())
    if non_ws == 0:
        return False
    bn_ratio = len(_BN_CHAR_RE.findall(sample)) / non_ws
    # Never flag valid Unicode Bangla
    if bn_ratio >= 0.05:
        return False
    if _BIJOY_TOKENS_RE.search(sample):
        return True
    symbol_hits = len(_BIJOY_SYMBOLS_RE.findall(sample))
    if symbol_hits >= 5 and (symbol_hits / non_ws) >= 0.01:
        return True
    return False


def clean_for_embedding(text: str) -> str:
    cleaned = _GAZETTE_HEADER_RE.sub(" ", text)
    cleaned = _PAGE_FOOTER_RE.sub(" ", cleaned)
    cleaned = _BDLAWS_MARKER_RE.sub("[", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def trim_span(source: str, start: int, end: int) -> tuple[int, int]:
    n = len(source)
    s = max(0, min(start, n))
    e = max(s, min(end, n))
    while s < e and source[s].isspace():
        s += 1
    while e > s and source[e - 1].isspace():
        e -= 1
    return s, e


def canonicalize_act_name(raw_act: str) -> Optional[str]:
    norm = _WS_RE.sub(" ", raw_act).strip()
    for pat, canon in _ACT_ALIASES:
        if pat.search(norm):
            return canon
    # Fallback slug for less common statutes
    slug = re.sub(r"\([^)]*\)", "", norm)
    slug = re.sub(r",?\s*\b(?:18|19|20)\d{2}\b", "", slug)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", slug).strip("_").lower()
    if not slug or len(slug) > 48:
        return None
    return slug


def normalize_statute_refs(refs: list[str] | None) -> list[str]:
    if not refs:
        return []
    keys: set[str] = set()
    for raw in refs:
        if not raw:
            continue
        cleaned = _WS_RE.sub(" ", raw).strip()
        m = _REF_LEAD_RE.match(cleaned)
        if not m:
            continue
        canon_act = canonicalize_act_name(m.group("act"))
        if not canon_act:
            continue
        nums_str = m.group("nums")
        # Remove subsection parentheticals like (1) or (a) before extracting section numbers
        nums_str = re.sub(r"\([0-9A-Za-z]+\)", "", nums_str)
        # Skip overly broad ranges like "to"
        for tok in _SEC_NUM_TOKEN_RE.findall(nums_str):
            if tok.lower() in {"and", "to"}:
                continue
            keys.add(f"{canon_act}:{tok}")
    return sorted(keys)


def extract_chunk_statute_keys(
    chunk_text: str, doc_statute_keys: list[str]
) -> list[str]:
    found: set[str] = set()
    if not chunk_text:
        return []

    # 1. Explicit inline mentions like "Section 302 of the Penal Code"
    for m in _INLINE_REF_RE.finditer(chunk_text):
        nums_str, act_str = m.group(1), m.group(2)
        canon_act = canonicalize_act_name(act_str)
        if not canon_act:
            continue
        for tok in _SEC_NUM_TOKEN_RE.findall(nums_str):
            found.add(f"{canon_act}:{tok}")

    # 2. Match section numbers mentioned in chunk against known doc_statute_keys
    if doc_statute_keys:
        by_num: dict[str, list[str]] = {}
        for k in doc_statute_keys:
            if ":" in k:
                _, sec = k.split(":", 1)
                by_num.setdefault(sec.upper(), []).append(k)
        for m in _CHUNK_SEC_NUM_RE.finditer(chunk_text):
            for tok in _SEC_NUM_TOKEN_RE.findall(m.group(1)):
                for k in by_num.get(tok.upper(), ()):
                    found.add(k)

    return sorted(found)


def extract_chunk_cited_cases(
    chunk_text: str, doc_cited_cases: list[dict[str, Any]] | None
) -> list[str]:
    if not chunk_text or not doc_cited_cases:
        return []
    hits: set[str] = set()
    low_text = chunk_text.lower()
    for item in doc_cited_cases:
        if not isinstance(item, dict):
            continue
        cit = (item.get("citation") or "").strip()
        name = (item.get("case_name") or "").strip()
        matched = False
        if cit and cit.lower() in low_text:
            matched = True
        elif name and len(name) >= 5 and name.lower() in low_text:
            matched = True
        if matched:
            hits.add(cit if cit else name)
    return sorted(hits)


def extract_year(
    year: Any,
    judgment_date: Optional[str],
    case_numbers: list[str] | None = None,
) -> Optional[int]:
    if isinstance(year, int) and 1900 <= year <= 2035:
        return year
    if judgment_date:
        m = _YEAR_RE.search(judgment_date)
        if m:
            return int(m.group(1))
    if case_numbers:
        for cn in case_numbers:
            m = _YEAR_RE.search(cn or "")
            if m:
                return int(m.group(1))
    return None
