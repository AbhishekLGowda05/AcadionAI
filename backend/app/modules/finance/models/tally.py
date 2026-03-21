"""
Finance Module — Tally Ledger Mapping Model

Table:
    tally_ledger_mappings — Maps fee components to Tally ledger names for CSV/XML export

Purpose:
    Indian schools use Tally for accounting. AcadionAI generates Tally-compatible
    reports (Phase 1: CSV/Excel; Phase 2: Tally XML push).

    Each school configures their Tally ledger names to match their Tally company.
    This table bridges the gap between AcadionAI's fee component model and the
    school's Tally chart of accounts.

Usage in TallyExportService:
    For each invoice line item, the service queries:
        SELECT tally_ledger, tally_group
        FROM tally_ledger_mappings
        WHERE school_id = :school_id
          AND voucher_type = 'receipt'
          AND (component_id = :component_id OR component_id IS NULL)
          AND is_active = true
        ORDER BY component_id NULLS LAST  -- specific beats default
        LIMIT 1

    component_id IS NULL row = fallback/default mapping.
    component_id = specific ID = overrides the fallback for that component.

Example configuration for a typical school:
    component=NULL,       voucher='receipt' → tally_ledger='Fee Income Account'
    component=tuition_id, voucher='receipt' → tally_ledger='Tuition Fee Income'
    component=transport,  voucher='receipt' → tally_ledger='Transport Fee Income'
    component=NULL,       voucher='payment' → tally_ledger='General Expenses'
    component=NULL,       voucher='contra'  → tally_ledger='Cash Account'

Unique constraint: (school_id, component_id, voucher_type)
    component_id=NULL is treated as a distinct value in PostgreSQL,
    so multiple NULL rows for the same school+voucher_type ARE allowed
    if the DB does not add a partial unique index. We handle this in
    TallyExportService by convention: one NULL row per voucher_type per school.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
if TYPE_CHECKING:
    from app.modules.finance.models.fee_structure import FeeComponent


# ──────────────────────────────────────────────────────────────────────────────
# ENUM (already exists in DB — create_type=False)
# ──────────────────────────────────────────────────────────────────────────────

_TALLY_VOUCHER_TYPE = Enum(
    "receipt", "payment", "contra", "journal",
    name="tally_voucher_type",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# TallyLedgerMapping
# ──────────────────────────────────────────────────────────────────────────────

class TallyLedgerMapping(Base, SchoolIsolatedMixin):
    """
    Maps a fee component + voucher type to a Tally ledger name.

    Used by TallyExportService to populate the ledger column in
    Tally-compatible CSV/Excel exports.

    Resolution priority (most specific wins):
        1. school_id matches + component_id matches + voucher_type matches
        2. school_id matches + component_id IS NULL + voucher_type matches (fallback)

    Fields:
        component_id   — NULL = default mapping; set for component-specific override
        voucher_type   — receipt / payment / contra / journal (Tally voucher classification)
        tally_ledger   — Exact ledger name as it appears in the school's Tally company.
                         e.g. 'Tuition Fee Income', 'Transport Fee Income',
                         'General Expenses A/c', 'Cash Account'
        tally_group    — Optional Tally group for the ledger.
                         e.g. 'Income from Operations', 'Direct Expenses'
                         Used for reference/validation; not required for export.

    Note: No TimestampMixin — DB table has only created_at.
    Note: No updated_at — these mappings are effectively immutable config.
          To change: deactivate old row, create new row.
    """

    __tablename__ = "tally_ledger_mappings"

    # Note: The DB has a UNIQUE(school_id, component_id, voucher_type) constraint.
    # PostgreSQL treats two NULL values as distinct in unique indexes by default,
    # but this constraint was created with standard UNIQUE which treats NULL = NULL.
    # In practice: one fallback (NULL component) row per voucher_type per school.
    __table_args__ = (
        UniqueConstraint(
            "school_id", "component_id", "voucher_type",
            name="uq_tally_ledger_mapping",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)

    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment=(
            "NULL = default/fallback mapping for this voucher_type. "
            "Set = overrides the fallback for this specific component."
        ),
    )
    voucher_type: str = Column(
        _TALLY_VOUCHER_TYPE,
        nullable=False,
        server_default="receipt",
        comment="Tally voucher type classification for export.",
    )
    tally_ledger: str = Column(
        String(100),
        nullable=False,
        comment=(
            "Exact ledger name as configured in the school's Tally company. "
            "e.g. 'Tuition Fee Income', 'Transport Fee Income', 'Cash Account'."
        ),
    )
    tally_group: str | None = Column(
        String(100),
        nullable=True,
        comment=(
            "Tally group/parent for this ledger. Optional, for reference only. "
            "e.g. 'Income from Operations', 'Direct Expenses'."
        ),
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    created_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    component: Mapped[FeeComponent | None] = relationship(
        "FeeComponent",
        back_populates="tally_mappings",
        lazy="select",
        foreign_keys=[component_id],
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_default_mapping(self) -> bool:
        """True when this row is the fallback (no specific component)."""
        return self.component_id is None

    def __repr__(self) -> str:
        return (
            f"<TallyLedgerMapping id={self.id} school={self.school_id} "
            f"component={self.component_id!r} type={self.voucher_type!r} "
            f"ledger={self.tally_ledger!r}>"
        )