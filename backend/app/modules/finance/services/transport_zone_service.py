"""
Finance Module — Transport Zone Service
=========================================
Business logic for transport fee zones and student zone assignments.

Zone resolution priority (handoff Section 14):
  1. v_transport_zone_pricing view (student → stop → zone → amount)
  2. student_fee_overrides with override_type='amount_override'
  3. fee_template_components.amount (fallback — logs WARNING)

Mid-year zone changes are immutable on already-issued invoices.
Every zone change is logged in student_transport_fee_zone_log for audit.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.core.exceptions import ResourceNotFoundError
from app.modules.finance.repositories import (
    StudentTransportFeeZoneLogRepository,
    TransportFeeZoneRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class TransportZoneService:
    """Business logic for transport fee zones."""

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.zone_repo = TransportFeeZoneRepository(session)
        self.log_repo = StudentTransportFeeZoneLogRepository(session)

    # =========================================================================
    # Zone CRUD
    # =========================================================================

    async def get_zone(
        self,
        zone_id: int,
        school_id: int,
    ) -> Any:
        """Get a transport zone by ID."""
        zone = await self.zone_repo.get_zone(zone_id, school_id)
        if zone is None:
            raise ResourceNotFoundError(
                resource_type="TransportFeeZone",
                resource_id=str(zone_id),
            )
        return zone

    async def list_zones(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Any], int]:
        """List transport zones with count."""
        items = await self.zone_repo.list_zones(
            school_id,
            academic_year_id=academic_year_id,
            is_active=is_active,
            offset=offset,
            limit=limit,
        )
        total = await self.zone_repo.count(school_id=school_id)
        return items, total

    async def create_zone(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """Create a transport fee zone."""
        zone = await self.zone_repo.create_zone(school_id, data)
        await self.session.commit()
        logger.info(
            "Created TransportFeeZone id=%s school=%s name='%s' amount=%s",
            zone.id,
            school_id,
            zone.zone_name,
            zone.amount,
        )
        return zone

    async def update_zone(
        self,
        zone_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """
        Update a zone (e.g., change amount for next year).

        NOTE: Mid-year zone amount changes do NOT affect already-issued
        invoices. The change will be picked up by the next invoice
        generation run. No Rule 1 equivalent here — transport zones are
        resolved live at generation time via the view, not snapshotted
        into templates.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_zone(zone_id, school_id)

        zone = await self.zone_repo.update_zone(zone_id, school_id, filtered)
        if zone is None:
            raise ResourceNotFoundError(
                resource_type="TransportFeeZone",
                resource_id=str(zone_id),
            )
        await self.session.commit()
        logger.info("Updated TransportFeeZone id=%s school_id=%s", zone_id, school_id)
        return zone

    async def deactivate_zone(
        self,
        zone_id: int,
        school_id: int,
    ) -> None:
        """Deactivate a transport zone."""
        deactivated = await self.zone_repo.soft_delete_zone(zone_id, school_id)
        if not deactivated:
            raise ResourceNotFoundError(
                resource_type="TransportFeeZone",
                resource_id=str(zone_id),
            )
        await self.session.commit()
        logger.info("Deactivated TransportFeeZone id=%s school_id=%s", zone_id, school_id)

    # =========================================================================
    # Stop → Zone Assignment
    # =========================================================================

    async def assign_stop_to_zone(
        self,
        stop_id: int,
        zone_id: int,
        school_id: int,
        changed_by_user_id: str,
        academic_year_id: int,
        reason: str | None = None,
    ) -> None:
        """
        Assign a transport stop to a zone.

        This triggers the v_transport_zone_pricing view to resolve a new
        amount for all students at this stop from the next invoice run.

        Mid-year change behaviour (handoff Section 14):
        - Already-issued invoices: IMMUTABLE (keep old amount).
        - Next invoice generation: uses new zone amount.
        - Audit: log the change in student_transport_fee_zone_log for every
          student currently assigned to this stop.
        """
        # Validate zone exists
        await self.get_zone(zone_id, school_id)

        # Update stop → zone assignment
        updated = await self.zone_repo.assign_stop_to_zone(
            stop_id=stop_id,
            zone_id=zone_id,
            school_id=school_id,
        )
        if not updated:
            raise ResourceNotFoundError(
                resource_type="TransportStop",
                resource_id=str(stop_id),
            )

        # Log zone change for all students at this stop
        await self._log_zone_change_for_stop_students(
            stop_id=stop_id,
            new_zone_id=zone_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            changed_by_user_id=changed_by_user_id,
            reason=reason,
        )

        await self.session.commit()
        logger.info(
            "Assigned TransportStop id=%s to zone_id=%s school_id=%s by user=%s",
            stop_id,
            zone_id,
            school_id,
            changed_by_user_id,
        )

    # =========================================================================
    # Zone Resolution (used by InvoiceGenerationService)
    # =========================================================================

    async def resolve_zone_amount_for_student(
        self,
        student_id: int,
        academic_year_id: int,
        fallback_template_amount: Decimal,
        school_id: int,
    ) -> Decimal:
        """
        Resolve the transport fee amount for a student following the
        three-priority resolution chain (handoff Section 14):

          Priority 1: v_transport_zone_pricing view — student → stop → zone
          Priority 2: (handled by caller via student_fee_overrides — 'amount_override')
          Priority 3: fallback_template_amount (caller provides from FeeTemplateComponent)

        Returns the resolved Decimal amount. Logs a WARNING if falling back.

        Args:
            student_id: Student to resolve for.
            academic_year_id: Academic year of the invoice being generated.
            fallback_template_amount: The template's base amount to use if
                no zone is found. Callers pass ftc.amount.
            school_id: For logging context only (not used in query).
        """
        zone_amount = await self.zone_repo.resolve_zone_amount_for_student(
            student_id=student_id,
            academic_year_id=academic_year_id,
        )

        if zone_amount is not None:
            return zone_amount

        # Priority 3: fallback
        logger.warning(
            "No transport zone found for student_id=%s academic_year_id=%s "
            "school_id=%s — using template fallback amount %s",
            student_id,
            academic_year_id,
            school_id,
            fallback_template_amount,
        )
        return fallback_template_amount

    # =========================================================================
    # Zone Change Log
    # =========================================================================

    async def get_zone_history_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Any]:
        """Return the zone change history for a student."""
        return await self.log_repo.list_for_student(
            student_id,
            school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _log_zone_change_for_stop_students(
        self,
        stop_id: int,
        new_zone_id: int,
        school_id: int,
        academic_year_id: int,
        changed_by_user_id: str,
        reason: str | None,
    ) -> None:
        """
        Create StudentTransportFeeZoneLog entries for every student
        currently assigned to this stop.

        Uses a raw query to find students at the stop — avoids importing
        transport module models into the finance module.
        """
        from sqlalchemy import text as sa_text

        # Find all students at this stop + their previous zone
        students_stmt = sa_text(
            """
            SELECT
                sta.student_id,
                ts.fee_zone_id AS old_zone_id
            FROM student_transport_assignments sta
            JOIN transport_stops ts ON ts.id = sta.pickup_stop_id
            WHERE sta.pickup_stop_id = :stop_id
              AND sta.is_active       = TRUE
            """
        )
        result = await self.session.execute(
            students_stmt, {"stop_id": stop_id}
        )
        rows = result.all()

        if not rows:
            return

        logs = [
            {
                "student_id": row.student_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
                "old_zone_id": row.old_zone_id,
                "new_zone_id": new_zone_id,
                "changed_by": changed_by_user_id,
                "change_reason": reason or "Stop zone reassignment",
            }
            for row in rows
        ]

        await self.log_repo.bulk_create(logs, resource_type="StudentTransportFeeZoneLog")
        logger.info(
            "Logged zone change for %d students at stop_id=%s → zone_id=%s",
            len(logs),
            stop_id,
            new_zone_id,
        )