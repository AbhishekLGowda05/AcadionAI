"""
ClassAssessmentConfigService — Domain Service

Manages how each grade group within a school is evaluated: which grading
mode (RUBRIC, GRADES, HYBRID, MARKS, GRADE_POINTS), which grading scale,
and which display preferences apply.

Classification: **Domain service** — flush only; entry layer commits.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.academic.presets import CLASS_GROUP_CONFIG_PRESETS
from app.modules.academic.entity_services import (
    ClassAssessmentConfigEntityService,
    GradingScaleEntityService,
)
from app.modules.academic.schemas import (
    ClassAssessmentConfigCreate,
    ClassAssessmentConfigResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class ClassAssessmentConfigService:
    """Manages grade-group assessment configuration."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._config_svc = ClassAssessmentConfigEntityService(session)
        self._grading_scale_svc = GradingScaleEntityService(session)
        # Request-level cache: grade_level → resolved config
        self._grade_cache: dict[tuple[int, int, int], ClassAssessmentConfigResponse] = {}

    # ------------------------------------------------------------------
    # Read: get config for a specific grade level (MOST CALLED METHOD)
    # ------------------------------------------------------------------

    async def get_config_for_grade(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level: int,
    ) -> ClassAssessmentConfigResponse:
        """
        Resolve the effective assessment config for a grade level.

        Uses request-level caching to avoid N+1 in report card generation.
        Returns the highest-priority config whose grade range contains
        the given level.
        """
        cache_key = (school_id, academic_year_id, grade_level)
        if cache_key in self._grade_cache:
            return self._grade_cache[cache_key]

        configs = await self._config_svc.get_configs_for_grade(
            school_id, academic_year_id, grade_level,
        )
        if not configs:
            raise ResourceNotFoundError(
                resource_type="ClassAssessmentConfig",
                resource_id=(
                    f"school={school_id}, year={academic_year_id}, "
                    f"grade={grade_level}"
                ),
                details={
                    "hint": "Assessment configuration has not been set up for this grade level. "
                            "Apply a config preset or create one manually.",
                },
            )

        # Highest priority is first (repo sorts DESC)
        winner = configs[0]
        response = ClassAssessmentConfigResponse.model_validate(winner)
        self._grade_cache[cache_key] = response
        return response

    # ------------------------------------------------------------------
    # Read: get config with full scope resolution
    # ------------------------------------------------------------------

    async def resolve_config(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level: int,
        *,
        class_id: int | None = None,
        subject_id: int | None = None,
        exam_type_id: int | None = None,
    ) -> ClassAssessmentConfigResponse:
        """
        Resolve the most specific config for a full scope.

        Priority hierarchy: subject+exam_type > class > global.
        """
        configs = await self._config_svc.get_config_by_full_scope(
            school_id, academic_year_id, grade_level,
            class_id=class_id,
            subject_id=subject_id,
            exam_type_id=exam_type_id,
        )
        if not configs:
            raise ResourceNotFoundError(
                resource_type="ClassAssessmentConfig",
                resource_id=(
                    f"school={school_id}, year={academic_year_id}, "
                    f"grade={grade_level}"
                ),
            )
        return ClassAssessmentConfigResponse.model_validate(configs[0])

    # ------------------------------------------------------------------
    # Read: list all configs
    # ------------------------------------------------------------------

    async def list_configs(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        grading_mode: str | None = None,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ClassAssessmentConfigResponse]:
        """List all configs for a school + year."""
        configs = await self._config_svc.list_configs(
            school_id, academic_year_id,
            grading_mode=grading_mode,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        return configs

    # ------------------------------------------------------------------
    # Write: apply a preset
    # ------------------------------------------------------------------

    async def apply_config_preset(
        self,
        school_id: int,
        academic_year_id: int,
        preset_code: str,
        *,
        grading_scale_id: int | None = None,
    ) -> list[ClassAssessmentConfigResponse]:
        """
        Apply a grade-group configuration preset.

        Validates no overlapping grade ranges exist and creates all groups.
        """
        preset = CLASS_GROUP_CONFIG_PRESETS.get(preset_code)
        if preset is None:
            raise InvalidDataError(
                f"Unknown config preset code '{preset_code}'. "
                f"Available: {list(CLASS_GROUP_CONFIG_PRESETS.keys())}",
            )

        # Validate grading scale ownership if provided
        if grading_scale_id is not None:
            await self._grading_scale_svc.get_scale(school_id, grading_scale_id)

        # Check for overlapping grade ranges
        for group in preset["groups"]:
            existing = await self._config_svc.list_configs_by_grade_range(
                school_id, academic_year_id,
                group["grade_level_min"],
                group["grade_level_max"],
            )
            if existing:
                raise InvalidDataError(
                    f"Grade range [{group['grade_level_min']}, "
                    f"{group['grade_level_max']}] overlaps with existing "
                    f"config(s) for this school and academic year.",
                )

        # Create all config rows
        results: list[ClassAssessmentConfigResponse] = []
        for group in preset["groups"]:
            config_data = {
                "academic_year_id": academic_year_id,
                "grade_level_min": group["grade_level_min"],
                "grade_level_max": group["grade_level_max"],
                "group_label": group["group_label"],
                "grading_mode": group["grading_mode"],
                "aggregation_strategy": group["aggregation_strategy"],
                "show_marks_to_parent": group["show_marks_to_parent"],
                "show_rank": group["show_rank"],
                "show_grade_point": group["show_grade_point"],
                "show_percentile": group["show_percentile"],
                "include_co_scholastic": group["include_co_scholastic"],
                "allow_manual_override": group["allow_manual_override"],
                "independent_exams": group["independent_exams"],
                "priority": group.get("priority", 0),
                "grading_scale_id": grading_scale_id,
            }
            obj = await self._config_svc.create_config(school_id, config_data)
            results.append(ClassAssessmentConfigResponse.model_validate(obj))

        await self.session.flush()
        logger.info(
            "Applied config preset=%s school_id=%s year_id=%s groups=%d",
            preset_code, school_id, academic_year_id, len(results),
        )
        return results

    # ------------------------------------------------------------------
    # Write: create single config
    # ------------------------------------------------------------------

    async def create_config(
        self,
        school_id: int,
        data: ClassAssessmentConfigCreate,
    ) -> ClassAssessmentConfigResponse:
        """Create a single assessment config with overlap validation."""
        # Validate grading scale
        if data.grading_scale_id is not None:
            await self._grading_scale_svc.get_scale(school_id, data.grading_scale_id)

        # Check for overlapping ranges at the same scope
        existing = await self._config_svc.list_configs_by_grade_range(
            school_id, data.academic_year_id,
            data.grade_level_min, data.grade_level_max,
        )
        # Filter to same scope level
        for cfg in existing:
            if (
                cfg.class_id == data.class_id
                and cfg.subject_id == data.subject_id
                and cfg.exam_type_id == data.exam_type_id
            ):
                raise InvalidDataError(
                    f"Grade range [{data.grade_level_min}, {data.grade_level_max}] "
                    f"overlaps with existing config id={cfg.id}.",
                )

        config_dict = data.model_dump(exclude_unset=False)
        obj = await self._config_svc.create_config(school_id, config_dict)
        await self.session.flush()
        logger.info(
            "Created assessment config id=%s school_id=%s grades=[%s,%s]",
            obj.id, school_id, obj.grade_level_min, obj.grade_level_max,
        )
        return ClassAssessmentConfigResponse.model_validate(obj)

    # ------------------------------------------------------------------
    # Write: update / delete
    # ------------------------------------------------------------------

    async def update_config(
        self,
        config_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> ClassAssessmentConfigResponse:
        """Update an existing config."""
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            cfg = await self._config_svc.get_config(config_id, school_id)
            if cfg is None:
                raise ResourceNotFoundError(
                    resource_type="ClassAssessmentConfig",
                    resource_id=str(config_id),
                )
            return ClassAssessmentConfigResponse.model_validate(cfg)

        obj = await self._config_svc.update_config(config_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ClassAssessmentConfig",
                resource_id=str(config_id),
            )
        await self.session.flush()
        # Invalidate cache
        self._grade_cache.clear()
        logger.info("Updated assessment config id=%s school_id=%s", config_id, school_id)
        return ClassAssessmentConfigResponse.model_validate(obj)

    async def delete_config(
        self,
        config_id: int,
        school_id: int,
    ) -> None:
        """Hard-delete a config."""
        deleted = await self._config_svc.delete_config(config_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ClassAssessmentConfig",
                resource_id=str(config_id),
            )
        await self.session.flush()
        self._grade_cache.clear()
        logger.info("Deleted assessment config id=%s school_id=%s", config_id, school_id)
