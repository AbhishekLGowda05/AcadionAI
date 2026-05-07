from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select

from app.modules.puc.models.ia_config import PucIaConfig
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucIaConfigRepository(PucScopedRepository[PucIaConfig]):
    model = PucIaConfig
    pk_field = "id"
    default_order_field = "display_order"
    default_order_desc = False

    async def get_total_weightage(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None,
    ) -> Decimal:
        """Sum of weightage for active configs in a scope group."""
        conditions = [
            PucIaConfig.school_id == school_id,
            PucIaConfig.academic_year_id == academic_year_id,
            PucIaConfig.is_active.is_(True),
        ]
        if subject_id is None:
            conditions.append(PucIaConfig.subject_id.is_(None))
        else:
            conditions.append(PucIaConfig.subject_id == subject_id)

        stmt = select(func.coalesce(func.sum(PucIaConfig.weightage), 0)).where(
            *conditions
        )
        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def get_configs_for_subject_resolution(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int,
    ) -> list[PucIaConfig]:
        """Return both global (subject_id=NULL) and subject-specific configs.

        Single query for the effective config resolution logic.
        """
        stmt = (
            select(PucIaConfig)
            .where(
                PucIaConfig.school_id == school_id,
                PucIaConfig.academic_year_id == academic_year_id,
                PucIaConfig.is_active.is_(True),
                or_(
                    PucIaConfig.subject_id == subject_id,
                    PucIaConfig.subject_id.is_(None),
                ),
            )
            .order_by(PucIaConfig.display_order)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_component_key(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None,
        component_key: str,
    ) -> PucIaConfig | None:
        """Lookup a single config by its unique natural key."""
        conditions = [
            PucIaConfig.school_id == school_id,
            PucIaConfig.academic_year_id == academic_year_id,
            PucIaConfig.component_key == component_key,
        ]
        if subject_id is None:
            conditions.append(PucIaConfig.subject_id.is_(None))
        else:
            conditions.append(PucIaConfig.subject_id == subject_id)

        stmt = select(PucIaConfig).where(*conditions)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_configs_for_subjects_batch(
        self,
        school_id: int,
        academic_year_id: int,
        subject_ids: list[int],
    ) -> list[PucIaConfig]:
        """Fetch all IA configs (global + subject-specific) for multiple subjects in ONE query.

        Used by compute_all_for_student to avoid one get_configs_for_subject_resolution
        call per subject. Returns both global (subject_id=NULL) rows and subject-specific
        rows for all requested subject_ids — callers resolve overrides in-memory.
        """
        if not subject_ids:
            return []
        stmt = (
            select(PucIaConfig)
            .where(
                PucIaConfig.school_id == school_id,
                PucIaConfig.academic_year_id == academic_year_id,
                PucIaConfig.is_active.is_(True),
                or_(
                    PucIaConfig.subject_id.in_(subject_ids),
                    PucIaConfig.subject_id.is_(None),
                ),
            )
            .order_by(PucIaConfig.subject_id.nulls_first(), PucIaConfig.display_order)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
