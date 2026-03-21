"""
Finance Module — Transport Zone Models

Tables:
    transport_fee_zones              — Distance/zone-based transport fee definitions
    student_transport_fee_zone_log   — Audit trail for mid-year zone/stop changes

Problem solved:
    Students pay different transport fees based on how far they live from school.
    e.g. Blossom School, Bagalgunte:
        Zone A (Nearby — Bagalgunte, Jalahalli):         ₹800/term
        Zone B (Mid — Hesarghatta, Malleshwaram):        ₹1,200/term
        Zone C (Far — Rajajinagar, Basaveshwara Nagar):  ₹1,500/term

    Resolution chain in InvoiceGenerationService for zone-priced components:
        1. Query v_transport_zone_pricing WHERE student_id=? AND academic_year_id=?
           (student → student_transport_assignments.pickup_stop_id
            → transport_stops.fee_zone_id → transport_fee_zones.amount)
        2. If no zone found → check student_fee_overrides for amount_override
        3. If neither    → use fee_template_components.amount (template default)
        4. Log WARNING at each fallback step

Zone change handling:
    Mid-year zone changes do NOT affect already-issued invoices (they are immutable).
    The new zone applies from the next invoice generation only.
    StudentTransportFeeZoneLog records the change for dispute resolution.

Multi-tenancy:
    TransportFeeZone is school-scoped AND academic-year-scoped.
    Each school defines their own zone names and prices independently.
    Zone prices can change year-to-year by creating new zone records.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin

# ──────────────────────────────────────────────────────────────────────────────
# TransportFeeZone
# ──────────────────────────────────────────────────────────────────────────────

class TransportFeeZone(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    A named distance/area-based zone with an associated fee amount.

    Schools define their own zones independently. Zone names are free-form
    (e.g. 'Zone A', 'Nearby', 'North Zone', '0-5 km').

    amount: The rupee amount charged per billing term for this zone.
        For annual-frequency transport: charged in Term 1 only.
        For per_term-frequency transport: charged every term.

    Unique constraint: (school_id, academic_year_id, zone_name)
    — prevents duplicate zone names within a school/year.

    display_order: Controls ordering in admin zone management UI.

    Relationship chain:
        TransportFeeZone → transport_stops.fee_zone_id (FK from transport_stops)
        transport_stops  → student_transport_assignments.pickup_stop_id
        student_transport_assignments → students

    This chain is traversed by the v_transport_zone_pricing DB view,
    which InvoiceGenerationService queries directly (not via ORM).
    """

    __tablename__ = "transport_fee_zones"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id", "zone_name",
            name="uq_transport_fee_zone",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    zone_name: str = Column(
        String(100),
        nullable=False,
        comment="School-defined zone name. e.g. 'Zone A', 'Nearby', '0-5 km'.",
    )
    description: str | None = Column(
        String(255),
        nullable=True,
        comment="Optional description e.g. 'Bagalgunte, Jalahalli, Yeshwanthpur'.",
    )
    amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment=(
            "Rupee amount per billing term for students in this zone. "
            "Frequency (per_term vs annual) is controlled by the fee_component.frequency setting."
        ),
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    display_order: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Ordering in admin UI. Lower number = appears first.",
    )
    created_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ──────────────────────────────────────────────────────
    zone_logs: Mapped[list[StudentTransportFeeZoneLog]] = relationship(
        "StudentTransportFeeZoneLog",
        foreign_keys="[StudentTransportFeeZoneLog.new_zone_id]",
        lazy="select",
        overlaps="old_zone_logs",
    )
    old_zone_logs: Mapped[list[StudentTransportFeeZoneLog]] = relationship(
        "StudentTransportFeeZoneLog",
        foreign_keys="[StudentTransportFeeZoneLog.old_zone_id]",
        lazy="select",
        overlaps="zone_logs",
    )

    def __repr__(self) -> str:
        return (
            f"<TransportFeeZone id={self.id} school={self.school_id} "
            f"year={self.academic_year_id} name={self.zone_name!r} "
            f"amount={self.amount}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# StudentTransportFeeZoneLog
# ──────────────────────────────────────────────────────────────────────────────

class StudentTransportFeeZoneLog(Base, SchoolIsolatedMixin):
    """
    Audit trail for mid-year transport stop and zone changes.

    When a student moves houses and changes their transport stop (and
    therefore possibly their zone), this record captures what changed,
    when, and who made the change.

    KEY RULE: Already-issued invoices are immutable. This log is for
    audit/dispute resolution only — it does NOT trigger any retroactive
    invoice recalculation. The new zone applies from the NEXT invoice
    generation run only.

    InvoiceGenerationService reads the student's CURRENT stop from
    student_transport_assignments at generation time. This log is not
    consulted during generation.

    Nullable FKs: old_stop_id and old_zone_id are NULL for the first
    assignment (no previous stop).
    """

    __tablename__ = "student_transport_fee_zone_log"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Previous stop/zone (NULL for first assignment)
    old_stop_id: int | None = Column(
        Integer,
        ForeignKey("transport_stops.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_stop_id: int | None = Column(
        Integer,
        ForeignKey("transport_stops.id", ondelete="SET NULL"),
        nullable=True,
        comment="The new stop the student is now assigned to.",
    )
    old_zone_id: int | None = Column(
        Integer,
        ForeignKey("transport_fee_zones.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_zone_id: int | None = Column(
        Integer,
        ForeignKey("transport_fee_zones.id", ondelete="SET NULL"),
        nullable=True,
        comment="The zone of the new stop. NULL if new stop has no zone assigned.",
    )

    effective_from: dt.date = Column(
        Date,
        nullable=False,
        server_default=__import__("sqlalchemy").func.current_date(),
        comment="Date from which the new stop/zone takes effect for future invoice generation.",
    )
    change_reason: str | None = Column(Text, nullable=True)
    changed_by: UUID | None = Column(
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
    new_zone: Mapped[TransportFeeZone | None] = relationship(
        "TransportFeeZone",
        foreign_keys=[new_zone_id],
        lazy="select",
        overlaps="zone_logs",
    )
    old_zone: Mapped[TransportFeeZone | None] = relationship(
        "TransportFeeZone",
        foreign_keys=[old_zone_id],
        lazy="select",
        overlaps="old_zone_logs",
    )

    def __repr__(self) -> str:
        return (
            f"<StudentTransportFeeZoneLog student={self.student_id} "
            f"from_zone={self.old_zone_id} to_zone={self.new_zone_id} "
            f"effective={self.effective_from}>"
        )