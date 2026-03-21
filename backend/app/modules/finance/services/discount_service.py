"""
Finance Module — Discount Service
=====================================
Business logic for discounts and student fee overrides.

Two types of discounts:
  scope='template' — applied to the invoice subtotal+tax total
  scope='component' — applied to a specific component line only

Two types of overrides:
  override_type='remove'          — skip the component entirely
  override_type='amount_override' — replace the component's base_amount

Validation rules:
  - component_id required when scope='component'
  - component_id must be None when scope='template'
  - Annual component discounts with applicable_months must align with
    the component's applicable_terms (warning — not a hard error)
  - Cannot assign a discount to a student if an identical
    (student_id, discount_id, academic_year_id) already exists (DB UNIQUE)
  - Overrides: only one override per (student, component, academic_year)

All entities use soft-delete (is_active=False) — finance records are
never hard-deleted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.repositories import (
    DiscountRepository,
    FeeComponentRepository,
    StudentFeeDiscountRepository,
    StudentFeeOverrideRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class DiscountService:
    """
    Business logic for discount definitions and student discount assignments.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.discount_repo = DiscountRepository(session)
        self.student_discount_repo = StudentFeeDiscountRepository(session)
        self.override_repo = StudentFeeOverrideRepository(session)
        self.component_repo = FeeComponentRepository(session)

    # =========================================================================
    # Discount Definition CRUD
    # =========================================================================

    async def get_discount(self, discount_id: int, school_id: int) -> Any:
        d = await self.discount_repo.get_discount(discount_id, school_id)
        if d is None:
            raise ResourceNotFoundError("Discount", str(discount_id))
        return d

    async def list_discounts(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        scope: str | None = None,
        component_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[list[Any], int]:
        items = await self.discount_repo.list_discounts(
            school_id,
            is_active=is_active,
            scope=scope,
            component_id=component_id,
            offset=offset,
            limit=limit,
        )
        total = await self.discount_repo.count(school_id=school_id)
        return items, total

    async def create_discount(self, school_id: int, data: dict[str, Any]) -> Any:
        """
        Create a discount definition.

        Validation:
          - scope='component' requires component_id
          - scope='template' requires component_id is None
          - component must exist and belong to school if provided
        """
        scope = data.get("scope", "template")
        component_id = data.get("component_id")

        if scope == "component" and not component_id:
            raise ValueError(
                "component_id is required when scope='component'."
            )
        if scope == "template" and component_id:
            raise ValueError(
                "component_id must be null when scope='template'. "
                "Template discounts apply to the invoice total, not a component."
            )
        if component_id:
            component = await self.component_repo.get_component(
                component_id, school_id
            )
            if component is None:
                raise ResourceNotFoundError("FeeComponent", str(component_id))

        discount = await self.discount_repo.create_discount(school_id, data)
        await self.session.commit()
        logger.info(
            "Created Discount id=%s school=%s name='%s' scope='%s'",
            discount.id, school_id, discount.name, scope,
        )
        return discount

    async def update_discount(
        self, discount_id: int, school_id: int, updates: dict[str, Any]
    ) -> Any:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_discount(discount_id, school_id)

        discount = await self.discount_repo.update_discount(
            discount_id, school_id, filtered
        )
        if discount is None:
            raise ResourceNotFoundError("Discount", str(discount_id))
        await self.session.commit()
        logger.info("Updated Discount id=%s school=%s", discount_id, school_id)
        return discount

    async def deactivate_discount(self, discount_id: int, school_id: int) -> None:
        deleted = await self.discount_repo.soft_delete_discount(discount_id, school_id)
        if not deleted:
            raise ResourceNotFoundError("Discount", str(discount_id))
        await self.session.commit()
        logger.info("Deactivated Discount id=%s school=%s", discount_id, school_id)

    # =========================================================================
    # Student Discount Assignment
    # =========================================================================

    async def get_student_discount(
        self, assignment_id: int, school_id: int
    ) -> Any:
        a = await self.student_discount_repo.get_assignment(assignment_id, school_id)
        if a is None:
            raise ResourceNotFoundError("StudentFeeDiscount", str(assignment_id))
        return a

    async def list_student_discounts(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[Any]:
        """Return all discount assignments for a student in a year."""
        return await self.student_discount_repo.list_by_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            is_active=is_active,
        )

    async def assign_discount_to_student(
        self, school_id: int, data: dict[str, Any]
    ) -> Any:
        """
        Assign a discount to a student for a school+year.

        Validates the discount exists and belongs to the school.
        The DB UNIQUE constraint on (student_id, discount_id, academic_year_id)
        prevents duplicate assignments.
        """
        discount_id = data["discount_id"]
        discount = await self.discount_repo.get_discount(discount_id, school_id)
        if discount is None:
            raise ResourceNotFoundError("Discount", str(discount_id))

        try:
            assignment = await self.student_discount_repo.create_assignment(
                school_id, data
            )
        except DuplicateResourceError:
            raise DuplicateResourceError(
                resource_type="StudentFeeDiscount",
                conflicting_field="student_id, discount_id, academic_year_id",
            )

        await self.session.commit()
        logger.info(
            "Assigned Discount id=%s to student_id=%s school=%s year=%s",
            discount_id,
            data.get("student_id"),
            school_id,
            data.get("academic_year_id"),
        )
        return assignment

    async def update_student_discount(
        self, assignment_id: int, school_id: int, updates: dict[str, Any]
    ) -> Any:
        """Update validity dates or is_active on a student discount."""
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_student_discount(assignment_id, school_id)

        assignment = await self.student_discount_repo.update_assignment(
            assignment_id, school_id, filtered
        )
        if assignment is None:
            raise ResourceNotFoundError("StudentFeeDiscount", str(assignment_id))
        await self.session.commit()
        logger.info(
            "Updated StudentFeeDiscount id=%s school=%s", assignment_id, school_id
        )
        return assignment

    async def deactivate_student_discount(
        self, assignment_id: int, school_id: int
    ) -> None:
        """Deactivate a student discount assignment."""
        deactivated = await self.student_discount_repo.deactivate_assignment(
            assignment_id, school_id
        )
        if not deactivated:
            raise ResourceNotFoundError("StudentFeeDiscount", str(assignment_id))
        await self.session.commit()
        logger.info(
            "Deactivated StudentFeeDiscount id=%s school=%s", assignment_id, school_id
        )

    # =========================================================================
    # Student Fee Overrides
    # =========================================================================

    async def get_override(self, override_id: int, school_id: int) -> Any:
        o = await self.override_repo.get_override(override_id, school_id)
        if o is None:
            raise ResourceNotFoundError("StudentFeeOverride", str(override_id))
        return o

    async def list_overrides_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[Any]:
        return await self.override_repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            is_active=is_active,
        )

    async def create_override(self, school_id: int, data: dict[str, Any]) -> Any:
        """
        Create a student fee override.

        Validates the component exists and belongs to school.
        DB UNIQUE on (student_id, academic_year_id, component_id) prevents
        creating two overrides for the same component.
        """
        component_id = data["component_id"]
        component = await self.component_repo.get_component(component_id, school_id)
        if component is None:
            raise ResourceNotFoundError("FeeComponent", str(component_id))

        # Check no existing active override for this student+component+year
        existing = await self.override_repo.exists_active_override(
            student_id=data["student_id"],
            school_id=school_id,
            academic_year_id=data["academic_year_id"],
            component_id=component_id,
        )
        if existing:
            raise DuplicateResourceError(
                resource_type="StudentFeeOverride",
                conflicting_field="student_id, academic_year_id, component_id",
            )

        override = await self.override_repo.create_override(school_id, data)
        await self.session.commit()
        logger.info(
            "Created StudentFeeOverride id=%s student=%s component=%s type='%s' school=%s",
            override.id,
            data.get("student_id"),
            component_id,
            data.get("override_type"),
            school_id,
        )
        return override

    async def deactivate_override(self, override_id: int, school_id: int) -> None:
        """
        Deactivate an override — component returns to normal billing
        from the next invoice generation run.
        """
        deactivated = await self.override_repo.deactivate_override(
            override_id, school_id
        )
        if not deactivated:
            raise ResourceNotFoundError("StudentFeeOverride", str(override_id))
        await self.session.commit()
        logger.info(
            "Deactivated StudentFeeOverride id=%s school=%s", override_id, school_id
        )