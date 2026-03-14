"""
Data validators — phone, email, date, gender, name normalization.

Every function returns a cleaned value or None if invalid.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any


# ── Phone ───────────────────────────────────────────────────────────────────

def normalize_phone(raw: Any) -> str | None:
    """
    Normalize an Indian phone number to +91XXXXXXXXXX format.

    Returns None if the number is missing or invalid.
    The DB CHECK constraint ``is_valid_phone()`` expects this format.
    """
    if raw is None:
        return None
    phone = re.sub(r"[^0-9]", "", str(raw).strip())
    if not phone:
        return None
    if len(phone) == 10 and phone[0] in "6789":
        return f"+91{phone}"
    if len(phone) == 12 and phone.startswith("91") and phone[2] in "6789":
        return f"+{phone}"
    if len(phone) == 13 and phone.startswith("091"):
        return f"+91{phone[3:]}"
    return None


# ── Email ───────────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def validate_email(raw: Any) -> str | None:
    """Return cleaned email or None if invalid."""
    if raw is None:
        return None
    email = str(raw).strip().lower()
    if not email:
        return None
    if _EMAIL_RE.match(email):
        return email
    return None


# ── Gender ──────────────────────────────────────────────────────────────────

_GENDER_MAP = {
    "MALE": "Male",
    "FEMALE": "Female",
    "M": "Male",
    "F": "Female",
    "BOY": "Male",
    "GIRL": "Female",
    "OTHER": "Other",
    "PREFER NOT TO SAY": "Prefer not to say",
}


def map_gender(raw: Any) -> str | None:
    """Map raw gender string to DB-acceptable value."""
    if raw is None:
        return None
    key = str(raw).upper().strip()
    return _GENDER_MAP.get(key)


# ── Names ───────────────────────────────────────────────────────────────────

_TITLE_RE = re.compile(r"^(Mrs?\.?|Ms\.?|Dr\.?|Prof\.?)\s+", re.IGNORECASE)


def split_name(full_name: str) -> tuple[str, str]:
    """
    Split a full name into (first_name, last_name).

    Removes common titles (Mr., Mrs., Ms., Dr., Prof.).
    If only one word, last_name = ''.
    """
    name = _TITLE_RE.sub("", full_name.strip())
    parts = name.split(None, 1)
    if len(parts) >= 2:
        return parts[0].strip(), parts[1].strip()
    return parts[0].strip() if parts else full_name.strip(), ""


def generate_username(full_name: str) -> str:
    """
    Generate a username from a full name.

    Removes titles, then uses first.last pattern.
    """
    name = _TITLE_RE.sub("", full_name.strip())
    parts = name.strip().split()
    if len(parts) >= 2:
        return f"{parts[0].lower()}_{parts[-1].lower()}"
    return parts[0].lower() if parts else "user"


def build_dummy_email(username: str, school_id: int) -> str:
    """
    Build a deterministic dummy email for Supabase Auth.

    Format: {clean_username}.{school_id}@acadion.internal
    """
    clean = re.sub(r"[^a-z0-9.]", "", username.lower().replace(" ", "."))
    clean = re.sub(r"\.{2,}", ".", clean).strip(".")
    if not clean:
        clean = "user"
    return f"{clean}.{school_id}@acadion.internal"


# ── Dates ───────────────────────────────────────────────────────────────────

def parse_date(raw: Any) -> date | None:
    """Accept datetime, date, or string; return date or None."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
    return None


# ── String Cleaning ─────────────────────────────────────────────────────────

def clean_string(raw: Any) -> str | None:
    """Strip whitespace and return None for empty strings."""
    if raw is None:
        return None
    s = str(raw).strip()
    return s if s else None
