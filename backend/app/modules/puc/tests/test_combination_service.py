"""PUC Combination Service — Unit Tests.

Tests all branches of PucCombinationService using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Coverage:
    create_combination     — success, duplicate code, duplicate subject_ids,
                             unexpected exception rollback
    get_combination        — success, not found
    list_combinations      — returns all, empty for wrong school
    update_combination     — success, not found, no-op empty payload
    deactivate_combination — success, already inactive idempotent,
                             blocked by active enrollments, not found
"""

from __future__ import annotations

from unittest.mock import AsyncMock, call

import pytest

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.schemas.combination import (
    CombinationCreate,
    CombinationSubjectCreate,
    CombinationUpdate,
)
from app.modules.puc.services.combination_service import PucCombinationService

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    make_combination,
    make_combination_subject,
)

# ---------------------------------------------------------------------------
# Helper: valid 6-subject CombinationCreate payload
# ---------------------------------------------------------------------------

def _valid_combination_create() -> CombinationCreate:
    subjects = [
        CombinationSubjectCreate(subject_id=101, part="part_i", subject_role="language_1"),
        CombinationSubjectCreate(subject_id=102, part="part_i", subject_role="language_2"),
        CombinationSubjectCreate(subject_id=103, part="part_ii", subject_role="optional_1"),
        CombinationSubjectCreate(subject_id=104, part="part_ii", subject_role="optional_2"),
        CombinationSubjectCreate(subject_id=105, part="part_ii", subject_role="optional_3"),
        CombinationSubjectCreate(subject_id=106, part="part_ii", subject_role="optional_4"),
    ]
    return CombinationCreate(
        academic_year_id=ACADEMIC_YEAR_ID,
        stream_id=1,
        code="PCMC",
        name="Physics Chemistry Maths Computer Science",
        subjects=subjects,
    )


