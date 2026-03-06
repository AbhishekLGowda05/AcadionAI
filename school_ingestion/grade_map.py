"""
Grade-level mapping — converts class labels to DB grade_level integers.

The DB constraint is: CHECK (grade_level >= 1 AND grade_level <= 12).
Pre-primary (Nursery, JKG, SKG) map to 1, 2, 3 — same as Class 1, 2, 3.
class_id (PK) is the true disambiguator.
"""

from __future__ import annotations

GRADE_LEVEL_MAP: dict[str, int] = {
    "nursery": 1, "nur": 1,
    "lkg": 2, "junior kg": 2, "jr.kg": 2, "jr. kg": 2, "jr kg": 2,
    "ukg": 3, "senior kg": 3, "sr.kg": 3, "sr. kg": 3, "sr kg": 3,
    "i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5,
    "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12,
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
    "7": 7, "8": 8, "9": 9, "10": 10, "11": 11, "12": 12,
}

PRE_PRIMARY_LABELS = {
    "nursery", "nur", "lkg", "junior kg", "jr.kg", "jr. kg",
    "jr kg", "ukg", "senior kg", "sr.kg", "sr. kg", "sr kg",
}


def map_grade_level(raw: str) -> int:
    """Convert a class label to a grade_level integer (1-12)."""
    key = str(raw).strip().lower()
    if key.startswith("class "):
        key = key[6:].strip()
    if key in GRADE_LEVEL_MAP:
        return GRADE_LEVEL_MAP[key]
    raise ValueError(f"Unknown grade level: {raw!r}")


def parse_class_section(raw: str) -> tuple[str, str]:
    """
    Parse combined class-section strings like '6A', 'Class 6 A', '6 A'.

    Returns (class_name_or_number, section_letter).
    """
    s = str(raw).strip()
    if s.lower().startswith("class "):
        s = s[6:].strip()

    # Try to split last character as section if it's a single letter
    if len(s) >= 2 and s[-1].isalpha() and (s[-2] == " " or s[-2].isdigit()):
        section = s[-1].upper()
        class_part = s[:-1].strip()
        if class_part:
            return class_part, section

    # Fallback: split on space
    parts = s.rsplit(None, 1)
    if len(parts) == 2 and len(parts[1]) == 1 and parts[1].isalpha():
        return parts[0], parts[1].upper()

    return s, "A"
