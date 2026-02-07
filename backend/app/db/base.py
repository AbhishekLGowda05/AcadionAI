"""
SQLAlchemy Declarative Base & ORM Mixins

Base class for all ORM models. Includes:
- ``Base``: Declarative base with snake_case naming convention
- ``SchoolIsolatedMixin``: Adds ``school_id`` column (multi-tenancy)
- ``TimestampMixin``: Adds ``created_at`` / ``updated_at`` columns
- ``SoftDeleteMixin``: Adds ``is_deleted`` / ``deleted_at`` columns

Every model that holds school-specific data MUST include ``SchoolIsolatedMixin``.
This column, combined with Supabase Row-Level Security, guarantees that School A
can never read or write School B's data — even if there is a bug in application code.

Usage::

    from app.db.base import Base, SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin

    class Student(Base, SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin):
        __tablename__ = "students"

        id = Column(Integer, primary_key=True)
        full_name = Column(String(200), nullable=False)
        # school_id, created_at, updated_at, is_deleted, deleted_at
        # are all inherited automatically.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    func,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.logging import get_logger

logger = get_logger(__name__)


# ======================================================================
# Naming Convention
# ======================================================================
# Consistent naming convention for auto-generated constraints.
# Alembic uses these to produce deterministic migration names.

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# ======================================================================
# Declarative Base
# ======================================================================

class Base(DeclarativeBase):
    """
    Root declarative base for all SQLAlchemy ORM models.

    Features:
    - Applies a consistent naming convention for indexes, constraints, and FKs.
    - All concrete models inherit from this class.

    Every model file should import ``Base`` and define ``__tablename__``::

        class School(Base):
            __tablename__ = "schools"
            ...
    """

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# ======================================================================
# SchoolIsolatedMixin — Multi-Tenancy Guard
# ======================================================================

class SchoolIsolatedMixin:
    """
    Adds a ``school_id`` column to any model.

    **This is the PRIMARY multi-tenancy enforcement layer at the ORM level.**

    Rules:
    - ``school_id`` is extracted from the verified JWT token — NEVER from
      the request body, query params, or any user-controlled input.
    - All repository queries MUST filter by ``school_id``.
    - Supabase RLS policies provide a second safety net at the database level.
    - The column is indexed for fast lookups and JOIN performance.

    Security warning:
        If you forget to filter by ``school_id`` in a query, RLS will still
        prevent cross-school data leakage. But DO NOT rely on RLS alone —
        defence in depth requires enforcement at every layer.

    Example::

        class Invoice(Base, SchoolIsolatedMixin, TimestampMixin):
            __tablename__ = "invoices"
            id = Column(Integer, primary_key=True)
            amount = Column(Numeric(10, 2), nullable=False)
            # school_id is inherited — no need to declare it again.
    """

    school_id: int = Column(  # type: ignore[assignment]
        Integer,
        nullable=False,
        index=True,
        comment="Tenant isolation key — always sourced from JWT, never user input",
    )


# ======================================================================
# TimestampMixin — Automatic created_at / updated_at
# ======================================================================

class TimestampMixin:
    """
    Adds ``created_at`` and ``updated_at`` columns with automatic timestamps.

    Behaviour:
    - **INSERT**: Both columns are set to ``now()`` at the database level.
    - **UPDATE**: ``updated_at`` is refreshed; ``created_at`` remains unchanged.

    Uses ``func.now()`` (database-side ``NOW()``) rather than Python's
    ``datetime.utcnow()`` to avoid clock-skew between app servers.
    """

    created_at: dt.datetime = Column(  # type: ignore[assignment]
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp (UTC, set by database)",
    )

    updated_at: dt.datetime = Column(  # type: ignore[assignment]
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Last modification timestamp (UTC, refreshed on every UPDATE)",
    )


# ======================================================================
# SoftDeleteMixin — Never Hard-Delete
# ======================================================================

class SoftDeleteMixin:
    """
    Adds ``is_deleted`` and ``deleted_at`` columns for soft-delete support.

    Philosophy:
        In a school ERP, data must NEVER be hard-deleted:
        - Fee records have legal implications.
        - Student history is required for transcripts.
        - Audit trails must be complete.

    Application-level queries should always include
    ``WHERE is_deleted = false`` to hide soft-deleted rows.

    Repository base class applies this filter automatically.

    Example::

        # Soft-delete a student:
        student.is_deleted = True
        student.deleted_at = datetime.now(timezone.utc)
        session.add(student)
        await session.commit()

        # Query active students only:
        stmt = select(Student).where(Student.is_deleted == False)  # noqa: E712
    """

    is_deleted: bool = Column(  # type: ignore[assignment]
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        comment="Soft-delete flag: false = active, true = logically deleted",
    )

    deleted_at: dt.datetime | None = Column(  # type: ignore[assignment]
        DateTime(timezone=True),
        nullable=True,
        default=None,
        comment="Timestamp when the row was soft-deleted (NULL = never deleted)",
    )
