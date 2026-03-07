"""
Fuzzy name matching for teachers and subjects.

Uses difflib.SequenceMatcher for name similarity scoring.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

_TITLE_RE = re.compile(r"\b(Mrs?|Ms|Dr|Mr)\b\.?\s*", re.IGNORECASE)


def _clean_name(name: str) -> str:
    """Remove titles, lowercase, strip whitespace."""
    return _TITLE_RE.sub("", name).strip().lower()


def fuzzy_match_teacher(
    input_name: str,
    teacher_list: list[dict[str, Any]] | list[str],
    threshold: float = 0.6,
) -> dict[str, Any] | str | None:
    """
    Return the best-matching teacher (dict or string) or None if confidence < threshold.

    Accepts a list of dicts (each with a 'full_name' key) or a list of plain strings.
    """
    if not input_name or not teacher_list:
        return None

    input_clean = _clean_name(input_name)
    best_match: dict[str, Any] | str | None = None
    best_ratio: float = 0.0

    for teacher in teacher_list:
        if isinstance(teacher, dict):
            teacher_clean = _clean_name(teacher.get("full_name", ""))
        else:
            teacher_clean = _clean_name(str(teacher))
        ratio = SequenceMatcher(None, input_clean, teacher_clean).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = teacher

    return best_match if best_ratio >= threshold else None


# ── Subject aliases ─────────────────────────────────────────────────────────

SUBJECT_ALIASES: dict[str, str] = {
    "social studies": "Social Science",
    "sst": "Social Science",
    "maths": "Mathematics",
    "math": "Mathematics",
    "bio": "Biology",
    "evs": "Environmental Science",
    "computer": "Computer Science",
    "computers": "Computer Science",
    "cs": "Computer Science",
    "p.e.": "Physical Education",
    "pe": "Physical Education",
    "pt": "Physical Education",
    "phy ed": "Physical Education",
    "english lang": "English",
    "english language": "English",
}


def fuzzy_match_subject(
    input_name: str,
    subject_list: list[dict[str, Any]] | list[str],
    threshold: float = 0.6,
) -> dict[str, Any] | str | None:
    """
    Return the best-matching subject (dict or string) or None.

    Checks: exact → alias → fuzzy.
    Accepts a list of dicts (each with a 'name' key) or a list of plain strings.
    """
    if not input_name or not subject_list:
        return None

    input_lower = input_name.strip().lower()

    # Exact match
    for subj in subject_list:
        subj_name = subj.get("name", "") if isinstance(subj, dict) else str(subj)
        if subj_name.strip().lower() == input_lower:
            return subj

    # Alias match
    alias_canonical = SUBJECT_ALIASES.get(input_lower)
    if alias_canonical:
        for subj in subject_list:
            subj_name = subj.get("name", "") if isinstance(subj, dict) else str(subj)
            if subj_name.strip().lower() == alias_canonical.lower():
                return subj

    # Fuzzy match
    best_match: dict[str, Any] | str | None = None
    best_ratio: float = 0.0

    for subj in subject_list:
        subj_lower = (subj.get("name", "") if isinstance(subj, dict) else str(subj)).strip().lower()
        ratio = SequenceMatcher(None, input_lower, subj_lower).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = subj

    return best_match if best_ratio >= threshold else None
