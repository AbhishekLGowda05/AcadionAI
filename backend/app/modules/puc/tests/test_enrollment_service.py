"""PUC Enrollment Service — Unit Tests.

Tests all branches of PucEnrollmentService using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction.

Coverage:
    enroll_student      — success (6 fresh creates), duplicate, inactive combo,
                          unsanctioned combo, not found, capacity exceeded,
                          no subjects defined, reactivate existing subject
    withdraw_student    — success (subjects + offering memberships), idempotent
    get_student_enrollment — returns subjects, empty
    change_combination  — success, target not found, target inactive
"""

from __future__ import annotations

from unittest.mock import AsyncMock, call

import pytest

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.services.enrollment_service import PucEnrollmentService

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    SUBJECT_IDS,
    _Attr,
    make_combination,
    make_combination_subject,
    make_offering_student,
    make_student_subject,
)

# ---------------------------------------------------------------------------
# Shared helper: 6 combination-subject _Attr objects
# ---------------------------------------------------------------------------

def _six_combo_subjects(combination_id: int = 1) -> list[_Attr]:
    specs = [
        (SUBJECT_IDS[0], "part_i",  "language_1"),
        (SUBJECT_IDS[1], "part_i",  "language_2"),
        (SUBJECT_IDS[2], "part_ii", "optional_1"),
        (SUBJECT_IDS[3], "part_ii", "optional_2"),
        (SUBJECT_IDS[4], "part_ii", "optional_3"),
        (SUBJECT_IDS[5], "part_ii", "optional_4"),
    ]
    return [
        make_combination_subject(
            id=i + 1,
            combination_id=combination_id,
            subject_id=sid,
            part=part,
            subject_role=role,
        )
        for i, (sid, part, role) in enumerate(specs)
    ]


# ---------------------------------------------------------------------------
# Shared helper: build per-subject student_subject records
# ---------------------------------------------------------------------------

def _six_student_subjects(combination_id: int = 1) -> list[_Attr]:
    specs = [
        (SUBJECT_IDS[0], "language_1"),
        (SUBJECT_IDS[1], "language_2"),
        (SUBJECT_IDS[2], "optional_1"),
        (SUBJECT_IDS[3], "optional_2"),
        (SUBJECT_IDS[4], "optional_3"),
        (SUBJECT_IDS[5], "optional_4"),
    ]
    return [
        make_student_subject(
            id=i + 1,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            combination_id=combination_id,
            subject_id=sid,
            subject_role=role,
            is_active=True,
        )
        for i, (sid, role) in enumerate(specs)
    ]


# ===========================================================================
# Test class
# ===========================================================================


