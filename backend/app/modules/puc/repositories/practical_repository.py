from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.modules.puc.models.practical_record import PucPracticalRecord
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucPracticalRepository(PucScopedRepository[PucPracticalRecord]):
    model = PucPracticalRecord
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    async def get_student_practicals(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucPracticalRecord]:
        """Return all practical records for a student-subject-year."""
        stmt = (
            select(PucPracticalRecord)
            .where(
                PucPracticalRecord.school_id == school_id,
                PucPracticalRecord.student_id == student_id,
                PucPracticalRecord.subject_id == subject_id,
                PucPracticalRecord.academic_year_id == academic_year_id,
            )
            .order_by(PucPracticalRecord.experiment_number.asc().nulls_last())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_create_records(
        self,
        items: list[dict[str, Any]],
    ) -> list[PucPracticalRecord]:
        """Batch-insert practical records."""
        return await self.bulk_create(items)
