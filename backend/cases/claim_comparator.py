"""Deterministic claim comparison & claim status engine (FR-33, FR-37, NFR-17).

Pure Python, zero database or LLM calls. Compares claims about the same event or
topic as `consistent`, `contradictory`, or `different_detail`, and assigns
`alleged`, `disputed`, `admitted`, or `unresolved` — never presenting a claim as
established fact.
"""

from __future__ import annotations

import hashlib
import re
from typing import Literal, Sequence

from pydantic import BaseModel

ClaimRelation = Literal["consistent", "contradictory", "different_detail"]
ClaimStatus = Literal["alleged", "disputed", "admitted", "unresolved"]

_TOKEN_RE = re.compile(r"[\w\u0980-\u09ff]+", re.UNICODE)

_STOPWORDS = frozenset(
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
        "has",
        "had",
        "have",
        "that",
        "this",
        "who",
        "when",
        "where",
        "after",
        "before",
        "he",
        "she",
        "they",
        "his",
        "her",
        "their",
        "it",
        "its",
        "not",
        "no",
        "stated",
        "claimed",
        "alleged",
        "reported",
    }
)

# Deterministic factual/legal contradiction cue pairs (checked symmetrically).
_CONFLICT_PAIRS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "vital_state_at_scene",
        (
            "confirm death",
            "confirmed death",
            "already dead",
            "dead on the spot",
            "additional round to confirm",
            "died immediately",
            "killed immediately",
            "mrit",
            "মৃত্যু নিশ্চিত",
        ),
        (
            "still alive",
            "begging for water",
            "asked for water",
            "alive when",
            "still breathing",
            "জীবিত ছিল",
            "পানি চেয়ে",
        ),
    ),
    (
        "cause_of_death_mechanism",
        (
            "strictly firearm",
            "firearm weapon",
            "firearm injury",
            "gunshot",
            "hemorrhage and shock",
            "due to firearm",
            "bullet wound",
        ),
        (
            "boot stomp",
            "stomped on",
            "stomp on his chest",
            "blunt trauma",
            "chest and neck assault",
            "rib fracture",
            "neck muscle tear",
        ),
    ),
    (
        "seizure_origin",
        (
            "recovered from car",
            "recovered from vehicle",
            "seized from victim",
            "found in possession",
            "yaba recovered from",
            "narcotics in car",
        ),
        (
            "planted",
            "came from pradeep",
            "from noah microbus",
            "microbus",
            "brought from police",
            "fabricated seizure",
        ),
    ),
    (
        "self_defence_vs_unarmed",
        (
            "self-defence",
            "self defence",
            "self-defense",
            "pointed pistol",
            "aimed pistol",
            "threatened to fire",
            "attempted to shoot",
        ),
        (
            "pistol in holster",
            "in his holster",
            "holstered",
            "unarmed",
            "hands raised",
            "raised his hands",
            "hands up",
        ),
    ),
    (
        "confession_voluntariness",
        (
            "voluntary",
            "voluntarily",
            "freely made",
            "without coercion",
        ),
        (
            "coerced",
            "tortured",
            "retracted",
            "custodial coercion",
            "forced confession",
            "under duress",
        ),
    ),
    (
        "scene_presence",
        (
            "arrived after",
            "post-shooting",
            "not present",
            "absent from scene",
            "came later",
            "after the shooting",
        ),
        (
            "present at scene",
            "participated in shooting",
            "opened fire",
            "fired shots",
            "fired one additional",
        ),
    ),
)


class GraphClaimInput(BaseModel):
    claim_id: str
    doc_id: str
    passage_id: str
    speaker_person_id: str | None = None
    speaker_name: str | None = None
    party_side: str = "unknown"
    about_event_id: str | None = None
    claim_text: str
    polarity: Literal["affirms", "denies"]
    basis: Literal["direct", "hearsay", "belief"]


class ClaimComparisonResult(BaseModel):
    comparison_id: str
    claim_a_id: str
    claim_b_id: str
    event_id: str | None = None
    relation: ClaimRelation
    reason: str


def _content_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall((text or "").lower())
        if len(tok) >= 3 and tok not in _STOPWORDS
    }


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def _detect_conflict_cue(text_a: str, text_b: str) -> str | None:
    la = (text_a or "").lower()
    lb = (text_b or "").lower()
    for cue_name, side_a_terms, side_b_terms in _CONFLICT_PAIRS:
        a_hit_1 = any(t in la for t in side_a_terms)
        a_hit_2 = any(t in la for t in side_b_terms)
        b_hit_1 = any(t in lb for t in side_a_terms)
        b_hit_2 = any(t in lb for t in side_b_terms)
        if (a_hit_1 and b_hit_2) or (a_hit_2 and b_hit_1):
            return cue_name
    return None


