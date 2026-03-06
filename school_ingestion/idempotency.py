"""
Idempotency helpers — fingerprinting, duplicate detection.

Provides file-hash based idempotency and row-existence checks.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def compute_file_hash(path: str) -> str:
    """Compute SHA-256 hash of a file for change-detection."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


async def get_existing_row(
    db: AsyncSession,
    table: str,
    where_clause: str,
    params: dict[str, Any],
    columns: str = "*",
) -> dict[str, Any] | None:
    """
    Generic row-existence check.

    Usage::

        row = await get_existing_row(db, "schools", "email = :email", {"email": "x@y.com"})
    """
    sql = text(f"SELECT {columns} FROM {table} WHERE {where_clause} LIMIT 1")
    result = await db.execute(sql, params)
    row = result.mappings().first()
    return dict(row) if row else None


async def upsert_school_setting(
    db: AsyncSession,
    school_id: int,
    setting_key: str,
    setting_value: Any,
    description: str | None = None,
) -> None:
    """Upsert a school_settings row by (school_id, setting_key)."""
    val_json = json.dumps(setting_value) if not isinstance(setting_value, str) else setting_value

    existing = await get_existing_row(
        db, "school_settings",
        "school_id = :sid AND setting_key = :sk",
        {"sid": school_id, "sk": setting_key},
    )
    if existing:
        await db.execute(
            text(
                "UPDATE school_settings SET setting_value = :val, updated_at = now() "
                "WHERE school_id = :sid AND setting_key = :sk"
            ),
            {"val": val_json, "sid": school_id, "sk": setting_key},
        )
    else:
        await db.execute(
            text(
                "INSERT INTO school_settings (school_id, setting_key, setting_value, description) "
                "VALUES (:sid, :sk, :val, :desc)"
            ),
            {"sid": school_id, "sk": setting_key, "val": val_json, "desc": description},
        )
    await db.flush()
