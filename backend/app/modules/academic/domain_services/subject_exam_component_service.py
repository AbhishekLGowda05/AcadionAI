"""
SubjectExamComponentService — Domain Service

Manages the breakdown of marks within a subject for a given exam type
and grade range.  E.g., Science for Grades 9-10 = Theory (70) + Practical (30).

Implements a fallback lookup:
  1. exam-type-specific components
  2. subject-level defaults (exam_type_id IS NULL)
  3. empty list → caller uses simple total marks

Classification: **Domain service** — flush only; entry layer commits.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.academic.presets import SUBJECT_COMPONENT_PRESETS
from app.modules.academic.entity_services import (
    ExamTypeEntityService,
    SubjectEntityService,
    SubjectExamComponentEntityService,
)
from app.modules.academic.schemas import (
    SubjectExamComponentCreate,
    SubjectExamComponentResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class SubjectExamComponentService:
    """Manages subject exam component breakdown definitions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._comp_svc = SubjectExamComponentEntityService(session)
        self._subject_svc = SubjectEntityService(session)
        self._exam_type_svc = ExamTypeEntityService(session)
        # Request-level cache: (subject_id, exam_type_id, grade) → components
        self._component_cache: dict[
            tuple[int, int | None, int | None], list[SubjectExamComponentResponse]
        ] = {}

    # ------------------------------------------------------------------
    # Read: get components for a context (with fallback — CORE METHOD)
    # ------------------------------------------------------------------

    async def get_components_for_context(
        self,
        school_id: int,
        subject_id: int,
        grade_level: int,
        *,
        exam_type_id: int | None = None,
    ) -> list[SubjectExamComponentResponse]:
        """
        Resolve applicable components with fallback logic.

        1. Look for exam-type-specific + grade-matching components
        2. If none and exam_type_id was provided, try defaults (exam_type_id=NULL)
        3. If still none, return empty → caller uses simple total marks
        """
        cache_key = (subject_id, exam_type_id, grade_level)
        if cache_key in self._component_cache:
            return self._component_cache[cache_key]

        components = []

        # Step 1: Try exact match
        if exam_type_id is not None:
            components = await self._comp_svc.get_components_by_subject_and_exam_type(
                school_id, subject_id, exam_type_id, grade_level=grade_level,
            )

        # Step 2: Fallback to defaults
        if not components:
            components = await self._comp_svc.get_default_components_for_subject(
                school_id, subject_id, grade_level=grade_level,
            )

        result = sorted(components, key=lambda x: (x.display_order, x.id))
        self._component_cache[cache_key] = result
        return result

    async def prefetch_components_for_subjects(
        self,
        school_id: int,
        subject_ids: list[int],
        grade_level: int,
        *,
        exam_type_id: int | None = None,
    ) -> None:
        if not subject_ids:
            return

        subject_ids_sorted = sorted(set(subject_ids))

        exam_specific: dict[int, list[SubjectExamComponentResponse]] = {}
        if exam_type_id is not None:
            rows = await self._comp_svc.list_components_for_subjects_exam_type(
                school_id,
                subject_ids_sorted,
                exam_type_id,
                grade_level=grade_level,
            )
            for r in rows:
                exam_specific.setdefault(r.subject_id, []).append(r)

        defaults: dict[int, list[SubjectExamComponentResponse]] = {}
        drows = await self._comp_svc.list_default_components_for_subjects(
            school_id, subject_ids_sorted, grade_level=grade_level,
        )
        for r in drows:
            defaults.setdefault(r.subject_id, []).append(r)

        for sid in subject_ids_sorted:
            comps = exam_specific.get(sid) or defaults.get(sid) or []
            self._component_cache[(sid, exam_type_id, grade_level)] = sorted(
                comps,
                key=lambda x: (x.display_order, x.id),
            )

    # ------------------------------------------------------------------
    # Pure calculation: total max marks from components
    # ------------------------------------------------------------------

    @staticmethod
    def get_total_max_marks(
        components: list[SubjectExamComponentResponse],
    ) -> Decimal:
        """Sum of max_marks across components. Pure computation, no DB."""
        return sum(
            (c.max_marks for c in components),
            Decimal("0"),
        )

    # ------------------------------------------------------------------
    # Read: list components
    # ------------------------------------------------------------------

    async def list_components(
        self,
        school_id: int,
        subject_id: int,
        *,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SubjectExamComponentResponse]:
        """List all components for a subject."""
        components = await self._comp_svc.list_components_by_subject(
            school_id, subject_id,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        return sorted(
            (SubjectExamComponentResponse.model_validate(c) for c in components),
            key=lambda x: (x.display_order, x.id),
        )

    # ------------------------------------------------------------------
    # Write: apply a preset
    # ------------------------------------------------------------------

    async def apply_component_preset(
        self,
        school_id: int,
        subject_id: int,
        preset_name: str,
        *,
        exam_type_id: int | None = None,
        grade_level_min: int = 1,
        grade_level_max: int = 12,
    ) -> list[SubjectExamComponentResponse]:
        """
        Apply a component preset for a subject.

        Idempotent: skips components that already exist.
        """
        preset = SUBJECT_COMPONENT_PRESETS.get(preset_name)
        if preset is None:
            raise InvalidDataError(
                f"Unknown component preset '{preset_name}'. "
                f"Available: {list(SUBJECT_COMPONENT_PRESETS.keys())}",
            )

        # Validate subject belongs to school
        await self._subject_svc.get_subject(school_id, subject_id)

        # Validate exam type if provided
        if exam_type_id is not None:
            await self._exam_type_svc.get_exam_type(exam_type_id, school_id)

        # Check existing and skip duplicates
        existing = await self._comp_svc.list_components_by_subject(
            school_id, subject_id, is_active=None, limit=200,
        )
        existing_names: set[str] = {
            c.component_name.strip().lower() for c in existing
            if (c.exam_type_id == exam_type_id or c.exam_type_id is None)
        }

        to_create: list[dict[str, Any]] = []
        for comp_def in preset["components"]:
            if comp_def["component_name"].strip().lower() in existing_names:
                logger.info(
                    "Skipping existing component=%s subject=%s school=%s",
                    comp_def["component_name"], subject_id, school_id,
                )
                continue

            to_create.append({
                "subject_id": subject_id,
                "exam_type_id": exam_type_id,
                "component_name": comp_def["component_name"],
                "component_type": comp_def["component_type"],
                "max_marks": comp_def["max_marks"],
                "min_passing_marks": comp_def.get("min_passing_marks"),
                "weightage": comp_def.get("weightage"),
                "calculation_type": comp_def.get("calculation_type", "SUM"),
                "grade_level_min": grade_level_min,
                "grade_level_max": grade_level_max,
                "display_order": comp_def.get("display_order", 0),
                "is_external_examiner": comp_def.get("is_external_examiner", False),
                "is_mandatory": comp_def.get("is_mandatory", True),
            })

        results: list[SubjectExamComponentResponse] = []
        if to_create:
            results = await self._comp_svc.bulk_create_components(school_id, to_create)

        await self.session.flush()
        self._component_cache.clear()
        logger.info(
            "Applied component preset=%s subject=%s school=%s created=%d",
            preset_name, subject_id, school_id, len(results),
        )
        return results

    # ------------------------------------------------------------------
    # Write: create single component
    # ------------------------------------------------------------------

    async def create_component(
        self,
        school_id: int,
        data: SubjectExamComponentCreate,
    ) -> SubjectExamComponentResponse:
        """Create a single component with ownership validation."""
        # Validate subject
        await self._subject_svc.get_subject(school_id, data.subject_id)

        # Validate exam type
        if data.exam_type_id is not None:
            await self._exam_type_svc.get_exam_type(data.exam_type_id, school_id)

        obj = await self._comp_svc.create_component(school_id, data)
        await self.session.flush()
        self._component_cache.clear()
        logger.info(
            "Created component id=%s subject=%s school=%s",
            obj.id, data.subject_id, school_id,
        )
        return SubjectExamComponentResponse.model_validate(obj)

    # ------------------------------------------------------------------
    # Write: update / delete
    # ------------------------------------------------------------------

    async def update_component(
        self,
        component_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> SubjectExamComponentResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            obj = await self._comp_svc.get_component(component_id, school_id)
            if obj is None:
                raise ResourceNotFoundError(
                    resource_type="SubjectExamComponent",
                    resource_id=str(component_id),
                )
            return SubjectExamComponentResponse.model_validate(obj)

        obj = await self._comp_svc.update_component(component_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="SubjectExamComponent",
                resource_id=str(component_id),
            )
        await self.session.flush()
        self._component_cache.clear()
        logger.info("Updated component id=%s school=%s", component_id, school_id)
        return SubjectExamComponentResponse.model_validate(obj)

    async def delete_component(
        self,
        component_id: int,
        school_id: int,
    ) -> None:
        deleted = await self._comp_svc.delete_component(component_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="SubjectExamComponent",
                resource_id=str(component_id),
            )
        await self.session.flush()
        self._component_cache.clear()
        logger.info("Deleted component id=%s school=%s", component_id, school_id)
