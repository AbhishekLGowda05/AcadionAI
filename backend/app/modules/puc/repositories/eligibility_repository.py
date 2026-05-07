from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.modules.puc.models.eligibility_snapshot import PucEligibilitySnapshot
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucEligibilityRepository(PucScopedRepository[PucEligibilitySnapshot]):
    model = PucEligibilitySnapshot
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    async def get_latest_snapshot(
        self,
        student_id: int,
        subject_id: int,
        school_id: int,
    ) -> PucEligibilitySnapshot | None:
        stmt = (
            select(PucEligibilitySnapshot)
            .where(
                PucEligibilitySnapshot.student_id == student_id,
                PucEligibilitySnapshot.subject_id == subject_id,
                PucEligibilitySnapshot.school_id == school_id,
            )
            .order_by(
                PucEligibilitySnapshot.snapshot_date.desc(),
                PucEligibilitySnapshot.created_at.desc(),
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_student_eligibility(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucEligibilitySnapshot]:
        stmt = (
            select(PucEligibilitySnapshot)
            .where(
                PucEligibilitySnapshot.student_id == student_id,
                PucEligibilitySnapshot.academic_year_id == academic_year_id,
                PucEligibilitySnapshot.school_id == school_id,
            )
            .order_by(
                PucEligibilitySnapshot.subject_id,
                PucEligibilitySnapshot.snapshot_date.desc(),
                PucEligibilitySnapshot.created_at.desc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_create_snapshots(
        self,
        items: list[dict[str, Any]],
    ) -> list[PucEligibilitySnapshot]:
        """Batch-insert eligibility snapshots."""
        return await self.bulk_create(items)

    # ------------------------------------------------------------------
    # Snapshot history & batch (Step 22)
    # ------------------------------------------------------------------

    async def get_snapshots_for_subject(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucEligibilitySnapshot]:
        """All snapshots for one student-subject-year, ordered by date desc."""
        stmt = (
            select(PucEligibilitySnapshot)
            .where(
                PucEligibilitySnapshot.student_id == student_id,
                PucEligibilitySnapshot.subject_id == subject_id,
                PucEligibilitySnapshot.academic_year_id == academic_year_id,
                PucEligibilitySnapshot.school_id == school_id,
            )
            .order_by(
                PucEligibilitySnapshot.snapshot_date.desc(),
                PucEligibilitySnapshot.created_at.desc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_per_subject(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucEligibilitySnapshot]:
        """Return the single most recent snapshot per subject_id.

        Uses MAX(id) grouped by subject_id (id is monotonically increasing).
        """
        latest_ids = (
            select(
                func.max(PucEligibilitySnapshot.id).label("max_id"),
            )
            .where(
                PucEligibilitySnapshot.student_id == student_id,
                PucEligibilitySnapshot.academic_year_id == academic_year_id,
                PucEligibilitySnapshot.school_id == school_id,
            )
            .group_by(PucEligibilitySnapshot.subject_id)
            .subquery()
        )
        stmt = (
            select(PucEligibilitySnapshot)
            .join(latest_ids, PucEligibilitySnapshot.id == latest_ids.c.max_id)
            .order_by(PucEligibilitySnapshot.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_per_subject_batch(
        self,
        student_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucEligibilitySnapshot]:
        """Latest snapshot per (student_id, subject_id) for multiple students."""
        if not student_ids:
            return []
        latest_ids = (
            select(
                func.max(PucEligibilitySnapshot.id).label("max_id"),
            )
            .where(
                PucEligibilitySnapshot.student_id.in_(student_ids),
                PucEligibilitySnapshot.academic_year_id == academic_year_id,
                PucEligibilitySnapshot.school_id == school_id,
            )
            .group_by(
                PucEligibilitySnapshot.student_id,
                PucEligibilitySnapshot.subject_id,
            )
            .subquery()
        )
        stmt = (
            select(PucEligibilitySnapshot)
            .join(latest_ids, PucEligibilitySnapshot.id == latest_ids.c.max_id)
            .order_by(
                PucEligibilitySnapshot.student_id,
                PucEligibilitySnapshot.subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_defaulters(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None = None,
    ) -> list[PucEligibilitySnapshot]:
        """Return the latest ineligible snapshot per student-subject.

        Uses a subquery to find the most recent snapshot per (student, subject)
        and filters to only those where is_eligible = False.
        """
        # Subquery: latest snapshot id per (student_id, subject_id)
        from sqlalchemy import func

        latest_sub = (
            select(
                func.max(PucEligibilitySnapshot.id).label("max_id"),
            )
            .where(
                PucEligibilitySnapshot.school_id == school_id,
                PucEligibilitySnapshot.academic_year_id == academic_year_id,
            )
            .group_by(
                PucEligibilitySnapshot.student_id,
                PucEligibilitySnapshot.subject_id,
            )
            .subquery()
        )

        conditions = [
            PucEligibilitySnapshot.id == latest_sub.c.max_id,
            PucEligibilitySnapshot.is_eligible.is_(False),
            PucEligibilitySnapshot.school_id == school_id,
        ]
        if subject_id is not None:
            conditions.append(PucEligibilitySnapshot.subject_id == subject_id)

        stmt = (
            select(PucEligibilitySnapshot)
            .join(latest_sub, PucEligibilitySnapshot.id == latest_sub.c.max_id)
            .where(*conditions)
            .order_by(
                PucEligibilitySnapshot.student_id,
                PucEligibilitySnapshot.subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
