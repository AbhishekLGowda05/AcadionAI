"""PUC Board Exam Service — Unit Tests.

Tests all branches of PucBoardExamService using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Coverage:
    create_attempt      — success (best flag set), duplicate raises,
                          not enrolled raises
    update_attempt      — success, not found raises, no-op on empty payload
    list_attempts       — returns all
    get_best_attempt    — success, not found raises
    compute_best_attempt — success, winner already correct (no update)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.modules.puc.schemas.exam import BoardExamAttemptCreate, BoardExamAttemptUpdate
from app.modules.puc.services.exam_service import PucBoardExamService

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    make_board_exam_attempt,
    make_student_subject,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_service(mock_session) -> PucBoardExamService:
    svc = PucBoardExamService(mock_session)
    svc.exam_repo = AsyncMock()
    svc.student_subject_repo = AsyncMock()
    return svc


def _attempt_create() -> BoardExamAttemptCreate:
    return BoardExamAttemptCreate(
        student_id=STUDENT_ID,
        academic_year_id=ACADEMIC_YEAR_ID,
        subject_id=101,
        puc_year=1,
        attempt_number=1,
        theory_marks=Decimal("55"),
    )


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestPucBoardExamService:

    # ------------------------------------------------------------------
    # create_attempt
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_attempt_success_sets_best(self, mock_session):
        """Successfully creates attempt and sets is_best_attempt=True via _recompute_best."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True)
        )
        svc.exam_repo.get_attempt_by_natural_key = AsyncMock(return_value=None)
        svc.exam_repo.create = AsyncMock(
            return_value=make_board_exam_attempt(id=1, is_best_attempt=False)
        )
        # _recompute_best: get all attempts → [one attempt, not yet best]
        svc.exam_repo.get_all_attempts_for_year = AsyncMock(
            return_value=[
                make_board_exam_attempt(
                    id=1, is_best_attempt=False, total_marks=Decimal("71")
                )
            ]
        )
        svc.exam_repo.clear_best_flags = AsyncMock()
        svc.exam_repo.update = AsyncMock()
        # After commit re-fetch
        svc.exam_repo.get_by_id = AsyncMock(
            return_value=make_board_exam_attempt(id=1, is_best_attempt=True)
        )

        result = await svc.create_attempt(SCHOOL_ID, _attempt_create(), ACTOR_ID)

        assert result.is_best_attempt is True
        mock_session.commit.assert_awaited_once()
        svc.exam_repo.clear_best_flags.assert_awaited_once()
        svc.exam_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_attempt_duplicate_raises(self, mock_session):
        """DuplicateResourceError is raised when attempt already exists.

        The duplicate check happens before entering the try/except block that
        owns rollback, so rollback is not called from this path.  The exception
        propagates immediately after the duplicate is detected.
        """
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(
            return_value=make_student_subject(is_active=True)
        )
        svc.exam_repo.get_attempt_by_natural_key = AsyncMock(
            return_value=make_board_exam_attempt(id=99)
        )

        with pytest.raises(DuplicateResourceError):
            await svc.create_attempt(SCHOOL_ID, _attempt_create(), ACTOR_ID)

        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_attempt_not_enrolled_raises(self, mock_session):
        """ResourceNotFoundError is raised when student is not enrolled in the subject."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subject_by_key = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.create_attempt(SCHOOL_ID, _attempt_create(), ACTOR_ID)

        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # update_attempt
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_attempt_success(self, mock_session):
        """Successfully updates attempt marks and recomputes best."""
        svc = _make_service(mock_session)

        existing = make_board_exam_attempt(
            id=1, student_id=STUDENT_ID, subject_id=101, academic_year_id=ACADEMIC_YEAR_ID
        )
        svc.exam_repo.get_by_id = AsyncMock(side_effect=[existing, existing])
        svc.exam_repo.update = AsyncMock(return_value=None)
        svc.exam_repo.get_all_attempts_for_year = AsyncMock(return_value=[existing])
        svc.exam_repo.clear_best_flags = AsyncMock()

        payload = BoardExamAttemptUpdate(theory_marks=Decimal("60"))

        result = await svc.update_attempt(SCHOOL_ID, 1, payload, ACTOR_ID)

        mock_session.commit.assert_awaited_once()
        svc.exam_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_attempt_not_found_raises(self, mock_session):
        """ResourceNotFoundError is raised when attempt does not exist."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.update_attempt(
                SCHOOL_ID, 999, BoardExamAttemptUpdate(theory_marks=Decimal("50")), ACTOR_ID,
            )

    @pytest.mark.asyncio
    async def test_update_attempt_no_changes_returns_existing(self, mock_session):
        """Empty update payload returns existing record without any DB writes."""
        svc = _make_service(mock_session)

        existing = make_board_exam_attempt(id=1)
        svc.exam_repo.get_by_id = AsyncMock(return_value=existing)

        # BoardExamAttemptUpdate with all None fields
        payload = BoardExamAttemptUpdate()

        result = await svc.update_attempt(SCHOOL_ID, 1, payload, ACTOR_ID)

        assert result.id == 1
        svc.exam_repo.update.assert_not_awaited()
        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # list_attempts
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_attempts_returns_all(self, mock_session):
        """Returns all attempts for a student-subject-year combination."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_all_attempts_for_year = AsyncMock(
            return_value=[
                make_board_exam_attempt(id=1),
                make_board_exam_attempt(id=2, attempt_number=2),
            ]
        )

        result = await svc.list_attempts(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        assert len(result) == 2

    # ------------------------------------------------------------------
    # get_best_attempt
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_best_attempt_success(self, mock_session):
        """Returns the best attempt when one exists."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_best_attempt_for_year = AsyncMock(
            return_value=make_board_exam_attempt(id=1, is_best_attempt=True)
        )

        result = await svc.get_best_attempt(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        assert result.is_best_attempt is True

    @pytest.mark.asyncio
    async def test_get_best_attempt_not_found_raises(self, mock_session):
        """ResourceNotFoundError is raised when no best attempt exists."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_best_attempt_for_year = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_best_attempt(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

    # ------------------------------------------------------------------
    # compute_best_attempt
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_compute_best_attempt_success(self, mock_session):
        """Triggers recomputation, commits, and returns the best attempt."""
        svc = _make_service(mock_session)

        attempt = make_board_exam_attempt(id=1, is_best_attempt=False, total_marks=Decimal("71"))
        svc.exam_repo.get_all_attempts_for_year = AsyncMock(return_value=[attempt])
        svc.exam_repo.clear_best_flags = AsyncMock()
        svc.exam_repo.update = AsyncMock()
        svc.exam_repo.get_best_attempt_for_year = AsyncMock(
            return_value=make_board_exam_attempt(id=1, is_best_attempt=True)
        )

        result = await svc.compute_best_attempt(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        assert result.is_best_attempt is True
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_recompute_best_already_correct_no_update(self, mock_session):
        """When the winner is already marked best and no others have best, update is skipped."""
        svc = _make_service(mock_session)

        # winner already has is_best_attempt=True, no others
        attempt = make_board_exam_attempt(
            id=1, is_best_attempt=True, total_marks=Decimal("71"), attempt_number=1
        )
        svc.exam_repo.get_all_attempts_for_year = AsyncMock(return_value=[attempt])
        svc.exam_repo.clear_best_flags = AsyncMock()
        svc.exam_repo.update = AsyncMock()
        svc.exam_repo.get_best_attempt_for_year = AsyncMock(
            return_value=make_board_exam_attempt(id=1, is_best_attempt=True)
        )

        result = await svc.compute_best_attempt(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID, ACTOR_ID,
        )

        # _recompute_best returns early — no clear, no update
        svc.exam_repo.clear_best_flags.assert_not_awaited()
        svc.exam_repo.update.assert_not_awaited()
        # compute_best_attempt still commits its own transaction
        mock_session.commit.assert_awaited_once()
        assert result.is_best_attempt is True
