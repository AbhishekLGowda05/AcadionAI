"""
Finance Module — Transport Zone Repositories

Repositories:
  TransportFeeZoneRepository           — transport_fee_zones
  StudentTransportFeeZoneLogRepository — student_transport_fee_zone_log

The v_transport_zone_pricing DB view does the heavy resolution work.
These repositories handle CRUD on the zones themselves and the audit log
for mid-year zone changes.

Zone resolution priority (from handoff Section 14):
  Priority 1: v_transport_zone_pricing view
    → student → student_transport_assignments.pickup_stop_id
    → transport_stops.fee_zone_id
    → transport_fee_zones.amount
  Priority 2: student_fee_overrides (amount_override type, if found)
  Priority 3: fee_template_components.amount (fallback, logs WARNING)
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, text

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models import (
    StudentTransportFeeZoneLog,
    TransportFeeZone,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ===========================================================================
# 1. TransportFeeZoneRepository
# ===========================================================================

class TransportFeeZoneRepository(BaseRepository[TransportFeeZone]):
    """
    Data-access layer for :class:`TransportFeeZone`.

    Transport fee zones represent distance-based pricing tiers.
    Each zone has a name (e.g., 'Zone A — 0-5km') and an amount
    (e.g., ₹1,500/term). Transport stops are assigned to a zone;
    students are assigned to a stop; invoice engine resolves
    the amount through v_transport_zone_pricing view.
    """

    model = TransportFeeZone
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "zone_name"
    default_order_desc = False

    async def get_zone(
        self,
        zone_id: int,
        school_id: int,
    ) -> TransportFeeZone | None:
        """Get a transport zone by ID within a school."""
        return await self.get(zone_id, school_id=school_id)

    async def list_zones(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TransportFeeZone]:
        """
        List transport fee zones for a school, optionally filtered by year.
        Used by fee structure configuration and zone assignment screens.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if academic_year_id is not None:
            stmt = stmt.where(
                TransportFeeZone.academic_year_id == academic_year_id
            )
        if is_active is not None:
            stmt = stmt.where(TransportFeeZone.is_active == is_active)

        stmt = stmt.order_by(TransportFeeZone.zone_name.asc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def resolve_zone_amount_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> Decimal | None:
        """
        Resolve a student's transport zone amount using the
        v_transport_zone_pricing DB view.

        This view encapsulates the join chain:
          student_transport_assignments
          → transport_stops.fee_zone_id
          → transport_fee_zones.amount

        Returns the Decimal amount if the student has a zone assignment,
        or None if they have no transport stop assigned (in which case
        the invoice engine falls back to template amount and logs a WARNING).

        IMPORTANT: This query uses the prebuilt view — do NOT rewrite this
        logic in Python. The view is the source of truth.
        """
        stmt = text(
            """
            SELECT amount
            FROM v_transport_zone_pricing
            WHERE student_id = :student_id
              AND school_id = :school_id
              AND academic_year_id = :academic_year_id
            LIMIT 1
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "student_id": student_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        row = result.one_or_none()
        if row is None:
            return None
        return Decimal(str(row.amount))

    async def create_zone(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> TransportFeeZone:
        """
        Create a transport fee zone.

        Raises:
            DuplicateResourceError: If a zone with the same name already
                exists for this school+year.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="TransportFeeZone",
            conflicting_field="zone_name",
        )

    async def update_zone(
        self,
        zone_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> TransportFeeZone | None:
        """
        Update a transport zone (e.g., change amount for next year).

        NOTE: Mid-year zone amount changes do NOT affect already-issued
        invoices. The StudentTransportFeeZoneLog records the change for
        audit/dispute purposes. Only future invoice runs use the new amount.
        """
        return await self.update(zone_id, updates, school_id=school_id)

    async def soft_delete_zone(
        self,
        zone_id: int,
        school_id: int,
    ) -> bool:
        """Deactivate a zone — never hard-delete."""
        instance = await self.get(zone_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def assign_stop_to_zone(
        self,
        stop_id: int,
        zone_id: int,
        school_id: int,
    ) -> bool:
        """
        Assign a transport stop to a fee zone.
        Updates the fee_zone_id on the transport_stops table.
        Returns True if the stop was found and updated.

        NOTE: This crosses module boundaries — transport_stops is in the
        transport module. Uses a raw update to avoid importing transport
        models here, keeping the finance module self-contained.
        """
        stmt = text(
            """
            UPDATE transport_stops
            SET fee_zone_id = :zone_id
            WHERE id = :stop_id
              AND school_id = :school_id
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "zone_id": zone_id,
                "stop_id": stop_id,
                "school_id": school_id,
            },
        )
        await self.session.flush()
        return result.rowcount > 0

    async def exists_zone(
        self,
        zone_id: int,
        school_id: int,
    ) -> bool:
        """Check existence of a zone within a school."""
        return await self.exists(zone_id, school_id=school_id)


# ===========================================================================
# 2. StudentTransportFeeZoneLogRepository
# ===========================================================================

class StudentTransportFeeZoneLogRepository(
    BaseRepository[StudentTransportFeeZoneLog]
):
    """
    Data-access layer for :class:`StudentTransportFeeZoneLog`.

    Audit trail for mid-year transport zone changes per student.
    Every time a student's stop assignment changes (or their zone amount
    changes), a log entry is created here.

    From handoff Section 14:
      "Already-issued invoices are immutable — they keep the old amount.
       The student_transport_fee_zone_log table records the change for
       audit/disputes. New zone applies from the next invoice generation
       run only."

    This table is append-only — no updates, no deletes.
    """

    model = StudentTransportFeeZoneLog
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "changed_at"
    default_order_desc = True

    async def get_log_entry(
        self,
        log_id: int,
        school_id: int,
    ) -> StudentTransportFeeZoneLog | None:
        """Get a log entry by ID within a school."""
        return await self.get(log_id, school_id=school_id)

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentTransportFeeZoneLog]:
        """
        Return the zone change history for a student.
        Used by dispute resolution and audit screens.
        Ordered most recent first.
        """
        stmt = (
            self._base_query()
            .where(
                StudentTransportFeeZoneLog.student_id == student_id,
                StudentTransportFeeZoneLog.school_id == school_id,
            )
            .order_by(StudentTransportFeeZoneLog.changed_at.desc())
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                StudentTransportFeeZoneLog.academic_year_id == academic_year_id
            )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_zone(
        self,
        zone_id: int,
        school_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentTransportFeeZoneLog]:
        """
        Return all log entries for a specific zone.
        Used to track which students were affected by zone changes.
        """
        stmt = (
            self._base_query()
            .where(
                StudentTransportFeeZoneLog.school_id == school_id,
            )
            .where(
                (StudentTransportFeeZoneLog.old_zone_id == zone_id)
                | (StudentTransportFeeZoneLog.new_zone_id == zone_id)
            )
            .order_by(StudentTransportFeeZoneLog.changed_at.desc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_log(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> StudentTransportFeeZoneLog:
        """
        Append a zone change log entry.
        This is an insert-only operation — no updates are ever made to
        existing log entries.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentTransportFeeZoneLog",
        )

    async def count_changes_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> int:
        """
        Count how many zone changes a student has had in a year.
        Used to flag students with frequent changes for review.
        """
        stmt = (
            select(func.count())
            .select_from(StudentTransportFeeZoneLog)
            .where(
                StudentTransportFeeZoneLog.student_id == student_id,
                StudentTransportFeeZoneLog.school_id == school_id,
                StudentTransportFeeZoneLog.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()