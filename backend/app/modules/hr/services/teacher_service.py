"""
Teacher Service — Business Logic for Teacher, EmploymentStatus & TeacherSubject

Handles:
- Teacher CRUD with activation/deactivation lifecycle
- Employment status management (admin-only)
- Teacher-subject assignment with primary-subject logic

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING, Any

from app.core.exceptions import (
    DuplicateResourceError,
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.hr.repositories import TeacherRepository
from app.modules.hr.schemas import (
    EmploymentStatusCreate,
    EmploymentStatusResponse,
    EmploymentStatusUpdate,
    TeacherCreate,
    TeacherListResponse,
    TeacherResponse,
    TeacherSubjectCreate,
    TeacherSubjectResponse,
    TeacherSubjectUpdate,
    TeacherSummary,
    TeacherUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class TeacherService:
    """
    Service layer for Teacher, EmploymentStatus, and TeacherSubject entities.

    Responsibilities:
    - Enforces business rules (duplicate check, primary subject logic)
    - Converts ORM instances to Pydantic response schemas
    - Owns transaction boundaries (commit / rollback)
    - Role-based permission enforcement for admin-only operations
    """

    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TeacherRepository(session)

    # ==================================================================
    # Teacher — Read
    # ==================================================================

    async def list_teachers(
        self,
        current_user: dict[str, Any],
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> TeacherListResponse:
        """List all active, non-deleted teachers for the school."""
        school_id: int = current_user["school_id"]

        total = await self.repo.count(
            school_id=school_id,
            filters={"is_active": True},
        )
        teachers = await self.repo.list_active(
            school_id, limit=limit, offset=offset,
        )
        items = [TeacherSummary.model_validate(t) for t in teachers]

        return TeacherListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def get_teacher(
        self,
        teacher_id: int,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Get full teacher detail with subjects."""
        school_id: int = current_user["school_id"]

        teacher = await self.repo.get_with_subjects(school_id, teacher_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )
        return TeacherResponse.model_validate(teacher)

    async def list_teacher_subjects(
        self,
        teacher_id: int,
        current_user: dict[str, Any],
    ) -> list[TeacherSubjectResponse]:
        """List all subject assignments for a teacher.

        Verifies teacher belongs to school first.
        Raises ResourceNotFoundError if teacher not found.
        """
        school_id: int = current_user["school_id"]
        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )
        subjects = await self.repo.get_subjects(school_id, teacher_id)
        return [TeacherSubjectResponse.model_validate(s) for s in subjects]

    async def get_teacher_by_user_id(
        self,
        user_id: uuid.UUID,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Get teacher by their auth user_id."""
        school_id: int = current_user["school_id"]

        teacher = await self.repo.get_by_user_id(school_id, user_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(user_id),
            )
        return TeacherResponse.model_validate(teacher)

    # ==================================================================
    # Teacher — Write
    # ==================================================================

    async def create_teacher(
        self,
        data: TeacherCreate,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Create a teacher profile.

        Checks for duplicate user_id within the school before creating.
        """
        school_id: int = current_user["school_id"]

        # Duplicate check
        exists = await self.repo.exists_by(
            school_id=school_id, user_id=data.user_id,
        )
        if exists:
            raise DuplicateResourceError(
                resource_type="Teacher",
                conflicting_field="user_id",
            )

        data_dict = data.model_dump(exclude_unset=True)
        data_dict["school_id"] = school_id

        teacher = await self.repo.create(
            data_dict,
            resource_type="Teacher",
            conflicting_field="user_id",
        )
        await self.session.commit()

        # Re-fetch with subjects for full response
        teacher = await self.repo.get_with_subjects(school_id, teacher.teacher_id)

        logger.info(
            "HR::TeacherService::create_teacher school_id=%d user_id=%s",
            school_id, str(current_user["user_id"]),
        )
        return TeacherResponse.model_validate(teacher)

    async def update_teacher(
        self,
        teacher_id: int,
        data: TeacherUpdate,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Update teacher fields. Partial update — only fields explicitly set."""
        school_id: int = current_user["school_id"]

        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )

        updates = data.model_dump(exclude_unset=True)
        if not updates:
            return TeacherResponse.model_validate(teacher)

        await self.repo.update(teacher_id, updates, school_id=school_id)
        await self.session.commit()

        teacher = await self.repo.get_with_subjects(school_id, teacher_id)

        logger.info(
            "HR::TeacherService::update_teacher school_id=%d user_id=%s teacher_id=%d",
            school_id, str(current_user["user_id"]), teacher_id,
        )
        return TeacherResponse.model_validate(teacher)

    async def deactivate_teacher(
        self,
        teacher_id: int,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Deactivate a teacher (is_active=False). Admin/super_admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )
        if not teacher.is_active:
            raise InvalidDataError(
                message="Teacher is already inactive",
            )

        teacher = await self.repo.deactivate(school_id, teacher_id)
        await self.session.commit()

        logger.info(
            "HR::TeacherService::deactivate_teacher school_id=%d user_id=%s teacher_id=%d",
            school_id, str(current_user["user_id"]), teacher_id,
        )
        return TeacherResponse.model_validate(teacher)

    async def reactivate_teacher(
        self,
        teacher_id: int,
        current_user: dict[str, Any],
    ) -> TeacherResponse:
        """Reactivate a teacher. Admin/super_admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )
        if teacher.is_active:
            raise InvalidDataError(
                message="Teacher is already active",
            )

        teacher = await self.repo.reactivate(school_id, teacher_id)
        await self.session.commit()

        logger.info(
            "HR::TeacherService::reactivate_teacher school_id=%d user_id=%s teacher_id=%d",
            school_id, str(current_user["user_id"]), teacher_id,
        )
        return TeacherResponse.model_validate(teacher)

    async def delete_teacher(
        self,
        teacher_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Soft-delete a teacher. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )

        await self.repo.delete(teacher_id, school_id=school_id)
        await self.session.commit()

        logger.info(
            "HR::TeacherService::delete_teacher school_id=%d user_id=%s teacher_id=%d",
            school_id, str(current_user["user_id"]), teacher_id,
        )

    # ==================================================================
    # Employment Status
    # ==================================================================

    async def list_employment_statuses(
        self,
        current_user: dict[str, Any],
    ) -> list[EmploymentStatusResponse]:
        """Return all employment statuses for the school."""
        school_id: int = current_user["school_id"]
        statuses = await self.repo.list_statuses(school_id)
        return [EmploymentStatusResponse.model_validate(s) for s in statuses]

    async def create_employment_status(
        self,
        data: EmploymentStatusCreate,
        current_user: dict[str, Any],
    ) -> EmploymentStatusResponse:
        """Create an employment status. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        status = await self.repo.create_status(
            school_id=school_id,
            status_name=data.status_name,
            description=data.description,
            is_active=data.is_active,
        )
        await self.session.commit()

        logger.info(
            "HR::TeacherService::create_employment_status school_id=%d user_id=%s",
            school_id, str(current_user["user_id"]),
        )
        return EmploymentStatusResponse.model_validate(status)

    async def update_employment_status(
        self,
        status_id: int,
        data: EmploymentStatusUpdate,
        current_user: dict[str, Any],
    ) -> EmploymentStatusResponse:
        """Update an employment status. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        status = await self.repo.update_status(school_id, status_id, updates)
        if status is None:
            raise ResourceNotFoundError(
                resource_type="EmploymentStatus",
                resource_id=str(status_id),
            )

        await self.session.commit()

        logger.info(
            "HR::TeacherService::update_employment_status school_id=%d user_id=%s status_id=%d",
            school_id, str(current_user["user_id"]), status_id,
        )
        return EmploymentStatusResponse.model_validate(status)

    # ==================================================================
    # Teacher Subject
    # ==================================================================

    async def assign_subject(
        self,
        teacher_id: int,
        data: TeacherSubjectCreate,
        current_user: dict[str, Any],
    ) -> TeacherSubjectResponse:
        """Assign a subject to a teacher.

        Checks for duplicate subject assignment before creating.
        """
        school_id: int = current_user["school_id"]

        # Verify teacher exists
        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )

        # Check for duplicate subject_id
        existing_subjects = await self.repo.get_subjects(school_id, teacher_id)
        for sub in existing_subjects:
            if sub.subject_id == data.subject_id:
                raise DuplicateResourceError(
                    resource_type="TeacherSubject",
                    conflicting_field="subject_id",
                )

        result = await self.repo.assign_subject(
            school_id=school_id,
            teacher_id=teacher_id,
            subject_id=data.subject_id,
            is_primary=data.is_primary,
            proficiency_level=data.proficiency_level,
            years_teaching_subject=data.years_teaching_subject,
            certification_number=data.certification_number,
        )
        await self.session.commit()

        logger.info(
            "HR::TeacherService::assign_subject school_id=%d user_id=%s teacher_id=%d subject_id=%d",
            school_id, str(current_user["user_id"]), teacher_id, data.subject_id,
        )
        return TeacherSubjectResponse.model_validate(result)

    async def update_subject_assignment(
        self,
        teacher_id: int,
        assignment_id: int,
        data: TeacherSubjectUpdate,
        current_user: dict[str, Any],
    ) -> TeacherSubjectResponse:
        """Update a teacher's subject assignment."""
        school_id: int = current_user["school_id"]

        updates = data.model_dump(exclude_unset=True)
        result = await self.repo.update_subject(school_id, assignment_id, updates)
        if result is None:
            raise ResourceNotFoundError(
                resource_type="TeacherSubject",
                resource_id=str(assignment_id),
            )

        await self.session.commit()

        logger.info(
            "HR::TeacherService::update_subject_assignment school_id=%d user_id=%s assignment_id=%d",
            school_id, str(current_user["user_id"]), assignment_id,
        )
        return TeacherSubjectResponse.model_validate(result)

    async def remove_subject_assignment(
        self,
        teacher_id: int,
        assignment_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Remove a subject assignment.

        Cannot remove the primary subject if it's the only assignment.
        """
        school_id: int = current_user["school_id"]

        # Fetch all subjects to check constraints
        subjects = await self.repo.get_subjects(school_id, teacher_id)
        target = None
        for sub in subjects:
            if sub.id == assignment_id:
                target = sub
                break

        if target is None:
            raise ResourceNotFoundError(
                resource_type="TeacherSubject",
                resource_id=str(assignment_id),
            )

        if target.is_primary and len(subjects) == 1:
            raise InvalidDataError(
                message="Cannot remove the only subject assignment. Assign another subject first.",
            )

        await self.repo.remove_subject(school_id, teacher_id, assignment_id)
        await self.session.commit()

        logger.info(
            "HR::TeacherService::remove_subject_assignment school_id=%d user_id=%s assignment_id=%d",
            school_id, str(current_user["user_id"]), assignment_id,
        )

    # ==================================================================
    # Teacher Filtered List (with nested subjects)
    # ==================================================================

    async def list_teachers_filtered(
        self,
        school_id: int,
        subject_id: int | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """List teachers with nested subjects, optionally filtered."""
        return await self.repo.list_teachers_filtered(
            school_id=school_id,
            subject_id=subject_id,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )

    # ==================================================================
    # Teacher Timetable (cross-module — raw SQL only)
    # ==================================================================

    async def get_teacher_timetable(
        self,
        teacher_id: int,
        current_user: dict,
        academic_year_id: int,
    ) -> dict:
        """Return a teacher's weekly timetable schedule."""
        school_id = current_user["school_id"]
        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )

        slots = await self.repo.get_teacher_timetable(
            teacher_id=teacher_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )
        return {
            "teacher_id": teacher_id,
            "academic_year_id": academic_year_id,
            "schedule": slots,
        }

    # ==================================================================
    # Teacher Classes (cross-module — raw SQL only)
    # ==================================================================

    async def get_teacher_classes(
        self,
        teacher_id: int,
        current_user: dict,
        academic_year_id: int,
    ) -> list[dict]:
        """Return distinct classes a teacher is scheduled to teach."""
        school_id = current_user["school_id"]
        teacher = await self.repo.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise ResourceNotFoundError(
                resource_type="Teacher",
                resource_id=str(teacher_id),
            )

        return await self.repo.get_teacher_classes(
            teacher_id=teacher_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )
