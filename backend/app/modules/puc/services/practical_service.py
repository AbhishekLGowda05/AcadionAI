"""PUC Practical Records Service (Step 20).

Manages lab experiment records, viva marks, and completion tracking
for subjects that have a practical component.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.puc.repositories.combination_subject_repository import (
    PucCombinationSubjectRepository,
)
from app.modules.puc.repositories.practical_repository import PucPracticalRepository
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.assessment import (
    PracticalRecordCreate,
    PracticalRecordResponse,
    PracticalRecordUpdate,
    PracticalSummary,
)

logger = logging.getLogger(__name__)


class PucPracticalService:
    """Manage practical experiment records.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = ("session", "practical_repo", "student_subject_repo", "combo_subject_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.practical_repo = PucPracticalRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)
        self.combo_subject_repo = PucCombinationSubjectRepository(session)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_record(
        self,
        school_id: int,
        payload: PracticalRecordCreate,
        actor_id: UUID,
    ) -> PracticalRecordResponse:
        """Create a single practical record."""
        await self._validate_practical_subject(
            school_id, payload.student_id, payload.subject_id, payload.academic_year_id,
        )

        data = payload.model_dump()
        data["school_id"] = school_id

        try:
            record = await self.practical_repo.create(data)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::PracticalService::create_record failed school_id=%d", school_id,
            )
            raise

        return PracticalRecordResponse.model_validate(record)

    async def create_records_bulk(
        self,
        school_id: int,
        payloads: list[PracticalRecordCreate],
        actor_id: UUID,
    ) -> list[PracticalRecordResponse]:
        """Batch-create practical records."""
        if not payloads:
            return []

        # Validate each unique (student_id, subject_id, academic_year_id) combination
        validated: set[tuple[int, int, int]] = set()
        for p in payloads:
            key = (p.student_id, p.subject_id, p.academic_year_id)
            if key not in validated:
                await self._validate_practical_subject(
                    school_id, p.student_id, p.subject_id, p.academic_year_id,
                )
                validated.add(key)

        items = [{"school_id": school_id, **p.model_dump()} for p in payloads]

        try:
            records = await self.practical_repo.bulk_create_records(items)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::PracticalService::create_records_bulk failed school_id=%d",
                school_id,
            )
            raise

        return [PracticalRecordResponse.model_validate(r) for r in records]

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_record(
        self,
        school_id: int,
        record_id: int,
    ) -> PracticalRecordResponse:
        """Get a single practical record by ID."""
        record = await self.practical_repo.get_by_id(record_id, school_id)
        if record is None:
            raise ResourceNotFoundError(resource_type="PucPracticalRecord")
        return PracticalRecordResponse.model_validate(record)

    async def list_records(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PracticalRecordResponse]:
        """List practical records for a student-subject-year."""
        records = await self.practical_repo.get_student_practicals(
            student_id, subject_id, academic_year_id, school_id,
        )
        # Apply pagination in Python (records are already filtered and ordered)
        paginated = records[offset:offset + limit]
        return [PracticalRecordResponse.model_validate(r) for r in paginated]

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_record(
        self,
        school_id: int,
        record_id: int,
        payload: PracticalRecordUpdate,
        actor_id: UUID,
    ) -> PracticalRecordResponse:
        """Update a practical record."""
        existing = await self.practical_repo.get_by_id(record_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucPracticalRecord")

        update_data = payload.model_dump(exclude_unset=True)
        if not update_data:
            return PracticalRecordResponse.model_validate(existing)

        # Validate marks if being updated
        new_marks = update_data.get("marks_obtained", existing.marks_obtained)
        new_max = update_data.get("max_marks", existing.max_marks)
        if new_marks is not None:
            if new_max is None:
                raise InvalidDataError(
                    message="max_marks required when marks_obtained is set.",
                )
            if new_marks > new_max:
                raise InvalidDataError(
                    message=f"marks_obtained ({new_marks}) exceeds max_marks ({new_max}).",
                )

        try:
            record = await self.practical_repo.update(record_id, school_id, update_data)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::PracticalService::update_record failed school_id=%d id=%d",
                school_id,
                record_id,
            )
            raise

        return PracticalRecordResponse.model_validate(record)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete_record(
        self,
        school_id: int,
        record_id: int,
        actor_id: UUID,
    ) -> bool:
        """Delete a practical record (idempotent)."""
        existing = await self.practical_repo.get_by_id(record_id, school_id)
        if existing is None:
            return True

        try:
            await self.practical_repo.delete(record_id, school_id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::PracticalService::delete_record failed school_id=%d id=%d",
                school_id,
                record_id,
            )
            raise

        return True

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    async def get_student_summary(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> PracticalSummary:
        """Compute practical summary for a student-subject-year."""
        records = await self.practical_repo.get_student_practicals(
            student_id, subject_id, academic_year_id, school_id,
        )

        total_experiments = len(records)
        completed_experiments = 0
        records_submitted = 0
        marks_pcts: list[Decimal] = []
        viva_total = Decimal("0.00")
        has_viva = False

        for r in records:
            if r.marks_obtained is not None:
                completed_experiments += 1
                if r.max_marks and r.max_marks > 0:
                    pct = (r.marks_obtained / r.max_marks) * 100
                    marks_pcts.append(pct)
            if r.record_submitted:
                records_submitted += 1
            if r.viva_marks is not None:
                viva_total += r.viva_marks
                has_viva = True

        average_marks_pct: Decimal | None = None
        if marks_pcts:
            average_marks_pct = (sum(marks_pcts) / len(marks_pcts)).quantize(
                Decimal("0.01"),
            )

        return PracticalSummary(
            student_id=student_id,
            subject_id=subject_id,
            total_experiments=total_experiments,
            completed_experiments=completed_experiments,
            records_submitted=records_submitted,
            average_marks_pct=average_marks_pct,
            total_viva_marks=viva_total if has_viva else None,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _validate_practical_subject(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> None:
        """Validate that student is enrolled and subject has practical component."""
        # Check enrollment
        enrollment = await self.student_subject_repo.get_student_subject_by_key(
            school_id, student_id, academic_year_id, subject_id,
        )
        if enrollment is None or not enrollment.is_active:
            raise ResourceNotFoundError(
                resource_type="PucStudentSubject",
                details={
                    "student_id": student_id,
                    "subject_id": subject_id,
                    "academic_year_id": academic_year_id,
                },
            )

        # Check has_practical
        combo_subject = await self.combo_subject_repo.get_by_combination_and_subject(
            enrollment.combination_id, subject_id,
        )
        if combo_subject is None or not combo_subject.has_practical:
            raise InvalidDataError(
                message="Subject does not have a practical component.",
                details={"subject_id": subject_id, "combination_id": enrollment.combination_id},
            )


__all__ = ["PucPracticalService"]
