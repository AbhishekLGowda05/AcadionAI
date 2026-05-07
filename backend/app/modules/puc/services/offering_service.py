"""PUC Offering Service — Step 12.

Manages PUC subject offerings (teaching groups) and roster membership.

An "offering" is the unit of instruction: one subject, one teacher, one
academic year, one type (theory / practical / lab_batch).  A school may have
multiple offerings for the same subject (e.g., two Physics batches split by
capacity).

Roster invariant: a student may be in at most ONE active offering per subject
per academic year, enforced by both this service layer and the partial unique
index ``uq_puc_student_active_offering``.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.offering_repository import PucOfferingRepository
from app.modules.puc.repositories.offering_student_repository import (
    PucOfferingStudentRepository,
)
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.enrollment import (
    OfferingStudentCreate,
    OfferingStudentResponse,
    SubjectOfferingCreate,
    SubjectOfferingResponse,
    SubjectOfferingUpdate,
    OfferingStudentSummary,
)

logger = logging.getLogger(__name__)


class PucOfferingService:
    """Orchestrates offering CRUD and student roster management.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = (
        "session",
        "offering_repo",
        "offering_student_repo",
        "student_subject_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.offering_repo = PucOfferingRepository(session)
        self.offering_student_repo = PucOfferingStudentRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)

    # ------------------------------------------------------------------
    # Offering CRUD
    # ------------------------------------------------------------------

    async def create_offering(
        self,
        school_id: int,
        payload: SubjectOfferingCreate,
        actor_id: UUID,
    ) -> SubjectOfferingResponse:
        """Create a subject offering (teaching group)."""
        logger.info(
            "PUC::OfferingService::create_offering school_id=%d subject=%d actor=%s",
            school_id,
            payload.subject_id,
            actor_id,
        )
        data: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": payload.academic_year_id,
            "subject_id": payload.subject_id,
            "teacher_id": payload.teacher_id,
            "offering_type": payload.offering_type,
            "group_name": payload.group_name,
            "group_code": payload.group_code,
            "room_number": payload.room_number,
            "max_students": payload.max_students,
        }
        try:
            offering = await self.offering_repo.create(data)
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::OfferingService::create_offering failed school_id=%d",
                school_id,
            )
            raise

        return await self._get_offering_response(offering.id, school_id)

    async def get_offering(
        self,
        school_id: int,
        offering_id: int,
    ) -> SubjectOfferingResponse:
        """Fetch a single offering with enrolled student summary."""
        return await self._get_offering_response(offering_id, school_id)

    async def list_offerings(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None = None,
        teacher_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SubjectOfferingResponse]:
        """List offerings for a school+year, optionally filtered."""
        if subject_id is not None:
            raw = await self.offering_repo.get_offerings_by_subject(
                subject_id=subject_id,
                academic_year_id=academic_year_id,
                school_id=school_id,
            )
        elif teacher_id is not None:
            raw = await self.offering_repo.get_teacher_offerings(
                teacher_id=teacher_id,
                academic_year_id=academic_year_id,
                school_id=school_id,
            )
        else:
            raw = await self.offering_repo.list(
                school_id,
                filters={"academic_year_id": academic_year_id},
                limit=limit,
                offset=offset,
            )

        # Fix 5: Load all roster members for the full offering list in ONE query
        # instead of one query per offering (was N+1).
        offering_ids = [o.id for o in raw]
        students_by_offering = await self.offering_repo.get_students_for_offerings(
            offering_ids=offering_ids,
            school_id=school_id,
        )
        return [
            _build_offering_response(offering, students_by_offering.get(offering.id, []))
            for offering in raw
        ]

    async def update_offering(
        self,
        school_id: int,
        offering_id: int,
        payload: SubjectOfferingUpdate,
        actor_id: UUID,
    ) -> SubjectOfferingResponse:
        """Update mutable fields of an offering."""
        logger.info(
            "PUC::OfferingService::update_offering id=%d school_id=%d actor=%s",
            offering_id,
            school_id,
            actor_id,
        )
        offering = await self.offering_repo.get_by_id(offering_id, school_id)
        if offering is None:
            raise ResourceNotFoundError(resource_type="PucSubjectOffering")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return await self._get_offering_response(offering_id, school_id)

        try:
            await self.offering_repo.update(offering_id, school_id, updates)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::OfferingService::update_offering failed id=%d school_id=%d",
                offering_id,
                school_id,
            )
            raise

        return await self._get_offering_response(offering_id, school_id)

    # ------------------------------------------------------------------
    # Roster management
    # ------------------------------------------------------------------

    async def assign_student_to_offering(
        self,
        school_id: int,
        payload: OfferingStudentCreate,
        actor_id: UUID,
    ) -> OfferingStudentResponse:
        """Add a student to an offering's roster.

        Enforces:
        - Offering must exist, be active, and belong to this school.
        - Student must be actively enrolled in the offering's subject for
          the offering's academic year.
        - Offering capacity (``max_students``) must not be exceeded.
        - Student may not be in another active offering for the same subject
          in the same year (partial unique index guard + service-layer check).

        Idempotent: if the student is already in this offering (``is_active``),
        returns the existing record without error.
        """
        logger.info(
            "PUC::OfferingService::assign_student offering=%d student=%d "
            "school_id=%d actor=%s",
            payload.offering_id,
            payload.student_id,
            school_id,
            actor_id,
        )
        try:
            offering = await self.offering_repo.get_by_id(
                payload.offering_id, school_id
            )
            if offering is None:
                raise ResourceNotFoundError(resource_type="PucSubjectOffering")
            if not offering.is_active:
                raise InvalidDataError(
                    message="Cannot assign student to an inactive offering.",
                    details={"offering_id": payload.offering_id},
                )

            # Verify student is enrolled in the subject for this year.
            student_subjects = await self.student_subject_repo.get_student_subjects(
                student_id=payload.student_id,
                academic_year_id=payload.academic_year_id,
                school_id=school_id,
            )
            enrolled_subject_ids = {ss.subject_id for ss in student_subjects}
            if offering.subject_id not in enrolled_subject_ids:
                raise InvalidDataError(
                    message=(
                        "Student is not enrolled in this subject. "
                        "Enroll the student in a combination that includes this subject first."
                    ),
                    details={
                        "student_id": payload.student_id,
                        "subject_id": offering.subject_id,
                        "academic_year_id": payload.academic_year_id,
                    },
                )

            # Idempotency: already in this offering?
            existing = await self.offering_student_repo.get_by_offering_student(
                offering_id=payload.offering_id,
                student_id=payload.student_id,
                school_id=school_id,
            )
            if existing is not None and existing.is_active:
                return OfferingStudentResponse.model_validate(existing)

            # Conflict: student already in a DIFFERENT active offering for this subject.
            active_membership = (
                await self.offering_student_repo.get_active_for_student_subject_year(
                    student_id=payload.student_id,
                    subject_id=offering.subject_id,
                    academic_year_id=payload.academic_year_id,
                    school_id=school_id,
                )
            )
            if active_membership is not None and active_membership.offering_id != payload.offering_id:
                raise InvalidDataError(
                    message=(
                        "Student is already assigned to a different offering for this subject. "
                        "Remove the student from the current offering first."
                    ),
                    details={
                        "student_id": payload.student_id,
                        "current_offering_id": active_membership.offering_id,
                        "requested_offering_id": payload.offering_id,
                    },
                )

            # Capacity check.
            if offering.max_students is not None:
                current_count = await self.offering_student_repo.count_active_in_offering(
                    offering_id=payload.offering_id,
                    school_id=school_id,
                )
                if current_count >= offering.max_students:
                    raise InvalidDataError(
                        message="Offering has reached maximum student capacity.",
                        details={
                            "offering_id": payload.offering_id,
                            "max_students": offering.max_students,
                            "current_count": current_count,
                        },
                    )

            # If a previous inactive record exists for (offering, student), reactivate it.
            if existing is not None and not existing.is_active:
                await self.offering_student_repo.update(
                    existing.id,
                    school_id,
                    {"is_active": True},
                )
                await self.session.commit()
                refreshed = await self.offering_student_repo.get_by_id(
                    existing.id, school_id
                )
                return OfferingStudentResponse.model_validate(refreshed)

            # Fresh insert.
            record = await self.offering_student_repo.create({
                "offering_id": payload.offering_id,
                "student_id": payload.student_id,
                "school_id": school_id,
                "subject_id": offering.subject_id,
                "academic_year_id": payload.academic_year_id,
            })
            await self.session.commit()
            return OfferingStudentResponse.model_validate(record)

        except (DuplicateResourceError, InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::OfferingService::assign_student failed offering=%d student=%d "
                "school_id=%d",
                payload.offering_id,
                payload.student_id,
                school_id,
            )
            raise

    async def remove_student_from_offering(
        self,
        school_id: int,
        offering_student_id: int,
        actor_id: UUID,
    ) -> bool:
        """Soft-remove a student from an offering roster (sets ``is_active=False``).

        Idempotent: returns ``True`` even if already inactive.
        """
        logger.info(
            "PUC::OfferingService::remove_student id=%d school_id=%d actor=%s",
            offering_student_id,
            school_id,
            actor_id,
        )
        record = await self.offering_student_repo.get_by_id(
            offering_student_id, school_id
        )
        if record is None:
            raise ResourceNotFoundError(resource_type="PucOfferingStudent")
        if not record.is_active:
            return True

        try:
            await self.offering_student_repo.update(
                offering_student_id,
                school_id,
                {"is_active": False},
            )
            await self.session.commit()
            return True
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::OfferingService::remove_student failed id=%d school_id=%d",
                offering_student_id,
                school_id,
            )
            raise

    async def bulk_assign_students(
        self,
        school_id: int,
        offering_id: int,
        student_ids: list[int],
        academic_year_id: int,
        actor_id: UUID,
    ) -> list[OfferingStudentResponse]:
        """Assign multiple students to an offering in a single operation.

        Partial success is allowed: each student is processed independently.
        Students who fail validation (not enrolled, wrong subject, at capacity)
        are silently skipped and the caller receives only the successfully
        assigned records.

        For strict all-or-nothing semantics, use ``assign_student_to_offering``
        per student within a coordinated transaction instead.
        """
        logger.info(
            "PUC::OfferingService::bulk_assign_students offering=%d count=%d "
            "school_id=%d actor=%s",
            offering_id,
            len(student_ids),
            school_id,
            actor_id,
        )
        results: list[OfferingStudentResponse] = []
        for student_id in student_ids:
            try:
                payload = OfferingStudentCreate(
                    offering_id=offering_id,
                    student_id=student_id,
                    subject_id=0,  # will be overwritten by assign_student
                    academic_year_id=academic_year_id,
                )
                result = await self.assign_student_to_offering(
                    school_id=school_id,
                    payload=payload,
                    actor_id=actor_id,
                )
                results.append(result)
            except (InvalidDataError, DuplicateResourceError, ResourceNotFoundError) as exc:
                logger.warning(
                    "PUC::OfferingService::bulk_assign_students skipping student=%d "
                    "offering=%d reason=%s school_id=%d",
                    student_id,
                    offering_id,
                    exc.message if hasattr(exc, "message") else str(exc),
                    school_id,
                )
        return results

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _get_offering_response(
        self,
        offering_id: int,
        school_id: int,
    ) -> SubjectOfferingResponse:
        offering = await self.offering_repo.get_by_id(offering_id, school_id)
        if offering is None:
            raise ResourceNotFoundError(resource_type="PucSubjectOffering")
        students = await self.offering_repo.get_students_in_offering(
            offering_id=offering_id,
            school_id=school_id,
        )
        return _build_offering_response(offering, students)


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _build_offering_response(offering, students) -> SubjectOfferingResponse:
    """Build a SubjectOfferingResponse with the enrolled_students list."""
    student_summaries = [
        OfferingStudentSummary.model_validate(s) for s in students
    ]
    data = SubjectOfferingResponse.model_validate(offering)
    # Replace the default empty list with the actual enrolled students.
    return data.model_copy(update={"enrolled_students": student_summaries})


__all__ = ["PucOfferingService"]