def _six_combo_subjects(combination_id: int = 1):
    """Build 6 _Attr combination-subject objects matching the canonical payload."""
    specs = [
        (101, "part_i",  "language_1"),
        (102, "part_i",  "language_2"),
        (103, "part_ii", "optional_1"),
        (104, "part_ii", "optional_2"),
        (105, "part_ii", "optional_3"),
        (106, "part_ii", "optional_4"),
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


# ===========================================================================
# Test class
# ===========================================================================


class TestPucCombinationService:

    # -----------------------------------------------------------------------
    # create_combination
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_combination_success(self, mock_session):
        """Happy path: combo created with 6 subjects, commit called once."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo_subjects = _six_combo_subjects()
        combo_with_subjects = make_combination(id=1, combination_subjects=combo_subjects)

        svc.combination_repo.list.return_value = []
        svc.combination_repo.create.return_value = make_combination(id=1)
        svc.combo_subject_repo.bulk_create_subjects.return_value = None
        svc.combination_repo.get_by_id_with_subjects.return_value = combo_with_subjects

        payload = _valid_combination_create()
        result = await svc.create_combination(
            school_id=SCHOOL_ID,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        assert result.id == 1
        assert len(result.combination_subjects) == 6
        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_not_awaited()
        svc.combination_repo.create.assert_awaited_once()
        svc.combo_subject_repo.bulk_create_subjects.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_combination_duplicate_code_raises(self, mock_session):
        """Raises DuplicateResourceError when code already exists for the same year."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        existing_combo = make_combination(id=99, code="PCMC")
        svc.combination_repo.list.return_value = [existing_combo]

        payload = _valid_combination_create()
        with pytest.raises(DuplicateResourceError):
            await svc.create_combination(
                school_id=SCHOOL_ID,
                payload=payload,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_combination_duplicate_subject_ids_raises(self, mock_session):
        """Raises InvalidDataError when the same subject_id appears in two entries.

        Pydantic only enforces unique *roles*; the service enforces unique
        subject_ids.  We supply valid distinct roles but reuse subject_id=101.
        """
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.list.return_value = []

        # Roles are all distinct (Pydantic accepts), but subject_id 101 appears twice.
        subjects_dup = [
            CombinationSubjectCreate(subject_id=101, part="part_i",  subject_role="language_1"),
            CombinationSubjectCreate(subject_id=102, part="part_i",  subject_role="language_2"),
            CombinationSubjectCreate(subject_id=101, part="part_ii", subject_role="optional_1"),
            CombinationSubjectCreate(subject_id=104, part="part_ii", subject_role="optional_2"),
            CombinationSubjectCreate(subject_id=105, part="part_ii", subject_role="optional_3"),
            CombinationSubjectCreate(subject_id=106, part="part_ii", subject_role="optional_4"),
        ]
        payload = CombinationCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            stream_id=1,
            code="PCMC",
            name="Physics Chemistry Maths Computer Science",
            subjects=subjects_dup,
        )

        with pytest.raises(InvalidDataError):
            await svc.create_combination(
                school_id=SCHOOL_ID,
                payload=payload,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_combination_rollback_on_unexpected_error(self, mock_session):
        """Any unexpected exception triggers rollback and re-raises."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.list.return_value = []
        svc.combination_repo.create.side_effect = RuntimeError("DB exploded")

        payload = _valid_combination_create()
        with pytest.raises(RuntimeError, match="DB exploded"):
            await svc.create_combination(
                school_id=SCHOOL_ID,
                payload=payload,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    # -----------------------------------------------------------------------
    # get_combination
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_combination_success(self, mock_session):
        """Returns CombinationResponse when combo exists."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo_subjects = _six_combo_subjects()
        combo = make_combination(id=7, combination_subjects=combo_subjects)
        svc.combination_repo.get_by_id_with_subjects.return_value = combo

        result = await svc.get_combination(school_id=SCHOOL_ID, combination_id=7)

        assert result.id == 7
        svc.combination_repo.get_by_id_with_subjects.assert_awaited_once_with(7, SCHOOL_ID)

    @pytest.mark.asyncio
    async def test_get_combination_not_found_raises(self, mock_session):
        """Raises ResourceNotFoundError when repo returns None."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.get_by_id_with_subjects.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await svc.get_combination(school_id=SCHOOL_ID, combination_id=999)

    # -----------------------------------------------------------------------
    # list_combinations
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_combinations_returns_all(self, mock_session):
        """Returns all combinations when two exist."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo1 = make_combination(id=1, combination_subjects=_six_combo_subjects(1))
        combo2 = make_combination(id=2, code="CBZM", combination_subjects=_six_combo_subjects(2))
        svc.combination_repo.list_with_subjects.return_value = [combo1, combo2]

        result = await svc.list_combinations(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert len(result) == 2
        assert result[0].id == 1
        assert result[1].id == 2

    @pytest.mark.asyncio
    async def test_list_combinations_empty_for_wrong_school(self, mock_session):
        """Returns empty list and passes correct school_id=999 to repo."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.list_with_subjects.return_value = []

        result = await svc.list_combinations(
            school_id=999,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result == []
        # Verify the wrong school_id was forwarded to the repo
        call_kwargs = svc.combination_repo.list_with_subjects.call_args.kwargs
        assert call_kwargs["school_id"] == 999

    # -----------------------------------------------------------------------
    # update_combination
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_combination_success(self, mock_session):
        """Updates mutable fields and commits once."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        original_combo = make_combination(id=3)
        updated_combo = make_combination(
            id=3,
            name="Updated Name",
            combination_subjects=_six_combo_subjects(3),
        )

        svc.combination_repo.get_by_id.return_value = original_combo
        svc.combination_repo.update.return_value = None
        svc.combination_repo.get_by_id_with_subjects.return_value = updated_combo

        payload = CombinationUpdate(name="Updated Name")
        result = await svc.update_combination(
            school_id=SCHOOL_ID,
            combination_id=3,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        assert result.id == 3
        assert result.name == "Updated Name"
        mock_session.commit.assert_awaited_once()
        svc.combination_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_combination_not_found_raises(self, mock_session):
        """Raises ResourceNotFoundError when combination does not exist."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.get_by_id.return_value = None

        payload = CombinationUpdate(name="Does not matter")
        with pytest.raises(ResourceNotFoundError):
            await svc.update_combination(
                school_id=SCHOOL_ID,
                combination_id=404,
                payload=payload,
                actor_id=ACTOR_ID,
            )

    @pytest.mark.asyncio
    async def test_update_combination_no_op_empty_payload(self, mock_session):
        """When payload is all-None, no update is issued and no commit is called."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo = make_combination(id=5, combination_subjects=_six_combo_subjects(5))
        svc.combination_repo.get_by_id.return_value = combo
        # get_combination delegates to get_by_id_with_subjects
        svc.combination_repo.get_by_id_with_subjects.return_value = combo

        empty_payload = CombinationUpdate()  # all fields are None → model_dump(exclude_unset=True) == {}
        result = await svc.update_combination(
            school_id=SCHOOL_ID,
            combination_id=5,
            payload=empty_payload,
            actor_id=ACTOR_ID,
        )

        assert result.id == 5
        svc.combination_repo.update.assert_not_awaited()
        mock_session.commit.assert_not_awaited()

    # -----------------------------------------------------------------------
    # deactivate_combination
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_deactivate_combination_success(self, mock_session):
        """Active combo with zero enrollments is deactivated and returns True."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        active_combo = make_combination(id=10, is_active=True)
        svc.combination_repo.get_by_id.return_value = active_combo
        svc.student_subject_repo.count_active_by_combination.return_value = 0
        svc.combination_repo.update.return_value = None

        result = await svc.deactivate_combination(
            school_id=SCHOOL_ID,
            combination_id=10,
            actor_id=ACTOR_ID,
        )

        assert result is True
        mock_session.commit.assert_awaited_once()
        svc.combination_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_deactivate_combination_already_inactive_idempotent(self, mock_session):
        """Already-inactive combo returns True immediately without DB writes."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        inactive_combo = make_combination(id=11, is_active=False)
        svc.combination_repo.get_by_id.return_value = inactive_combo

        result = await svc.deactivate_combination(
            school_id=SCHOOL_ID,
            combination_id=11,
            actor_id=ACTOR_ID,
        )

        assert result is True
        svc.combination_repo.update.assert_not_awaited()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_deactivate_combination_blocked_by_active_enrollments(self, mock_session):
        """Raises InvalidDataError with 'active student enrollments' when count > 0."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        active_combo = make_combination(id=12, is_active=True)
        svc.combination_repo.get_by_id.return_value = active_combo
        svc.student_subject_repo.count_active_by_combination.return_value = 5

        with pytest.raises(InvalidDataError, match="active student enrollments"):
            await svc.deactivate_combination(
                school_id=SCHOOL_ID,
                combination_id=12,
                actor_id=ACTOR_ID,
            )

        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_deactivate_combination_not_found_raises(self, mock_session):
        """Raises ResourceNotFoundError when combination does not exist."""
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        svc.combination_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await svc.deactivate_combination(
                school_id=SCHOOL_ID,
                combination_id=999,
                actor_id=ACTOR_ID,
            )
