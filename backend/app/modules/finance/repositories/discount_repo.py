"""
Finance Module — Discount Repositories

Repositories:
  DiscountRepository            — discounts (master discount definitions)
  StudentFeeDiscountRepository  — student_fee_discounts (assignments)
  StudentFeeOverrideRepository  — student_fee_overrides (component removals)

Design notes:
  - Discounts have two scopes: 'template' (applied to invoice total) and
    'component' (applied to a specific component line).
  - StudentFeeOverride only supports override_type='remove' in this version.
    'amount_override' is in the DB ENUM but not yet exposed in the service.
  - No hard-deletes — all finance records are legal artefacts.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, or_, select

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models import (
    Discount,
    StudentFeeDiscount,
    StudentFeeOverride,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ===========================================================================
# 1. DiscountRepository
# ===========================================================================

class DiscountRepository(BaseRepository[Discount]):
    """
    Data-access layer for :class:`Discount`.

    Discounts are master definitions per school. Schools define discount
    types (Sibling Discount, Staff Ward Discount, Merit Scholarship, etc.)
    and then assign them to specific students via StudentFeeDiscount.
    """

    model = Discount
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    async def get_discount(
        self,
        discount_id: int,
        school_id: int,
    ) -> Discount | None:
        """Get a discount definition by ID within a school."""
        return await self.get(discount_id, school_id=school_id)

    async def list_discounts(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        scope: str | None = None,
        component_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Discount]:
        """
        List discount definitions with optional filters.

        Args:
            scope: 'template' or 'component' — filter by discount scope.
            component_id: Filter to discounts targeting a specific component.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if is_active is not None:
            stmt = stmt.where(Discount.is_active == is_active)
        if scope is not None:
            stmt = stmt.where(Discount.scope == scope)
        if component_id is not None:
            stmt = stmt.where(Discount.component_id == component_id)

        stmt = stmt.order_by(Discount.name.asc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_component_discounts(
        self,
        school_id: int,
        component_id: int,
        *,
        is_active: bool = True,
    ) -> list[Discount]:
        """
        Return all component-scope discounts targeting a specific component.
        Used by invoice engine Step 3-E to apply component-level discounts
        during line item computation.
        """
        stmt = (
            self._base_query()
            .where(
                Discount.school_id == school_id,
                Discount.scope == "component",
                Discount.component_id == component_id,
                Discount.is_active == is_active,
            )
            .order_by(Discount.name.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_template_discounts(
        self,
        school_id: int,
        *,
        is_active: bool = True,
    ) -> list[Discount]:
        """
        Return all template-scope discounts for a school.
        Used by invoice engine Step 4 to compute the template-level
        discount total applied to the invoice subtotal.
        """
        stmt = (
            self._base_query()
            .where(
                Discount.school_id == school_id,
                Discount.scope == "template",
                Discount.is_active == is_active,
            )
            .order_by(Discount.name.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_discount(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Discount:
        """
        Create a discount definition.

        Raises:
            DuplicateResourceError: If a discount with the same name
                already exists in this school.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="Discount",
            conflicting_field="name",
        )

    async def update_discount(
        self,
        discount_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Discount | None:
        """Update a discount definition."""
        return await self.update(discount_id, updates, school_id=school_id)

    async def soft_delete_discount(
        self,
        discount_id: int,
        school_id: int,
    ) -> bool:
        """Deactivate a discount — never hard-delete."""
        instance = await self.get(discount_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def exists_discount(
        self,
        discount_id: int,
        school_id: int,
    ) -> bool:
        """Check existence of a discount within a school."""
        return await self.exists(discount_id, school_id=school_id)


# ===========================================================================
# 2. StudentFeeDiscountRepository
# ===========================================================================

class StudentFeeDiscountRepository(BaseRepository[StudentFeeDiscount]):
    """
    Data-access layer for :class:`StudentFeeDiscount`.

    Assigns a Discount to a specific student for a school+year.
    The invoice engine reads these to compute the discount_amount on
    each invoice line and the overall discount_total on the invoice.
    """

    model = StudentFeeDiscount
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_assignment(
        self,
        assignment_id: int,
        school_id: int,
    ) -> StudentFeeDiscount | None:
        """Get a discount assignment by ID within a school."""
        return await self.get(assignment_id, school_id=school_id)

    async def list_by_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[StudentFeeDiscount]:
        """
        Return all discount assignments for a student in a school+year.
        Used by the invoice engine to gather all applicable discounts
        before computing line items.
        """
        stmt = (
            self._base_query()
            .where(
                StudentFeeDiscount.student_id == student_id,
                StudentFeeDiscount.school_id == school_id,
                StudentFeeDiscount.academic_year_id == academic_year_id,
            )
            .order_by(StudentFeeDiscount.id.asc())
        )
        if is_active is not None:
            stmt = stmt.where(StudentFeeDiscount.is_active == is_active)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_for_student_component(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        component_id: int,
        as_of_date: date,
    ) -> list[StudentFeeDiscount]:
        """
        Return active component-scope discounts for a specific student+component
        that are valid on the given date (invoice term due date).

        This is the primary query for invoice engine Step 3-E:
        'Apply component-scope discounts' — filters to discounts where
        discount.scope='component' AND discount.component_id=component_id
        AND the assignment's valid date range includes as_of_date.

        Args:
            as_of_date: The fee term's due date. Used to filter discounts
                that have valid_from / valid_to date bounds.
        """
        stmt = (
            select(StudentFeeDiscount)
            .join(
                Discount,
                StudentFeeDiscount.discount_id == Discount.id,
            )
            .where(
                StudentFeeDiscount.student_id == student_id,
                StudentFeeDiscount.school_id == school_id,
                StudentFeeDiscount.academic_year_id == academic_year_id,
                StudentFeeDiscount.is_active.is_(True),
                Discount.school_id == school_id,
                Discount.scope == "component",
                Discount.component_id == component_id,
                Discount.is_active.is_(True),
                # Date range check: valid_from is null or <= as_of_date
                or_(
                    StudentFeeDiscount.valid_from.is_(None),
                    StudentFeeDiscount.valid_from <= as_of_date,
                ),
                # And: valid_to is null or >= as_of_date
                or_(
                    StudentFeeDiscount.valid_to.is_(None),
                    StudentFeeDiscount.valid_to >= as_of_date,
                ),
            )
            .order_by(StudentFeeDiscount.id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_template_discounts_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        as_of_date: date,
        fee_term_number: int,
    ) -> list[StudentFeeDiscount]:
        """
        Return active template-scope discounts for a student valid on
        the given date and applicable to the given term number.

        Used in invoice engine Step 4 to compute template_discount_total.
        Filters discounts with applicable_months or applicable_terms constraints
        against the term's month and term_number.

        Args:
            fee_term_number: The term's number (1-based). Discounts with
                applicable_terms set are only applied on matching terms.
        """
        stmt = (
            select(StudentFeeDiscount)
            .join(
                Discount,
                StudentFeeDiscount.discount_id == Discount.id,
            )
            .where(
                StudentFeeDiscount.student_id == student_id,
                StudentFeeDiscount.school_id == school_id,
                StudentFeeDiscount.academic_year_id == academic_year_id,
                StudentFeeDiscount.is_active.is_(True),
                Discount.school_id == school_id,
                Discount.scope == "template",
                Discount.is_active.is_(True),
                or_(
                    StudentFeeDiscount.valid_from.is_(None),
                    StudentFeeDiscount.valid_from <= as_of_date,
                ),
                or_(
                    StudentFeeDiscount.valid_to.is_(None),
                    StudentFeeDiscount.valid_to >= as_of_date,
                ),
                # Filter on applicable_terms: NULL means all terms apply
                or_(
                    Discount.applicable_terms.is_(None),
                    Discount.applicable_terms.contains([fee_term_number]),
                ),
            )
            .order_by(StudentFeeDiscount.id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_assignment(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> StudentFeeDiscount:
        """Assign a discount to a student for a school+year."""
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentFeeDiscount",
            conflicting_field="student_id, discount_id, academic_year_id",
        )

    async def update_assignment(
        self,
        assignment_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> StudentFeeDiscount | None:
        """Update a discount assignment (e.g., change validity dates)."""
        return await self.update(assignment_id, updates, school_id=school_id)

    async def deactivate_assignment(
        self,
        assignment_id: int,
        school_id: int,
    ) -> bool:
        """Deactivate a student discount assignment — never hard-delete."""
        instance = await self.get(assignment_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def list_by_discount(
        self,
        discount_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentFeeDiscount]:
        """
        List all student assignments for a given discount definition.
        Used by the concession report.
        """
        stmt = (
            self._base_query()
            .where(
                StudentFeeDiscount.discount_id == discount_id,
                StudentFeeDiscount.school_id == school_id,
            )
            .order_by(StudentFeeDiscount.student_id.asc())
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                StudentFeeDiscount.academic_year_id == academic_year_id
            )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# ===========================================================================
# 3. StudentFeeOverrideRepository
# ===========================================================================

class StudentFeeOverrideRepository(BaseRepository[StudentFeeOverride]):
    """
    Data-access layer for :class:`StudentFeeOverride`.

    Records a student-specific override for a fee component within an
    academic year. Currently only override_type='remove' is in use —
    the 'amount_override' type exists in the DB ENUM but is reserved
    for a future version.

    Use cases:
      - Remove Transport Fee from a day-scholar who doesn't use the bus.
      - Remove Uniform (Girls) from a student who was assigned the wrong
        gender template.

    Invoice engine Step 3-A checks this table first before computing
    the base_amount for each component.
    """

    model = StudentFeeOverride
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_override(
        self,
        override_id: int,
        school_id: int,
    ) -> StudentFeeOverride | None:
        """Get an override by ID within a school."""
        return await self.get(override_id, school_id=school_id)

    async def get_active_override(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        component_id: int,
    ) -> StudentFeeOverride | None:
        """
        Find an active override for a specific student+component+year.

        This is the primary lookup in invoice engine Step 3-A:
          override = await get_active_override(student_id, school_id,
                         academic_year_id, component_id)
          if override and override.override_type == 'remove':
              continue  # skip this component entirely

        Returns None if no override exists — component proceeds normally.
        """
        stmt = (
            select(StudentFeeOverride)
            .where(
                StudentFeeOverride.student_id == student_id,
                StudentFeeOverride.school_id == school_id,
                StudentFeeOverride.academic_year_id == academic_year_id,
                StudentFeeOverride.component_id == component_id,
                StudentFeeOverride.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[StudentFeeOverride]:
        """
        Return all overrides for a student in a school+year.
        Used by invoice generation to bulk-load overrides before iterating
        components — avoids one DB query per component.
        """
        stmt = (
            self._base_query()
            .where(
                StudentFeeOverride.student_id == student_id,
                StudentFeeOverride.school_id == school_id,
                StudentFeeOverride.academic_year_id == academic_year_id,
            )
            .order_by(StudentFeeOverride.component_id.asc())
        )
        if is_active is not None:
            stmt = stmt.where(StudentFeeOverride.is_active == is_active)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_component(
        self,
        component_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentFeeOverride]:
        """
        Return all active overrides for a specific component across all
        students in a school+year. Used by reporting screens.
        """
        stmt = (
            self._base_query()
            .where(
                StudentFeeOverride.component_id == component_id,
                StudentFeeOverride.school_id == school_id,
                StudentFeeOverride.academic_year_id == academic_year_id,
                StudentFeeOverride.is_active.is_(True),
            )
            .order_by(StudentFeeOverride.student_id.asc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_override(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> StudentFeeOverride:
        """
        Create a student fee override.

        The UNIQUE constraint on (student_id, academic_year_id, component_id)
        ensures only one override per component per student per year.

        Raises:
            DuplicateResourceError: If an override for this student+component
                already exists in this year.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentFeeOverride",
            conflicting_field="student_id, academic_year_id, component_id",
        )

    async def deactivate_override(
        self,
        override_id: int,
        school_id: int,
    ) -> bool:
        """
        Deactivate an override — never hard-delete.
        When an override is removed, the component returns to normal billing
        from the next invoice generation run.
        """
        instance = await self.get(override_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def exists_active_override(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        component_id: int,
    ) -> bool:
        """Quick existence check for an active override."""
        stmt = (
            select(func.count())
            .select_from(StudentFeeOverride)
            .where(
                StudentFeeOverride.student_id == student_id,
                StudentFeeOverride.school_id == school_id,
                StudentFeeOverride.academic_year_id == academic_year_id,
                StudentFeeOverride.component_id == component_id,
                StudentFeeOverride.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0