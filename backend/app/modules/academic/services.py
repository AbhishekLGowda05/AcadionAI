"""
Academic module services.

Business logic layer for academic structure management.  Services:

1. Receive validated data from the API layer.
2. Apply business rules and cross-entity validation.
3. Delegate persistence to repositories.
4. Own the commit / rollback transaction boundary.

Each service method either succeeds (commits) or fails (rolls back).
Domain exceptions (``ResourceNotFoundError``, ``DuplicateResourceError``,
``InvalidDataError``) propagate to the API layer where they are handled
by the global exception handlers.

Design principles:
- Services NEVER access ``request`` or ``Response`` objects.
- ``school_id`` is always passed explicitly (extracted from JWT by the route).
- Repositories are injected via constructor for testability.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
    DuplicateResourceError,
    InsufficientPermissionsError,
)
from app.core.logging import get_logger
from app.modules.academic.authorization import assert_student_self_or_staff
from app.modules.academic.repositories import (
    ClassPeriodRepository,
    ClassRepository,
    ClassSubjectRepository,
    StreamRepository,
    StreamSubjectRepository,
    SubjectRepository,
    CurriculumStructureRepository,
    TeachingPlanTemplateRepository,
    TeachingPlanRepository,
    SyllabusCoverageRepository,
    ExamTypeRepository,
    ExamRepository,
    ExamClassMappingRepository,
    MarkRepository,
    GradingScaleRepository,
    GradeDefinitionRepository,
    QuestionBankRepository,
    ObjectiveExamRepository,
    ObjectiveExamQuestionRepository,
    StudentObjectiveAnswerRepository,
    ObjectiveExamResultRepository,
    BaselineAssessmentRepository,
    BaselineAssessmentScoreRepository,
    CoScholasticAreaRepository,
    CoScholasticGradeRepository,
    ReportCardTemplateRepository,
    StudentReportCardRepository,
    ExamSubjectScopeRepository,
)

from app.modules.academic.models.objective_exams import QuestionBank
from app.modules.academic.schemas import (
    BaselineAssessmentResponse,
    BaselineAssessmentScoreResponse,
    ClassPeriodResponse,
    ClassResponse,
    ClassSubjectResponse,
    CoScholasticAreaResponse,
    CoScholasticGradeBulkCreate,
    CoScholasticGradeResponse,
    CurriculumStructureResponse,
    ExamClassMappingResponse,
    ExamResponse,
    ExamTypeResponse,
    GradeDefinitionResponse,
    GradingScaleResponse,
    MarkResponse,
    ObjectiveExamQuestionResponse,
    ObjectiveExamResponse,
    ObjectiveExamResultResponse,
    QuestionBankResponse,
    ReportCardTemplateResponse,
    StreamResponse,
    StreamSubjectResponse,
    StudentObjectiveAnswerResponse,
    StudentReportCardResponse,
    SubjectClassResponse,
    SubjectResponse,
    SyllabusCoverageResponse,
    TeachingPlanResponse,
    TeachingPlanTemplateResponse,
)
from datetime import datetime

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ======================================================================
# 1. StreamService
# ======================================================================


class StreamService:
    """Business logic for academic stream management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StreamRepository(session)

    async def get_stream(
        self, stream_id: int, school_id: int,
    ) -> StreamResponse:
        """
        Get a stream by ID.

        Raises:
            ResourceNotFoundError: If the stream does not exist.
        """
        stream = await self.repo.get_stream(stream_id, school_id)
        if stream is None:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(stream_id),
            )
        return StreamResponse.model_validate(stream)

    async def list_streams(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list[StreamResponse]:
        """List streams for a school."""
        rows = await self.repo.list_streams(
            school_id=school_id,
            limit=limit,
            offset=offset,
            is_active=is_active,
        )
        return [StreamResponse.model_validate(r) for r in rows]

    async def create_stream(
        self, school_id: int, data: dict[str, Any],
    ) -> StreamResponse:
        """
        Create a new stream.

        Business rules:
        - If ``code`` is provided, it must be unique within the school.

        Raises:
            DuplicateResourceError: If the code already exists.
        """
        stream = await self.repo.create_stream(school_id, data)
        await self.session.flush()
        logger.info(
            "Created stream id=%s school_id=%s code=%s",
            stream.id, school_id, stream.code,
        )
        return StreamResponse.model_validate(stream)

    async def update_stream(
        self, stream_id: int, school_id: int, updates: dict[str, Any],
    ) -> StreamResponse:
        """
        Update an existing stream.

        Raises:
            ResourceNotFoundError: If the stream does not exist.
        """
        # Filter out None values — only update fields that were explicitly set
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_stream(stream_id, school_id)

        stream = await self.repo.update_stream(stream_id, school_id, filtered)
        if stream is None:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(stream_id),
            )
        await self.session.flush()
        logger.info("Updated stream id=%s school_id=%s", stream_id, school_id)
        return StreamResponse.model_validate(stream)

    async def delete_stream(
        self, stream_id: int, school_id: int,
    ) -> None:
        """
        Delete a stream.

        Raises:
            ResourceNotFoundError: If the stream does not exist.
        """
        deleted = await self.repo.delete_stream(stream_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(stream_id),
            )
        await self.session.flush()
        logger.info("Deleted stream id=%s school_id=%s", stream_id, school_id)


# ======================================================================
# 2. SubjectService
# ======================================================================


class SubjectService:
    """Business logic for subject management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = SubjectRepository(session)

    async def get_subject(
        self, subject_id: int, school_id: int,
    ) -> SubjectResponse:
        """
        Get a subject by ID.

        Raises:
            ResourceNotFoundError: If the subject does not exist.
        """
        subject = await self.repo.get_subject(subject_id, school_id)
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(subject_id),
            )
        return SubjectResponse.model_validate(subject)

    async def list_subjects(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
        is_compulsory: bool | None = None,
        category: str | None = None,
    ) -> list[SubjectResponse]:
        """List subjects for a school with optional filters."""
        rows = await self.repo.list_subjects(
            school_id=school_id,
            limit=limit,
            offset=offset,
            is_active=is_active,
            is_compulsory=is_compulsory,
            category=category,
        )
        return [SubjectResponse.model_validate(r) for r in rows]

    async def create_subject(
        self, school_id: int, data: dict[str, Any],
    ) -> SubjectResponse:
        """
        Create a new subject.

        Business rules:
        - If ``short_code`` is provided, it must be unique within the school.

        Raises:
            DuplicateResourceError: If the short code already exists.
        """
        subject = await self.repo.create_subject(school_id, data)
        await self.session.flush()
        logger.info(
            "Created subject id=%s school_id=%s code=%s",
            subject.subject_id, school_id, subject.short_code,
        )
        return SubjectResponse.model_validate(subject)

    async def update_subject(
        self, subject_id: int, school_id: int, updates: dict[str, Any],
    ) -> SubjectResponse:
        """
        Update an existing subject.

        Raises:
            ResourceNotFoundError: If the subject does not exist.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_subject(subject_id, school_id)

        subject = await self.repo.update_subject(subject_id, school_id, filtered)
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(subject_id),
            )
        await self.session.flush()
        logger.info("Updated subject id=%s school_id=%s", subject_id, school_id)
        return SubjectResponse.model_validate(subject)

    async def delete_subject(
        self, subject_id: int, school_id: int,
    ) -> None:
        """
        Delete a subject.

        Raises:
            ResourceNotFoundError: If the subject does not exist.
        """
        deleted = await self.repo.delete_subject(subject_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(subject_id),
            )
        await self.session.flush()
        logger.info("Deleted subject id=%s school_id=%s", subject_id, school_id)

    async def list_classes_for_subject(
        self, subject_id: int, school_id: int,
    ) -> list[SubjectClassResponse]:
        """Return all class-subject mappings for this subject."""
        if not await self.repo.exists_subject(subject_id, school_id):
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(subject_id),
            )
        rows = await self.repo.list_class_subjects_for_subject(subject_id, school_id)
        return [SubjectClassResponse.model_validate(r) for r in rows]

    async def bulk_create_subjects(
        self, school_id: int, subjects_data: list[dict],
    ) -> list[SubjectResponse]:
        """Create multiple subjects in one go."""
        result = await self.repo.bulk_create_subjects(school_id, subjects_data)
        await self.session.flush()
        logger.info(
            "Bulk-created %d subjects for school_id=%s",
            len(result), school_id,
        )
        return [SubjectResponse.model_validate(r) for r in result]


# ======================================================================
# 3. StreamSubjectService
# ======================================================================


