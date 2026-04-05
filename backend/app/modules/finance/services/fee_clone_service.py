"""
Finance Module — Fee Clone Service (Gap 4)
===========================================
Gap 4: Fee Structure Clone / Copy for New Academic Year

Every school at the start of a new year (e.g. 2026-27) needs to recreate
their fee structure from the previous year (2025-26). Without this feature,
they manually recreate 30+ templates and 100+ assignments — a 3-hour task.

What is cloned (in this order):
    1. fee_terms          — billing periods, NEW due_dates offset by year gap
    2. fee_templates      — named collections, linked to new year
    3. fee_template_components — per-component amounts × price_increase_pct
    4. class_fee_structure — class→template assignments (remapped to new year)

What is NOT cloned:
    - fee_components      — school-level, already shared across all years
    - FeePaymentPolicy    — admin must create fresh (rules may change year-to-year)
    - Discounts           — student-specific, re-assigned manually
    - Invoice records     — never cloned

Real DB column usage (verified against database.txt):
    fee_templates:          id, school_id, academic_year_id, name, description,
                            currency, total_amount, is_active, tax_percentage,
                            is_tax_inclusive
    fee_template_components: id, template_id, component_id, amount, fee_term_id
    fee_terms:              id, school_id, academic_year_id, name, due_date,
                            start_date, end_date
    class_fee_structure:    id, class_id, template_id
    classes:                class_id, school_id, academic_year_id,
                            grade_level, section

Amount rounding:
    new_amount = ROUND(old_amount * (1 + pct/100))
    Rounded to nearest rupee (Decimal, not float).
    0.5 rounds up (ROUND_HALF_UP).

Due date offset:
    New term due_date = source due_date + (target_year.start_date - source_year.start_date)
    This preserves the relative timing (e.g. "15th of Month 2" stays "15th of Month 2").
    start_date and end_date are offset by the same delta.

Class remapping:
    Source class (grade_level=8, section='A', year=2025-26) →
    Target class (grade_level=8, section='A', year=2026-27)
    If no matching class exists in the target year, a warning is emitted
    and the assignment is skipped (class must be created first).

Idempotency:
    Templates with the same name in the target year are skipped (not duplicated).
    Fee terms with the same name in the target year are skipped.
    Class assignments where the target class already has a template are skipped.

Invariants:
    - school_id always from JWT, never from request body
    - All amounts are Decimal, never float
    - All DB writes use flush() — service owns the commit
    - Raw SQL only — this service crosses module boundaries (academic.classes)
      and must not import from other domain modules
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.schemas.fee_clone import FeeCloneResult, FeeCloneWarning

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")
_ONE_RUPEE = Decimal("1")


class FeeCloneService:
    """
    Clones fee structure from one academic year to another.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session

    # =========================================================================
    # Public entry point
    # =========================================================================

    async def clone_year(
        self,
        school_id: int,
        source_year_id: int,
        target_year_id: int,
        price_increase_pct: Decimal,
    ) -> FeeCloneResult:
        """
        Clone the complete fee structure from source_year to target_year.

        Args:
            school_id:          Tenant key (from JWT, never from request body).
            source_year_id:     Year to clone FROM.
            target_year_id:     Year to clone INTO.
            price_increase_pct: Percentage increase on all component amounts.
                                0 = exact copy, 10 = 10% increase.

        Returns:
            FeeCloneResult with counts and any non-fatal warnings.

        Raises:
            ResourceNotFoundError: Source or target academic year not in this school.
            ValueError:            Source year has no fee structure to clone.
        """
        # ── Pre-flight: verify both years exist and belong to this school ──────
        source_year = await self._get_year(source_year_id, school_id)
        if source_year is None:
            raise ResourceNotFoundError("AcademicYear (source)", str(source_year_id))

        target_year = await self._get_year(target_year_id, school_id)
        if target_year is None:
            raise ResourceNotFoundError("AcademicYear (target)", str(target_year_id))

        # Date offset: how many days between year starts
        date_offset = target_year["start_date"] - source_year["start_date"]

        warnings: list[FeeCloneWarning] = []
        result = FeeCloneResult(
            source_academic_year_id=source_year_id,
            target_academic_year_id=target_year_id,
            price_increase_pct=price_increase_pct,
            templates_cloned=0,
            template_components_cloned=0,
            terms_cloned=0,
            class_assignments_cloned=0,
            templates_skipped=0,
            terms_skipped=0,
            warnings=[],
        )

        # ── Step 1: Clone fee_terms ────────────────────────────────────────────
        term_id_map = await self._clone_fee_terms(
            school_id=school_id,
            source_year_id=source_year_id,
            target_year_id=target_year_id,
            date_offset=date_offset,
            result=result,
        )

        # ── Step 2: Clone fee_templates ────────────────────────────────────────
        template_id_map = await self._clone_fee_templates(
            school_id=school_id,
            source_year_id=source_year_id,
            target_year_id=target_year_id,
            result=result,
        )

        if not template_id_map and result.templates_cloned == 0:
            # Nothing to clone — source year has no templates
            logger.warning(
                "No fee_templates found for school_id=%s source_year_id=%s",
                school_id,
                source_year_id,
            )
            await self.session.commit()
            return result

        # ── Step 3: Clone fee_template_components ──────────────────────────────
        await self._clone_template_components(
            template_id_map=template_id_map,
            term_id_map=term_id_map,
            price_increase_pct=price_increase_pct,
            result=result,
        )

        # ── Step 4: Update total_amount on cloned templates ───────────────────
        await self._recompute_template_totals(list(template_id_map.values()))

        # ── Step 5: Clone class_fee_structure assignments ──────────────────────
        await self._clone_class_assignments(
            school_id=school_id,
            source_year_id=source_year_id,
            target_year_id=target_year_id,
            template_id_map=template_id_map,
            result=result,
            warnings=warnings,
        )

        result.warnings = warnings

        await self.session.commit()

        logger.info(
            "Fee structure cloned: school=%s %s→%s "
            "templates=%d components=%d terms=%d assignments=%d warnings=%d",
            school_id,
            source_year_id,
            target_year_id,
            result.templates_cloned,
            result.template_components_cloned,
            result.terms_cloned,
            result.class_assignments_cloned,
            len(warnings),
        )
        return result

    # =========================================================================
    # Step 1: Clone fee_terms
    # =========================================================================

    async def _clone_fee_terms(
        self,
        school_id: int,
        source_year_id: int,
        target_year_id: int,
        date_offset: dt.timedelta,
        result: FeeCloneResult,
    ) -> dict[int, int]:
        """
        Clone fee_terms from source year to target year.

        Due dates, start_dates, end_dates are offset by date_offset so the
        relative timing is preserved.

        Returns:
            {source_term_id: new_term_id} mapping for component link remapping.
        """
        # Load source terms
        rows = await self.session.execute(
            text(
                """
                SELECT id, name, due_date, start_date, end_date
                FROM   fee_terms
                WHERE  school_id       = :school_id
                  AND  academic_year_id = :year_id
                ORDER BY due_date ASC
                """
            ),
            {"school_id": school_id, "year_id": source_year_id},
        )
        source_terms = rows.mappings().all()

        if not source_terms:
            logger.info(
                "No fee_terms found for school=%s source_year=%s — skipping term clone",
                school_id,
                source_year_id,
            )
            return {}

        # Load existing target terms (for skip-if-exists idempotency)
        existing = await self.session.execute(
            text(
                """
                SELECT name FROM fee_terms
                WHERE school_id = :school_id AND academic_year_id = :year_id
                """
            ),
            {"school_id": school_id, "year_id": target_year_id},
        )
        existing_names = {row[0] for row in existing}

        term_id_map: dict[int, int] = {}

        for term in source_terms:
            if term["name"] in existing_names:
                result.terms_skipped += 1
                # Still need to find the existing target term id for mapping
                existing_term = await self.session.execute(
                    text(
                        """
                        SELECT id FROM fee_terms
                        WHERE school_id = :sid AND academic_year_id = :yid
                          AND name = :name
                        """
                    ),
                    {
                        "sid": school_id,
                        "yid": target_year_id,
                        "name": term["name"],
                    },
                )
                existing_row = existing_term.one_or_none()
                if existing_row:
                    term_id_map[term["id"]] = existing_row[0]
                continue

            # Offset dates
            new_due = _offset_date(term["due_date"], date_offset)
            new_start = _offset_date(term["start_date"], date_offset)
            new_end = _offset_date(term["end_date"], date_offset)

            insert = await self.session.execute(
                text(
                    """
                    INSERT INTO fee_terms
                        (school_id, academic_year_id, name, due_date, start_date, end_date)
                    VALUES
                        (:school_id, :year_id, :name, :due_date, :start_date, :end_date)
                    RETURNING id
                    """
                ),
                {
                    "school_id": school_id,
                    "year_id": target_year_id,
                    "name": term["name"],
                    "due_date": new_due,
                    "start_date": new_start,
                    "end_date": new_end,
                },
            )
            new_id = insert.scalar_one()
            term_id_map[term["id"]] = new_id
            result.terms_cloned += 1

        await self.session.flush()
        return term_id_map

    # =========================================================================
    # Step 2: Clone fee_templates
    # =========================================================================

    async def _clone_fee_templates(
        self,
        school_id: int,
        source_year_id: int,
        target_year_id: int,
        result: FeeCloneResult,
    ) -> dict[int, int]:
        """
        Clone fee_templates from source year to target year.

        total_amount is set to 0 initially — Step 4 recomputes it from
        the cloned components.

        Returns:
            {source_template_id: new_template_id} mapping.
        """
        rows = await self.session.execute(
            text(
                """
                SELECT id, name, description, currency,
                       tax_percentage, is_tax_inclusive, is_active
                FROM   fee_templates
                WHERE  school_id        = :school_id
                  AND  academic_year_id  = :year_id
                  AND  is_active         = TRUE
                ORDER BY id ASC
                """
            ),
            {"school_id": school_id, "year_id": source_year_id},
        )
        source_templates = rows.mappings().all()

        if not source_templates:
            return {}

        # Existing target template names (skip-if-exists)
        existing = await self.session.execute(
            text(
                """
                SELECT name FROM fee_templates
                WHERE school_id = :school_id AND academic_year_id = :year_id
                """
            ),
            {"school_id": school_id, "year_id": target_year_id},
        )
        existing_names = {row[0] for row in existing}

        template_id_map: dict[int, int] = {}

        for tmpl in source_templates:
            if tmpl["name"] in existing_names:
                result.templates_skipped += 1
                # Map to existing target template for component cloning
                existing_tmpl = await self.session.execute(
                    text(
                        """
                        SELECT id FROM fee_templates
                        WHERE school_id = :sid AND academic_year_id = :yid
                          AND name = :name
                        """
                    ),
                    {
                        "sid": school_id,
                        "yid": target_year_id,
                        "name": tmpl["name"],
                    },
                )
                existing_row = existing_tmpl.one_or_none()
                if existing_row:
                    template_id_map[tmpl["id"]] = existing_row[0]
                continue

            insert = await self.session.execute(
                text(
                    """
                    INSERT INTO fee_templates
                        (school_id, academic_year_id, name, description,
                         currency, total_amount, tax_percentage,
                         is_tax_inclusive, is_active)
                    VALUES
                        (:school_id, :year_id, :name, :description,
                         :currency, 0.00, :tax_pct,
                         :tax_inclusive, TRUE)
                    RETURNING id
                    """
                ),
                {
                    "school_id": school_id,
                    "year_id": target_year_id,
                    "name": tmpl["name"],
                    "description": tmpl["description"],
                    "currency": tmpl["currency"] or "INR",
                    "tax_pct": tmpl["tax_percentage"] or Decimal("0.00"),
                    "tax_inclusive": tmpl["is_tax_inclusive"] or False,
                },
            )
            new_id = insert.scalar_one()
            template_id_map[tmpl["id"]] = new_id
            result.templates_cloned += 1

        await self.session.flush()
        return template_id_map

    # =========================================================================
    # Step 3: Clone fee_template_components
    # =========================================================================

    async def _clone_template_components(
        self,
        template_id_map: dict[int, int],
        term_id_map: dict[int, int],
        price_increase_pct: Decimal,
        result: FeeCloneResult,
    ) -> None:
        """
        Clone fee_template_components for all cloned templates.

        Amount formula:
            new_amount = ROUND(old_amount * (1 + pct/100), 0, ROUND_HALF_UP)
            Rounded to nearest rupee.

        fee_term_id is remapped via term_id_map. If a component references a
        term that was not cloned (e.g. already existed), use the mapped id.
        If term not in map, keep fee_term_id = NULL (component applies to all terms).
        """
        if not template_id_map:
            return

        multiplier = _HUNDRED + price_increase_pct

        for source_template_id, new_template_id in template_id_map.items():
            rows = await self.session.execute(
                text(
                    """
                    SELECT id, component_id, amount, fee_term_id
                    FROM   fee_template_components
                    WHERE  template_id = :template_id
                    ORDER BY id ASC
                    """
                ),
                {"template_id": source_template_id},
            )
            components = rows.mappings().all()

            for comp in components:
                old_amount = Decimal(str(comp["amount"]))

                # Apply price increase, round to nearest rupee
                if price_increase_pct == _ZERO:
                    new_amount = old_amount
                else:
                    new_amount = (old_amount * multiplier / _HUNDRED).quantize(
                        _ONE_RUPEE, rounding=ROUND_HALF_UP
                    )
                # Floor at 0 — discount or edge case
                new_amount = max(new_amount, _ZERO)

                # Remap fee_term_id to new year's term
                old_term_id = comp["fee_term_id"]
                new_term_id = term_id_map.get(old_term_id) if old_term_id else None

                await self.session.execute(
                    text(
                        """
                        INSERT INTO fee_template_components
                            (template_id, component_id, amount, fee_term_id)
                        VALUES
                            (:template_id, :component_id, :amount, :fee_term_id)
                        """
                    ),
                    {
                        "template_id": new_template_id,
                        "component_id": comp["component_id"],
                        "amount": new_amount,
                        "fee_term_id": new_term_id,
                    },
                )
                result.template_components_cloned += 1

        await self.session.flush()

    # =========================================================================
    # Step 4: Recompute total_amount on cloned templates
    # =========================================================================

    async def _recompute_template_totals(
        self,
        new_template_ids: list[int],
    ) -> None:
        """
        Set total_amount = SUM(fee_template_components.amount) for each
        newly cloned template.

        This mirrors the existing FeeStructureService behaviour of
        denormalising the total on every component change.
        """
        if not new_template_ids:
            return

        for tmpl_id in new_template_ids:
            await self.session.execute(
                text(
                    """
                    UPDATE fee_templates
                    SET    total_amount = (
                        SELECT COALESCE(SUM(amount), 0)
                        FROM   fee_template_components
                        WHERE  template_id = :tmpl_id
                    )
                    WHERE  id = :tmpl_id
                    """
                ),
                {"tmpl_id": tmpl_id},
            )
        await self.session.flush()

    # =========================================================================
    # Step 5: Clone class_fee_structure assignments
    # =========================================================================

    async def _clone_class_assignments(
        self,
        school_id: int,
        source_year_id: int,
        target_year_id: int,
        template_id_map: dict[int, int],
        result: FeeCloneResult,
        warnings: list[FeeCloneWarning],
    ) -> None:
        """
        Clone class→template assignments from source year to target year.

        Remapping logic:
            1. For each class_fee_structure row in the source year:
               - Look up the class's (grade_level, section)
               - Find a class with the same (grade_level, section) in target year
               - If found and not already assigned: insert new class_fee_structure
               - If not found: emit a warning (class not created yet in target year)
               - If already assigned: skip (idempotent)
        """
        # Load all source-year class assignments
        rows = await self.session.execute(
            text(
                """
                SELECT
                    cfs.class_id,
                    cfs.template_id,
                    c.grade_level,
                    c.section
                FROM   class_fee_structure cfs
                JOIN   classes c ON cfs.class_id = c.class_id
                WHERE  c.school_id        = :school_id
                  AND  c.academic_year_id  = :source_year_id
                  AND  c.is_active         = TRUE
                """
            ),
            {"school_id": school_id, "source_year_id": source_year_id},
        )
        source_assignments = rows.mappings().all()

        if not source_assignments:
            return

        # Load target-year classes as a dict: (grade_level, section) → class_id
        target_classes_result = await self.session.execute(
            text(
                """
                SELECT class_id, grade_level, section
                FROM   classes
                WHERE  school_id        = :school_id
                  AND  academic_year_id  = :target_year_id
                  AND  is_active         = TRUE
                """
            ),
            {"school_id": school_id, "target_year_id": target_year_id},
        )
        target_class_map: dict[tuple[int, str], int] = {
            (row["grade_level"], row["section"]): row["class_id"]
            for row in target_classes_result.mappings().all()
        }

        # Load existing target assignments (to skip duplicates)
        existing_assignments_result = await self.session.execute(
            text(
                """
                SELECT cfs.class_id
                FROM   class_fee_structure cfs
                JOIN   classes c ON cfs.class_id = c.class_id
                WHERE  c.school_id        = :school_id
                  AND  c.academic_year_id  = :target_year_id
                """
            ),
            {"school_id": school_id, "target_year_id": target_year_id},
        )
        already_assigned_class_ids = {
            row[0] for row in existing_assignments_result
        }

        for assignment in source_assignments:
            source_template_id = assignment["template_id"]
            new_template_id = template_id_map.get(source_template_id)

            if new_template_id is None:
                # Template was skipped (existed in target) — the map still has it
                # if it was mapped to an existing template. If truly absent, warn.
                warnings.append(
                    FeeCloneWarning(
                        entity_type="ClassAssignment",
                        entity_name=(
                            f"Grade {assignment['grade_level']}{assignment['section']}"
                        ),
                        message=(
                            f"Source template_id={source_template_id} was not cloned "
                            f"and has no mapping in the target year. "
                            f"Assignment skipped."
                        ),
                    )
                )
                continue

            # Find matching class in target year
            target_class_id = target_class_map.get(
                (assignment["grade_level"], assignment["section"])
            )

            if target_class_id is None:
                warnings.append(
                    FeeCloneWarning(
                        entity_type="ClassAssignment",
                        entity_name=(
                            f"Grade {assignment['grade_level']}"
                            f"{assignment['section']}"
                        ),
                        message=(
                            f"No class with grade_level={assignment['grade_level']} "
                            f"section='{assignment['section']}' found in target year "
                            f"{target_year_id}. Create the class first, then re-run clone "
                            f"or assign the fee template manually."
                        ),
                    )
                )
                continue

            if target_class_id in already_assigned_class_ids:
                # Already has a template — skip silently
                continue

            await self.session.execute(
                text(
                    """
                    INSERT INTO class_fee_structure (class_id, template_id)
                    VALUES (:class_id, :template_id)
                    ON CONFLICT (class_id) DO NOTHING
                    """
                ),
                {"class_id": target_class_id, "template_id": new_template_id},
            )
            result.class_assignments_cloned += 1

        await self.session.flush()

    # =========================================================================
    # Helper: fetch year info
    # =========================================================================

    async def _get_year(
        self,
        academic_year_id: int,
        school_id: int,
    ) -> dict[str, Any] | None:
        """Fetch academic year, verify it belongs to this school."""
        result = await self.session.execute(
            text(
                """
                SELECT id, name, start_date, end_date
                FROM   academic_years
                WHERE  id        = :year_id
                  AND  school_id = :school_id
                """
            ),
            {"year_id": academic_year_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None


# ─────────────────────────────────────────────────────────────────────────────
# Utility
# ─────────────────────────────────────────────────────────────────────────────

def _offset_date(
    d: dt.date | None,
    offset: dt.timedelta,
) -> dt.date | None:
    """Add offset to a date. Returns None if date is None."""
    if d is None:
        return None
    return d + offset