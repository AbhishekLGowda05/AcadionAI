"""
Finance Module — Ad-Hoc Charge Service (Gap 7)
===============================================
CRUD service for student ad-hoc charges.
Owns session.commit() / session.rollback().

The billing integration (Step 3.5) is a separate patch file:
    PATCH_invoice_generation_service_gap7.py
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.models.adhoc_charge import StudentAdhocCharge
from app.modules.finance.repositories.adhoc_charge_repo import (
    StudentAdhocChargeRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")

VALID_CHARGE_TYPES = frozenset({
    "library_fine", "lab_damage", "retest_fee", "transport_fine",
    "uniform_damage", "sports_damage", "lost_id_card", "other",
})


class AdhocChargeService:

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.repo = StudentAdhocChargeRepository(session)

    async def create(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        description: str,
        amount: Decimal,
        charge_type: str,
        created_by: str,
        fee_term_id: int | None = None,
    ) -> StudentAdhocCharge:
        """
        Create an ad-hoc charge for a student.

        Raises:
            ValueError: amount <= 0 or charge_type invalid.
        """
        if amount <= _ZERO:
            raise ValueError(f"Charge amount must be positive. Got: {amount}")
        if charge_type not in VALID_CHARGE_TYPES:
            raise ValueError(
                f"Invalid charge_type '{charge_type}'. "
                f"Valid: {sorted(VALID_CHARGE_TYPES)}"
            )

        charge = await self.repo.create_charge(
            school_id,
            {
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "fee_term_id": fee_term_id,
                "description": description.strip(),
                "amount": amount,
                "charge_type": charge_type,
                "is_billed": False,
                "is_active": True,
                "created_by": created_by,
            },
        )
        await self.session.commit()
        logger.info(
            "Adhoc charge created: id=%s student=%s type='%s' amount=%s school=%s",
            charge.id, student_id, charge_type, amount, school_id,
        )
        return charge

    async def get(self, charge_id: int, school_id: int) -> StudentAdhocCharge:
        charge = await self.repo.get(charge_id, school_id=school_id)
        if charge is None:
            raise ResourceNotFoundError("AdhocCharge", str(charge_id))
        return charge

    async def list_for_student(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        include_billed: bool = True,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[StudentAdhocCharge], int]:
        items = await self.repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            include_billed=include_billed,
            offset=offset,
            limit=limit,
        )
        total = await self.repo.count_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )
        return items, total

    async def deactivate(self, charge_id: int, school_id: int) -> StudentAdhocCharge:
        """
        Soft-delete. Only allowed if not yet billed.

        Raises:
            ResourceNotFoundError: Charge not found.
            ValueError: Already billed.
        """
        charge = await self.repo.deactivate(charge_id, school_id)
        if charge is None:
            raise ResourceNotFoundError("AdhocCharge", str(charge_id))
        await self.session.commit()
        return charge

    async def list_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        charge_type: str | None = None,
        is_billed: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentAdhocCharge]:
        return await self.repo.list_for_school(
            school_id=school_id,
            academic_year_id=academic_year_id,
            charge_type=charge_type,
            is_billed=is_billed,
            offset=offset,
            limit=limit,
        )