class StreamSubjectService:
    """Business logic for stream ↔ subject mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StreamSubjectRepository(session)
        self.stream_repo = StreamRepository(session)
        self.subject_repo = SubjectRepository(session)

    async def list_by_stream(
        self, stream_id: int, school_id: int,
    ) -> list[StreamSubjectResponse]:
        """
        List all subjects linked to a stream.

        Validates that the stream belongs to the school.

        Raises:
            ResourceNotFoundError: If the stream does not exist.
        """
        stream = await self.stream_repo.get_stream(stream_id, school_id)
        if stream is None:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(stream_id),
            )
        rows = await self.repo.list_by_stream(stream_id, school_id)
        return [StreamSubjectResponse.model_validate(r) for r in rows]

    async def create_mapping(
        self, school_id: int, data: dict[str, Any],
    ) -> StreamSubjectResponse:
        """
        Link a subject to a stream.

        Business rules:
        - Both the stream and subject must belong to the same school.

        Raises:
            ResourceNotFoundError: If stream or subject not found.
            DuplicateResourceError: If the mapping already exists.
        """
        # Validate stream belongs to school
        stream = await self.stream_repo.get_stream(data["stream_id"], school_id)
        if stream is None:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(data["stream_id"]),
            )

        # Validate subject belongs to school
        subject = await self.subject_repo.get_subject(data["subject_id"], school_id)
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(data["subject_id"]),
            )

        mapping = await self.repo.create_mapping(data)
        await self.session.flush()
        logger.info(
            "Created stream-subject mapping stream_id=%s subject_id=%s",
            data["stream_id"], data["subject_id"],
        )
        return StreamSubjectResponse.model_validate(mapping)

    async def delete_mapping(
        self, stream_id: int, subject_id: int, school_id: int,
    ) -> None:
        """
        Remove a stream-subject link.

        Validates that the stream belongs to the school before deleting.

        Raises:
            ResourceNotFoundError: If the stream or mapping does not exist.
        """
        # Validate stream belongs to school
        stream = await self.stream_repo.get_stream(stream_id, school_id)
        if stream is None:
            raise ResourceNotFoundError(
                resource_type="Stream",
                resource_id=str(stream_id),
            )

        deleted = await self.repo.delete_mapping(stream_id, subject_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="StreamSubject",
                resource_id=f"{stream_id},{subject_id}",
            )
        await self.session.flush()
        logger.info(
            "Deleted stream-subject mapping stream_id=%s subject_id=%s",
            stream_id, subject_id,
        )


# ======================================================================
# 4. ClassService
# ======================================================================


class ClassService:
    """Business logic for class management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ClassRepository(session)
        self.stream_repo = StreamRepository(session)

    async def get_class(
        self, class_id: int, school_id: int,
    ) -> ClassResponse:
        """
        Get a class by ID.

        Raises:
            ResourceNotFoundError: If the class does not exist.
        """
        cls = await self.repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        return ClassResponse.model_validate(cls)

    async def list_classes(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        stream_id: int | None = None,
        is_active: bool | None = None,
    ) -> list[ClassResponse]:
        """List classes for a school with optional filters."""
        rows = await self.repo.list_classes(
            school_id=school_id,
            limit=limit,
            offset=offset,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            stream_id=stream_id,
            is_active=is_active,
        )
        return [ClassResponse.model_validate(r) for r in rows]

    async def create_class(
        self, school_id: int, data: dict[str, Any],
    ) -> ClassResponse:
        """
        Create a new class.

        Business rules:
        - If ``stream_id`` is provided, it must belong to the same school.
        - The (school, year, grade, section) combination must be unique.

        Raises:
            ResourceNotFoundError: If the stream does not exist.
            DuplicateResourceError: If the combination already exists.
            InvalidDataError: If stream is provided for non-senior grades.
        """
        # Validate stream if provided
        if data.get("stream_id") is not None:
            stream = await self.stream_repo.get_stream(
                data["stream_id"], school_id,
            )
            if stream is None:
                raise ResourceNotFoundError(
                    resource_type="Stream",
                    resource_id=str(data["stream_id"]),
                )

        cls = await self.repo.create_class(school_id, data)
        await self.session.flush()
        logger.info(
            "Created class id=%s school_id=%s grade=%s section=%s",
            cls.class_id, school_id, cls.grade_level, cls.section,
        )
        return ClassResponse.model_validate(cls)

    async def update_class(
        self, class_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassResponse:
        """
        Update an existing class.

        Raises:
            ResourceNotFoundError: If the class does not exist.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_class(class_id, school_id)

        # Validate stream if being changed
        if "stream_id" in filtered and filtered["stream_id"] is not None:
            stream = await self.stream_repo.get_stream(
                filtered["stream_id"], school_id,
            )
            if stream is None:
                raise ResourceNotFoundError(
                    resource_type="Stream",
                    resource_id=str(filtered["stream_id"]),
                )

        cls = await self.repo.update_class(class_id, school_id, filtered)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        await self.session.flush()
        logger.info("Updated class id=%s school_id=%s", class_id, school_id)
        return ClassResponse.model_validate(cls)

    async def delete_class(
        self, class_id: int, school_id: int,
    ) -> None:
        """
        Delete a class.

        Raises:
            ResourceNotFoundError: If the class does not exist.
        """
        deleted = await self.repo.delete_class(class_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        await self.session.flush()
        logger.info("Deleted class id=%s school_id=%s", class_id, school_id)

    async def list_students_in_class(
        self,
        class_id: int,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """List active students in a class."""
        if not await self.repo.exists_class(class_id, school_id):
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        return await self.repo.list_students_in_class(
            class_id, school_id, limit=limit, offset=offset,
        )

    async def get_class_summary(
        self, class_id: int, school_id: int,
    ) -> dict:
        """Get aggregated summary for a class."""
        cls = await self.repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        student_count = await self.repo.count_students_in_class(class_id, school_id)
        return {
            "class_id": cls.class_id,
            "grade_level": cls.grade_level,
            "section": cls.section,
            "student_count": student_count,
            "class_teacher_id": cls.class_teacher_id,
            "is_active": cls.is_active,
        }

    async def bulk_create_classes(
        self, school_id: int, classes_data: list[dict],
    ) -> list[ClassResponse]:
        """Create multiple classes in one go."""
        result = await self.repo.bulk_create_classes(school_id, classes_data)
        await self.session.flush()
        logger.info(
            "Bulk-created %d classes for school_id=%s",
            len(result), school_id,
        )
        return [ClassResponse.model_validate(r) for r in result]

    async def assign_class_teacher(
        self, class_id: int, school_id: int, teacher_id: int,
    ) -> ClassResponse:
        """Set or update the class teacher."""
        cls = await self.repo.get_class(class_id, school_id)
        if not cls:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        updated = await self.repo.update_class(
            class_id, school_id, {"class_teacher_id": teacher_id},
        )
        await self.session.flush()
        logger.info(
            "Assigned teacher_id=%s to class_id=%s school_id=%s",
            teacher_id, class_id, school_id,
        )
        return ClassResponse.model_validate(updated)


# ======================================================================
# 5. ClassSubjectService
# ======================================================================


class ClassSubjectService:
    """Business logic for class ↔ subject mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ClassSubjectRepository(session)
        self.class_repo = ClassRepository(session)
        self.subject_repo = SubjectRepository(session)
        self.stream_repo = StreamRepository(session)

    async def list_by_class(
        self, class_id: int, school_id: int,
    ) -> list[ClassSubjectResponse]:
        """
        List all subjects assigned to a class.

        Validates that the class belongs to the school.

        Raises:
            ResourceNotFoundError: If the class does not exist.
        """
        cls = await self.class_repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        rows = await self.repo.list_by_class(class_id, school_id=school_id)
        return [ClassSubjectResponse.model_validate(r) for r in rows]

    async def create_class_subject(
        self, school_id: int, data: dict[str, Any],
    ) -> ClassSubjectResponse:
        """
        Assign a subject to a class.

        Business rules:
        - The class must belong to the school.
        - The subject must belong to the school.
        - If ``stream_id`` is provided, it must belong to the school.
        - The (class, subject) pair must be unique.

        Raises:
            ResourceNotFoundError: If class, subject, or stream not found.
            DuplicateResourceError: If the mapping already exists.
        """
        # Validate class belongs to school
        cls = await self.class_repo.get_class(data["class_id"], school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(data["class_id"]),
            )

        # Validate subject belongs to school
        subject = await self.subject_repo.get_subject(
            data["subject_id"], school_id,
        )
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(data["subject_id"]),
            )

        # Validate stream if provided
        if data.get("stream_id") is not None:
            stream = await self.stream_repo.get_stream(
                data["stream_id"], school_id,
            )
            if stream is None:
                raise ResourceNotFoundError(
                    resource_type="Stream",
                    resource_id=str(data["stream_id"]),
                )

        mapping = await self.repo.create_class_subject(data)
        await self.session.flush()
        logger.info(
            "Created class-subject mapping class_id=%s subject_id=%s",
            data["class_id"], data["subject_id"],
        )
        return ClassSubjectResponse.model_validate(mapping)

    async def update_class_subject(
        self, class_subject_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassSubjectResponse:
        """
        Update a class-subject mapping.

        Validates ownership through the linked class before updating.

        Raises:
            ResourceNotFoundError: If the mapping or class does not exist.
        """
        # First get the existing mapping to verify ownership
        existing = await self.repo.get_class_subject(class_subject_id, school_id=school_id)
        if existing is None:
            raise ResourceNotFoundError(
                resource_type="ClassSubject",
                resource_id=str(class_subject_id),
            )

        # Verify the linked class belongs to this school
        cls = await self.class_repo.get_class(existing.class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="ClassSubject",
                resource_id=str(class_subject_id),
            )

        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return ClassSubjectResponse.model_validate(existing)

        # Validate stream if being changed
        if "stream_id" in filtered and filtered["stream_id"] is not None:
            stream = await self.stream_repo.get_stream(
                filtered["stream_id"], school_id,
            )
            if stream is None:
                raise ResourceNotFoundError(
                    resource_type="Stream",
                    resource_id=str(filtered["stream_id"]),
                )

        mapping = await self.repo.update_class_subject(
            class_subject_id, filtered,
        )
        await self.session.flush()
        logger.info(
            "Updated class-subject mapping id=%s", class_subject_id,
        )
        return ClassSubjectResponse.model_validate(mapping)

    async def delete_class_subject(
        self, class_subject_id: int, school_id: int,
    ) -> None:
        """
        Remove a class-subject link.

        Validates ownership through the linked class before deleting.

        Raises:
            ResourceNotFoundError: If the mapping or class does not exist.
        """
        # First get the existing mapping to verify ownership
        existing = await self.repo.get_class_subject(class_subject_id, school_id=school_id)
        if existing is None:
            raise ResourceNotFoundError(
                resource_type="ClassSubject",
                resource_id=str(class_subject_id),
            )

        # Verify the linked class belongs to this school
        cls = await self.class_repo.get_class(existing.class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="ClassSubject",
                resource_id=str(class_subject_id),
            )

        await self.repo.delete_class_subject(class_subject_id)
        await self.session.flush()
        logger.info(
            "Deleted class-subject mapping id=%s", class_subject_id,
        )


# ======================================================================
# 6. ClassPeriodService
# ======================================================================


class ClassPeriodService:
    """Business logic for class period (timetable slot) management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ClassPeriodRepository(session)

    async def get_period(
        self, period_id: int, school_id: int,
    ) -> ClassPeriodResponse:
        """
        Get a period by ID.

        Raises:
            ResourceNotFoundError: If the period does not exist.
        """
        period = await self.repo.get_period(period_id, school_id)
        if period is None:
            raise ResourceNotFoundError(
                resource_type="ClassPeriod",
                resource_id=str(period_id),
            )
        return ClassPeriodResponse.model_validate(period)

    async def list_periods(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        period_type: str | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClassPeriodResponse]:
        """List periods for a school, ordered by sequence."""
        rows = await self.repo.list_periods(
            school_id=school_id,
            academic_year_id=academic_year_id,
            period_type=period_type,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        return [ClassPeriodResponse.model_validate(r) for r in rows]

    async def create_period(
        self, school_id: int, data: dict[str, Any],
    ) -> ClassPeriodResponse:
        """
        Create a new period slot.

        Business rules:
        - The (school, year, ordering) combination must be unique.
        - ``end_time`` must be after ``start_time`` (validated in schema).

        Raises:
            DuplicateResourceError: If the ordering slot is already taken.
        """
        period = await self.repo.create_period(school_id, data)
        await self.session.flush()
        logger.info(
            "Created period id=%s school_id=%s name=%s ordering=%s",
            period.period_id, school_id, period.name, period.ordering,
        )
        return ClassPeriodResponse.model_validate(period)

    async def update_period(
        self, period_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassPeriodResponse:
        """
        Update an existing period slot.

        Raises:
            ResourceNotFoundError: If the period does not exist.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_period(period_id, school_id)

        period = await self.repo.update_period(period_id, school_id, filtered)
        if period is None:
            raise ResourceNotFoundError(
                resource_type="ClassPeriod",
                resource_id=str(period_id),
            )
        await self.session.flush()
        logger.info("Updated period id=%s school_id=%s", period_id, school_id)
        return ClassPeriodResponse.model_validate(period)

    async def delete_period(
        self, period_id: int, school_id: int,
    ) -> None:
        """
        Delete a period slot.

        Raises:
            ResourceNotFoundError: If the period does not exist.
        """
        deleted = await self.repo.delete_period(period_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ClassPeriod",
                resource_id=str(period_id),
            )
        await self.session.flush()
        logger.info("Deleted period id=%s school_id=%s", period_id, school_id)



# ======================================================================
# 7. CurriculumStructureService
# ======================================================================

# ...existing code...

class CurriculumStructureService:
    """Business logic for curriculum definitions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = CurriculumStructureRepository(session)
        self._subject_repo = SubjectRepository(session)

    async def create_curriculum(
        self, school_id: int, data: dict[str, Any],
    ) -> CurriculumStructureResponse:
        # Validate subject belongs to this school
        subject = await self._subject_repo.get_subject(data["subject_id"], school_id)
        if subject is None:
            raise ResourceNotFoundError("Subject", data["subject_id"])

        obj = await self._repo.create_curriculum(school_id, data)
        await self._session.commit()
        logger.info(
            "Created curriculum id=%s school_id=%s subject=%s",
            obj.id, school_id, data["subject_id"],
        )
        return CurriculumStructureResponse.model_validate(obj)

    async def get_curriculum(self, curriculum_id: int, school_id: int) -> CurriculumStructureResponse:
        obj = await self._repo.get_curriculum(curriculum_id, school_id)
        if obj is None:
            raise ResourceNotFoundError("CurriculumStructure", curriculum_id)
        return CurriculumStructureResponse.model_validate(obj)

    async def list_curricula(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        subject_id: int | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CurriculumStructureResponse]:
        rows = await self._repo.list_curricula(
            school_id,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            subject_id=subject_id,
            is_active=is_active,
            offset=offset,
            limit=limit,
        )
        return [CurriculumStructureResponse.model_validate(r) for r in rows]

    async def update_curriculum(
        self, curriculum_id: int, school_id: int, data: dict[str, Any],
    ) -> CurriculumStructureResponse:
        # Filter out None values to prevent NULL constraint violations
        filtered_data = {k: v for k, v in data.items() if v is not None}
        if not filtered_data:
            # No actual updates, return existing
            return await self.get_curriculum(curriculum_id, school_id)
        
        obj = await self._repo.update_curriculum(curriculum_id, school_id, filtered_data)
        if obj is None:
            raise ResourceNotFoundError("CurriculumStructure", curriculum_id)
        await self._session.commit()
        logger.info("Updated curriculum id=%s school_id=%s", curriculum_id, school_id)
        return CurriculumStructureResponse.model_validate(obj)

    async def delete_curriculum(self, curriculum_id: int, school_id: int) -> bool:
        deleted = await self._repo.delete_curriculum(curriculum_id, school_id)
        if not deleted:
            raise ResourceNotFoundError("CurriculumStructure", curriculum_id)
        await self._session.commit()
        logger.info("Deleted curriculum id=%s school_id=%s", curriculum_id, school_id)
        return deleted

# ...existing code...

# ======================================================================
# 8. TeachingPlanTemplateService
# ======================================================================
# ...existing code...

class TeachingPlanTemplateService:
    """Business logic for teaching plan templates."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = TeachingPlanTemplateRepository(session)
        self._subject_repo = SubjectRepository(session)

    async def create_template(
        self, school_id: int, data: dict[str, Any],
    ) -> TeachingPlanTemplateResponse:
        # If subject_id provided, validate ownership
        if "subject_id" in data and data["subject_id"] is not None:
            subject = await self._subject_repo.get_subject(data["subject_id"], school_id)
            if subject is None:
                raise ResourceNotFoundError("Subject", data["subject_id"])

        obj = await self._repo.create_template(school_id, data)
        await self._session.commit()
        logger.info(
            "Created teaching_plan_template id=%s school_id=%s",
            obj.id, school_id,
        )
        return TeachingPlanTemplateResponse.model_validate(obj)

    async def get_template(self, template_id: int, school_id: int) -> TeachingPlanTemplateResponse:
        obj = await self._repo.get_template(template_id, school_id)
        if obj is None:
            raise ResourceNotFoundError("TeachingPlanTemplate", template_id)
        return TeachingPlanTemplateResponse.model_validate(obj)

    async def list_templates(
        self, school_id: int, *, subject_id: int | None = None,
        offset: int = 0, limit: int = 50,
    ) -> list[TeachingPlanTemplateResponse]:
        rows = await self._repo.list_templates(
            school_id, subject_id=subject_id, offset=offset, limit=limit,
        )
        return [TeachingPlanTemplateResponse.model_validate(r) for r in rows]

    async def update_template(
        self, template_id: int, school_id: int, data: dict[str, Any],
    ) -> TeachingPlanTemplateResponse:
        obj = await self._repo.update_template(template_id, school_id, data)
        if obj is None:
            raise ResourceNotFoundError("TeachingPlanTemplate", template_id)
        await self._session.commit()
        logger.info("Updated teaching_plan_template id=%s school_id=%s", template_id, school_id)
        return TeachingPlanTemplateResponse.model_validate(obj)

    async def delete_template(self, template_id: int, school_id: int) -> bool:
        deleted = await self._repo.delete_template(template_id, school_id)
        if not deleted:
            raise ResourceNotFoundError("TeachingPlanTemplate", template_id)
        await self._session.commit()
        logger.info("Deleted teaching_plan_template id=%s school_id=%s", template_id, school_id)
        return deleted

# ...existing code...

# ======================================================================
# 9. TeachingPlanService
# ======================================================================


# ...existing code...

class TeachingPlanService:
    """Business logic for teaching plans."""

    VALID_STATUSES = {"planned", "in_progress", "completed", "postponed"}
    VALID_REVIEW_STATUSES = {"pending", "approved", "changes_requested", "rejected"}

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = TeachingPlanRepository(session)
        self._subject_repo = SubjectRepository(session)
        self._class_repo = ClassRepository(session)

    async def create_plan(
        self, school_id: int, data: dict[str, Any],
    ) -> TeachingPlanResponse:
        # Validate subject belongs to this school
        subject = await self._subject_repo.get_subject(data["subject_id"], school_id)
        if subject is None:
            raise ResourceNotFoundError("Subject", data["subject_id"])

        # If class_id provided, validate ownership
        if "class_id" in data and data["class_id"] is not None:
            cls = await self._class_repo.get_class(data["class_id"], school_id)
            if cls is None:
                raise ResourceNotFoundError("Class", data["class_id"])

        # Validate status
        if "status" in data and data["status"] not in self.VALID_STATUSES:
            raise InvalidDataError(
                f"Invalid status. Must be one of: {', '.join(self.VALID_STATUSES)}"
            )

        obj = await self._repo.create_plan(school_id, data)
        await self._session.commit()
        logger.info(
            "Created teaching_plan id=%s school_id=%s subject=%s",
            obj.id, school_id, data["subject_id"],
        )
        return TeachingPlanResponse.model_validate(obj)

    async def get_plan(self, plan_id: int, school_id: int) -> TeachingPlanResponse:
        obj = await self._repo.get_plan(plan_id, school_id)
        if obj is None:
            raise ResourceNotFoundError("TeachingPlan", plan_id)
        return TeachingPlanResponse.model_validate(obj)

    async def list_plans(
        self,
        school_id: int,
        *,
        teacher_id: int | None = None,
        academic_year_id: int | None = None,
        subject_id: int | None = None,
        class_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TeachingPlanResponse]:
        rows = await self._repo.list_plans(
            school_id,
            teacher_id=teacher_id,
            academic_year_id=academic_year_id,
            subject_id=subject_id,
            class_id=class_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        return [TeachingPlanResponse.model_validate(r) for r in rows]

    async def update_plan(
        self, plan_id: int, school_id: int, data: dict[str, Any],
    ) -> TeachingPlanResponse:
        # Validate status if provided
        if "status" in data and data["status"] not in self.VALID_STATUSES:
            raise InvalidDataError(
                f"Invalid status. Must be one of: {', '.join(self.VALID_STATUSES)}"
            )

        # Validate review status if provided
        if "supervisor_review_status" in data and data["supervisor_review_status"] not in self.VALID_REVIEW_STATUSES:
            raise InvalidDataError(
                f"Invalid review status. Must be one of: {', '.join(self.VALID_REVIEW_STATUSES)}"
            )

        obj = await self._repo.update_plan(plan_id, school_id, data)
        if obj is None:
            raise ResourceNotFoundError("TeachingPlan", plan_id)
        await self._session.commit()
        logger.info("Updated teaching_plan id=%s school_id=%s", plan_id, school_id)
        return TeachingPlanResponse.model_validate(obj)

    async def delete_plan(self, plan_id: int, school_id: int) -> bool:
        deleted = await self._repo.delete_plan(plan_id, school_id)
        if not deleted:
            raise ResourceNotFoundError("TeachingPlan", plan_id)
        await self._session.commit()
        logger.info("Deleted teaching_plan id=%s school_id=%s", plan_id, school_id)
        return deleted

# ======================================================================
# 10. SyllabusCoverageService
# ======================================================================

# ...existing code...

class SyllabusCoverageService:
    """Business logic for syllabus coverage tracking."""

    VALID_STATUSES = {"not_started", "in_progress", "completed", "skipped"}

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = SyllabusCoverageRepository(session)
        self._curriculum_repo = CurriculumStructureRepository(session)
        self._class_repo = ClassRepository(session)

    async def create_coverage(
        self, school_id: int, data: dict[str, Any],
    ) -> SyllabusCoverageResponse:
        # Validate curriculum belongs to this school
        curriculum = await self._curriculum_repo.get_curriculum(data["curriculum_id"], school_id)
        if curriculum is None:
            raise ResourceNotFoundError("CurriculumStructure", data["curriculum_id"])

        # Validate class belongs to this school
        cls = await self._class_repo.get_class(data["class_id"], school_id)
        if cls is None:
            raise ResourceNotFoundError("Class", data["class_id"])

        # Validate status
        status = data.get("status", "not_started")
        if status not in self.VALID_STATUSES:
            raise InvalidDataError(
                f"Invalid status '{status}'. Must be one of: {self.VALID_STATUSES}",
            )

        obj = await self._repo.create_coverage(school_id, data)
        await self._session.commit()
        logger.info(
            "Created syllabus_coverage id=%s school_id=%s curriculum=%s class=%s",
            obj.id, school_id, data["curriculum_id"], data["class_id"],
        )
        return SyllabusCoverageResponse.model_validate(obj)

    async def get_coverage(self, coverage_id: int, school_id: int) -> SyllabusCoverageResponse:
        obj = await self._repo.get_coverage(coverage_id, school_id)
        if obj is None:
            raise ResourceNotFoundError("SyllabusCoverage", coverage_id)
        return SyllabusCoverageResponse.model_validate(obj)

    async def list_by_curriculum(
        self,
        curriculum_id: int,
        school_id: int,
        *,
        class_id: int | None = None,
        teacher_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[SyllabusCoverageResponse]:
        # Validate curriculum ownership
        curriculum = await self._curriculum_repo.get_curriculum(curriculum_id, school_id)
        if curriculum is None:
            raise ResourceNotFoundError("CurriculumStructure", curriculum_id)

        rows = await self._repo.list_by_curriculum(
            curriculum_id,
            school_id,
            class_id=class_id,
            teacher_id=teacher_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        return [SyllabusCoverageResponse.model_validate(r) for r in rows]

    async def list_by_class(
        self,
        class_id: int,
        school_id: int,
        *,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[SyllabusCoverageResponse]:
        # Validate class ownership
        cls = await self._class_repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError("Class", class_id)

        rows = await self._repo.list_by_class(
            class_id,
            school_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        return [SyllabusCoverageResponse.model_validate(r) for r in rows]

    async def update_coverage(
        self, coverage_id: int, school_id: int, data: dict[str, Any],
    ) -> SyllabusCoverageResponse:
        status = data.get("status")
        if status is not None and status not in self.VALID_STATUSES:
            raise InvalidDataError(
                f"Invalid status '{status}'. Must be one of: {self.VALID_STATUSES}",
            )

        updates = {k: v for k, v in data.items() if v is not None}
        if not updates:
            return await self.get_coverage(coverage_id, school_id)
        
        obj = await self._repo.update_coverage(coverage_id, school_id, updates)
        if obj is None:
            raise ResourceNotFoundError("SyllabusCoverage", coverage_id)
        await self._session.commit()
        logger.info("Updated syllabus_coverage id=%s school_id=%s", coverage_id, school_id)
        return SyllabusCoverageResponse.model_validate(obj)

    async def delete_coverage(self, coverage_id: int, school_id: int) -> bool:
        deleted = await self._repo.delete_coverage(coverage_id, school_id)
        if not deleted:
            raise ResourceNotFoundError("SyllabusCoverage", coverage_id)
        await self._session.commit()
        logger.info("Deleted syllabus_coverage id=%s school_id=%s", coverage_id, school_id)
        return deleted

    async def get_coverage_summary(
        self, curriculum_id: int, school_id: int, class_id: int,
    ) -> dict[str, Any]:
        # Validate ownership
        curriculum = await self._curriculum_repo.get_curriculum(curriculum_id, school_id)
        if curriculum is None:
            raise ResourceNotFoundError("CurriculumStructure", curriculum_id)
        cls = await self._class_repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError("Class", class_id)

        raw = await self._repo.get_coverage_summary(curriculum_id, school_id, class_id)
        total = sum(raw.values())
        completed = raw.get("completed", 0)
        return {
            "not_started": raw.get("not_started", 0),
            "in_progress": raw.get("in_progress", 0),
            "completed": completed,
            "skipped": raw.get("skipped", 0),
            "total": total,
            "completion_rate": round(completed / total * 100, 1) if total > 0 else 0.0,
        }

# ======================================================================
# 11. ExamTypeService
# ======================================================================


class ExamTypeService:
    """Business logic for exam type management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ExamTypeRepository(session)

    async def get_exam_type(
        self, exam_type_id: int, school_id: int,
    ) -> ExamTypeResponse:
        obj = await self.repo.get_exam_type(exam_type_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ExamType",
                resource_id=str(exam_type_id),
            )
        return ExamTypeResponse.model_validate(obj)

    async def list_exam_types(
        self,
        school_id: int,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExamTypeResponse]:
        rows = await self.repo.list_exam_types(
            school_id, offset=offset, limit=limit,
        )
        return [ExamTypeResponse.model_validate(r) for r in rows]

    async def create_exam_type(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> ExamTypeResponse:

        existing = await self.repo.get_by_code(
            school_id,
            data["code"],
        )
        if existing:

            raise DuplicateResourceError(
                resource_type="ExamType",
                conflicting_field="code",
            )
        obj = await self.repo.create_exam_type(
            school_id,
            data,
        )

        await self.session.flush()

        logger.info(
            "Created exam_type id=%s school_id=%s code=%s",
            obj.exam_type_id,
            school_id,
            obj.code,
        )

        return ExamTypeResponse.model_validate(obj)

    async def update_exam_type(
        self, exam_type_id: int, school_id: int, updates: dict[str, Any],
    ) -> ExamTypeResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_exam_type(exam_type_id, school_id)

        obj = await self.repo.update_exam_type(exam_type_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ExamType",
                resource_id=str(exam_type_id),
            )
        await self.session.flush()
        logger.info(
            "Updated exam_type id=%s school_id=%s", exam_type_id, school_id,
        )
        return ExamTypeResponse.model_validate(obj)

    async def delete_exam_type(
        self, exam_type_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_exam_type(exam_type_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ExamType",
                resource_id=str(exam_type_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted exam_type id=%s school_id=%s", exam_type_id, school_id,
        )


# ======================================================================
# 12. ExamService
# ======================================================================


class ExamService:
    """Business logic for exam management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ExamRepository(session)
        self._exam_type_repo = ExamTypeRepository(session)
        self._mapping_repo = ExamClassMappingRepository(session)
        self._class_repo = ClassRepository(session)
        self._scope_repo = ExamSubjectScopeRepository(session)
        self._class_subject_repo = ClassSubjectRepository(session)

    async def get_exam(
        self, exam_id: int, school_id: int,
    ) -> ExamResponse:
        obj = await self.repo.get_exam(exam_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        return ExamResponse.model_validate(obj)

    async def list_exams(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        exam_type_id: int | None = None,
        is_active: bool | None = None,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExamResponse]:
        rows = await self.repo.list_exams(
            school_id,
            academic_year_id=academic_year_id,
            exam_type_id=exam_type_id,
            is_active=is_active,
            is_published=is_published,
            offset=offset,
            limit=limit,
        )
        return [ExamResponse.model_validate(r) for r in rows]

    async def list_exams_by_class(
        self,
        school_id: int,
        class_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExamResponse]:
        # Validate class belongs to school
        cls = await self._class_repo.get_class(class_id, school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(class_id),
            )
        rows = await self.repo.list_exams_by_class(
            school_id, class_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )
        return [ExamResponse.model_validate(r) for r in rows]

    async def create_exam(
        self,
        school_id: int,
        data: dict[str, Any],
        *,
        class_ids: list[int] | None = None,
    ) -> ExamResponse:
        
        class_ids = data.pop("class_ids", None)
        # Validate exam type if provided
        exam_type_id = data.get("exam_type_id")
        if exam_type_id is not None:
            et = await self._exam_type_repo.get_exam_type(exam_type_id, school_id)
            if et is None:
                raise ResourceNotFoundError(
                    resource_type="ExamType",
                    resource_id=str(exam_type_id),
                )

        # Validate date constraint
        if data.get("end_date") and data.get("start_date"):
            if data["end_date"] < data["start_date"]:
                raise InvalidDataError(
                    "end_date must be >= start_date",
                )


        # Validate marks
        total = data.get("total_marks")
        passing = data.get("passing_marks")

        if total is not None and passing is not None:
            if passing > total:
                raise InvalidDataError(
                    "passing_marks cannot be greater than total_marks"
                )
            
        # Validate class_ids if provided
        if class_ids:
            for cid in class_ids:
                cls = await self._class_repo.get_class(cid, school_id)
                if cls is None:
                    raise ResourceNotFoundError(
                        resource_type="Class",
                        resource_id=str(cid),
                    )
                
        ay = data.get("academic_year_id")
        ename = data.get("exam_name")
        if ay is not None and ename:
            dup = await self.repo.get_exam_by_name_and_year(
                school_id, int(ay), str(ename),
            )
            if dup is not None:
                raise DuplicateResourceError(
                    resource_type="Exam",
                    conflicting_field="exam_name",
                )

        exam = await self.repo.create_exam(school_id, data)

        # Create class mappings
        if class_ids:
            for cid in class_ids:
                await self._mapping_repo.create_mapping(
                    {"exam_id": exam.id, "class_id": cid},
                )

            # Auto-populate exam subject scope from class-subject assignments
            academic_year_id = data.get("academic_year_id")
            if academic_year_id is not None:
                scope_created = 0
                for cid in class_ids:
                    class_subjects = await self._class_subject_repo.list_by_class(
                        cid, school_id,
                    )
                    for cs in class_subjects:
                        existing = await self._scope_repo.get_specific_scope(
                            school_id=school_id,
                            exam_id=exam.id,
                            class_id=cid,
                            subject_id=cs.subject_id,
                        )
                        if existing is None:
                            await self._scope_repo.create_scope(
                                school_id,
                                {
                                    "exam_id": exam.id,
                                    "class_id": cid,
                                    "subject_id": cs.subject_id,
                                    "academic_year_id": academic_year_id,
                                },
                            )
                            scope_created += 1
                logger.info(
                    "Auto-populated %d scope entries for exam_id=%s",
                    scope_created, exam.id,
                )

        await self.session.flush()
        logger.info(
            "Created exam id=%s school_id=%s name=%s classes=%s",
            exam.id, school_id, exam.exam_name, class_ids,
        )
        return ExamResponse.model_validate(exam)

    async def update_exam(
        self, exam_id: int, school_id: int, updates: dict[str, Any],
    ) -> ExamResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_exam(exam_id, school_id)

        # Validate exam type if being changed
        if "exam_type_id" in filtered and filtered["exam_type_id"] is not None:
            et = await self._exam_type_repo.get_exam_type(
                filtered["exam_type_id"], school_id,
            )
            if et is None:
                raise ResourceNotFoundError(
                    resource_type="ExamType",
                    resource_id=str(filtered["exam_type_id"]),
                )

        obj = await self.repo.update_exam(exam_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info("Updated exam id=%s school_id=%s", exam_id, school_id)
        return ExamResponse.model_validate(obj)

    async def publish_exam(
        self, exam_id: int, school_id: int,
    ) -> ExamResponse:
        obj = await self.repo.update_exam(
            exam_id, school_id, {"is_published": True},
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info("Published exam id=%s school_id=%s", exam_id, school_id)
        return ExamResponse.model_validate(obj)

    async def delete_exam(
        self, exam_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_exam(exam_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info("Deleted exam id=%s school_id=%s", exam_id, school_id)

    async def get_exams_kpi(
        self, school_id: int, academic_year_id: int,
    ) -> dict:
        """Aggregate exam KPIs for a school/year."""
        return await self.repo.get_exams_kpi(school_id, academic_year_id)


# ======================================================================
# 13. ExamClassMappingService
# ======================================================================


class ExamClassMappingService:
    """Business logic for exam ↔ class mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ExamClassMappingRepository(session)
        self._exam_repo = ExamRepository(session)
        self._class_repo = ClassRepository(session)

    async def list_by_exam(
        self, exam_id: int, school_id: int,
    ) -> list[ExamClassMappingResponse]:
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        rows = await self.repo.list_by_exam(exam_id, school_id=school_id)
        return [ExamClassMappingResponse.model_validate(r) for r in rows]

    async def add_mapping(
        self, school_id: int, data: dict[str, Any],
    ) -> ExamClassMappingResponse:
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(data["exam_id"], school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(data["exam_id"]),
            )

        # Validate class belongs to school
        cls = await self._class_repo.get_class(data["class_id"], school_id)
        if cls is None:
            raise ResourceNotFoundError(
                resource_type="Class",
                resource_id=str(data["class_id"]),
            )

        mapping = await self.repo.create_mapping(data)
        await self.session.flush()
        logger.info(
            "Created exam-class mapping exam_id=%s class_id=%s",
            data["exam_id"], data["class_id"],
        )
        return ExamClassMappingResponse.model_validate(mapping)

    async def remove_mapping(
        self, exam_id: int, class_id: int, school_id: int,
    ) -> None:
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )

        deleted = await self.repo.delete_mapping(exam_id, class_id, school_id=school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ExamClassMapping",
                resource_id=f"{exam_id},{class_id}",
            )
        await self.session.flush()
        logger.info(
            "Deleted exam-class mapping exam_id=%s class_id=%s",
            exam_id, class_id,
        )


# ======================================================================
# 14. MarkService
# ======================================================================


class MarkService:
    """Business logic for marks / scores management."""

    VALID_ENTRY_MODES = {"manual", "bulk_upload", "objective_exam"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = MarkRepository(session)
        self._exam_repo = ExamRepository(session)
        self._subject_repo = SubjectRepository(session)
        self._grade_def_repo = GradeDefinitionRepository(session)
        self._grading_scale_repo = GradingScaleRepository(session)
        self._class_subject_repo = ClassSubjectRepository(session)
        self._scope_repo = ExamSubjectScopeRepository(session)

    async def get_mark(
        self, mark_id: int, school_id: int,
    ) -> MarkResponse:
        obj = await self.repo.get_mark(mark_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="Mark",
                resource_id=str(mark_id),
            )
        return MarkResponse.model_validate(obj)

    async def list_by_student_exam(
        self,
        student_id: int,
        exam_id: int,
        school_id: int,
        *,
        user_role: str | None = None,
        acting_student_id: int | None = None,
    ) -> list[MarkResponse]:
        """Report-card view: all marks for a student in an exam."""
        if user_role is not None:
            assert_student_self_or_staff(
                role=user_role,
                target_student_id=student_id,
                acting_student_id=acting_student_id,
            )
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        rows = await self.repo.list_by_student_exam(student_id, exam_id, school_id)
        return [MarkResponse.model_validate(r) for r in rows]

    async def list_by_exam_subject(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[MarkResponse]:
        """Mark-entry sheet: all marks for a subject in an exam."""
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        # Validate subject belongs to school
        subject = await self._subject_repo.get_subject(subject_id, school_id)
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(subject_id),
            )
        rows = await self.repo.list_by_exam_subject(
            school_id, exam_id, subject_id,
            offset=offset, limit=limit,
        )
        return [MarkResponse.model_validate(r) for r in rows]

    async def create_mark(
        self, school_id: int, data: dict[str, Any],
        *,
        teacher_id: int | None = None,
        class_id: int | None = None,
        user_role: str | None = None,
    ) -> MarkResponse:
        if user_role and user_role.strip().lower() == "student":
            raise InsufficientPermissionsError(
                "Students cannot create mark entries.",
            )
        # Teacher authorization check (when caller is a teacher)
        if teacher_id is not None and class_id is not None:
            teacher_assignments = await self._class_subject_repo.list_by_teacher(
                teacher_id, school_id,
            )
            is_authorized = any(
                ta.class_id == class_id and ta.subject_id == data["subject_id"]
                for ta in teacher_assignments
            )
            if not is_authorized:
                raise InsufficientPermissionsError(
                    "You are not assigned to teach this subject in this class.",
                )

        # Scope validation: check subject is expected for this exam
        if class_id is not None:
            scope_entry = await self._scope_repo.get_specific_scope(
                school_id=school_id,
                exam_id=data["exam_id"],
                class_id=class_id,
                subject_id=data["subject_id"],
            )
            if scope_entry is not None and not scope_entry.is_active:
                raise InvalidDataError(
                    "This subject is not expected for marks entry "
                    "in this exam for this class.",
                )

        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(data["exam_id"], school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(data["exam_id"]),
            )

        # Validate subject belongs to school
        subject = await self._subject_repo.get_subject(
            data["subject_id"], school_id,
        )
        if subject is None:
            raise ResourceNotFoundError(
                resource_type="Subject",
                resource_id=str(data["subject_id"]),
            )

        # Validate marks <= max_marks
        marks_obtained = data.get("marks_obtained", 0)
        max_marks = data.get("max_marks", 100)
        if marks_obtained is not None and marks_obtained > max_marks:
            raise InvalidDataError(
                "marks_obtained must be <= max_marks",
            )

        # Validate entry_mode
        entry_mode = data.get("entry_mode", "manual")
        if entry_mode not in self.VALID_ENTRY_MODES:
            raise InvalidDataError(
                f"Invalid entry_mode '{entry_mode}'. "
                f"Must be one of: {self.VALID_ENTRY_MODES}",
            )

        orm_mark = await self.repo.create_mark(school_id, data)
        await self.session.flush()
        obj = await self.auto_assign_grade(orm_mark.id, school_id)
        await self.session.flush()

        logger.info(
            "Created mark id=%s school_id=%s student=%s exam=%s subject=%s",
            obj.id, school_id, obj.student_id, obj.exam_id, obj.subject_id,
        )
        return obj

    async def update_mark(
        self, mark_id: int, school_id: int, updates: dict[str, Any],
    ) -> MarkResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_mark(mark_id, school_id)

        obj = await self.repo.update_mark(mark_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="Mark",
                resource_id=str(mark_id),
            )
        await self.session.flush()

        obj = await self.auto_assign_grade(
            mark_id,
            school_id,
        )
        await self.session.flush()

        logger.info("Updated mark id=%s school_id=%s", mark_id, school_id)
        return obj

    async def delete_mark(
        self, mark_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_mark(mark_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="Mark",
                resource_id=str(mark_id),
            )
        await self.session.flush()
        logger.info("Deleted mark id=%s school_id=%s", mark_id, school_id)

    async def get_subject_statistics(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
    ) -> dict[str, Any]:
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="Exam",
                resource_id=str(exam_id),
            )
        return await self.repo.get_subject_statistics(
            school_id, exam_id, subject_id,
        )

    async def bulk_upsert_marks(
        self,
        school_id: int,
        marks_data: list[dict[str, Any]],
        *,
        teacher_id: int | None = None,
        class_id: int | None = None,
        user_role: str | None = None,
    ) -> int:
        """Bulk insert/update marks. Returns number of rows affected."""
        if user_role and user_role.strip().lower() == "student":
            raise InsufficientPermissionsError(
                "Students cannot bulk upsert marks.",
            )
        # Teacher authorization check
        if teacher_id is not None and class_id is not None:
            teacher_assignments = await self._class_subject_repo.list_by_teacher(
                teacher_id, school_id,
            )
            teacher_subject_set = {
                (ta.class_id, ta.subject_id) for ta in teacher_assignments
            }
            for entry in marks_data:
                key = (class_id, entry.get("subject_id"))
                if key not in teacher_subject_set:
                    raise InsufficientPermissionsError(
                        f"You are not assigned to teach subject_id={entry.get('subject_id')} "
                        f"in class_id={class_id}.",
                    )

        # Validate all exam_ids belong to school (deduplicate)
        exam_ids = {entry["exam_id"] for entry in marks_data}
        for eid in exam_ids:
            exam = await self._exam_repo.get_exam(eid, school_id)
            if exam is None:
                raise ResourceNotFoundError(
                    resource_type="Exam",
                    resource_id=str(eid),
                )

        mark_ids = await self.repo.bulk_upsert_marks(school_id, marks_data)
        await self.session.flush()

        for mid in mark_ids:
            await self.auto_assign_grade(mid, school_id)

        await self.session.flush()
        logger.info(
            "Bulk upserted %d marks school_id=%s", len(mark_ids), school_id,
        )
        return len(mark_ids)

    async def auto_assign_grade(
        self,
        mark_id: int,
        school_id: int,
    ) -> MarkResponse:

        mark = await self.get_mark(mark_id, school_id)
        if not mark.max_marks or mark.marks_obtained is None:
            return mark

        # get exam
        exam = await self._exam_repo.get_exam(mark.exam_id, school_id)
        if exam is None:
            return mark

        # get grading scale
        scale = await self._grading_scale_repo.get_default_scale(
            school_id,
            academic_year_id=exam.academic_year_id,
        )

        if scale is None:
            return mark

        pct = float(mark.marks_obtained) / float(mark.max_marks) * 100
        grade_def = await self._grade_def_repo.resolve_grade(
            school_id=school_id,
            scale_id=scale.id,
            percentage=pct,
        )

        if grade_def:
            obj = await self.repo.update_mark(
                mark_id,
                school_id,
                {
                    "grade_obtained": grade_def.grade_name,
                    "grade_point": grade_def.grade_point,
                },
            )
            # NOTE: NO commit() here — caller owns the transaction boundary
            await self.session.flush()
            return MarkResponse.model_validate(obj)

        return mark

    # ------------------------------------------------------------------
    # New analytics / aggregation service methods
    # ------------------------------------------------------------------

    async def get_marks_entry_status(
        self, exam_id: int, class_id: int, school_id: int,
    ) -> dict:
        """Marks entry status for an exam + class."""
        return await self.repo.get_marks_entry_status(exam_id, class_id, school_id)

    async def compute_class_ranklist(
        self, exam_id: int, class_id: int, school_id: int,
    ) -> list[dict]:
        """Rank students in a class for a given exam."""
        return await self.repo.compute_class_ranklist(exam_id, class_id, school_id)

    async def get_marks_kpi(
        self, school_id: int, academic_year_id: int,
    ) -> dict:
        """Marks KPIs across an academic year."""
        return await self.repo.get_marks_kpi(school_id, academic_year_id)

    async def get_class_exam_performance(
        self,
        school_id: int,
        academic_year_id: int,
        class_id: int,
    ) -> list[dict]:
        """Bar-chart: avg marks per exam for a class."""
        return await self.repo.get_class_exam_performance(
            school_id, academic_year_id, class_id,
        )

    async def get_student_subject_progression(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
    ) -> list[dict]:
        """Line-chart: student marks per exam for a subject."""
        return await self.repo.get_student_subject_progression(
            school_id, student_id, subject_id,
        )

    async def get_class_subject_trend(
        self,
        school_id: int,
        class_id: int,
        subject_id: int,
    ) -> list[dict]:
        """Trend: class avg for a subject across exams."""
        return await self.repo.get_class_subject_trend(
            school_id, class_id, subject_id,
        )

    async def get_student_exam_marks(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> list[dict]:
        """All subject marks for a student in a given exam."""
        return await self.repo.get_student_exam_marks(
            school_id, student_id, exam_id,
        )


# ======================================================================
# 15. GradingScaleService
# ======================================================================


class GradingScaleService:
    """Business logic for grading scale management."""

    VALID_SCALE_TYPES = {"percentage", "gpa", "letter", "custom"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = GradingScaleRepository(session)

    async def get_scale(
        self, scale_id: int, school_id: int,
    ) -> GradingScaleResponse:
        obj = await self.repo.get_scale(scale_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="GradingScale",
                resource_id=str(scale_id),
            )
        return GradingScaleResponse.model_validate(obj)

    async def list_scales(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[GradingScaleResponse]:
        rows = await self.repo.list_scales(
            school_id,
            academic_year_id=academic_year_id,
            is_active=is_active,
            offset=offset,
            limit=limit,
        )
        return [GradingScaleResponse.model_validate(r) for r in rows]

    async def create_scale(
        self, school_id: int, data: dict[str, Any],
    ) -> GradingScaleResponse:
        # Validate scale_type
        scale_type = data.get("scale_type")
        if scale_type is not None and scale_type not in self.VALID_SCALE_TYPES:
            raise InvalidDataError(
                f"Invalid scale_type '{scale_type}'. "
                f"Must be one of: {self.VALID_SCALE_TYPES}",
            )

        obj = await self.repo.create_scale(school_id, data)
        await self.session.flush()
        logger.info(
            "Created grading_scale id=%s school_id=%s name=%s",
            obj.id, school_id, obj.name,
        )
        return GradingScaleResponse.model_validate(obj)

    async def update_scale(
        self, scale_id: int, school_id: int, updates: dict[str, Any],
    ) -> GradingScaleResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_scale(scale_id, school_id)

        # Validate scale_type if being changed
        scale_type = filtered.get("scale_type")
        if scale_type is not None and scale_type not in self.VALID_SCALE_TYPES:
            raise InvalidDataError(
                f"Invalid scale_type '{scale_type}'. "
                f"Must be one of: {self.VALID_SCALE_TYPES}",
            )

        obj = await self.repo.update_scale(scale_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="GradingScale",
                resource_id=str(scale_id),
            )
        await self.session.flush()
        logger.info("Updated grading_scale id=%s school_id=%s", scale_id, school_id)
        return GradingScaleResponse.model_validate(obj)

    async def delete_scale(
        self, scale_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_scale(scale_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="GradingScale",
                resource_id=str(scale_id),
            )
        await self.session.flush()
        logger.info("Deleted grading_scale id=%s school_id=%s", scale_id, school_id)


# ======================================================================
# 16. GradeDefinitionService
# ======================================================================


class GradeDefinitionService:
    """Business logic for grade definition management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = GradeDefinitionRepository(session)
        self._scale_repo = GradingScaleRepository(session)

    async def get_definition(
        self, definition_id: int, school_id: int,
    ) -> GradeDefinitionResponse:
        obj = await self.repo.get_definition(definition_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="GradeDefinition",
                resource_id=str(definition_id),
            )
        return GradeDefinitionResponse.model_validate(obj)

    async def list_definitions(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[GradeDefinitionResponse]:
        rows = await self.repo.list_definitions(
            school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )
        return [GradeDefinitionResponse.model_validate(r) for r in rows]

    async def create_definition(
        self, school_id: int, data: dict[str, Any],
    ) -> GradeDefinitionResponse:
        # Validate min < max
        min_pct = data.get("min_percentage", 0)
        max_pct = data.get("max_percentage", 100)
        if min_pct > max_pct:
            raise InvalidDataError(
                "min_percentage must be <= max_percentage",
            )
        
        scale_id = data.get("scale_id")
        if not scale_id:
            raise InvalidDataError("scale_id is required")

        scale = await self._scale_repo.get(scale_id, school_id=school_id)

        if scale is None:
            raise ResourceNotFoundError(
                resource_type="GradingScale",
                resource_id=str(scale_id),
            )
        
        overlap = await self.repo.check_overlap(
            school_id=school_id,
            scale_id=scale_id,
            min_percentage=min_pct,
            max_percentage=max_pct,
        )

        if overlap:
            raise InvalidDataError(
            "Grade percentage range overlaps with existing definition"
        )

        obj = await self.repo.create_definition(school_id, data)
        await self.session.flush()
        logger.info(
            "Created grade_definition id=%s school_id=%s name=%s",
            obj.id, school_id, obj.grade_name,
        )
        return GradeDefinitionResponse.model_validate(obj)

    async def update_definition(
        self, definition_id: int, school_id: int, updates: dict[str, Any],
    ) -> GradeDefinitionResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_definition(definition_id, school_id)

        obj = await self.repo.update_definition(
            definition_id, school_id, filtered,
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="GradeDefinition",
                resource_id=str(definition_id),
            )
        await self.session.flush()
        logger.info(
            "Updated grade_definition id=%s school_id=%s",
            definition_id, school_id,
        )
        return GradeDefinitionResponse.model_validate(obj)

    async def delete_definition(
        self, definition_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_definition(definition_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="GradeDefinition",
                resource_id=str(definition_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted grade_definition id=%s school_id=%s",
            definition_id, school_id,
        )

    async def resolve_grade(
        self,
        school_id: int,
        percentage: float,
        scale_id: int,
        *,
        academic_year_id: int | None = None,
    ) -> GradeDefinitionResponse:
        """Look up the grade for a given percentage."""
        obj = await self.repo.resolve_grade(
            school_id, percentage, academic_year_id=academic_year_id, scale_id=scale_id,
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="GradeDefinition",
                resource_id=f"percentage={percentage}",
            )
        return GradeDefinitionResponse.model_validate(obj)

# ...existing code...

# ======================================================================
# 17. QuestionBankService
# ======================================================================


class QuestionBankService:
    """Business logic for question bank management."""

    VALID_COMPLEXITY = {"easy", "medium", "hard"}
    VALID_QUESTION_TYPES = {"mcq", "true_false", "fill_blank", "short_answer"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = QuestionBankRepository(session)
        self._subject_repo = SubjectRepository(session)

    async def get_question(
        self, question_id: int, school_id: int,
    ) -> QuestionBankResponse:
        obj = await self.repo.get_question(question_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="QuestionBank",
                resource_id=str(question_id),
            )
        return QuestionBankResponse.model_validate(obj)

    async def list_questions(
        self,
        school_id: int,
        *,
        subject_id: int | None = None,
        complexity_level: str | None = None,
        question_type: str | None = None,
        topic_tag: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[QuestionBankResponse]:
        # Validate complexity filter
        if complexity_level and complexity_level not in self.VALID_COMPLEXITY:
            raise InvalidDataError(
                f"Invalid complexity_level '{complexity_level}'. "
                f"Must be one of: {self.VALID_COMPLEXITY}",
            )
        rows = await self.repo.list_questions(
            school_id,
            subject_id=subject_id,
            complexity_level=complexity_level,
            question_type=question_type,
            topic_tag=topic_tag,
            offset=offset,
            limit=limit,
        )
        return [QuestionBankResponse.model_validate(r) for r in rows]

    async def create_question(
        self, school_id: int, data: dict[str, Any],
    ) -> QuestionBankResponse:
        # Validate subject
        subject_id = data.get("subject_id")
        if subject_id is not None:
            s = await self._subject_repo.get_subject(subject_id, school_id)
            if s is None:
                raise ResourceNotFoundError(
                    resource_type="Subject",
                    resource_id=str(subject_id),
                )

        # Validate complexity
        complexity = data.get("complexity_level")
        if complexity is not None and complexity not in self.VALID_COMPLEXITY:
            raise InvalidDataError(
                f"Invalid complexity_level '{complexity}'. "
                f"Must be one of: {self.VALID_COMPLEXITY}",
            )

        # Validate question_type
        qtype = data.get("question_type", "mcq")
        if qtype not in self.VALID_QUESTION_TYPES:
            raise InvalidDataError(
                f"Invalid question_type '{qtype}'. "
                f"Must be one of: {self.VALID_QUESTION_TYPES}",
            )

        # Validate MCQ has options
        if qtype == "mcq" and not data.get("options"):
            raise InvalidDataError(
                "MCQ questions must include options",
            )

        if qtype == "mcq":
            correct = data.get("correct_answer")
            options = data.get("options")
            if not correct:
                raise InvalidDataError(
                    "MCQ must include correct_answer"
                )
            if correct not in options:
                raise InvalidDataError(
                    "correct_answer must match option key"
                )
            
        tags = data.get("topic_tags")

        if tags is not None:
            if not isinstance(tags, list):
                raise InvalidDataError(
                    "topic_tags must be list[str]"
                )

        obj = await self.repo.create_question(school_id, data)
        await self.session.flush()
        logger.info(
            "Created question id=%s school_id=%s type=%s",
            obj.question_id, school_id, obj.question_type,
        )
        return QuestionBankResponse.model_validate(obj)

    async def update_question(
        self, question_id: int, school_id: int, updates: dict[str, Any],
    ) -> QuestionBankResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_question(question_id, school_id)

        # Validate complexity if changing
        complexity = filtered.get("complexity_level")
        if complexity is not None and complexity not in self.VALID_COMPLEXITY:
            raise InvalidDataError(
                f"Invalid complexity_level '{complexity}'. "
                f"Must be one of: {self.VALID_COMPLEXITY}",
            )

        obj = await self.repo.update_question(question_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="QuestionBank",
                resource_id=str(question_id),
            )
        await self.session.flush()
        logger.info(
            "Updated question id=%s school_id=%s", question_id, school_id,
        )
        return QuestionBankResponse.model_validate(obj)

    async def delete_question(
        self, question_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_question(question_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="QuestionBank",
                resource_id=str(question_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted question id=%s school_id=%s", question_id, school_id,
        )

    async def bulk_create_questions(
        self,
        school_id: int,
        questions: list[dict[str, Any]],
    ) -> list[QuestionBankResponse]:
        # Validate each question
        for q in questions:
            complexity = q.get("complexity_level")
            if complexity is not None and complexity not in self.VALID_COMPLEXITY:
                raise InvalidDataError(
                    f"Invalid complexity_level '{complexity}' in bulk data.",
                )
            qtype = q.get("question_type", "mcq")
            if qtype == "mcq" and not q.get("options"):
                raise InvalidDataError(
                    "MCQ questions must include options (bulk).",
                )

        result = await self.repo.bulk_create_questions(school_id, questions)
        await self.session.flush()
        logger.info(
            "Bulk created %d questions school_id=%s", len(result), school_id,
        )
        return [QuestionBankResponse.model_validate(r) for r in result]


# ======================================================================
# 18. ObjectiveExamService
# ======================================================================


class ObjectiveExamService:
    """Business logic for objective exam management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ObjectiveExamRepository(session)
        self._question_link_repo = ObjectiveExamQuestionRepository(session)
        self._question_repo = QuestionBankRepository(session)

    async def get_exam(
        self, exam_id: int, school_id: int,
    ) -> ObjectiveExamResponse:
        obj = await self.repo.get_exam(exam_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        return ObjectiveExamResponse.model_validate(obj)

    async def get_by_exam_key(self, exam_key: str, school_id: int) -> ObjectiveExamResponse:
        obj = await self.repo.get_by_exam_key(exam_key, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=exam_key,
            )
        return ObjectiveExamResponse.model_validate(obj)

    async def list_exams(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ObjectiveExamResponse]:
        rows = await self.repo.list_exams(
            school_id,
            academic_year_id=academic_year_id,
            is_published=is_published,
            offset=offset,
            limit=limit,
        )
        return [ObjectiveExamResponse.model_validate(r) for r in rows]

    async def create_exam(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> ObjectiveExamResponse:
        # Validate duration
        question_ids = data.pop("question_ids", [])
        duration = data.get("duration_minutes")

        if duration is not None and duration <= 0:
            raise InvalidDataError("duration_minutes must be positive")
        
        # Validate question_ids belong to this school
        if question_ids:
            for qid in question_ids:
                q = await self._question_repo.get_question(qid, school_id)
                if q is None:
                    raise ResourceNotFoundError(
                        resource_type="QuestionBank",
                        resource_id=str(qid),
                    )

        if not data.get("subject_id"):
            raise InvalidDataError("subject_id required")

        if not data.get("class_id"):
            raise InvalidDataError("class_id required")

        if not data.get("exam_date"):
            raise InvalidDataError("exam_date required")

        exam = await self.repo.create_exam(school_id, data)

        if question_ids:
            links = [
                {
                    "exam_id": exam.exam_id,
                    "question_id": qid,
                    "question_order": idx + 1,
                }
                for idx, qid in enumerate(question_ids)
            ]

            await self._question_link_repo.bulk_create_links(links)

        await self.session.flush()
        logger.info(
            "Created objective_exam id=%s school_id=%s title=%s questions=%d",
            exam.exam_id, school_id, exam.title,
            len(question_ids) if question_ids else 0,
        )
        return ObjectiveExamResponse.model_validate(exam)

    async def update_exam(
        self, exam_id: int, school_id: int, updates: dict[str, Any],
    ) -> ObjectiveExamResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_exam(exam_id, school_id)

        obj = await self.repo.update_exam(exam_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info(
            "Updated objective_exam id=%s school_id=%s", exam_id, school_id,
        )
        return ObjectiveExamResponse.model_validate(obj)

    async def publish_exam(
        self, exam_id: int, school_id: int,
    ) -> ObjectiveExamResponse:
        # Ensure at least one question is linked
        count = await self._question_link_repo.count_by_exam(exam_id, school_id=school_id)
        if count == 0:
            raise InvalidDataError(
                "Cannot publish an exam with zero questions",
            )

        obj = await self.repo.update_exam(
            exam_id, school_id, {"is_published": True},
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info(
            "Published objective_exam id=%s school_id=%s", exam_id, school_id,
        )
        return ObjectiveExamResponse.model_validate(obj)

    async def delete_exam(
        self, exam_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_exam(exam_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted objective_exam id=%s school_id=%s", exam_id, school_id,
        )

    async def add_question(
        self,
        exam_id: int,
        school_id: int,
        question_id: int,
        *,
        question_order: int | None = None,
        marks_assigned: float | None = None,
    ) -> ObjectiveExamQuestionResponse:
        # Validate exam
        await self.get_exam(exam_id, school_id)

        # Validate question
        q = await self._question_repo.get_question(question_id, school_id)
        if q is None:
            raise ResourceNotFoundError(
                resource_type="QuestionBank",
                resource_id=str(question_id),
            )

        link_data: dict[str, Any] = {
            "exam_id": exam_id,
            "question_id": question_id,
        }
        if question_order is not None:
            link_data["question_order"] = question_order
        if marks_assigned is not None:
            link_data["marks_assigned"] = marks_assigned

        link = await self._question_link_repo.create_link(link_data)
        await self.session.flush()
        logger.info(
            "Added question %d to objective_exam %d", question_id, exam_id,
        )
        return ObjectiveExamQuestionResponse.model_validate(link)

    async def remove_question(
        self, exam_id: int, school_id: int, question_id: int,
    ) -> None:
        # Validate exam
        await self.get_exam(exam_id, school_id)

        deleted = await self._question_link_repo.delete_link(
            exam_id, question_id, school_id=school_id,
        )
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExamQuestion",
                resource_id=f"{exam_id},{question_id}",
            )
        await self.session.flush()
        logger.info(
            "Removed question %d from objective_exam %d",
            question_id, exam_id,
        )

    async def list_questions(
        self,
        exam_id: int,
        school_id: int,
        *,
        offset: int = 0,
        limit: int = 200,
    ) -> list[ObjectiveExamQuestionResponse]:
        await self.get_exam(exam_id, school_id)
        rows = await self._question_link_repo.list_by_exam(
            exam_id, school_id=school_id, offset=offset, limit=limit,
        )
        return [ObjectiveExamQuestionResponse.model_validate(r) for r in rows]

# ======================================================================
# StudentObjectiveAnswerService - FIXED
# ======================================================================

class StudentObjectiveAnswerService:
    """Business logic for student objective exam answer submission."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StudentObjectiveAnswerRepository(session)
        self._exam_repo = ObjectiveExamRepository(session)
        self._question_link_repo = ObjectiveExamQuestionRepository(session)

    async def list_by_student_exam(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> list[StudentObjectiveAnswerResponse]:
        # Validate exam belongs to school
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        rows = await self.repo.list_by_student_exam(
            school_id, student_id, exam_id,
        )
        return [StudentObjectiveAnswerResponse.model_validate(r) for r in rows]

    async def submit_answer(
        self, school_id: int, data: dict[str, Any],
    ) -> StudentObjectiveAnswerResponse:
        """
        Submit a single answer with automatic is_correct and marks_obtained calculation.
        """
        # Validate exam belongs to school and is published
        exam = await self._exam_repo.get_exam(data["exam_id"], school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(data["exam_id"]),
            )
        if not exam.is_published:
            raise InvalidDataError(
                "Cannot submit answers for an unpublished exam",
            )

        # Validate question is linked to this exam
        link = await self._question_link_repo.get_by_exam_question(
            data["exam_id"], data["question_id"], school_id=school_id,
        )
        if link is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExamQuestion",
                resource_id=f"exam={data['exam_id']},q={data['question_id']}",
            )

        question = await self.session.get(
            QuestionBank, data["question_id"]
        )
        if question is None:
            raise ResourceNotFoundError(
                resource_type="QuestionBank",
                resource_id=str(data["question_id"]),
            )

        # Calculate is_correct and marks_obtained
        selected = data.get("selected_option_id")
        correct = question.correct_answer
        is_correct = selected == correct if selected else False
        marks = link.marks_assigned or question.marks_default or 0
        marks_obtained = marks if is_correct else 0

        # Update data with calculated fields
        data["is_correct"] = is_correct
        data["marks_obtained"] = marks_obtained
        data["answered_at"] = datetime.utcnow()

        obj = await self.repo.create_answer(school_id, data)
        await self.session.flush()
        logger.info(
            "Student %d answered q=%d in exam=%d (is_correct=%s, marks=%.2f)",
            data["student_id"], data["question_id"], data["exam_id"],
            is_correct, marks_obtained,
        )
        return StudentObjectiveAnswerResponse.model_validate(obj)

    async def bulk_submit_answers(
        self,
        school_id: int,
        exam_id: int,
        student_id: int,
        answers: list[dict[str, Any]],
    ) -> list[StudentObjectiveAnswerResponse]:
        """
        Submit all answers for a student in one go with auto-calculation.
        Each answer's is_correct and marks_obtained are computed.
        """
        # Validate exam
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        if not exam.is_published:
            raise InvalidDataError(
                "Cannot submit answers for an unpublished exam",
            )

        evaluated_answers = []
        now = datetime.utcnow()

        for ans in answers:
            # Validate question link
            link = await self._question_link_repo.get_by_exam_question(
                exam_id, ans["question_id"], school_id=school_id,
            )
            if link is None:
                raise ResourceNotFoundError(
                    resource_type="ObjectiveExamQuestion",
                    resource_id=f"exam={exam_id},q={ans['question_id']}",
                )

            question = await self.session.get(
                QuestionBank,
                ans["question_id"]
            )
            if question is None:
                raise ResourceNotFoundError(
                    resource_type="QuestionBank",
                    resource_id=str(ans["question_id"]),
                )

            # Calculate is_correct and marks
            selected = ans.get("selected_option_id")
            correct = question.correct_answer
            is_correct = selected == correct if selected else False
            marks = link.marks_assigned or question.marks_default or 0
            marks_obtained = marks if is_correct else 0

            evaluated_answers.append({
                "school_id": school_id,
                "exam_id": exam_id,
                "student_id": student_id,
                "question_id": ans["question_id"],
                "selected_option_id": selected,
                "is_correct": is_correct,
                "marks_obtained": marks_obtained,
                "answered_at": now,
            })

        result = await self.repo.bulk_create_answers(
            school_id,
            evaluated_answers
        )
        await self.session.flush()
        logger.info(
            "Bulk submitted %d answers student=%d exam=%d school=%d",
            len(result), student_id, exam_id, school_id,
        )
        return [StudentObjectiveAnswerResponse.model_validate(r) for r in result]

    async def get_student_summary(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> dict[str, int]:
        """
        Return correctness summary for a student's exam attempt.
        ✓ FIXED: Returns fields matching CorrectnessSummaryResponse
        """
        # Use repository's get_correctness_summary for accurate DB-level calculation
        summary = await self.repo.get_correctness_summary(
            school_id,
            student_id,
            exam_id
        )
        return {
            "total": summary["total"],
            "attempted": summary["attempted"],
            "correct": summary["correct"],
            "wrong": summary["wrong"],
        }


# ======================================================================
# ObjectiveExamResultService - FIXED
# ======================================================================

class ObjectiveExamResultService:
    """Business logic for objective exam results and ranking."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ObjectiveExamResultRepository(session)
        self._exam_repo = ObjectiveExamRepository(session)
        self._answer_repo = StudentObjectiveAnswerRepository(session)

    async def get_result(
        self, result_id: int, school_id: int,
    ) -> ObjectiveExamResultResponse:
        obj = await self.repo.get_result(result_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExamResult",
                resource_id=str(result_id),
            )
        return ObjectiveExamResultResponse.model_validate(obj)

    async def get_student_result(
        self,
        school_id: int,
        exam_id: int,
        student_id: int,
    ) -> ObjectiveExamResultResponse:
        obj = await self.repo.get_by_student_exam(exam_id, student_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExamResult",
                resource_id=f"exam={exam_id},student={student_id}",
            )
        return ObjectiveExamResultResponse.model_validate(obj)

    async def list_by_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[ObjectiveExamResultResponse]:
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )
        rows = await self.repo.list_by_exam(
            school_id, exam_id, offset=offset, limit=limit,
        )
        return [ObjectiveExamResultResponse.model_validate(r) for r in rows]

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ObjectiveExamResultResponse]:
        rows = await self.repo.list_by_student(
            school_id, student_id, offset=offset, limit=limit,
        )
        return [ObjectiveExamResultResponse.model_validate(r) for r in rows]

    async def create_result(
        self, school_id: int, data: dict[str, Any],
    ) -> ObjectiveExamResultResponse:
        # Validate exam
        exam = await self._exam_repo.get_exam(data["exam_id"], school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(data["exam_id"]),
            )

        obj = await self.repo.create_result(school_id, data)
        await self.session.flush()
        logger.info(
            "Created result id=%s exam=%s student=%s school=%s",
            obj.id, obj.exam_id, obj.student_id, school_id,
        )
        return ObjectiveExamResultResponse.model_validate(obj)

    async def evaluate_student(
        self,
        school_id: int,
        exam_id: int,
        student_id: int,
    ) -> ObjectiveExamResultResponse:
        """
        Evaluate a student's answers and create/update the result row.

        Aggregates from student_objective_answers, computes percentage,
        and upserts into objective_exam_results.
        """
        # Validate exam
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )

        # Get answer summary from DB (already has is_correct and marks_obtained)
        summary = await self._answer_repo.get_correctness_summary(
            school_id, student_id, exam_id,
        )

        # Get answers to sum marks_obtained
        answers = await self._answer_repo.list_by_student_exam(
            school_id, student_id, exam_id,
        )
        marks_obtained = sum(
            float(a.marks_obtained or 0) for a in answers
        )
        total_max = float(exam.total_marks) if exam.total_marks else 0.0
        percentage = (
            (marks_obtained / total_max * 100) if total_max > 0 else 0.0
        )

        result_data = {
            "exam_id": exam_id,
            "student_id": student_id,
            "total_questions": summary["total"],
            "attempted_questions": summary["attempted"],
            "correct_answers": summary["correct"],
            "wrong_answers": summary["wrong"],
            "marks_obtained": marks_obtained,
            "total_max_marks": total_max,
        }

        # Upsert
        existing = await self.repo.get_by_student_exam(
            exam_id, student_id, school_id,
        )
        if existing:
            obj = await self.repo.update_result(
                existing.id, school_id, result_data,
            )
        else:
            obj = await self.repo.create_result(school_id, result_data)

        await self.session.flush()
        logger.info(
            "Evaluated student=%d exam=%d → marks=%.2f pct=%.2f",
            student_id, exam_id, marks_obtained, percentage,
        )
        return ObjectiveExamResultResponse.model_validate(obj)

    async def compute_ranks(
        self, school_id: int, exam_id: int,
    ) -> int:
        """Compute and assign ranks for all students in an exam."""
        exam = await self._exam_repo.get_exam(exam_id, school_id)
        if exam is None:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExam",
                resource_id=str(exam_id),
            )

        count = await self.repo.compute_ranks(school_id, exam_id)
        await self.session.flush()
        logger.info(
            "Computed ranks for %d results exam=%d school=%d",
            count, exam_id, school_id,
        )
        return count

    async def delete_result(
        self, result_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_result(result_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ObjectiveExamResult",
                resource_id=str(result_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted result id=%s school_id=%s", result_id, school_id,
        )

# ======================================================================
# 21. BaselineAssessmentService
# ======================================================================


class BaselineAssessmentService:
    """Business logic for baseline assessment management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BaselineAssessmentRepository(session)

    async def get_assessment(
        self, assessment_id: int, school_id: int,
    ) -> BaselineAssessmentResponse:
        obj = await self.repo.get_assessment(assessment_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(assessment_id),
            )
        return BaselineAssessmentResponse.model_validate(obj)

    async def list_assessments(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        subject_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[BaselineAssessmentResponse]:
        rows = await self.repo.list_assessments(
            school_id,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            subject_id=subject_id,
            offset=offset,
            limit=limit,
        )
        return [BaselineAssessmentResponse.model_validate(r) for r in rows]

    async def create_assessment(
        self, school_id: int, data: dict[str, Any],
    ) -> BaselineAssessmentResponse:
        if data.get("grade_level") is not None and data["grade_level"] <= 0:
            raise InvalidDataError("grade_level must be positive")

        obj = await self.repo.create_assessment(school_id, data)
        await self.session.flush()
        logger.info(
            "Created baseline_assessment id=%s school_id=%s name=%s",
            obj.id, school_id, obj.name,
        )
        return BaselineAssessmentResponse.model_validate(obj)

    async def update_assessment(
        self, assessment_id: int, school_id: int, updates: dict[str, Any],
    ) -> BaselineAssessmentResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_assessment(assessment_id, school_id)

        obj = await self.repo.update_assessment(assessment_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(assessment_id),
            )
        await self.session.flush()
        logger.info(
            "Updated baseline_assessment id=%s school_id=%s",
            assessment_id, school_id,
        )
        return BaselineAssessmentResponse.model_validate(obj)

    async def delete_assessment(
        self, assessment_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_assessment(assessment_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(assessment_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted baseline_assessment id=%s school_id=%s",
            assessment_id, school_id,
        )


# ======================================================================
# 22. BaselineAssessmentScoreService
# ======================================================================


class BaselineAssessmentScoreService:
    """Business logic for baseline assessment scores."""

    VALID_PROFICIENCY = {"below", "basic", "proficient", "advanced"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BaselineAssessmentScoreRepository(session)
        self._baseline_repo = BaselineAssessmentRepository(session)

    async def get_score(
        self, score_id: int, school_id: int,
    ) -> BaselineAssessmentScoreResponse:
        obj = await self.repo.get_score(score_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessmentScore",
                resource_id=str(score_id),
            )
        return BaselineAssessmentScoreResponse.model_validate(obj)

    async def list_by_baseline(
        self,
        school_id: int,
        baseline_id: int,
        *,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[BaselineAssessmentScoreResponse]:
        # Validate baseline
        b = await self._baseline_repo.get_assessment(baseline_id, school_id)
        if b is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(baseline_id),
            )
        rows = await self.repo.list_by_baseline(
            school_id, baseline_id,
            student_id=student_id,
            offset=offset,
            limit=limit,
        )
        return [BaselineAssessmentScoreResponse.model_validate(r) for r in rows]

    async def create_score(
        self, school_id: int, data: dict[str, Any],
    ) -> BaselineAssessmentScoreResponse:
        # Validate baseline
        b = await self._baseline_repo.get_assessment(
            data["baseline_id"], school_id,
        )
        if b is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(data["baseline_id"]),
            )

        # Validate proficiency
        level = data.get("proficiency_level")
        if level is not None and level not in self.VALID_PROFICIENCY:
            raise InvalidDataError(
                f"Invalid proficiency_level '{level}'. "
                f"Must be one of: {self.VALID_PROFICIENCY}",
            )

        obj = await self.repo.create_score(school_id, data)
        await self.session.flush()
        logger.info(
            "Created baseline_score id=%s baseline=%s student=%s",
            obj.id, obj.baseline_id, obj.student_id,
        )
        return BaselineAssessmentScoreResponse.model_validate(obj)

    async def update_score(
        self, score_id: int, school_id: int, updates: dict[str, Any],
    ) -> BaselineAssessmentScoreResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_score(score_id, school_id)

        level = filtered.get("proficiency_level")
        if level is not None and level not in self.VALID_PROFICIENCY:
            raise InvalidDataError(
                f"Invalid proficiency_level '{level}'. "
                f"Must be one of: {self.VALID_PROFICIENCY}",
            )

        obj = await self.repo.update_score(score_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessmentScore",
                resource_id=str(score_id),
            )
        await self.session.flush()
        logger.info(
            "Updated baseline_score id=%s school_id=%s", score_id, school_id,
        )
        return BaselineAssessmentScoreResponse.model_validate(obj)

    async def delete_score(
        self, score_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_score(score_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessmentScore",
                resource_id=str(score_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted baseline_score id=%s school_id=%s", score_id, school_id,
        )

    async def bulk_create_scores(
        self,
        school_id: int,
        baseline_id: int,
        scores: list[dict[str, Any]],
    ) -> list[BaselineAssessmentScoreResponse]:
        # Validate baseline
        b = await self._baseline_repo.get_assessment(baseline_id, school_id)
        if b is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(baseline_id),
            )

        # Validate proficiency levels
        for s in scores:
            s["baseline_id"] = baseline_id
            level = s.get("proficiency_level")
            if level is not None and level not in self.VALID_PROFICIENCY:
                raise InvalidDataError(
                    f"Invalid proficiency_level '{level}' in bulk data.",
                )

        result = await self.repo.bulk_create_scores(school_id, scores)
        await self.session.flush()
        logger.info(
            "Bulk created %d baseline_scores baseline=%s school=%s",
            len(result), baseline_id, school_id,
        )
        return [BaselineAssessmentScoreResponse.model_validate(r) for r in result]

    async def get_proficiency_distribution(
        self, school_id: int, baseline_id: int,
    ) -> dict[str, int]:
        b = await self._baseline_repo.get_assessment(baseline_id, school_id)
        if b is None:
            raise ResourceNotFoundError(
                resource_type="BaselineAssessment",
                resource_id=str(baseline_id),
            )
        return await self.repo.get_proficiency_distribution(
            school_id, baseline_id,
        )


# ======================================================================
# 23. CoScholasticAreaService
# ======================================================================


class CoScholasticAreaService:
    """Business logic for co-scholastic area management."""

    VALID_AREA_TYPES = {"activity", "skill", "behavior"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CoScholasticAreaRepository(session)

    async def get_area(
        self, area_id: int, school_id: int,
    ) -> CoScholasticAreaResponse:
        obj = await self.repo.get_area(area_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="CoScholasticArea",
                resource_id=str(area_id),
            )
        return CoScholasticAreaResponse.model_validate(obj)

    async def list_areas(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        area_type: str | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CoScholasticAreaResponse]:
        if area_type is not None and area_type not in self.VALID_AREA_TYPES:
            raise InvalidDataError(
                f"Invalid area_type '{area_type}'. "
                f"Must be one of: {self.VALID_AREA_TYPES}",
            )
        rows = await self.repo.list_areas(
            school_id,
            academic_year_id=academic_year_id,
            area_type=area_type,
            is_active=is_active,
            offset=offset,
            limit=limit,
        )
        return [CoScholasticAreaResponse.model_validate(r) for r in rows]

    async def create_area(
        self, school_id: int, data: dict[str, Any],
    ) -> CoScholasticAreaResponse:
        area_type = data.get("area_type")
        if area_type is not None and area_type not in self.VALID_AREA_TYPES:
            raise InvalidDataError(
                f"Invalid area_type '{area_type}'. "
                f"Must be one of: {self.VALID_AREA_TYPES}",
            )

        obj = await self.repo.create_area(school_id, data)
        await self.session.flush()
        logger.info(
            "Created co_scholastic_area id=%s school_id=%s name=%s",
            obj.id, school_id, obj.area_name,
        )
        return CoScholasticAreaResponse.model_validate(obj)

    async def update_area(
        self, area_id: int, school_id: int, updates: dict[str, Any],
    ) -> CoScholasticAreaResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_area(area_id, school_id)

        area_type = filtered.get("area_type")
        if area_type is not None and area_type not in self.VALID_AREA_TYPES:
            raise InvalidDataError(
                f"Invalid area_type '{area_type}'. "
                f"Must be one of: {self.VALID_AREA_TYPES}",
            )

        obj = await self.repo.update_area(area_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="CoScholasticArea",
                resource_id=str(area_id),
            )
        await self.session.flush()
        logger.info(
            "Updated co_scholastic_area id=%s school_id=%s",
            area_id, school_id,
        )
        return CoScholasticAreaResponse.model_validate(obj)

    async def delete_area(
        self, area_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_area(area_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="CoScholasticArea",
                resource_id=str(area_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted co_scholastic_area id=%s school_id=%s",
            area_id, school_id,
        )


# ======================================================================
# 24. CoScholasticGradeService
# ======================================================================


class CoScholasticGradeService:
    """Business logic for co-scholastic grading."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CoScholasticGradeRepository(session)
        self._area_repo = CoScholasticAreaRepository(session)

    async def get_grade(
        self, grade_id: int, school_id: int,
    ) -> CoScholasticGradeResponse:
        obj = await self.repo.get_grade(grade_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="CoScholasticGrade",
                resource_id=str(grade_id),
            )
        return CoScholasticGradeResponse.model_validate(obj)

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        academic_year_id: int | None = None,
        exam_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[CoScholasticGradeResponse]:
        rows = await self.repo.list_by_student(
            school_id, student_id,
            academic_year_id=academic_year_id,
            exam_id=exam_id,
            offset=offset,
            limit=limit,
        )
        return [CoScholasticGradeResponse.model_validate(r) for r in rows]

    async def list_by_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        area_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[CoScholasticGradeResponse]:
        rows = await self.repo.list_by_exam(
            school_id, exam_id,
            area_id=area_id,
            offset=offset,
            limit=limit,
        )
        return [CoScholasticGradeResponse.model_validate(r) for r in rows]

    async def create_grade(
        self, school_id: int, data: dict[str, Any],
    ) -> CoScholasticGradeResponse:
        # Validate area
        area = await self._area_repo.get_area(
            data["co_scholastic_area_id"], school_id,
        )
        if area is None:
            raise ResourceNotFoundError(
                resource_type="CoScholasticArea",
                resource_id=str(data["co_scholastic_area_id"]),
            )

        # Validate grade against max_grade if set
        if area.max_grade and data.get("grade_obtained"):
            # Simple alphabetical check (A > B > C etc.)
            if data["grade_obtained"] > area.max_grade:
                raise InvalidDataError(
                    f"grade_obtained '{data['grade_obtained']}' exceeds "
                    f"max_grade '{area.max_grade}' for this area",
                )

        obj = await self.repo.create_grade(school_id, data)
        await self.session.flush()
        logger.info(
            "Created co_scholastic_grade id=%s student=%s area=%s",
            obj.id, obj.student_id, obj.co_scholastic_area_id,
        )
        return CoScholasticGradeResponse.model_validate(obj)

    async def update_grade(
        self, grade_id: int, school_id: int, updates: dict[str, Any],
    ) -> CoScholasticGradeResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_grade(grade_id, school_id)

        obj = await self.repo.update_grade(grade_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="CoScholasticGrade",
                resource_id=str(grade_id),
            )
        await self.session.flush()
        logger.info(
            "Updated co_scholastic_grade id=%s school_id=%s",
            grade_id, school_id,
        )
        return CoScholasticGradeResponse.model_validate(obj)

    async def delete_grade(
        self, grade_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_grade(grade_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="CoScholasticGrade",
                resource_id=str(grade_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted co_scholastic_grade id=%s school_id=%s",
            grade_id, school_id,
        )

    async def bulk_create_grades(
        self,
        school_id: int,
        payload: CoScholasticGradeBulkCreate,
    ) -> list[CoScholasticGradeResponse]:

        records = []
        for g in payload.grades:
            records.append(
                {
                    "student_id": g.student_id,
                    "co_scholastic_area_id": g.co_scholastic_area_id,
                    "grade_obtained": g.grade_obtained,
                    "remarks": g.remarks,

                    # CRITICAL FIX
                    "academic_year_id": payload.academic_year_id,
                    "exam_id": payload.exam_id,
                    "assessed_by": payload.assessed_by,
                }
            )

        result = await self.repo.bulk_create_grades(
            school_id,
            records,
        )
        await self.session.flush()
        logger.info(
            "Bulk created %d co_scholastic_grades school=%s",
            len(result),
            school_id,
        )
        return [CoScholasticGradeResponse.model_validate(r) for r in result]


# ======================================================================
# 25. ReportCardTemplateService
# ======================================================================


class ReportCardTemplateService:
    """Business logic for report card template management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ReportCardTemplateRepository(session)

    async def get_template(
        self, template_id: int, school_id: int,
    ) -> ReportCardTemplateResponse:
        obj = await self.repo.get_template(template_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ReportCardTemplate",
                resource_id=str(template_id),
            )
        return ReportCardTemplateResponse.model_validate(obj)

    async def get_default_template(
        self, school_id: int, academic_year_id: int | None = None,
    ) -> ReportCardTemplateResponse:
        obj = await self.repo.get_default_template(school_id, academic_year_id=academic_year_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ReportCardTemplate",
                resource_id="default",
            )
        return ReportCardTemplateResponse.model_validate(obj)

    async def list_templates(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ReportCardTemplateResponse]:
        rows = await self.repo.list_templates(
            school_id, is_active=is_active,
            academic_year_id=academic_year_id,
            offset=offset, limit=limit,
        )
        return [ReportCardTemplateResponse.model_validate(r) for r in rows]

    async def create_template(
        self, school_id: int, data: dict[str, Any],
    ) -> ReportCardTemplateResponse:
        obj = await self.repo.create_template(school_id, data)
        await self.session.flush()
        logger.info(
            "Created report_card_template id=%s school_id=%s name=%s",
            obj.id, school_id, obj.name,
        )
        return ReportCardTemplateResponse.model_validate(obj)

    async def update_template(
        self, template_id: int, school_id: int, updates: dict[str, Any],
    ) -> ReportCardTemplateResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_template(template_id, school_id)

        obj = await self.repo.update_template(template_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ReportCardTemplate",
                resource_id=str(template_id),
            )
        await self.session.flush()
        logger.info(
            "Updated report_card_template id=%s school_id=%s",
            template_id, school_id,
        )
        return ReportCardTemplateResponse.model_validate(obj)

    async def set_default(
        self, template_id: int, school_id: int,
    ) -> ReportCardTemplateResponse:
        obj = await self.repo.set_default(template_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ReportCardTemplate",
                resource_id=str(template_id),
            )
        await self.session.flush()
        logger.info(
            "Set default template id=%s school_id=%s", template_id, school_id,
        )
        return ReportCardTemplateResponse.model_validate(obj)

    async def delete_template(
        self, template_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_template(template_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="ReportCardTemplate",
                resource_id=str(template_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted report_card_template id=%s school_id=%s",
            template_id, school_id,
        )


# ======================================================================
# 26. StudentReportCardService
# ======================================================================


class StudentReportCardService:
    """Business logic for student report card generation and publishing."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StudentReportCardRepository(session)
        self._template_repo = ReportCardTemplateRepository(session)

    async def get_report(
        self, report_id: int, school_id: int,
    ) -> StudentReportCardResponse:
        obj = await self.repo.get_report(report_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="StudentReportCard",
                resource_id=str(report_id),
            )
        return StudentReportCardResponse.model_validate(obj)

    async def get_by_student_exam(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> StudentReportCardResponse:
        obj = await self.repo.get_by_student_exam(
            student_id, exam_id, school_id,
        )
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="StudentReportCard",
                resource_id=f"student={student_id},exam={exam_id}",
            )
        return StudentReportCardResponse.model_validate(obj)

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentReportCardResponse]:
        rows = await self.repo.list_by_student(
            school_id, student_id,
            academic_year_id=academic_year_id,
            offset=offset, limit=limit,
        )
        return [StudentReportCardResponse.model_validate(r) for r in rows]

    async def list_by_class_exam(
        self,
        school_id: int,
        class_id: int,
        exam_id: int,
        *,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentReportCardResponse]:
        rows = await self.repo.list_by_class_exam(
            school_id, class_id, exam_id,
            is_published=is_published,
            offset=offset, limit=limit,
        )
        return [StudentReportCardResponse.model_validate(r) for r in rows]

    async def create_report(
        self, school_id: int, data: dict[str, Any],
    ) -> StudentReportCardResponse:
        # Validate percentage
        pct = data.get("percentage")
        if pct is not None and float(pct) > 100:
            raise InvalidDataError("percentage cannot exceed 100")

        # Validate template if provided
        template_id = data.get("template_id")
        if template_id is not None:
            t = await self._template_repo.get_template(template_id, school_id)
            if t is None:
                raise ResourceNotFoundError(
                    resource_type="ReportCardTemplate",
                    resource_id=str(template_id),
                )

        obj = await self.repo.create_report(school_id, data)
        await self.session.flush()
        logger.info(
            "Created report_card id=%s student=%s exam=%s school=%s",
            obj.id, obj.student_id, obj.exam_id, school_id,
        )
        return StudentReportCardResponse.model_validate(obj)

    async def update_report(
        self, report_id: int, school_id: int, updates: dict[str, Any],
    ) -> StudentReportCardResponse:
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_report(report_id, school_id)

        pct = filtered.get("percentage")
        if pct is not None and float(pct) > 100:
            raise InvalidDataError("percentage cannot exceed 100")

        obj = await self.repo.update_report(report_id, school_id, filtered)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="StudentReportCard",
                resource_id=str(report_id),
            )
        await self.session.flush()
        logger.info(
            "Updated report_card id=%s school_id=%s", report_id, school_id,
        )
        return StudentReportCardResponse.model_validate(obj)

    async def publish_batch(
        self,
        school_id: int,
        class_id: int,
        exam_id: int,
        published_by: UUID,
    ) -> int:
        count = await self.repo.publish_batch(
            school_id, class_id, exam_id, published_by,
        )
        await self.session.flush()
        logger.info(
            "Published %d report_cards class=%s exam=%s school=%s",
            count, class_id, exam_id, school_id,
        )
        return count

    async def compute_ranks(
        self, school_id: int, class_id: int, exam_id: int,
    ) -> int:
        count = await self.repo.compute_class_ranks(
            school_id, class_id, exam_id,
        )
        await self.session.flush()
        logger.info(
            "Computed ranks for %d reports class=%s exam=%s school=%s",
            count, class_id, exam_id, school_id,
        )
        return count

    async def delete_report(
        self, report_id: int, school_id: int,
    ) -> None:
        deleted = await self.repo.delete_report(report_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="StudentReportCard",
                resource_id=str(report_id),
            )
        await self.session.flush()
        logger.info(
            "Deleted report_card id=%s school_id=%s", report_id, school_id,
        )