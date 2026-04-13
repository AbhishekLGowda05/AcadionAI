"""
FoundationalSkillEntryService — Domain Service

Handles skill-based assessment for pre-primary students (Nursery, LKG, UKG).
This is a completely separate data path from the marks system.

Classification: **Domain service** — flush on upsert; entry layer commits.
Read methods do NOT commit.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Any

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.academic.domain_services.class_assessment_config_service import (
    ClassAssessmentConfigService,
)
from app.modules.academic.entity_services import (
    ExamEntityService,
    FoundationalSkillEntryEntityService,
)
from app.modules.academic.schemas import (
    FoundationalSkillBulkCreate,
    FoundationalSkillEntryResponse,
    SkillDomainGroup,
    StudentSkillReport,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class FoundationalSkillEntryService:
    """Manages pre-primary skill-based assessments."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._entry_svc = FoundationalSkillEntryEntityService(session)
        self._exam_svc = ExamEntityService(session)
        self._config_service = ClassAssessmentConfigService(session)

    # ------------------------------------------------------------------
    # Write: bulk upsert skill entries
    # ------------------------------------------------------------------

    async def bulk_upsert_entries(
        self,
        school_id: int,
        data: FoundationalSkillBulkCreate,
        *,
        grade_level: int | None = None,
        academic_year_id: int | None = None,
    ) -> list[FoundationalSkillEntryResponse]:
        """
        Bulk upsert skill entries for a student + exam.

        Validates:
          - Student's grade group has assessment_mode=RUBRIC
          - Exam belongs to school
          - Performs upsert (update if exists, create if not)

        Flushes once at the end.
        """
        # Validate assessment mode if grade_level is provided
        if grade_level is not None and academic_year_id is not None:
            config = await self._config_service.get_config_for_grade(
                school_id, academic_year_id or data.academic_year_id, grade_level,
            )
            if config.grading_mode != "RUBRIC":
                raise InvalidDataError(
                    f"Skill entries are only valid for RUBRIC assessment mode. "
                    f"This grade group uses '{config.grading_mode}'.",
                )

        # Validate exam if provided
        if data.exam_id is not None:
            await self._exam_svc.get_exam(data.exam_id, school_id)

        student_ids = sorted({e.student_id for e in data.entries})
        existing_rows = await self._entry_svc.list_by_students_exam(
            school_id, student_ids, data.exam_id,
        )
        existing_map: dict[tuple[int, str, str], Any] = {
            (r.student_id, r.skill_domain, r.skill_name): r
            for r in existing_rows
        }

        to_create: list[dict[str, Any]] = []
        to_update: list[dict[str, Any]] = []
        for entry in data.entries:
            key = (entry.student_id, entry.skill_domain, entry.skill_name)
            row = existing_map.get(key)
            if row is None:
                to_create.append(
                    {
                        "student_id": entry.student_id,
                        "academic_year_id": data.academic_year_id,
                        "exam_id": data.exam_id,
                        "class_id": data.class_id,
                        "skill_domain": entry.skill_domain,
                        "skill_name": entry.skill_name,
                        "rating": entry.rating,
                        "teacher_remarks": entry.teacher_remarks,
                    }
                )
            else:
                upd: dict[str, Any] = {"id": row.id, "rating": entry.rating}
                if entry.teacher_remarks is not None:
                    upd["teacher_remarks"] = entry.teacher_remarks
                to_update.append(upd)

        created = []
        updated = []
        if to_create:
            created = await self._entry_svc.bulk_create(school_id, to_create)
        if to_update:
            updated = await self._entry_svc.bulk_update(school_id, to_update)

        results = [
            FoundationalSkillEntryResponse.model_validate(x)
            for x in [*created, *updated]
        ]

        await self.session.flush()
        logger.info(
            "Bulk upserted %d skill entries school_id=%s exam_id=%s",
            len(results), school_id, data.exam_id,
        )
        return results

    # ------------------------------------------------------------------
    # Read: get assessment card data (grouped by domain)
    # ------------------------------------------------------------------

    async def get_assessment_card_data(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> StudentSkillReport:
        """
        Fetch skill entries grouped by domain for a student + exam.

        Returns the structured data shape the report card renderer expects.
        Read-only — no commit.
        """
        entries = await self._entry_svc.list_by_students_exam(
            school_id, [student_id], exam_id,
        )

        # Group by skill_domain in memory
        domain_groups: dict[str, list[FoundationalSkillEntryResponse]] = defaultdict(list)
        for entry in entries:
            resp = FoundationalSkillEntryResponse.model_validate(entry)
            domain_groups[resp.skill_domain].append(resp)

        domains = sorted(
            (
                SkillDomainGroup(
                    skill_domain=domain_name,
                    skills=skills,
                )
                for domain_name, skills in domain_groups.items()
            ),
            key=lambda g: g.skill_domain or "",
        )

        return StudentSkillReport(
            student_id=student_id,
            exam_id=exam_id,
            domains=domains,
        )

    # ------------------------------------------------------------------
    # Read: list entries by student across a full year
    # ------------------------------------------------------------------

    async def list_by_student_year(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[FoundationalSkillEntryResponse]:
        """All skill entries for a student across all exams in an academic year."""
        entries = await self._entry_svc.list_by_student_year(
            school_id, student_id, academic_year_id,
        )
        return [
            FoundationalSkillEntryResponse.model_validate(e)
            for e in entries
        ]
