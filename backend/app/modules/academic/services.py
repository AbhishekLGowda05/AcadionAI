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

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.modules.academic.repositories import (
    ClassPeriodRepository,
    ClassRepository,
    ClassSubjectRepository,
    StreamRepository,
    StreamSubjectRepository,
    SubjectRepository,
)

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
    ) -> dict[str, Any]:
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
        return stream

    async def list_streams(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list:
        """List streams for a school."""
        return await self.repo.list_streams(
            school_id=school_id,
            limit=limit,
            offset=offset,
            is_active=is_active,
        )

    async def create_stream(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
        """
        Create a new stream.

        Business rules:
        - If ``code`` is provided, it must be unique within the school.

        Raises:
            DuplicateResourceError: If the code already exists.
        """
        stream = await self.repo.create_stream(school_id, data)
        await self.session.commit()
        logger.info(
            "Created stream id=%s school_id=%s code=%s",
            stream.id, school_id, stream.code,
        )
        return stream

    async def update_stream(
        self, stream_id: int, school_id: int, updates: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info("Updated stream id=%s school_id=%s", stream_id, school_id)
        return stream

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
        await self.session.commit()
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
    ) -> Any:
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
        return subject

    async def list_subjects(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
        is_compulsory: bool | None = None,
        category: str | None = None,
    ) -> list:
        """List subjects for a school with optional filters."""
        return await self.repo.list_subjects(
            school_id=school_id,
            limit=limit,
            offset=offset,
            is_active=is_active,
            is_compulsory=is_compulsory,
            category=category,
        )

    async def create_subject(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
        """
        Create a new subject.

        Business rules:
        - If ``short_code`` is provided, it must be unique within the school.

        Raises:
            DuplicateResourceError: If the short code already exists.
        """
        subject = await self.repo.create_subject(school_id, data)
        await self.session.commit()
        logger.info(
            "Created subject id=%s school_id=%s code=%s",
            subject.subject_id, school_id, subject.short_code,
        )
        return subject

    async def update_subject(
        self, subject_id: int, school_id: int, updates: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info("Updated subject id=%s school_id=%s", subject_id, school_id)
        return subject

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
        await self.session.commit()
        logger.info("Deleted subject id=%s school_id=%s", subject_id, school_id)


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
    ) -> list:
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
        return await self.repo.list_by_stream(stream_id)

    async def create_mapping(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info(
            "Created stream-subject mapping stream_id=%s subject_id=%s",
            data["stream_id"], data["subject_id"],
        )
        return mapping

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

        deleted = await self.repo.delete_mapping(stream_id, subject_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="StreamSubject",
                resource_id=f"{stream_id},{subject_id}",
            )
        await self.session.commit()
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
    ) -> Any:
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
        return cls

    async def list_classes(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        stream_id: int | None = None,
        is_active: bool | None = None,
    ) -> list:
        """List classes for a school with optional filters."""
        return await self.repo.list_classes(
            school_id=school_id,
            limit=limit,
            offset=offset,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            stream_id=stream_id,
            is_active=is_active,
        )

    async def create_class(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info(
            "Created class id=%s school_id=%s grade=%s section=%s",
            cls.class_id, school_id, cls.grade_level, cls.section,
        )
        return cls

    async def update_class(
        self, class_id: int, school_id: int, updates: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info("Updated class id=%s school_id=%s", class_id, school_id)
        return cls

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
        await self.session.commit()
        logger.info("Deleted class id=%s school_id=%s", class_id, school_id)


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
    ) -> list:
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
        return await self.repo.list_by_class(class_id)

    async def create_class_subject(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info(
            "Created class-subject mapping class_id=%s subject_id=%s",
            data["class_id"], data["subject_id"],
        )
        return mapping

    async def update_class_subject(
        self, class_subject_id: int, school_id: int, updates: dict[str, Any],
    ) -> Any:
        """
        Update a class-subject mapping.

        Validates ownership through the linked class before updating.

        Raises:
            ResourceNotFoundError: If the mapping or class does not exist.
        """
        # First get the existing mapping to verify ownership
        existing = await self.repo.get_class_subject(class_subject_id)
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
            return existing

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
        await self.session.commit()
        logger.info(
            "Updated class-subject mapping id=%s", class_subject_id,
        )
        return mapping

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
        existing = await self.repo.get_class_subject(class_subject_id)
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
        await self.session.commit()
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
    ) -> Any:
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
        return period

    async def list_periods(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        period_type: str | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list:
        """List periods for a school, ordered by sequence."""
        return await self.repo.list_periods(
            school_id=school_id,
            academic_year_id=academic_year_id,
            period_type=period_type,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )

    async def create_period(
        self, school_id: int, data: dict[str, Any],
    ) -> Any:
        """
        Create a new period slot.

        Business rules:
        - The (school, year, ordering) combination must be unique.
        - ``end_time`` must be after ``start_time`` (validated in schema).

        Raises:
            DuplicateResourceError: If the ordering slot is already taken.
        """
        period = await self.repo.create_period(school_id, data)
        await self.session.commit()
        logger.info(
            "Created period id=%s school_id=%s name=%s ordering=%s",
            period.period_id, school_id, period.name, period.ordering,
        )
        return period

    async def update_period(
        self, period_id: int, school_id: int, updates: dict[str, Any],
    ) -> Any:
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
        await self.session.commit()
        logger.info("Updated period id=%s school_id=%s", period_id, school_id)
        return period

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
        await self.session.commit()
        logger.info("Deleted period id=%s school_id=%s", period_id, school_id)