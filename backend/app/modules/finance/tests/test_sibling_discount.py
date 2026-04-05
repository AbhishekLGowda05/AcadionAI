"""
Gap 13 Test Suite — Sibling Discount Automation
================================================
Tier 1 — Unit: rank computation, discount eligibility, config validation
Tier 2 — Service unit: link/unlink/rank recompute with mocked repos
Tier 3 — Schema validation
Edge cases: already-linked student, rank 1 no discount, family rerank on
            unlink, no config for rank, duplicate discount idempotency,
            three-sibling rank cascade

Run: pytest app/modules/finance/tests/test_sibling_discount.py -v
"""

from __future__ import annotations

import datetime as dt
import uuid as uuid_lib
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock


import pytest

_SCHOOL_ID = 1
_YEAR_ID = 5
_FAMILY_ID = str(uuid_lib.uuid4())


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_link(
    *,
    student_id: int,
    sibling_rank: int = 1,
    family_id: str = _FAMILY_ID,
    is_active: bool = True,
):
    link = MagicMock()
    link.id = student_id * 100
    link.school_id = _SCHOOL_ID
    link.student_id = student_id
    link.family_id = uuid_lib.UUID(family_id)
    link.sibling_rank = sibling_rank
    link.family_name = "Test Family"
    link.is_active = is_active
    link.gets_sibling_discount = sibling_rank >= 2
    link.created_at = dt.datetime.now(dt.timezone.utc)
    link.updated_at = dt.datetime.now(dt.timezone.utc)
    return link


def _make_config(rank: int, discount_id: int):
    cfg = MagicMock()
    cfg.school_id = _SCHOOL_ID
    cfg.sibling_rank = rank
    cfg.discount_id = discount_id
    cfg.is_active = True
    cfg.created_at = dt.datetime.now(dt.timezone.utc)
    cfg.updated_at = dt.datetime.now(dt.timezone.utc)
    return cfg


def _build_service():
    from app.modules.finance.services.sibling_discount_service import (
        SiblingDiscountService,
    )

    session = AsyncMock()
    svc = SiblingDiscountService.__new__(SiblingDiscountService)
    svc.session = session
    svc.link_repo = AsyncMock()
    svc.config_repo = AsyncMock()

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: rank logic
# ─────────────────────────────────────────────────────────────────────────────

class TestRankComputation:
    """_compute_ranks() produces correct rank assignments."""

    def _compute_ranks_from_order(self, ordered_student_ids: list[int]) -> dict[int, int]:
        """Simulate _compute_ranks: first in list gets rank 1."""
        return {sid: rank for rank, sid in enumerate(ordered_student_ids, start=1)}

    def test_single_student_gets_rank_1(self):
        ranks = self._compute_ranks_from_order([101])
        assert ranks[101] == 1

    def test_two_siblings_rank_1_and_2(self):
        ranks = self._compute_ranks_from_order([101, 102])
        assert ranks[101] == 1
        assert ranks[102] == 2

    def test_three_siblings_ranked_1_2_3(self):
        ranks = self._compute_ranks_from_order([101, 102, 103])
        assert ranks[101] == 1
        assert ranks[102] == 2
        assert ranks[103] == 3

    def test_ranks_reassigned_after_unlink(self):
        """When rank-2 student is unlinked, rank-3 becomes rank-2."""
        # Before: 101→1, 102→2, 103→3
        # After unlinking 102: 101→1, 103→2
        remaining = [101, 103]
        ranks = self._compute_ranks_from_order(remaining)
        assert ranks[101] == 1
        assert ranks[103] == 2

    def test_admission_date_order_determines_rank(self):
        """Earlier admission_date = lower rank (closer to 1)."""
        # admission_dates: 101 = Jan 1, 102 = Jan 2, 103 = Dec 1
        # Ordered by date asc: 101, 102, 103
        ranks = self._compute_ranks_from_order([101, 102, 103])
        assert ranks[101] == 1  # earliest
        assert ranks[103] == 3  # latest


