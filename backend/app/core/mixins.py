"""
SQLAlchemy 2.0 ORM Mixins — Multi-Tenancy, Timestamps & Soft Delete

Reusable mixin classes for the school ERP data model.  Every table that holds
school-specific data should compose these mixins to get consistent columns and
behaviour across the entire schema.

Mixins
------
``TimestampMixin``
    Automatic ``created_at`` / ``updated_at`` columns.

``SchoolIsolatedMixin``
    Adds an indexed ``school_id`` FK — the primary multi-tenancy guard at the
    ORM level.  Combined with Supabase RLS this guarantees tenant isolation
    even if application code has a bug.

``SoftDeleteMixin``
    ``is_deleted`` + ``deleted_at`` columns and a convenience
    ``soft_delete()`` helper.  In a school ERP, data must **never** be
    hard-deleted (fee records, transcripts, audit trails).

Usage::

    from app.db.base import Base
    from app.core.mixins import SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin

    class Student(Base, SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin):
        __tablename__ = "students"

        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        full_name: Mapped[str] = mapped_column(String(200), nullable=False)
        # school_id, created_at, updated_at, is_deleted, deleted_at
        # are all inherited automatically.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

if TYPE_CHECKING:
    import datetime as dt


# ======================================================================
# TimestampMixin — Automatic created_at / updated_at
# ======================================================================

class TimestampMixin:
    """
    Adds ``created_at`` and ``updated_at`` columns with automatic timestamps.

    Behaviour
    ---------
    - **INSERT** — Both columns are set to ``NOW()`` at the database level via
      ``server_default=func.now()``.
    - **UPDATE** — ``updated_at`` is refreshed automatically via ``onupdate``;
      ``created_at`` remains unchanged.

    All timestamps are **timezone-aware** (``DateTime(timezone=True)``) and
    stored as ``TIMESTAMP WITH TIME ZONE`` in PostgreSQL — eliminating any
    ambiguity about UTC vs local time.

    ``func.now()`` delegates to the database clock, avoiding clock-skew
    issues that arise when multiple application servers use Python-side
    ``datetime.utcnow()``.
    """

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp (UTC, set by database)",
    )

    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Last modification timestamp (UTC, refreshed on every UPDATE)",
    )


# ======================================================================
# SchoolIsolatedMixin — Multi-Tenancy Guard
# ======================================================================

class SchoolIsolatedMixin:
    """
    Adds a ``school_id`` foreign-key column that ties every row to a school.

    **This is the PRIMARY multi-tenancy enforcement layer at the ORM level.**

    Rules
    -----
    1. ``school_id`` is extracted from the verified JWT — **NEVER** from the
       request body, query parameters, or any user-controlled input.
    2. All repository queries **MUST** filter by ``school_id``.
    3. Supabase RLS policies provide a second safety net at the database level.
    4. The column is **indexed** for fast lookups and JOIN performance.

    Security Warning
    ~~~~~~~~~~~~~~~~
    If you forget to filter by ``school_id`` in a query, RLS will still
    prevent cross-school data leakage.  But DO NOT rely on RLS alone —
    defence-in-depth requires enforcement at every layer.
    """

    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
        comment="Tenant isolation key — always sourced from JWT, never user input",
    )


# ======================================================================
# SoftDeleteMixin — Never Hard-Delete
# ======================================================================

class SoftDeleteMixin:
    """
    Adds ``is_deleted`` and ``deleted_at`` columns for soft-delete support.

    Philosophy
    ----------
    In a school ERP, data must **NEVER** be hard-deleted:

    - Fee records have legal implications.
    - Student history is required for transcripts.
    - Audit trails must be complete.

    Application-level queries should always include
    ``WHERE is_deleted = false`` to hide soft-deleted rows.  The repository
    base class applies this filter automatically.

    Convenience Method
    ------------------
    Call ``instance.soft_delete()`` to mark a row as deleted with the
    current UTC timestamp.  The caller is still responsible for flushing /
    committing the session.

    Example::

        student.soft_delete()
        session.add(student)
        await session.commit()
    """

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        comment="Soft-delete flag: false = active, true = logically deleted",
    )

    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        comment="Timestamp when the row was soft-deleted (NULL = never deleted)",
    )

    # ------------------------------------------------------------------
    # Helper
    # ------------------------------------------------------------------

    def soft_delete(self) -> None:
        """Mark this row as soft-deleted with the current UTC timestamp.

        Sets ``is_deleted = True`` and ``deleted_at`` to the current
        UTC time.  The object must still be added to a session and
        committed by the caller.
        """
        import datetime as _dt  # runtime import to satisfy TYPE_CHECKING guard

        self.is_deleted = True
        self.deleted_at = _dt.datetime.now(_dt.timezone.utc)
