"""PUC Enrollment Service — Step 11.

Enrolls a student into a PUC combination by atomically creating (or
reactivating) 6 ``PucStudentSubject`` records — one per combination subject.

Key invariants:
- A student may have at most one active enrollment per academic year.
- Each (school_id, student_id, academic_year_id, subject_id) is unique.
  Re-enrollment after withdrawal reactivates existing records rather than
  inserting duplicates that would violate the unique constraint.
- ``change_combination`` is a single atomic transaction: old enrollment
  withdrawn, new enrollment created.
"""

from __future__ import annotations

import datetime as dt
import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.combination_repository import PucCombinationRepository
from app.modules.puc.repositories.combination_subject_repository import (
    PucCombinationSubjectRepository,
)
from app.modules.puc.repositories.offering_student_repository import (
    PucOfferingStudentRepository,
)
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.enrollment import StudentSubjectResponse

logger = logging.getLogger(__name__)


class PucEnrollmentService:
    """Orchestrates student enrollment into PUC combinations.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.  Repositories only ``flush()``.
    """

    __slots__ = (
        "session",
        "combination_repo",
        "combo_subject_repo",
        "student_subject_repo",
        "offering_student_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.combination_repo = PucCombinationRepository(session)
        self.combo_subject_repo = PucCombinationSubjectRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)
        self.offering_student_repo = PucOfferingStudentRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def enroll_student(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        combination_id: int,
        actor_id: UUID,
    ) -> list[StudentSubjectResponse]:
        """Enroll a student into a combination.

        Creates (or reactivates) one ``PucStudentSubject`` row per combination
        subject.  The operation is atomic: all 6 rows succeed or none.

        Raises:
            ResourceNotFoundError: Combination not found.
            InvalidDataError: Combination is inactive or not sanctioned.
            InvalidDataError: Combination is at capacity.
            DuplicateResourceError: Student already has an active enrollment
                for this academic year.
        """
        logger.info(
            "PUC::EnrollmentService::enroll_student student=%d combination=%d "
            "school_id=%d actor=%s",
            student_id,
            combination_id,
            school_id,
            actor_id,
        )
        try:
            combination = await self.combination_repo.get_by_id(
                combination_id, school_id
            )
            if combination is None:
                raise ResourceNotFoundError(resource_type="PucCombination")
            if not combination.is_active:
                raise InvalidDataError(
                    message="Cannot enroll into an inactive combination.",
                    details={"combination_id": combination_id},
                )
            if not combination.is_sanctioned:
                raise InvalidDataError(
                    message="Cannot enroll into an unsanctioned combination.",
                    details={"combination_id": combination_id},
                )

            # Capacity check.
            if combination.max_students is not None:
                enrolled_count = await self.student_subject_repo.count_active_by_combination(
                    combination_id=combination_id,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
                if enrolled_count >= combination.max_students:
                    raise InvalidDataError(
                        message="Combination has reached maximum student capacity.",
                        details={
                            "combination_id": combination_id,
                            "max_students": combination.max_students,
                            "current_count": enrolled_count,
                        },
                    )

            # Duplicate enrollment check.
            active_subjects = await self.student_subject_repo.get_student_subjects(
                student_id=student_id,
                academic_year_id=academic_year_id,
                school_id=school_id,
            )
            if active_subjects:
                raise DuplicateResourceError(
                    resource_type="PucStudentSubject",
                    conflicting_field="student_id+academic_year_id",
                )

            # Load combination subjects to know which 6 subjects to enroll.
            combo_subjects = await self.combo_subject_repo.get_by_combination(
                combination_id
            )
            if not combo_subjects:
                raise InvalidDataError(
                    message="Combination has no subjects defined.",
                    details={"combination_id": combination_id},
                )

            # For each combination subject, create or reactivate the
            # PucStudentSubject row.
            created_records = []
            for cs in combo_subjects:
                record = await self._upsert_student_subject(
                    school_id=school_id,
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                    combination_id=combination_id,
                    subject_id=cs.subject_id,
                    subject_role=cs.subject_role,
                )
                created_records.append(record)

            await self.session.commit()

            logger.info(
                "PUC::EnrollmentService::enroll_student enrolled student=%d "
                "combination=%d records=%d school_id=%d",
                student_id,
                combination_id,
                len(created_records),
                school_id,
            )
            return [StudentSubjectResponse.model_validate(r) for r in created_records]

        except (DuplicateResourceError, InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EnrollmentService::enroll_student failed student=%d school_id=%d",
                student_id,
                school_id,
            )
            raise

    async def withdraw_student(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> bool:
        """Withdraw a student from their current enrollment.

        Sets ``is_active=False`` and ``withdrawn_at=now()`` on all active
        ``PucStudentSubject`` rows for this student+year.  Also deactivates
        any active ``PucOfferingStudent`` membership rows so the student is
        removed from teaching groups.

        Idempotent: returns ``True`` even if the student was not enrolled.
        """
        logger.info(
            "PUC::EnrollmentService::withdraw_student student=%d school_id=%d actor=%s",
            student_id,
            school_id,
            actor_id,
        )
        try:
            now = dt.datetime.now(dt.timezone.utc)

            # Deactivate subject rows.
            active_subjects = await self.student_subject_repo.get_student_subjects(
                student_id=student_id,
                academic_year_id=academic_year_id,
                school_id=school_id,
            )
            for ss in active_subjects:
                await self.student_subject_repo.update(
                    ss.id,
                    school_id,
                    {"is_active": False, "withdrawn_at": now},
                )

            # Cascade-deactivate offering memberships.
            active_offering_memberships = (
                await self.offering_student_repo.get_active_for_student_year(
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
            )
            for osm in active_offering_memberships:
                await self.offering_student_repo.update(
                    osm.id,
                    school_id,
                    {"is_active": False},
                )

            await self.session.commit()
            return True

        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EnrollmentService::withdraw_student failed student=%d school_id=%d",
                student_id,
                school_id,
            )
            raise

    async def get_student_enrollment(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[StudentSubjectResponse]:
        """Return active subject enrollments for a student in an academic year."""
        subjects = await self.student_subject_repo.get_student_subjects(
            student_id=student_id,
            academic_year_id=academic_year_id,
            school_id=school_id,
        )
        return [StudentSubjectResponse.model_validate(s) for s in subjects]

    async def change_combination(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        new_combination_id: int,
        actor_id: UUID,
    ) -> list[StudentSubjectResponse]:
        """Move a student from their current combination to a new one.

        Implemented as a single transaction:
        1. Withdraw from the old combination (deactivates all subject rows
           and offering memberships).
        2. Enroll in the new combination (creates / reactivates subject rows).

        If both the old and new combinations share a subject_id, the existing
        inactive row for that subject is reactivated rather than duplicated.
        """
        logger.info(
            "PUC::EnrollmentService::change_combination student=%d "
            "new_combination=%d school_id=%d actor=%s",
            student_id,
            new_combination_id,
            school_id,
            actor_id,
        )
        try:
            # Step 1: Withdraw (does not commit yet — we're in one transaction).
            now = dt.datetime.now(dt.timezone.utc)
            active_subjects = await self.student_subject_repo.get_student_subjects(
                student_id=student_id,
                academic_year_id=academic_year_id,
                school_id=school_id,
            )
            for ss in active_subjects:
                await self.student_subject_repo.update(
                    ss.id,
                    school_id,
                    {"is_active": False, "withdrawn_at": now},
                )

            active_offering_memberships = (
                await self.offering_student_repo.get_active_for_student_year(
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
            )
            for osm in active_offering_memberships:
                await self.offering_student_repo.update(
                    osm.id,
                    school_id,
                    {"is_active": False},
                )

            # Step 2: Validate and enroll in the new combination.
            combination = await self.combination_repo.get_by_id(
                new_combination_id, school_id
            )
            if combination is None:
                raise ResourceNotFoundError(resource_type="PucCombination")
            if not combination.is_active or not combination.is_sanctioned:
                raise InvalidDataError(
                    message="Target combination is inactive or not sanctioned.",
                    details={"combination_id": new_combination_id},
                )

            if combination.max_students is not None:
                enrolled_count = await self.student_subject_repo.count_active_by_combination(
                    combination_id=new_combination_id,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
                if enrolled_count >= combination.max_students:
                    raise InvalidDataError(
                        message="Target combination has reached maximum student capacity.",
                        details={"combination_id": new_combination_id},
                    )

            combo_subjects = await self.combo_subject_repo.get_by_combination(
                new_combination_id
            )

            new_records = []
            for cs in combo_subjects:
                record = await self._upsert_student_subject(
                    school_id=school_id,
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                    combination_id=new_combination_id,
                    subject_id=cs.subject_id,
                    subject_role=cs.subject_role,
                )
                new_records.append(record)

            await self.session.commit()

            logger.info(
                "PUC::EnrollmentService::change_combination done student=%d "
                "new_combination=%d school_id=%d",
                student_id,
                new_combination_id,
                school_id,
            )
            return [StudentSubjectResponse.model_validate(r) for r in new_records]

        except (InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EnrollmentService::change_combination failed student=%d school_id=%d",
                student_id,
                school_id,
            )
            raise

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _upsert_student_subject(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        combination_id: int,
        subject_id: int,
        subject_role: str,
    ):
        """Create a new PucStudentSubject row, or reactivate an existing
        inactive one.

        The unique constraint ``uq_puc_student_subject_year`` is on
        (school_id, student_id, academic_year_id, subject_id).  If a student
        was previously enrolled in a combination that shared a subject with the
        new combination, an inactive row already exists and must be reactivated
        to avoid a DB-level constraint violation.
        """
        existing = await self.student_subject_repo.get_student_subject_by_key(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            subject_id=subject_id,
        )

        if existing is not None:
            # Reactivate and point to new combination.
            await self.student_subject_repo.update(
                existing.id,
                school_id,
                {
                    "is_active": True,
                    "combination_id": combination_id,
                    "subject_role": subject_role,
                    "withdrawn_at": None,
                    "enrolled_at": dt.datetime.now(dt.timezone.utc),
                },
            )
            # Re-fetch the updated instance.
            return await self.student_subject_repo.get_by_id(existing.id, school_id)

        # No existing row — create fresh.
        return await self.student_subject_repo.create({
            "school_id": school_id,
            "student_id": student_id,
            "academic_year_id": academic_year_id,
            "combination_id": combination_id,
            "subject_id": subject_id,
            "subject_role": subject_role,
            "is_active": True,
        })


__all__ = ["PucEnrollmentService"]