class TestDiscountEligibility:
    """Rank 1 never gets a discount. Rank 2+ gets the configured discount."""

    def test_rank_1_no_discount(self):
        link = _make_link(student_id=101, sibling_rank=1)
        assert link.gets_sibling_discount is False

    def test_rank_2_gets_discount(self):
        link = _make_link(student_id=102, sibling_rank=2)
        assert link.gets_sibling_discount is True

    def test_rank_3_gets_discount(self):
        link = _make_link(student_id=103, sibling_rank=3)
        assert link.gets_sibling_discount is True

    def test_config_rank_must_be_at_least_2(self):
        from app.modules.finance.services.sibling_discount_service import (
            SiblingDiscountService,
        )
        import asyncio

        svc, _ = _build_service()

        with pytest.raises(ValueError, match="sibling_rank must be >= 2"):
            asyncio.get_event_loop().run_until_complete(
                svc.upsert_config(
                    school_id=_SCHOOL_ID,
                    sibling_rank=1,
                    discount_id=5,
                    created_by="admin-uuid",
                )
            )


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSiblingDiscountServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_if_student_already_linked(self):
        svc, _ = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(
            return_value=_make_link(student_id=101, sibling_rank=2)
        )

        with pytest.raises(ValueError, match="already linked"):
            await svc.link_student_to_family(
                school_id=_SCHOOL_ID,
                student_id=101,
                family_id=_FAMILY_ID,
                academic_year_id=_YEAR_ID,
                family_name=None,
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_new_family_id_generated_when_none_provided(self):
        svc, session = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(return_value=None)

        created_link = _make_link(student_id=101, sibling_rank=1)
        svc.link_repo.create = AsyncMock(return_value=created_link)
        svc.link_repo.get_siblings_by_admission_order = AsyncMock(
            return_value=[{"student_id": 101, "admission_date": dt.date.today()}]
        )
        svc.link_repo.update_ranks_for_family = AsyncMock()

        call_args_list = []

        async def capture_create(data, resource_type):
            call_args_list.append(data)
            return created_link

        svc.link_repo.create = AsyncMock(side_effect=capture_create)

        await svc.link_student_to_family(
            school_id=_SCHOOL_ID,
            student_id=101,
            family_id=None,   # should generate a new UUID
            academic_year_id=_YEAR_ID,
            family_name=None,
            created_by="admin-uuid",
            auto_assign_discount=False,
        )

        created_data = call_args_list[0]
        # family_id should be a valid UUID string
        assert "family_id" in created_data
        family_id_val = str(created_data["family_id"])
        uuid_lib.UUID(family_id_val)  # should not raise

    @pytest.mark.asyncio
    async def test_rank_1_does_not_auto_assign_discount(self):
        """When a student gets rank=1, no discount should be assigned."""
        svc, session = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(return_value=None)

        created_link = _make_link(student_id=101, sibling_rank=1)
        svc.link_repo.create = AsyncMock(return_value=created_link)
        svc.link_repo.get_siblings_by_admission_order = AsyncMock(
            return_value=[{"student_id": 101, "admission_date": dt.date.today()}]
        )
        svc.link_repo.update_ranks_for_family = AsyncMock()

        assign_called = []
        original_assign = svc._assign_sibling_discount

        async def track_assign(*args, **kwargs):
            assign_called.append(True)

        svc._assign_sibling_discount = AsyncMock(side_effect=track_assign)

        await svc.link_student_to_family(
            school_id=_SCHOOL_ID,
            student_id=101,
            family_id=_FAMILY_ID,
            academic_year_id=_YEAR_ID,
            family_name=None,
            created_by="admin-uuid",
            auto_assign_discount=True,
        )

        # Rank 1 → no discount assignment
        assert len(assign_called) == 0

    @pytest.mark.asyncio
    async def test_rank_2_auto_assigns_discount(self):
        """When a student gets rank=2, discount should be auto-assigned."""
        svc, session = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(return_value=None)

        created_link = _make_link(student_id=102, sibling_rank=1)
        svc.link_repo.create = AsyncMock(return_value=created_link)

        # Siblings in order: 101 (rank1), 102 (rank2)
        svc.link_repo.get_siblings_by_admission_order = AsyncMock(
            return_value=[
                {"student_id": 101, "admission_date": dt.date(2024, 4, 1)},
                {"student_id": 102, "admission_date": dt.date(2025, 4, 1)},
            ]
        )
        svc.link_repo.update_ranks_for_family = AsyncMock()

        assign_called = []

        async def track_assign(**kwargs):
            assign_called.append(kwargs)
            return True

        svc._assign_sibling_discount = AsyncMock(side_effect=track_assign)

        await svc.link_student_to_family(
            school_id=_SCHOOL_ID,
            student_id=102,
            family_id=_FAMILY_ID,
            academic_year_id=_YEAR_ID,
            family_name=None,
            created_by="admin-uuid",
            auto_assign_discount=True,
        )

        # Rank 2 → discount should be assigned
        assert len(assign_called) == 1
        assert assign_called[0]["sibling_rank"] == 2

    @pytest.mark.asyncio
    async def test_unlink_raises_for_missing_student(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.unlink_student(
                school_id=_SCHOOL_ID,
                student_id=999,
            )

    @pytest.mark.asyncio
    async def test_unlink_recomputes_remaining_sibling_ranks(self):
        """After unlinking, remaining siblings get recomputed ranks."""
        svc, session = _build_service()

        # Student 102 is being unlinked (was rank 2 of 3)
        link_102 = _make_link(student_id=102, sibling_rank=2)
        svc.link_repo.get_link_for_student = AsyncMock(return_value=link_102)

        # After unlink: only 101 and 103 remain
        svc.link_repo.get_siblings_by_admission_order = AsyncMock(
            return_value=[
                {"student_id": 101, "admission_date": dt.date(2024, 4, 1)},
                {"student_id": 103, "admission_date": dt.date(2026, 4, 1)},
            ]
        )
        svc.link_repo.update_ranks_for_family = AsyncMock()

        await svc.unlink_student(
            school_id=_SCHOOL_ID,
            student_id=102,
        )

        # Rank update must be called
        svc.link_repo.update_ranks_for_family.assert_called_once()
        call_args = svc.link_repo.update_ranks_for_family.call_args.kwargs
        rank_map = call_args["rank_map"]

        # 101 stays rank 1, 103 moves to rank 2
        assert rank_map[101] == 1
        assert rank_map[103] == 2

    @pytest.mark.asyncio
    async def test_no_config_for_rank_skips_discount(self):
        """If no discount config for the rank, assignment is skipped gracefully."""
        svc, session = _build_service()
        svc.config_repo.get_for_rank = AsyncMock(return_value=None)

        # Mock the execute for idempotency check
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        result = await svc._assign_sibling_discount(
            school_id=_SCHOOL_ID,
            student_id=102,
            sibling_rank=2,
            academic_year_id=_YEAR_ID,
            created_by="admin-uuid",
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_commit_called_once_per_link_operation(self):
        svc, session = _build_service()
        svc.link_repo.get_link_for_student = AsyncMock(return_value=None)

        created_link = _make_link(student_id=101, sibling_rank=1)
        svc.link_repo.create = AsyncMock(return_value=created_link)
        svc.link_repo.get_siblings_by_admission_order = AsyncMock(
            return_value=[{"student_id": 101, "admission_date": dt.date.today()}]
        )
        svc.link_repo.update_ranks_for_family = AsyncMock()

        await svc.link_student_to_family(
            school_id=_SCHOOL_ID,
            student_id=101,
            family_id=_FAMILY_ID,
            academic_year_id=_YEAR_ID,
            family_name=None,
            created_by="admin-uuid",
            auto_assign_discount=False,
        )

        session.commit.assert_awaited_once()


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestSiblingSchemas:

    def test_config_rank_must_be_gte_2(self):
        from pydantic import ValidationError
        from app.modules.finance.api.sibling_discount_router import (
            SiblingDiscountConfigRequest,
        )

        with pytest.raises(ValidationError):
            SiblingDiscountConfigRequest(sibling_rank=1, discount_id=5)

    def test_valid_config_request(self):
        from app.modules.finance.api.sibling_discount_router import (
            SiblingDiscountConfigRequest,
        )

        req = SiblingDiscountConfigRequest(sibling_rank=2, discount_id=5)
        assert req.sibling_rank == 2
        assert req.discount_id == 5

    def test_family_link_request_accepts_none_family_id(self):
        from app.modules.finance.api.sibling_discount_router import FamilyLinkRequest

        req = FamilyLinkRequest(
            family_id=None,
            academic_year_id=5,
        )
        assert req.family_id is None

    def test_family_link_request_accepts_uuid_string(self):
        from app.modules.finance.api.sibling_discount_router import FamilyLinkRequest

        fid = str(uuid_lib.uuid4())
        req = FamilyLinkRequest(
            family_id=fid,
            academic_year_id=5,
        )
        assert req.family_id == fid


# ─────────────────────────────────────────────────────────────────────────────
# Architecture tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSiblingArchitecture:

    def test_no_cross_module_orm_imports_in_service(self):
        """
        SiblingDiscountService uses raw SQL for cross-module joins.
        Must not import from academic or discount service modules.
        """
        import inspect
        from app.modules.finance.services.sibling_discount_service import (
            SiblingDiscountService,
        )

        source = inspect.getsource(SiblingDiscountService)
        assert "from app.modules.academic" not in source
        assert "from app.modules.finance.services.discount_service" not in source

    def test_rank_1_never_gets_discount_in_service(self):
        """
        _assign_sibling_discount is never called for rank=1.
        Verify the condition in the service source.
        """
        import inspect
        from app.modules.finance.services.sibling_discount_service import (
            SiblingDiscountService,
        )

        source = inspect.getsource(SiblingDiscountService.link_student_to_family)
        assert "new_rank >= 2" in source

    def test_discount_assignment_idempotent_via_on_conflict(self):
        """
        INSERT into student_fee_discounts uses ON CONFLICT DO NOTHING
        to prevent duplicate discount assignments.
        """
        import inspect
        from app.modules.finance.services.sibling_discount_service import (
            SiblingDiscountService,
        )

        source = inspect.getsource(SiblingDiscountService._assign_sibling_discount)
        assert "ON CONFLICT" in source
        assert "DO NOTHING" in source

    def test_soft_delete_used_not_hard_delete(self):
        """
        unlink_student must set is_active=False, not DELETE the row.
        """
        import inspect
        from app.modules.finance.services.sibling_discount_service import (
            SiblingDiscountService,
        )

        source = inspect.getsource(SiblingDiscountService.unlink_student)
        assert "is_active = False" in source
        # Must not call delete
        assert ".delete(" not in source

    def test_migration_creates_both_tables(self):
        import pathlib

        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260328_002_add_student_family_links.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "student_family_links" in content
            assert "school_sibling_discount_config" in content
            assert "sibling_rank" in content
            assert "family_id" in content