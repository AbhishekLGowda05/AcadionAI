"""
AssessmentPlanService — Domain Service

Manages a school's assessment plan (exam calendar structure) for an
academic year.  Reads from the static presets in ``presets.py`` and
materialises them as ``ExamType`` + ``AssessmentPlanAssignment`` rows.

Classification: **Domain service** — flush only; entry layer / request scope commits.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.academic.presets import ASSESSMENT_PLAN_PRESETS
from app.modules.academic.entity_services import (
    AssessmentPlanAssignmentEntityService,
    ExamTypeEntityService,
)
from app.modules.academic.schemas import (
    AssessmentPlanAssignmentResponse,
    AssessmentPresetResponse,
    ApplyPresetResponse,
    ExamTypePresetItem,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class AssessmentPlanService:
    """Manages assessment plan presets — apply, view, remove."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._plan_svc = AssessmentPlanAssignmentEntityService(session)
        self._exam_type_svc = ExamTypeEntityService(session)

    # ------------------------------------------------------------------
    # Read-only: list available presets (pure constants, no DB)
    # ------------------------------------------------------------------

    def list_available_presets(self) -> list[AssessmentPresetResponse]:
        """Return all available preset definitions from constants."""
        result: list[AssessmentPresetResponse] = []
        for code, preset in ASSESSMENT_PLAN_PRESETS.items():
            items = [
                ExamTypePresetItem(
                    type_name=et["type_name"],
                    code=et["code"],
                    term_number=et.get("term_number"),
                    sequence_order=et["sequence_order"],
                    assessment_category=et["assessment_category"],
                    weightage=et.get("weightage"),
                    description=et.get("description"),
                )
                for et in preset["exam_types"]
            ]
            result.append(
                AssessmentPresetResponse(
                    code=code,
                    name=preset["name"],
                    description=preset["description"],
                    exam_types=items,
                    suitable_for=preset.get("suitable_for"),
                )
            )
        return result

    # ------------------------------------------------------------------
    # Write: apply a preset to a school + year
    # ------------------------------------------------------------------

    async def apply_preset(
        self,
        school_id: int,
        academic_year_id: int,
        preset_code: str,
        applied_by_user_id: UUID | None = None,
    ) -> ApplyPresetResponse:
        """
        Materialise a preset as ExamType rows + record the assignment.

        Idempotent for exam types: codes that already exist are skipped.
        NOT idempotent for the assignment: raises if a plan is already active.
        """
        # 1. Validate preset exists
        preset = ASSESSMENT_PLAN_PRESETS.get(preset_code)
        if preset is None:
            raise InvalidDataError(
                f"Unknown preset code '{preset_code}'. "
                f"Available: {list(ASSESSMENT_PLAN_PRESETS.keys())}",
            )

        # 2. Check no active plan already exists
        existing = await self._plan_svc.get_active_plan(
            school_id, academic_year_id,
        )
        if existing is not None:
            raise InvalidDataError(
                f"An assessment plan ('{existing.preset_code}') is already active "
                f"for this school and academic year. Remove it first.",
            )

        # 3. Create exam types (skip existing codes — idempotent)
        existing_types = await self._exam_type_svc.list_exam_types(
            school_id, limit=200,
        )
        existing_codes: set[str] = {et.code for et in existing_types}

        created_count = 0
        for et_def in preset["exam_types"]:
            if et_def["code"] in existing_codes:
                logger.info(
                    "Skipping existing exam type code=%s school_id=%s",
                    et_def["code"], school_id,
                )
                continue

            await self._exam_type_svc.create_exam_type(
                school_id,
                {
                    "type_name": et_def["type_name"],
                    "code": et_def["code"],
                    "term_number": et_def.get("term_number"),
                    "sequence_order": et_def["sequence_order"],
                    "assessment_category": et_def["assessment_category"],
                    "weightage": et_def.get("weightage"),
                    "description": et_def.get("description"),
                },
            )
            created_count += 1

        # 4. Create the assignment record with config snapshot
        snapshot = {
            "preset_code": preset_code,
            "exam_types": [
                {
                    "code": et["code"],
                    "type_name": et["type_name"],
                    "weightage": str(et["weightage"]) if et.get("weightage") else None,
                    "assessment_category": et["assessment_category"],
                }
                for et in preset["exam_types"]
            ],
        }

        await self._plan_svc.create_assignment(
            school_id,
            {
                "academic_year_id": academic_year_id,
                "preset_code": preset_code,
                "plan_name": preset["name"],
                "aggregation_enabled": preset.get("aggregation_enabled", True),
                "snapshot_config": snapshot,
                "applied_by": applied_by_user_id,
            },
        )

        await self.session.flush()

        logger.info(
            "Applied assessment plan preset=%s school_id=%s year_id=%s "
            "exam_types_created=%d",
            preset_code, school_id, academic_year_id, created_count,
        )

        return ApplyPresetResponse(
            preset_code=preset_code,
            plan_name=preset["name"],
            exam_types_created=created_count,
            message=f"Successfully applied '{preset['name']}' with {created_count} new exam types.",
        )

    # ------------------------------------------------------------------
    # Read: get current plan for a school + year
    # ------------------------------------------------------------------

    async def get_current_plan(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> AssessmentPlanAssignmentResponse:
        """Fetch the active assessment plan. Raises 404 if none."""
        plan = await self._plan_svc.get_active_plan(
            school_id, academic_year_id,
        )
        if plan is None:
            raise ResourceNotFoundError(
                resource_type="AssessmentPlanAssignment",
                resource_id=f"school={school_id}, year={academic_year_id}",
            )
        return AssessmentPlanAssignmentResponse.model_validate(plan)

    # ------------------------------------------------------------------
    # Write: remove (deactivate) the current plan
    # ------------------------------------------------------------------

    async def remove_plan(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> None:
        """
        Deactivate the current assessment plan.

        Does NOT delete ExamType rows — they may already have exams linked.
        """
        logger.warning(
            "Removing assessment plan school_id=%s year_id=%s",
            school_id, academic_year_id,
        )
        deactivated = await self._plan_svc.deactivate_plan(
            school_id, academic_year_id,
        )
        if not deactivated:
            raise ResourceNotFoundError(
                resource_type="AssessmentPlanAssignment",
                resource_id=f"school={school_id}, year={academic_year_id}",
            )
        await self.session.flush()
        logger.info(
            "Deactivated assessment plan school_id=%s year_id=%s",
            school_id, academic_year_id,
        )