class TestPucEnrollmentService:

    # -----------------------------------------------------------------------
    # enroll_student
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_enroll_student_success_six_subjects(self, mock_session):
        """Student enrolled fresh: 6 creates, all subject IDs match, commit once."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        combo = make_combination(id=1, is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = combo

        # No active enrollment exists yet
        svc.student_subject_repo.get_student_subjects.return_value = []

        combo_subjects = _six_combo_subjects()
        svc.combo_subject_repo.get_by_combination.return_value = combo_subjects

        # Each subject has no existing row → create path
        svc.student_subject_repo.get_student_subject_by_key.return_value = None
        created_records = [
            make_student_subject(
                id=i + 1,
                subject_id=SUBJECT_IDS[i],
                subject_role=cs.subject_role,
                is_active=True,
            )
            for i, cs in enumerate(combo_subjects)
        ]
        svc.student_subject_repo.create.side_effect = created_records

        result = await svc.enroll_student(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            combination_id=1,
            actor_id=ACTOR_ID,
        )

        assert len(result) == 6
        result_subject_ids = {r.subject_id for r in result}
        assert result_subject_ids == set(SUBJECT_IDS)
        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_duplicate_raises(self, mock_session):
        """Raises DuplicateResourceError when student already has an active enrollment."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        combo = make_combination(id=1, is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = combo

        existing_subject = make_student_subject(id=1, is_active=True)
        svc.student_subject_repo.get_student_subjects.return_value = [existing_subject]

        with pytest.raises(DuplicateResourceError):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_inactive_combination_raises(self, mock_session):
        """Raises InvalidDataError with 'inactive' when combination is inactive."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        inactive_combo = make_combination(id=1, is_active=False, is_sanctioned=True)
        svc.combination_repo.get_by_id.return_value = inactive_combo

        with pytest.raises(InvalidDataError, match="inactive"):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_unsanctioned_combination_raises(self, mock_session):
        """Raises InvalidDataError with 'unsanctioned' when combo is not sanctioned."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        unsanctioned_combo = make_combination(id=1, is_active=True, is_sanctioned=False)
        svc.combination_repo.get_by_id.return_value = unsanctioned_combo

        with pytest.raises(InvalidDataError, match="unsanctioned"):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_combination_not_found_raises(self, mock_session):
        """Raises ResourceNotFoundError when combination does not exist."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        svc.combination_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=999,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_capacity_exceeded_raises(self, mock_session):
        """Raises InvalidDataError with 'capacity' when max_students is reached."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        full_combo = make_combination(id=1, is_active=True, is_sanctioned=True, max_students=30)
        svc.combination_repo.get_by_id.return_value = full_combo
        # Current enrollment equals max_students
        svc.student_subject_repo.count_active_by_combination.return_value = 30

        with pytest.raises(InvalidDataError, match="capacity"):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_no_subjects_defined_raises(self, mock_session):
        """Raises InvalidDataError with 'no subjects' when combination has no subjects."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        combo = make_combination(id=1, is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = combo
        svc.student_subject_repo.get_student_subjects.return_value = []
        svc.combo_subject_repo.get_by_combination.return_value = []

        with pytest.raises(InvalidDataError, match="no subjects"):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enroll_student_reactivates_existing_subject(self, mock_session):
        """When an inactive row exists, update is called to reactivate it."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        combo = make_combination(id=1, is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = combo

        svc.student_subject_repo.get_student_subjects.return_value = []

        # Only one combo subject for simplicity: language_1
        cs = make_combination_subject(
            id=1, combination_id=1, subject_id=SUBJECT_IDS[0],
            part="part_i", subject_role="language_1",
        )
        svc.combo_subject_repo.get_by_combination.return_value = [cs]

        # An existing *inactive* row for this subject
        inactive_row = make_student_subject(
            id=10,
            subject_id=SUBJECT_IDS[0],
            subject_role="language_1",
            is_active=False,
        )
        svc.student_subject_repo.get_student_subject_by_key.return_value = inactive_row

        reactivated_row = make_student_subject(
            id=10,
            subject_id=SUBJECT_IDS[0],
            subject_role="language_1",
            is_active=True,
        )
        svc.student_subject_repo.update.return_value = None
        svc.student_subject_repo.get_by_id.return_value = reactivated_row

        result = await svc.enroll_student(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            combination_id=1,
            actor_id=ACTOR_ID,
        )

        # update must have been called (reactivate path)
        svc.student_subject_repo.update.assert_awaited_once()
        # create must NOT have been called
        svc.student_subject_repo.create.assert_not_awaited()
        mock_session.commit.assert_awaited_once()
        assert len(result) == 1
        assert result[0].is_active is True

    # -----------------------------------------------------------------------
    # withdraw_student
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_withdraw_student_success(self, mock_session):
        """Active subjects and offering memberships are deactivated; commit called."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        active_subjects = [
            make_student_subject(id=1, is_active=True),
            make_student_subject(id=2, is_active=True),
        ]
        svc.student_subject_repo.get_student_subjects.return_value = active_subjects

        active_memberships = [make_offering_student(id=1, is_active=True)]
        svc.offering_student_repo.get_active_for_student_year.return_value = active_memberships

        svc.student_subject_repo.update.return_value = None
        svc.offering_student_repo.update.return_value = None

        result = await svc.withdraw_student(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            actor_id=ACTOR_ID,
        )

        assert result is True
        # update called once per active subject (2) + once per offering membership (1) = 3 total
        assert svc.student_subject_repo.update.await_count == 2
        assert svc.offering_student_repo.update.await_count == 1
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_withdraw_student_idempotent_no_active_records(self, mock_session):
        """Returns True even when student has no active subjects or memberships."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        svc.student_subject_repo.get_student_subjects.return_value = []
        svc.offering_student_repo.get_active_for_student_year.return_value = []

        result = await svc.withdraw_student(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            actor_id=ACTOR_ID,
        )

        assert result is True
        svc.student_subject_repo.update.assert_not_awaited()
        svc.offering_student_repo.update.assert_not_awaited()
        # Commit is still called even with no work (service always commits on success)
        mock_session.commit.assert_awaited_once()

    # -----------------------------------------------------------------------
    # get_student_enrollment
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_student_enrollment_returns_subjects(self, mock_session):
        """Returns 6 StudentSubjectResponse objects when 6 subjects are active."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        subjects = _six_student_subjects()
        svc.student_subject_repo.get_student_subjects.return_value = subjects

        result = await svc.get_student_enrollment(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert len(result) == 6
        svc.student_subject_repo.get_student_subjects.assert_awaited_once_with(
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            school_id=SCHOOL_ID,
        )

    @pytest.mark.asyncio
    async def test_get_student_enrollment_empty(self, mock_session):
        """Returns empty list when student has no active enrollment."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        svc.student_subject_repo.get_student_subjects.return_value = []

        result = await svc.get_student_enrollment(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result == []

    # -----------------------------------------------------------------------
    # change_combination
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_change_combination_success(self, mock_session):
        """Old subjects are withdrawn, new combination enrolled atomically."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        # Old subjects to withdraw
        old_subjects = _six_student_subjects(combination_id=1)
        old_membership = make_offering_student(id=1, is_active=True)

        # After withdrawal call, no more active subjects (get_student_subjects used in
        # change_combination for the withdraw step)
        svc.student_subject_repo.get_student_subjects.return_value = old_subjects
        svc.offering_student_repo.get_active_for_student_year.return_value = [old_membership]

        # New combination
        new_combo = make_combination(id=2, is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = new_combo

        new_combo_subjects = _six_combo_subjects(combination_id=2)
        svc.combo_subject_repo.get_by_combination.return_value = new_combo_subjects

        # Each new subject has no existing row → fresh create
        svc.student_subject_repo.get_student_subject_by_key.return_value = None
        new_records = [
            make_student_subject(
                id=i + 10,
                subject_id=SUBJECT_IDS[i],
                subject_role=cs.subject_role,
                combination_id=2,
                is_active=True,
            )
            for i, cs in enumerate(new_combo_subjects)
        ]
        svc.student_subject_repo.create.side_effect = new_records
        svc.student_subject_repo.update.return_value = None
        svc.offering_student_repo.update.return_value = None

        result = await svc.change_combination(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            new_combination_id=2,
            actor_id=ACTOR_ID,
        )

        assert len(result) == 6
        # Commit called exactly once for the entire atomic operation
        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_change_combination_target_not_found(self, mock_session):
        """Raises ResourceNotFoundError and rolls back when new combo not found."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        # Old withdrawal step (may be empty — change_combination withdraws first)
        svc.student_subject_repo.get_student_subjects.return_value = []
        svc.offering_student_repo.get_active_for_student_year.return_value = []

        # New combination does not exist
        svc.combination_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await svc.change_combination(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                new_combination_id=999,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_change_combination_target_inactive_raises(self, mock_session):
        """Raises InvalidDataError and rolls back when target combo is inactive."""
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        svc.student_subject_repo.get_student_subjects.return_value = []
        svc.offering_student_repo.get_active_for_student_year.return_value = []

        inactive_new_combo = make_combination(
            id=2, is_active=False, is_sanctioned=True
        )
        svc.combination_repo.get_by_id.return_value = inactive_new_combo

        with pytest.raises(InvalidDataError):
            await svc.change_combination(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                new_combination_id=2,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()
