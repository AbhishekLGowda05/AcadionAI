"""Tests for PucOfferingService.

Covers: create, get, list, update, assign_student, and remove_student flows
including success paths, idempotency paths, and all expected error paths.
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.puc.services.offering_service import PucOfferingService
from app.modules.puc.schemas.enrollment import (
    SubjectOfferingCreate,
    SubjectOfferingUpdate,
    OfferingStudentCreate,
)

from .conftest import (
    SCHOOL_ID,
    ACADEMIC_YEAR_ID,
    STUDENT_ID,
    ACTOR_ID,
    make_offering,
    make_offering_student,
    make_student_subject,
    _Attr,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _offering_create_payload() -> SubjectOfferingCreate:
    return SubjectOfferingCreate(
        academic_year_id=ACADEMIC_YEAR_ID,
        subject_id=101,
        teacher_id=10,
        offering_type="theory",
        group_name="Section A",
        group_code="SEC-A",
        room_number="R101",
    )


def _make_svc(mock_session) -> PucOfferingService:
    """Build service with all repos replaced by AsyncMocks."""
    svc = PucOfferingService(mock_session)
    svc.offering_repo = AsyncMock()
    svc.offering_student_repo = AsyncMock()
    svc.student_subject_repo = AsyncMock()
    return svc


# ---------------------------------------------------------------------------
# TestPucOfferingService
# ---------------------------------------------------------------------------

class TestPucOfferingService:

    # -----------------------------------------------------------------------
    # create_offering
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_offering_success(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101)
        svc.offering_repo.create = AsyncMock(return_value=offering)
        # After commit, _get_offering_response calls get_by_id then get_students_in_offering
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.offering_repo.get_students_in_offering = AsyncMock(return_value=[])

        result = await svc.create_offering(
            school_id=SCHOOL_ID,
            payload=_offering_create_payload(),
            actor_id=ACTOR_ID,
        )

        assert result.id == 1
        assert result.subject_id == 101
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_offering_rollback_on_error(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_repo.create = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await svc.create_offering(
                school_id=SCHOOL_ID,
                payload=_offering_create_payload(),
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_called_once()

    # -----------------------------------------------------------------------
    # get_offering
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_offering_success(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=3, subject_id=101)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.offering_repo.get_students_in_offering = AsyncMock(return_value=[])

        result = await svc.get_offering(school_id=SCHOOL_ID, offering_id=3)

        assert result.id == 3

    @pytest.mark.asyncio
    async def test_get_offering_not_found_raises(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_offering(school_id=SCHOOL_ID, offering_id=99)

    # -----------------------------------------------------------------------
    # list_offerings
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_offerings_by_subject(self, mock_session):
        svc = _make_svc(mock_session)
        offerings = [make_offering(id=1), make_offering(id=2)]
        svc.offering_repo.get_offerings_by_subject = AsyncMock(return_value=offerings)
        svc.offering_repo.get_students_for_offerings = AsyncMock(
            return_value={1: [], 2: []}
        )

        result = await svc.list_offerings(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            subject_id=101,
        )

        assert len(result) == 2
        svc.offering_repo.get_offerings_by_subject.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_offerings_by_teacher(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_repo.get_teacher_offerings = AsyncMock(
            return_value=[make_offering(id=1)]
        )
        svc.offering_repo.get_students_for_offerings = AsyncMock(
            return_value={1: []}
        )

        result = await svc.list_offerings(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            teacher_id=10,
        )

        assert len(result) == 1
        svc.offering_repo.get_teacher_offerings.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_offerings_all(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_repo.list = AsyncMock(return_value=[make_offering(id=1)])
        svc.offering_repo.get_students_for_offerings = AsyncMock(return_value={})

        result = await svc.list_offerings(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert len(result) == 1
        svc.offering_repo.list.assert_called_once()

    # -----------------------------------------------------------------------
    # update_offering
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_offering_success(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=5)
        # First get_by_id: check existence; second: inside _get_offering_response after commit
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.offering_repo.update = AsyncMock()
        svc.offering_repo.get_students_in_offering = AsyncMock(return_value=[])

        payload = SubjectOfferingUpdate(group_name="Section B")
        result = await svc.update_offering(
            school_id=SCHOOL_ID,
            offering_id=5,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        svc.offering_repo.update.assert_called_once()
        mock_session.commit.assert_called_once()
        assert result.id == 5

    @pytest.mark.asyncio
    async def test_update_offering_not_found_raises(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_repo.get_by_id = AsyncMock(return_value=None)

        payload = SubjectOfferingUpdate(group_name="Section B")
        with pytest.raises(ResourceNotFoundError):
            await svc.update_offering(
                school_id=SCHOOL_ID,
                offering_id=99,
                payload=payload,
                actor_id=ACTOR_ID,
            )

    @pytest.mark.asyncio
    async def test_update_offering_no_op_empty_payload(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=7)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.offering_repo.get_students_in_offering = AsyncMock(return_value=[])

        # An update with no fields set → model_dump(exclude_unset=True) == {}
        payload = SubjectOfferingUpdate()
        result = await svc.update_offering(
            school_id=SCHOOL_ID,
            offering_id=7,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        svc.offering_repo.update.assert_not_called()
        assert result.id == 7

    # -----------------------------------------------------------------------
    # assign_student_to_offering
    # -----------------------------------------------------------------------

    def _assign_payload(
        self,
        offering_id: int = 1,
        student_id: int = STUDENT_ID,
        subject_id: int = 101,
        academic_year_id: int = ACADEMIC_YEAR_ID,
    ) -> OfferingStudentCreate:
        return OfferingStudentCreate(
            offering_id=offering_id,
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
        )

    @pytest.mark.asyncio
    async def test_assign_student_fresh_insert(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101)]
        )
        svc.offering_student_repo.get_by_offering_student = AsyncMock(return_value=None)
        svc.offering_student_repo.get_active_for_student_subject_year = AsyncMock(
            return_value=None
        )
        record = make_offering_student(id=1)
        svc.offering_student_repo.create = AsyncMock(return_value=record)

        result = await svc.assign_student_to_offering(
            school_id=SCHOOL_ID,
            payload=self._assign_payload(),
            actor_id=ACTOR_ID,
        )

        assert result.id == 1
        svc.offering_student_repo.create.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_student_idempotent_already_active(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101)]
        )
        existing = make_offering_student(id=5, is_active=True)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=existing
        )

        result = await svc.assign_student_to_offering(
            school_id=SCHOOL_ID,
            payload=self._assign_payload(),
            actor_id=ACTOR_ID,
        )

        assert result.id == 5
        svc.offering_student_repo.create.assert_not_called()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_assign_student_offering_inactive_raises(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, is_active=False)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.assign_student_to_offering(
                school_id=SCHOOL_ID,
                payload=self._assign_payload(),
                actor_id=ACTOR_ID,
            )

        assert "inactive" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_student_not_enrolled_in_subject(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        # Student is enrolled in subject 999, not 101
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=999)]
        )

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.assign_student_to_offering(
                school_id=SCHOOL_ID,
                payload=self._assign_payload(),
                actor_id=ACTOR_ID,
            )

        assert "not enrolled" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_student_conflict_with_different_offering(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101)]
        )
        svc.offering_student_repo.get_by_offering_student = AsyncMock(return_value=None)
        # Student already active in offering_id=99 (different from payload's 1)
        conflict_membership = make_offering_student(id=10, offering_id=99, is_active=True)
        svc.offering_student_repo.get_active_for_student_subject_year = AsyncMock(
            return_value=conflict_membership
        )

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.assign_student_to_offering(
                school_id=SCHOOL_ID,
                payload=self._assign_payload(offering_id=1),
                actor_id=ACTOR_ID,
            )

        assert "different offering" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_student_capacity_exceeded(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True, max_students=30)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101)]
        )
        svc.offering_student_repo.get_by_offering_student = AsyncMock(return_value=None)
        svc.offering_student_repo.get_active_for_student_subject_year = AsyncMock(
            return_value=None
        )
        # Current count equals max_students → capacity exceeded
        svc.offering_student_repo.count_active_in_offering = AsyncMock(return_value=30)

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.assign_student_to_offering(
                school_id=SCHOOL_ID,
                payload=self._assign_payload(),
                actor_id=ACTOR_ID,
            )

        assert "capacity" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_student_reactivates_inactive_record(self, mock_session):
        svc = _make_svc(mock_session)
        offering = make_offering(id=1, subject_id=101, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101)]
        )
        # Existing record is inactive — will be reactivated
        inactive_record = make_offering_student(id=3, is_active=False)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=inactive_record
        )
        svc.offering_student_repo.get_active_for_student_subject_year = AsyncMock(
            return_value=None
        )
        svc.offering_student_repo.update = AsyncMock()
        reactivated = make_offering_student(id=3, is_active=True)
        svc.offering_student_repo.get_by_id = AsyncMock(return_value=reactivated)

        result = await svc.assign_student_to_offering(
            school_id=SCHOOL_ID,
            payload=self._assign_payload(),
            actor_id=ACTOR_ID,
        )

        svc.offering_student_repo.update.assert_called_once()
        mock_session.commit.assert_called_once()
        assert result.id == 3

    # -----------------------------------------------------------------------
    # remove_student_from_offering
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_remove_student_success(self, mock_session):
        svc = _make_svc(mock_session)
        record = make_offering_student(id=1, is_active=True)
        svc.offering_student_repo.get_by_id = AsyncMock(return_value=record)
        svc.offering_student_repo.update = AsyncMock()

        result = await svc.remove_student_from_offering(
            school_id=SCHOOL_ID,
            offering_student_id=1,
            actor_id=ACTOR_ID,
        )

        assert result is True
        svc.offering_student_repo.update.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_remove_student_already_inactive_idempotent(self, mock_session):
        svc = _make_svc(mock_session)
        record = make_offering_student(id=2, is_active=False)
        svc.offering_student_repo.get_by_id = AsyncMock(return_value=record)

        result = await svc.remove_student_from_offering(
            school_id=SCHOOL_ID,
            offering_student_id=2,
            actor_id=ACTOR_ID,
        )

        assert result is True
        svc.offering_student_repo.update.assert_not_called()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_remove_student_not_found_raises(self, mock_session):
        svc = _make_svc(mock_session)
        svc.offering_student_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.remove_student_from_offering(
                school_id=SCHOOL_ID,
                offering_student_id=999,
                actor_id=ACTOR_ID,
            )