def _short_cmp_id(case_id: str, a_id: str, b_id: str) -> str:
    pair = sorted((a_id, b_id))
    digest = hashlib.sha256(f"{case_id}:{pair[0]}:{pair[1]}".encode("utf-8")).hexdigest()[:12]
    return f"cmp_{digest}"


def _classify_pair(a: GraphClaimInput, b: GraphClaimInput, tok_a: set[str], tok_b: set[str]) -> tuple[ClaimRelation, str]:
    # 1. Opposite polarity on the same event/subject
    if a.polarity != b.polarity:
        return (
            "contradictory",
            f"Opposite polarity on same subject ({a.polarity} vs {b.polarity}).",
        )

    # 2. Deterministic factual/legal conflict cues
    cue = _detect_conflict_cue(a.claim_text, b.claim_text)
    if cue is not None:
        return (
            "contradictory",
            f"Conflicting account detected on '{cue}'.",
        )

    # 3. Same polarity & no conflict -> consistent vs different_detail
    sim = _jaccard(tok_a, tok_b)
    if sim >= 0.45:
        return (
            "consistent",
            f"Same polarity with overlapping factual detail (similarity={sim:.2f}).",
        )
    return (
        "different_detail",
        f"Same event/topic and polarity with distinct details (similarity={sim:.2f}).",
    )


def compare_claims(
    case_id: str,
    claims: Sequence[GraphClaimInput],
) -> tuple[list[ClaimComparisonResult], dict[str, ClaimStatus]]:
    """Compare related claims and compute deterministic claim statuses (FR-37, FR-33)."""
    n = len(claims)
    if n == 0:
        return [], {}

    tokens = [_content_tokens(c.claim_text) for c in claims]
    by_id = {c.claim_id: c for c in claims}
    comparisons: list[ClaimComparisonResult] = []
    seen_pairs: set[tuple[str, str]] = set()

    for i in range(n):
        for j in range(i + 1, n):
            a, b = claims[i], claims[j]
            if a.claim_id == b.claim_id:
                continue
            pair_key = (min(a.claim_id, b.claim_id), max(a.claim_id, b.claim_id))
            if pair_key in seen_pairs:
                continue

            # Compare only across distinct speakers or documents/passages.
            same_speaker = bool(
                a.speaker_person_id and b.speaker_person_id and a.speaker_person_id == b.speaker_person_id
            )
            if same_speaker and a.passage_id == b.passage_id:
                continue

            related = False
            shared_event_id: str | None = None
            if a.about_event_id and b.about_event_id and a.about_event_id == b.about_event_id:
                related = True
                shared_event_id = a.about_event_id
            else:
                # Fallback: compare unassigned (or differently-tagged) claims with strong lexical overlap
                # or explicit factual conflict cues.
                sim = _jaccard(tokens[i], tokens[j])
                has_cue = _detect_conflict_cue(a.claim_text, b.claim_text) is not None
                if sim >= 0.35 or has_cue:
                    related = True
                    shared_event_id = a.about_event_id or b.about_event_id

            if not related:
                continue

            relation, reason = _classify_pair(a, b, tokens[i], tokens[j])
            seen_pairs.add(pair_key)
            comparisons.append(
                ClaimComparisonResult(
                    comparison_id=_short_cmp_id(case_id, pair_key[0], pair_key[1]),
                    claim_a_id=pair_key[0],
                    claim_b_id=pair_key[1],
                    event_id=shared_event_id,
                    relation=relation,
                    reason=reason,
                )
            )

    # Compute claim statuses (never established fact; FR-33, FR-37).
    has_contradiction: dict[str, bool] = {c.claim_id: False for c in claims}
    has_cross_side_consistent: dict[str, bool] = {c.claim_id: False for c in claims}
    has_direct_consistent: dict[str, bool] = {c.claim_id: False for c in claims}

    for cmp in comparisons:
        ca = by_id[cmp.claim_a_id]
        cb = by_id[cmp.claim_b_id]
        if cmp.relation == "contradictory":
            has_contradiction[ca.claim_id] = True
            has_contradiction[cb.claim_id] = True
        elif cmp.relation == "consistent":
            sides = {ca.party_side, cb.party_side}
            if sides == {"prosecution", "defence"}:
                has_cross_side_consistent[ca.claim_id] = True
                has_cross_side_consistent[cb.claim_id] = True
            if cb.basis == "direct":
                has_direct_consistent[ca.claim_id] = True
            if ca.basis == "direct":
                has_direct_consistent[cb.claim_id] = True

    statuses: dict[str, ClaimStatus] = {}
    for c in claims:
        if has_contradiction[c.claim_id]:
            statuses[c.claim_id] = "disputed"
        elif has_cross_side_consistent[c.claim_id]:
            statuses[c.claim_id] = "admitted"
        elif c.basis in ("hearsay", "belief") and not has_direct_consistent[c.claim_id]:
            statuses[c.claim_id] = "unresolved"
        else:
            statuses[c.claim_id] = "alleged"

    return comparisons, statuses
