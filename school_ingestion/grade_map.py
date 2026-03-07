"""
Grade-level mapping — converts class labels to DB grade_level integers.

Indian school taxonomy (corrected):
  -2 = Nursery / Playgroup / Pre-Nursery
  -1 = LKG (Lower Kindergarten / Junior KG / JKG)
   0 = UKG (Upper Kindergarten / Senior KG / SKG)
   1 = Class 1  ...  12 = Class 12

IMPORTANT: The DB constraint on public.classes.grade_level must be:
  CHECK (grade_level >= -2 AND grade_level <= 12)
  See migration: migrations/20260306120000_fix_grade_level_constraint.sql

class_id (PK) is always the true disambiguator; grade_level is for ordering
and display grouping only.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Core grade level integer map
# Keys are normalised (lowercase, stripped) class label variants.
# ---------------------------------------------------------------------------
GRADE_LEVEL_MAP: dict[str, int] = {
    # ── Pre-Nursery / Playgroup (grade_level = -2) ──────────────────────
    "playgroup": -2,
    "play group": -2,
    "pg": -2,
    "pre-nursery": -2,
    "pre nursery": -2,
    "prenursery": -2,
    "pn": -2,
    "nursery": -2,
    "nur": -2,

    # ── LKG — Lower Kindergarten (grade_level = -1) ──────────────────────
    "lkg": -1,
    "l.k.g": -1,
    "l.k.g.": -1,
    "lower kg": -1,
    "lower kindergarten": -1,
    "junior kg": -1,
    "junior kindergarten": -1,
    "jr.kg": -1,
    "jr. kg": -1,
    "jr kg": -1,
    "jrkg": -1,
    "jkg": -1,
    "j.k.g": -1,
    "j.k.g.": -1,

    # ── UKG — Upper Kindergarten (grade_level = 0) ───────────────────────
    "ukg": 0,
    "u.k.g": 0,
    "u.k.g.": 0,
    "upper kg": 0,
    "upper kindergarten": 0,
    "senior kg": 0,
    "senior kindergarten": 0,
    "sr.kg": 0,
    "sr. kg": 0,
    "sr kg": 0,
    "srkg": 0,
    "skg": 0,
    "s.k.g": 0,
    "s.k.g.": 0,
    "kg": 0,  # bare "KG" defaults to UKG (most common Indian convention)

    # ── Class 1–12 (Roman numerals) ──────────────────────────────────────
    "i": 1,
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
    "xi": 11,
    "xii": 12,

    # ── Class 1–12 (Arabic numerals as strings) ──────────────────────────
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
    "7": 7, "8": 8, "9": 9, "10": 10, "11": 11, "12": 12,
}

# ---------------------------------------------------------------------------
# Set of all normalised labels that are pre-primary (grade_level <= 0)
# Used by pipeline & validators to apply pre-primary-specific business rules.
# ---------------------------------------------------------------------------
PRE_PRIMARY_LABELS: set[str] = {
    k for k, v in GRADE_LEVEL_MAP.items() if v <= 0
}

# ---------------------------------------------------------------------------
# Human-readable display labels for the frontend / report cards / UI.
# Frontend should use this mapping when rendering grade_level integers.
# ---------------------------------------------------------------------------
GRADE_LEVEL_DISPLAY: dict[int, str] = {
    -2: "Nursery",
    -1: "LKG",
     0: "UKG",
     1: "Class 1",   2: "Class 2",   3: "Class 3",
     4: "Class 4",   5: "Class 5",   6: "Class 6",
     7: "Class 7",   8: "Class 8",   9: "Class 9",
    10: "Class 10",  11: "Class 11", 12: "Class 12",
}


def map_grade_level(raw: str) -> int:
    """
    Convert a class label string to a grade_level integer (-2 to 12).

    Handles:
      - Pre-primary labels: Nursery (-2), LKG (-1), UKG (0)
      - Roman numerals: I–XII (1–12)
      - Arabic numerals: 1–12
      - Common Indian school abbreviations and variant spellings

    Raises ValueError if the label cannot be recognised.
    """
    key = str(raw).strip().lower()

    # Strip float suffix as safety net (e.g. "1.0" → "1")
    if key.endswith('.0'):
        try:
            key = str(int(float(key)))
        except (ValueError, TypeError):
            pass

    # Strip leading "class " prefix (e.g. "Class 6" → "6")
    if key.startswith("class "):
        key = key[6:].strip()
    if key in GRADE_LEVEL_MAP:
        return GRADE_LEVEL_MAP[key]
    raise ValueError(
        f"Unknown grade level: {raw!r}. "
        f"Accepted values include: Nursery, LKG, UKG, 1–12, I–XII, "
        f"Junior KG, Senior KG, and common variants."
    )


def is_pre_primary(grade_level: int) -> bool:
    """Return True if this grade level is pre-primary (Nursery, LKG, or UKG)."""
    return grade_level <= 0


def get_display_label(grade_level: int) -> str:
    """Return the human-readable display label for a grade_level integer."""
    return GRADE_LEVEL_DISPLAY.get(grade_level, f"Grade {grade_level}")


def parse_class_section(raw: str) -> tuple[str, str]:
    """
    Parse combined class-section strings into (class_name, section_letter).

    Handles formats:
      - "6A"          → ("6", "A")
      - "Class 6 A"   → ("6", "A")
      - "LKG A"       → ("LKG", "A")
      - "Junior KG B" → ("JUNIOR KG", "B")
      - "UKGA"        → ("UKG", "A")
      - "Senior KG"   → ("SENIOR KG", "A")   ← section defaults to A

    Returns (class_name_normalised, section_letter_uppercase).
    """
    s = str(raw).strip()

    # Strip leading "class " prefix
    if s.lower().startswith("class "):
        s = s[6:].strip()

    # ── Handle pre-primary labels with optional section suffix ───────────
    # Sort by length descending so "Junior KG" is matched before "KG"
    for label in sorted(PRE_PRIMARY_LABELS, key=len, reverse=True):
        if s.lower().startswith(label):
            remainder = s[len(label):].strip()
            if remainder and len(remainder) == 1 and remainder.isalpha():
                return label.upper(), remainder.upper()
            # No section suffix — default to "A"
            return label.upper(), "A"

    # ── Numeric / Roman numeral classes ─────────────────────────────────
    # Try to split last character as section if it's a single alpha and
    # the preceding character is a digit or space.
    if len(s) >= 2 and s[-1].isalpha() and (s[-2] == " " or s[-2].isdigit()):
        section = s[-1].upper()
        class_part = s[:-1].strip()
        if class_part:
            return class_part, section

    # Fallback: split on last space
    parts = s.rsplit(None, 1)
    if len(parts) == 2 and len(parts[1]) == 1 and parts[1].isalpha():
        return parts[0], parts[1].upper()

    # No section found — default to "A"
    return s, "A"
