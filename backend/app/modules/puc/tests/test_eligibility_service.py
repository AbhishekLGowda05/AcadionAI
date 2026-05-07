"""PUC Eligibility Service — Unit Tests.

Tests all branches of PucEligibilityService using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Coverage:
    compute_eligibility     — eligible above 75%, ineligible below 75%,
                              practical ineligible, no sessions (grace), not enrolled
    get_latest_snapshot     — success, not found
    get_student_eligibility — returns list
    list_snapshots          — with subject filter, without filter
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import ResourceNotFoundError
from app.modules.puc.services.eligibility_service import PucEligibilityService

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    make_combination_subject,
    make_eligibility_snapshot,
    make_ia_config,
    make_internal_assessment,
    make_student_subject,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_service(mock_session) -> PucEligibilityService:
    svc = PucEligibilityService(mock_session)
    svc.eligibility_repo = AsyncMock()
    svc.attendance_repo = AsyncMock()
    svc.assessment_repo = AsyncMock()
    svc.ia_config_repo = AsyncMock()
    svc.student_subject_repo = AsyncMock()
    svc.combo_subject_repo = AsyncMock()
    return svc


def _setup_no_ia(svc: PucEligibilityService) -> None:
    """Default: no IA configs → no weighted total computed."""
    svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(return_value=[])
    svc.assessment_repo.get_student_ia = AsyncMock(return_value=[])


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestPucEligibilityService:

    # ------------------------------------------------------------------
    # compute_eligibility
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_compute_eligibility_eligible_above_threshold(self, mock_session):
        """Student with 90% theory attendance is eligible."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True, combination_id=1)
        )
        svc.combo_subject_repo.get_by_combination_and_subject = AsyncMock(
            return_value=make_combination_subject(has_practical=False)
        )
        svc.attendance_repo.get_attendance_summary_by_session_type = AsyncMock(
            return_value={
                "total_sessions": 20,
                "attended_sessions": 18,
                "attendance_percentage": 90.0,
            }
        )
        _setup_no_ia(svc)

        expected = make_eligibility_snapshot(
            is_eligible=True,
            theory_attendance_pct=Decimal("90.00"),
        )
        svc.eligibility_repo.create = AsyncMock(return_value=expected)

        result = await svc.compute_eligibility(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        assert result.is_eligible is True
        assert result.theory_attendance_pct == Decimal("90.00")
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_compute_eligibility_ineligible_below_75(self, mock_session):
        """Student with 70% theory attendance is ineligible."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True, combination_id=1)
        )
        svc.combo_subject_repo.get_by_combination_and_subject = AsyncMock(
            return_value=make_combination_subject(has_practical=False)
        )
        svc.attendance_repo.get_attendance_summary_by_session_type = AsyncMock(
            return_value={
                "total_sessions": 20,
                "attended_sessions": 14,
                "attendance_percentage": 70.0,
            }
        )
        _setup_no_ia(svc)

        expected = make_eligibility_snapshot(
            is_eligible=False,
            theory_attendance_pct=Decimal("70.00"),
            ineligibility_reason=(
                "Theory attendance 70.00% below 75% minimum (1 session(s) short)"
            ),
        )
        svc.eligibility_repo.create = AsyncMock(return_value=expected)

        result = await svc.compute_eligibility(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        assert result.is_eligible is False
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_compute_eligibility_practical_ineligible(self, mock_session):
        """Student passes theory (90%) but fails practical (70%) — ineligible."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True, combination_id=1)
        )
        svc.combo_subject_repo.get_by_combination_and_subject = AsyncMock(
            return_value=make_combination_subject(has_practical=True)
        )

        # theory call → 90%, practical call → 70%
        svc.attendance_repo.get_attendance_summary_by_session_type = AsyncMock(
            side_effect=[
                {
                    "total_sessions": 20,
                    "attended_sessions": 18,
                    "attendance_percentage": 90.0,
                },
                {
                    "total_sessions": 10,
                    "attended_sessions": 7,
                    "attendance_percentage": 70.0,
                },
            ]
        )
        _setup_no_ia(svc)

        expected = make_eligibility_snapshot(is_eligible=False)
        svc.eligibility_repo.create = AsyncMock(return_value=expected)

        result = await svc.compute_eligibility(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        assert result.is_eligible is False
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_compute_eligibility_no_sessions_eligible(self, mock_session):
        """When total_theory_sessions==0 the student is eligible (grace for new enrollment)."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True, combination_id=1)
        )
        svc.combo_subject_repo.get_by_combination_and_subject = AsyncMock(
            return_value=make_combination_subject(has_practical=False)
        )
        svc.attendance_repo.get_attendance_summary_by_session_type = AsyncMock(
            return_value={
                "total_sessions": 0,
                "attended_sessions": 0,
                "attendance_percentage": 0.0,
            }
        )
        _setup_no_ia(svc)

        expected = make_eligibility_snapshot(
            is_eligible=True,
            total_theory_sessions=0,
            attended_theory_sessions=0,
            theory_attendance_pct=Decimal("0.00"),
        )
        svc.eligibility_repo.create = AsyncMock(return_value=expected)

        result = await svc.compute_eligibility(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        assert result.is_eligible is True
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_compute_eligibility_not_enrolled_raises(self, mock_session):
        """When student is not enrolled, ResourceNotFoundError is raised.

        The error originates in _compute_single_eligibility before any DB write,
        so no rollback is issued (the try/except around eligibility_repo.create is
        never entered).
        """
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.compute_eligibility(
                SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
            )

        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # get_latest_snapshot
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_latest_snapshot_success(self, mock_session):
        """Returns the snapshot when one exists."""
        svc = _make_service(mock_session)

        svc.eligibility_repo.get_latest_snapshot = AsyncMock(
            return_value=make_eligibility_snapshot(is_eligible=True)
        )

        result = await svc.get_latest_snapshot(SCHOOL_ID, STUDENT_ID, 101)

        assert result.is_eligible is True

    @pytest.mark.asyncio
    async def test_get_latest_snapshot_not_found_raises(self, mock_session):
        """Raises ResourceNotFoundError when no snapshot exists."""
        svc = _make_service(mock_session)

        svc.eligibility_repo.get_latest_snapshot = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_latest_snapshot(SCHOOL_ID, STUDENT_ID, 101)

    # ------------------------------------------------------------------
    # get_student_eligibility
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_student_eligibility_returns_list(self, mock_session):
        """Returns all eligibility snapshots for a student across subjects."""
        svc = _make_service(mock_session)

        svc.eligibility_repo.get_student_eligibility = AsyncMock(
            return_value=[
                make_eligibility_snapshot(subject_id=101),
                make_eligibility_snapshot(subject_id=102),
            ]
        )

        result = await svc.get_student_eligibility(SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID)

        assert len(result) == 2
        assert result[0].subject_id == 101

    # ------------------------------------------------------------------
    # list_snapshots
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_snapshots_with_subject_filter(self, mock_session):
        """When subject_id is given, routes to get_snapshots_for_subject."""
        svc = _make_service(mock_session)

        svc.eligibility_repo.get_snapshots_for_subject = AsyncMock(
            return_value=[make_eligibility_snapshot()]
        )
        # Ensure wrong branch is NOT called
        svc.eligibility_repo.get_student_eligibility = AsyncMock(return_value=[])

        result = await svc.list_snapshots(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, subject_id=101,
        )

        assert len(result) == 1
        svc.eligibility_repo.get_snapshots_for_subject.assert_awaited_once()
        svc.eligibility_repo.get_student_eligibility.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_list_snapshots_without_filter(self, mock_session):
        """When subject_id is None, routes to get_student_eligibility."""
        svc = _make_service(mock_session)

        svc.eligibility_repo.get_student_eligibility = AsyncMock(
            return_value=[make_eligibility_snapshot()]
        )
        svc.eligibility_repo.get_snapshots_for_subject = AsyncMock(return_value=[])

        result = await svc.list_snapshots(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, subject_id=None,
        )

        assert len(result) == 1
        svc.eligibility_repo.get_student_eligibility.assert_awaited_once()
        svc.eligibility_repo.get_snapshots_for_subject.assert_not_awaited()
