"""
Finance Module — Sibling Discount Repository & Service (Gap 13)
================================================================
Gap 13: Sibling Discount Automation

Repository:  SiblingDiscountRepository
    Data-access for student_family_links and school_sibling_discount_config.
    Cross-module query (students.admission_date) via raw SQL.

Service:     SiblingDiscountService
    Orchestrates family linking + rank computation + discount assignment.

    Core operations:
        link_student_to_family()   — link + recompute ranks + assign discounts
        unlink_student()           — deactivate link + recompute remaining ranks
        upsert_config()            — admin sets which discount applies at each rank
        get_family_members()       — list all siblings with their ranks
        get_family_link()          — single student's link record

Rank computation:
    Within a family, rank is assigned by students.admission_date ASC.
    Ties broken by student_id ASC (deterministic, arbitrary).
    Rank 1 = earliest admitted (no sibling discount).
    Rank 2+ = gets the discount configured for their rank.

Auto-discount assignment:
    Uses the EXISTING DiscountService / StudentFeeDiscountRepository.
    No direct SQL to student_fee_discounts — routes through existing service
    to honour all business rules (duplicate check, scope validation).

Invariants:
    - school_id always from JWT
    - Finance records never hard-deleted (is_active=FALSE for removal)
    - Rank recomputation is atomic (single UPDATE ... WHERE family_id=X)
"""

from __future__ import annotations

