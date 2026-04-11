"""
Communication Module — Pagination and Ordering Utilities
=========================================================

Reusable functions that apply ordering and pagination to SQLAlchemy
Select statements.

Design rules:
    - Accept a Select statement, apply clauses, return the modified statement
    - Never execute queries — execution belongs to the repository layer
    - Never import repositories, schemas, or services
    - apply_ordering uses created_at DESC as primary, id DESC as tiebreaker
      so results are stable across pages even when created_at values collide

Usage pattern (in a repository):
    stmt = select(Announcement).where(Announcement.school_id == school_id)
    stmt = apply_announcement_filters(stmt, filters)
    stmt = apply_ordering(stmt, Announcement)
    stmt = apply_pagination(stmt, filters.limit, filters.offset)
    result = await self.session.execute(stmt)
"""

from __future__ import annotations

from sqlalchemy.sql import Select


# ══════════════════════════════════════════════════════════════════════════════
# Pagination
# ══════════════════════════════════════════════════════════════════════════════

def apply_pagination(stmt: Select, limit: int, offset: int) -> Select:
    """
    Apply LIMIT and OFFSET clauses to a Select statement.

    Args:
        stmt:   A SQLAlchemy Select object.
        limit:  Maximum number of rows to return.
        offset: Number of rows to skip before returning results.

    Returns:
        The modified Select statement with LIMIT and OFFSET applied.
    """
    return stmt.limit(limit).offset(offset)


# ══════════════════════════════════════════════════════════════════════════════
# Ordering
# ══════════════════════════════════════════════════════════════════════════════

def apply_ordering(stmt: Select, model) -> Select:
    """
    Apply standard descending chronological ordering to a Select statement.

    Order: created_at DESC, id DESC

    created_at DESC ensures newest records appear first.
    id DESC is the tiebreaker for rows inserted within the same timestamp
    (possible under high concurrency) — it guarantees a stable, deterministic
    page order so cursor-based pagination added in future remains consistent.

    Args:
        stmt:  A SQLAlchemy Select object.
        model: The SQLAlchemy ORM model class being queried. Must have
               both created_at and id columns.

    Returns:
        The modified Select statement with ORDER BY applied.
    """
    return stmt.order_by(
        model.created_at.desc(),
        model.id.desc(),
    )
