"""
ExamSubjectScopeService — Domain Service

Manages the auto-population of expected subjects for marks entry when
an exam is created.  Converts "Admin created FA1 for Grades 6-8" into
"these 47 specific subject+class combinations need marks entered."

Classification:
  - ``auto_populate_scope_for_exam``: Write, NO commit (called within ExamService)
  - ``deactivate_scope_entry``: Write, flush only
  - All other methods: Read-only, no commit
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.modules.academic.entity_services import (
    ClassSubjectEntityService,
    ExamEntityService,
    ExamSubjectScopeEntityService,
)
from app.modules.academic.schemas import (
    ExamSubjectScopeResponse,
    ExamSubjectScopeWithNames,
    ExamScopeClassResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class ExamSubjectScopeService:
    """Manages exam subject scope — auto-population and teacher views."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._scope_svc = ExamSubjectScopeEntityService(session)
        self._class_subject_svc = ClassSubjectEntityService(session)
        self._exam_svc = ExamEntityService(session)

    # ------------------------------------------------------------------
    # Write (NO COMMIT): auto-populate scope rows for an exam
    # ------------------------------------------------------------------

    async def auto_populate_scope_for_exam(
        self,
        school_id: int,
        exam_id: int,
        class_ids: list[int],
        academic_year_id: int,
    ) -> int:
        """
        Auto-populate ExamSubjectScope rows from ClassSubject assignments.

        Called by ExamService.create_exam() — does NOT commit.
        The caller owns the commit.

        Returns the number of scope rows created.
        """
        if not class_ids:
            return 0

        class_subjects = await self._class_subject_svc.list_by_classes(
            class_ids, school_id,
        )
        existing = await self._scope_svc.list_scopes_for_exam_classes(
            school_id, exam_id, class_ids,
        )
        existing_keys: set[tuple[int, int]] = {
            (s.class_id, s.subject_id) for s in existing
        }

        to_create: list[dict[str, Any]] = []
        for cs in class_subjects:
            key = (cs.class_id, cs.subject_id)
            if key in existing_keys:
                continue
            to_create.append(
                {
                    "exam_id": exam_id,
                    "class_id": cs.class_id,
                    "subject_id": cs.subject_id,
                    "academic_year_id": academic_year_id,
                }
            )

        created_count = 0
        if to_create:
            created = await self._scope_svc.bulk_create_scopes(
                school_id, to_create,
            )
            created_count = len(created)

        logger.info(
            "Auto-populated %d scope entries for exam_id=%s school_id=%s classes=%s",
            created_count, exam_id, school_id, class_ids,
        )
        return created_count

    # ------------------------------------------------------------------
    # Read: list scope for an exam + class (admin view)
    # ------------------------------------------------------------------

    async def list_scope_for_exam_class(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
    ) -> list[ExamSubjectScopeResponse]:
        """List all scope entries for an exam + class."""
        # Validate exam
        await self._exam_svc.get_exam(exam_id, school_id)

        return await self._scope_svc.get_subjects_for_exam_class(
            school_id, exam_id, class_id,
        )

    # ------------------------------------------------------------------
    # Read: get entry sheet for a teacher
    # ------------------------------------------------------------------

    async def get_entry_sheet_for_teacher(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        teacher_id: int,
    ) -> list[ExamSubjectScopeWithNames]:
        """
        Get the marks entry sheet filtered for a specific teacher.

        Only includes subjects where teacher is primary_teacher_id.
        """
        # Validate exam
        await self._exam_svc.get_exam(exam_id, school_id)

        # Get all scope entries for this exam+class
        all_scopes = await self._scope_svc.get_subjects_for_exam_class(
            school_id, exam_id, class_id,
        )

        # Filter to teacher's subjects
        teacher_subjects = await self._class_subject_svc.list_by_teacher(
            teacher_id, school_id,
        )
        teacher_subject_map: dict[tuple[int, int], Any] = {
            (ts.class_id, ts.subject_id): ts
            for ts in teacher_subjects
        }

        result: list[ExamSubjectScopeWithNames] = []
        for scope in all_scopes:
            if not scope.is_active:
                continue
            key = (scope.class_id, scope.subject_id)
            if key in teacher_subject_map:
                result.append(ExamSubjectScopeWithNames.model_validate(scope))

        return result

    # ------------------------------------------------------------------
    # Validation helper: check if subject is in scope
    # ------------------------------------------------------------------

    async def validate_subject_in_scope(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        subject_id: int,
    ) -> None:
        """
        Validate that a subject is expected for marks entry.

        Raises InvalidDataError if not in scope or inactive.
        """
        entry = await self._scope_svc.get_specific_scope(
            school_id=school_id,
            exam_id=exam_id,
            class_id=class_id,
            subject_id=subject_id,
        )
        if entry is None or not entry.is_active:
            raise InvalidDataError(
                "This subject is not expected for marks entry "
                "in this exam for this class.",
            )

    # ------------------------------------------------------------------
    # Write: deactivate a scope entry
    # ------------------------------------------------------------------

    async def deactivate_scope_entry(
        self,
        scope_id: int,
        school_id: int,
    ) -> ExamSubjectScopeResponse:
        """Deactivate a scope entry (admin only)."""
        obj = await self._scope_svc.update_scope(
            scope_id, school_id, {"is_active": False},
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ExamSubjectScope",
                resource_id=str(scope_id),
            )
        await self.session.flush()
        logger.info(
            "Deactivated scope entry id=%s school_id=%s", scope_id, school_id,
        )
        return ExamSubjectScopeResponse.model_validate(obj)