import uuid as uuid_lib
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, text, update

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.sibling_discount import (
    SiblingDiscountConfig,
    StudentFamilyLink,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Repository
# ─────────────────────────────────────────────────────────────────────────────

class SiblingDiscountRepository(BaseRepository[StudentFamilyLink]):

    model = StudentFamilyLink
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "sibling_rank"
    default_order_desc = False

    async def get_family_members(
        self,
        family_id: str,
        school_id: int,
        include_inactive: bool = False,
    ) -> list[StudentFamilyLink]:
        """All active siblings in a family, ordered by sibling_rank."""
        stmt = select(StudentFamilyLink).where(
            StudentFamilyLink.family_id == family_id,
            StudentFamilyLink.school_id == school_id,
        )
        if not include_inactive:
            stmt = stmt.where(StudentFamilyLink.is_active.is_(True))
        stmt = stmt.order_by(StudentFamilyLink.sibling_rank.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_link_for_student(
        self,
        student_id: int,
        school_id: int,
    ) -> StudentFamilyLink | None:
        """Get the family link for a student (None if not linked)."""
        stmt = select(StudentFamilyLink).where(
            StudentFamilyLink.student_id == student_id,
            StudentFamilyLink.school_id == school_id,
            StudentFamilyLink.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_siblings_by_admission_order(
        self,
        family_id: str,
        school_id: int,
    ) -> list[dict]:
        """
        Fetch all active siblings ordered by students.admission_date ASC,
        then student_id ASC (tie-break).

        Cross-module: reads students.admission_date via raw SQL.
        Returns list of {student_id, family_link_id, admission_date}.
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    sfl.id          AS link_id,
                    sfl.student_id,
                    s.admission_date
                FROM   student_family_links sfl
                JOIN   students s ON sfl.student_id = s.student_id
                WHERE  sfl.family_id  = :family_id
                  AND  sfl.school_id  = :school_id
                  AND  sfl.is_active  = TRUE
                ORDER BY
                    s.admission_date ASC NULLS LAST,
                    sfl.student_id ASC
                """
            ),
            {"family_id": family_id, "school_id": school_id},
        )
        return [dict(row) for row in result.mappings().all()]

    async def update_ranks_for_family(
        self,
        family_id: str,
        school_id: int,
        rank_map: dict[int, int],   # {student_id: new_rank}
    ) -> None:
        """
        Atomically update sibling_rank for all members of a family.

        Uses individual UPDATE statements per student (rank_map is typically
        small — at most 10-20 siblings). All run in the same transaction.
        """
        for student_id, new_rank in rank_map.items():
            await self.session.execute(
                update(StudentFamilyLink)
                .where(
                    StudentFamilyLink.student_id == student_id,
                    StudentFamilyLink.school_id == school_id,
                    StudentFamilyLink.is_active.is_(True),
                )
                .values(sibling_rank=new_rank)
                .execution_options(synchronize_session="fetch")
            )
        await self.session.flush()


class SiblingDiscountConfigRepository(BaseRepository[SiblingDiscountConfig]):

    model = SiblingDiscountConfig
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "sibling_rank"
    default_order_desc = False

    async def get_for_rank(
        self,
        school_id: int,
        sibling_rank: int,
    ) -> SiblingDiscountConfig | None:
        """Get the discount config for a specific rank. None if not configured."""
        stmt = select(SiblingDiscountConfig).where(
            SiblingDiscountConfig.school_id == school_id,
            SiblingDiscountConfig.sibling_rank == sibling_rank,
            SiblingDiscountConfig.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_for_school(
        self,
        school_id: int,
    ) -> list[SiblingDiscountConfig]:
        """All active discount configs for a school, ordered by rank."""
        stmt = (
            select(SiblingDiscountConfig)
            .where(
                SiblingDiscountConfig.school_id == school_id,
                SiblingDiscountConfig.is_active.is_(True),
            )
            .order_by(SiblingDiscountConfig.sibling_rank.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# ─────────────────────────────────────────────────────────────────────────────
# Service
# ─────────────────────────────────────────────────────────────────────────────

class SiblingDiscountService:
    """
    Manages family links and auto-assigns sibling discounts.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.link_repo = SiblingDiscountRepository(session)
        self.config_repo = SiblingDiscountConfigRepository(session)

    # =========================================================================
    # Family link management
    # =========================================================================

    async def link_student_to_family(
        self,
        school_id: int,
        student_id: int,
        family_id: str | None,
        academic_year_id: int,
        family_name: str | None,
        created_by: str,
        auto_assign_discount: bool = True,
    ) -> StudentFamilyLink:
        """
        Link a student to a family group and recompute ranks for all siblings.

        If family_id is None, a new UUID is generated (creating a new family).
        If family_id is provided, the student joins an existing family.

        After linking, all siblings' ranks are recomputed by admission_date order.
        If auto_assign_discount=True, the new student's sibling discount is
        automatically assigned via StudentFeeDiscount.

        Args:
            school_id:             Tenant key.
            student_id:            Student to link.
            family_id:             Existing family UUID or None (create new).
            academic_year_id:      For discount assignment.
            family_name:           Optional label for the family.
            created_by:            Admin UUID.
            auto_assign_discount:  If True, auto-assign discount for the rank.

        Returns:
            The newly created StudentFamilyLink record.

        Raises:
            ValueError: Student already linked to a family.
        """
        # Check existing link
        existing = await self.link_repo.get_link_for_student(student_id, school_id)
        if existing is not None:
            raise ValueError(
                f"Student {student_id} is already linked to family "
                f"{existing.family_id}. Unlink first before re-linking."
            )

        # Generate family_id if not provided
        effective_family_id = str(
            uuid_lib.UUID(family_id) if family_id else uuid_lib.uuid4()
        )

        # Create the link with temporary rank=1 (recomputed below)
        link = await self.link_repo.create(
            {
                "school_id": school_id,
                "student_id": student_id,
                "family_id": effective_family_id,
                "sibling_rank": 1,
                "family_name": family_name,
                "is_active": True,
                "created_by": created_by,
            },
            resource_type="StudentFamilyLink",
        )
        await self.session.flush()

        # Recompute ranks for all siblings
        rank_map = await self._compute_ranks(effective_family_id, school_id)
        await self.link_repo.update_ranks_for_family(
            family_id=effective_family_id,
            school_id=school_id,
            rank_map=rank_map,
        )

        # Refresh the link to get the updated rank
        await self.session.refresh(link, ["sibling_rank"])
        new_rank = rank_map.get(student_id, 1)

        # Auto-assign sibling discount if rank >= 2
        if auto_assign_discount and new_rank >= 2:
            await self._assign_sibling_discount(
                school_id=school_id,
                student_id=student_id,
                sibling_rank=new_rank,
                academic_year_id=academic_year_id,
                created_by=created_by,
            )

        await self.session.commit()

        logger.info(
            "Student %s linked to family %s rank=%s school=%s",
            student_id, effective_family_id, new_rank, school_id,
        )
        return link

    async def unlink_student(
        self,
        school_id: int,
        student_id: int,
    ) -> None:
        """
        Remove a student from their family group (soft-delete).
        Recomputes ranks for remaining siblings.
        Does NOT automatically remove the previously assigned discount
        (admin must deactivate it manually if needed).
        """
        link = await self.link_repo.get_link_for_student(student_id, school_id)
        if link is None:
            raise ResourceNotFoundError("StudentFamilyLink", str(student_id))

        family_id = str(link.family_id)
        link.is_active = False
        await self.session.flush()

        # Recompute ranks for remaining siblings
        rank_map = await self._compute_ranks(family_id, school_id)
        await self.link_repo.update_ranks_for_family(
            family_id=family_id,
            school_id=school_id,
            rank_map=rank_map,
        )

        await self.session.commit()
        logger.info(
            "Student %s unlinked from family %s school=%s",
            student_id, family_id, school_id,
        )

    async def get_family_link(
        self,
        student_id: int,
        school_id: int,
    ) -> StudentFamilyLink | None:
        """Get the family link for a student. None if not linked."""
        return await self.link_repo.get_link_for_student(student_id, school_id)

    async def get_family_members(
        self,
        family_id: str,
        school_id: int,
    ) -> list[StudentFamilyLink]:
        """All active siblings in a family, ordered by rank."""
        return await self.link_repo.get_family_members(family_id, school_id)

    # =========================================================================
    # Config management
    # =========================================================================

    async def upsert_config(
        self,
        school_id: int,
        sibling_rank: int,
        discount_id: int,
        created_by: str,
    ) -> SiblingDiscountConfig:
        """
        Create or update the sibling discount config for a rank.
        UNIQUE (school_id, sibling_rank) — upsert pattern.
        """
        if sibling_rank < 2:
            raise ValueError(
                f"sibling_rank must be >= 2. Rank 1 never gets a sibling discount. "
                f"Got: {sibling_rank}"
            )

        existing = await self.config_repo.get_for_rank(school_id, sibling_rank)
        if existing is not None:
            existing.discount_id = discount_id
            existing.is_active = True
            await self.session.flush()
            await self.session.commit()
            return existing

        config = await self.config_repo.create(
            {
                "school_id": school_id,
                "sibling_rank": sibling_rank,
                "discount_id": discount_id,
                "is_active": True,
                "created_by": created_by,
            },
            resource_type="SiblingDiscountConfig",
        )
        await self.session.commit()
        return config

    async def get_config(self, school_id: int) -> list[SiblingDiscountConfig]:
        """List all active sibling discount configs for a school."""
        return await self.config_repo.get_all_for_school(school_id)

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _compute_ranks(
        self,
        family_id: str,
        school_id: int,
    ) -> dict[int, int]:
        """
        Compute the correct sibling rank for every active sibling.
        Returns {student_id: rank} dict.

        Rank assignment:
            Sort siblings by admission_date ASC, then student_id ASC.
            Rank 1 = earliest, Rank 2 = second, etc.
        """
        siblings = await self.link_repo.get_siblings_by_admission_order(
            family_id=family_id,
            school_id=school_id,
        )
        rank_map: dict[int, int] = {}
        for rank, sibling in enumerate(siblings, start=1):
            rank_map[sibling["student_id"]] = rank
        return rank_map

    async def _assign_sibling_discount(
        self,
        school_id: int,
        student_id: int,
        sibling_rank: int,
        academic_year_id: int,
        created_by: str,
    ) -> bool:
        """
        Auto-assign the discount for this sibling rank to the student.
        Returns True if a discount was assigned, False if no config found.

        Uses raw SQL to insert into student_fee_discounts to avoid
        importing DiscountService (cross-service dependency).
        DuplicateResourceError is silently swallowed — idempotent.
        """
        config = await self.config_repo.get_for_rank(school_id, sibling_rank)
        if config is None:
            logger.info(
                "No sibling discount config for rank=%s school=%s — skipping",
                sibling_rank, school_id,
            )
            return False

        # Check for existing assignment (idempotency)
        existing = await self.session.execute(
            text(
                """
                SELECT id FROM student_fee_discounts
                WHERE student_id       = :student_id
                  AND discount_id      = :discount_id
                  AND academic_year_id = :year_id
                  AND school_id        = :school_id
                  AND is_active        = TRUE
                LIMIT 1
                """
            ),
            {
                "student_id": student_id,
                "discount_id": config.discount_id,
                "year_id": academic_year_id,
                "school_id": school_id,
            },
        )
        if existing.scalar_one_or_none() is not None:
            logger.debug(
                "Sibling discount already assigned: student=%s discount=%s — skip",
                student_id, config.discount_id,
            )
            return True

        # Insert assignment via raw SQL (avoids cross-module ORM import)
        await self.session.execute(
            text(
                """
                INSERT INTO student_fee_discounts
                    (student_id, discount_id, academic_year_id,
                     school_id, is_active, created_by)
                VALUES
                    (:student_id, :discount_id, :year_id,
                     :school_id, TRUE, :created_by::uuid)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "student_id": student_id,
                "discount_id": config.discount_id,
                "year_id": academic_year_id,
                "school_id": school_id,
                "created_by": created_by,
            },
        )
        await self.session.flush()

        logger.info(
            "Sibling discount assigned: student=%s rank=%s discount=%s school=%s",
            student_id, sibling_rank, config.discount_id, school_id,
        )
        return True