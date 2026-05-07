"""PUC Internal Assessment Services — Unit Tests.

Tests all branches of PucIaConfigService (Step 18) and
PucIaComputationService (Step 19) using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Coverage:
    PucIaConfigService
        create_config   — success, weightage cap exceeded, duplicate rollback
        get_config      — success, not found
        list_configs    — all, by subject with global
        update_config   — success, weightage cap on update
        delete_config   — success, already gone (idempotent), blocked by assessments

    PucIaComputationService
        record_assessment   — new insert, update existing, unknown component_key,
                              max_marks mismatch, locked assessment
        lock_assessment     — success, already locked (idempotent)
        update_assessment   — success, locked raises
        compute_ia_total    — with marks, no configs, missing marks (incomplete)
        get_student_ia      — returns list
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.schemas.assessment import (
    IaConfigCreate,
    IaConfigUpdate,
    InternalAssessmentCreate,
    InternalAssessmentUpdate,
)
from app.modules.puc.services.ia_service import (
    PucIaComputationService,
    PucIaConfigService,
)

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    _Attr,
    make_ia_config,
    make_internal_assessment,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_ia_config_create(**overrides) -> IaConfigCreate:
    defaults = dict(
        academic_year_id=ACADEMIC_YEAR_ID,
        subject_id=101,
        component_key="test_1",
        display_name="Unit Test 1",
        max_marks=Decimal("25"),
        weightage=Decimal("10"),
    )
    defaults.update(overrides)
    return IaConfigCreate(**defaults)


def _make_ia_create(**overrides) -> InternalAssessmentCreate:
    defaults = dict(
        student_id=STUDENT_ID,
        academic_year_id=ACADEMIC_YEAR_ID,
        subject_id=101,
        component_key="test_1",
        max_marks=Decimal("25"),
        marks_obtained=Decimal("20"),
    )
    defaults.update(overrides)
    return InternalAssessmentCreate(**defaults)


# ===========================================================================
# TestPucIaConfigService
# ===========================================================================


class TestPucIaConfigService:
    # ------------------------------------------------------------------
    # create_config
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_config_success(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_total_weightage = AsyncMock(return_value=Decimal("0"))
        expected = make_ia_config(id=1, component_key="test_1", weightage=Decimal("10"))
        svc.ia_config_repo.create = AsyncMock(return_value=expected)

        payload = _make_ia_config_create(weightage=Decimal("10"))
        result = await svc.create_config(SCHOOL_ID, payload, ACTOR_ID)

        assert result.id == 1
        assert result.component_key == "test_1"
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_config_weightage_cap_exceeded_raises(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        # 15 + 10 = 25 > 20
        svc.ia_config_repo.get_total_weightage = AsyncMock(return_value=Decimal("15"))

        payload = _make_ia_config_create(weightage=Decimal("10"))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.create_config(SCHOOL_ID, payload, ACTOR_ID)

        assert "weightage" in str(exc_info.value).lower()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_config_duplicate_raises_rollback(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_total_weightage = AsyncMock(return_value=Decimal("0"))
        svc.ia_config_repo.create = AsyncMock(side_effect=DuplicateResourceError(resource_type="PucIaConfig"))

        payload = _make_ia_config_create()

        with pytest.raises(DuplicateResourceError):
            await svc.create_config(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.rollback.assert_called_once()

    # ------------------------------------------------------------------
    # get_config
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_config_success(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_by_id = AsyncMock(return_value=make_ia_config(id=3))

        result = await svc.get_config(SCHOOL_ID, 3)

        assert result.id == 3

    @pytest.mark.asyncio
    async def test_get_config_not_found_raises(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_config(SCHOOL_ID, 99)

    # ------------------------------------------------------------------
    # list_configs
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_configs_all(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.list = AsyncMock(
            return_value=[make_ia_config(id=1), make_ia_config(id=2)]
        )

        result = await svc.list_configs(SCHOOL_ID, ACADEMIC_YEAR_ID)

        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_list_configs_by_subject_with_global(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[make_ia_config(id=1)]
        )

        # subject_id provided + include_global=True → uses get_configs_for_subject_resolution
        result = await svc.list_configs(
            SCHOOL_ID, ACADEMIC_YEAR_ID, subject_id=101, include_global=True
        )

        assert len(result) == 1
        svc.ia_config_repo.get_configs_for_subject_resolution.assert_called_once()

    # ------------------------------------------------------------------
    # update_config
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_config_success(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        existing = make_ia_config(id=1, weightage=Decimal("10"))
        svc.ia_config_repo.get_by_id = AsyncMock(return_value=existing)
        updated = make_ia_config(id=1, display_name="New Name", weightage=Decimal("10"))
        svc.ia_config_repo.update = AsyncMock(return_value=updated)

        payload = IaConfigUpdate(display_name="New Name")
        result = await svc.update_config(SCHOOL_ID, 1, payload, ACTOR_ID)

        assert result.id == 1
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_config_weightage_cap_on_update_raises(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        existing = make_ia_config(id=1, weightage=Decimal("10"))
        svc.ia_config_repo.get_by_id = AsyncMock(return_value=existing)
        # current_total=18, new_total = 18 - 10 + 15 = 23 > 20
        svc.ia_config_repo.get_total_weightage = AsyncMock(return_value=Decimal("18"))

        payload = IaConfigUpdate(weightage=Decimal("15"))

        with pytest.raises(InvalidDataError):
            await svc.update_config(SCHOOL_ID, 1, payload, ACTOR_ID)

    # ------------------------------------------------------------------
    # delete_config
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_delete_config_success(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_by_id = AsyncMock(return_value=make_ia_config(id=1))
        svc.ia_config_repo.delete = AsyncMock(return_value=None)

        with patch("app.modules.puc.services.ia_service.PucAssessmentRepository") as MockRepo:
            MockRepo.return_value.exists_for_component = AsyncMock(return_value=False)
            result = await svc.delete_config(SCHOOL_ID, 1, ACTOR_ID)

        assert result is True
        svc.ia_config_repo.delete.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_config_already_gone_idempotent(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_by_id = AsyncMock(return_value=None)

        result = await svc.delete_config(SCHOOL_ID, 99, ACTOR_ID)

        assert result is True
        svc.ia_config_repo.delete.assert_not_called()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_delete_config_blocked_by_assessments(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        svc.ia_config_repo.get_by_id = AsyncMock(return_value=make_ia_config(id=1))

        with patch("app.modules.puc.services.ia_service.PucAssessmentRepository") as MockRepo:
            MockRepo.return_value.exists_for_component = AsyncMock(return_value=True)

            with pytest.raises(InvalidDataError) as exc_info:
                await svc.delete_config(SCHOOL_ID, 1, ACTOR_ID)

        assert "existing assessment records" in str(exc_info.value).lower()


# ===========================================================================
# TestPucIaComputationService
# ===========================================================================


class TestPucIaComputationService:
    # ------------------------------------------------------------------
    # record_assessment
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_record_assessment_new_insert(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(component_key="test_1", max_marks=Decimal("25"))
            ]
        )
        svc.assessment_repo.get_by_natural_key = AsyncMock(return_value=None)
        created = make_internal_assessment(id=1, component_key="test_1")
        svc.assessment_repo.create = AsyncMock(return_value=created)

        payload = _make_ia_create(component_key="test_1", max_marks=Decimal("25"), marks_obtained=Decimal("20"))
        result = await svc.record_assessment(SCHOOL_ID, payload, ACTOR_ID)

        assert result.id == 1
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_record_assessment_updates_existing(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(component_key="test_1", max_marks=Decimal("25"))
            ]
        )
        existing = make_internal_assessment(id=5, is_locked=False, change_log=[])
        svc.assessment_repo.get_by_natural_key = AsyncMock(return_value=existing)
        updated = make_internal_assessment(id=5, marks_obtained=Decimal("22"))
        svc.assessment_repo.update = AsyncMock(return_value=updated)

        payload = _make_ia_create(component_key="test_1", max_marks=Decimal("25"), marks_obtained=Decimal("22"))
        result = await svc.record_assessment(SCHOOL_ID, payload, ACTOR_ID)

        assert result.id == 5
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_record_assessment_unknown_component_key_raises(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[make_ia_config(component_key="test_1")]
        )

        payload = _make_ia_create(component_key="unknown_key", max_marks=Decimal("25"))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.record_assessment(SCHOOL_ID, payload, ACTOR_ID)

        # Validation happens before the try block, so no rollback is triggered
        assert "Unknown component_key" in str(exc_info.value)
        mock_session.rollback.assert_not_called()

    @pytest.mark.asyncio
    async def test_record_assessment_max_marks_mismatch_raises(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        # Config has max_marks=25, payload sends 30
        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(component_key="test_1", max_marks=Decimal("25"))
            ]
        )

        payload = _make_ia_create(component_key="test_1", max_marks=Decimal("30"), marks_obtained=Decimal("20"))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.record_assessment(SCHOOL_ID, payload, ACTOR_ID)

        # Validation happens before the try block, so no rollback is triggered
        assert "max_marks" in str(exc_info.value).lower()
        mock_session.rollback.assert_not_called()

    @pytest.mark.asyncio
    async def test_record_assessment_locked_assessment_raises(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(component_key="test_1", max_marks=Decimal("25"))
            ]
        )
        locked = make_internal_assessment(is_locked=True)
        svc.assessment_repo.get_by_natural_key = AsyncMock(return_value=locked)

        payload = _make_ia_create(component_key="test_1", max_marks=Decimal("25"))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.record_assessment(SCHOOL_ID, payload, ACTOR_ID)

        assert "locked" in str(exc_info.value).lower()
        mock_session.rollback.assert_called_once()

    # ------------------------------------------------------------------
    # lock_assessment
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_lock_assessment_success(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()

        svc.assessment_repo.get_by_id = AsyncMock(
            return_value=make_internal_assessment(id=1, is_locked=False, change_log=[])
        )
        locked_record = make_internal_assessment(id=1, is_locked=True)
        svc.assessment_repo.update = AsyncMock(return_value=locked_record)

        result = await svc.lock_assessment(SCHOOL_ID, 1, ACTOR_ID)

        assert result.is_locked is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_lock_assessment_already_locked_idempotent(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()

        svc.assessment_repo.get_by_id = AsyncMock(
            return_value=make_internal_assessment(id=1, is_locked=True)
        )

        result = await svc.lock_assessment(SCHOOL_ID, 1, ACTOR_ID)

        assert result.is_locked is True
        svc.assessment_repo.update.assert_not_called()
        mock_session.commit.assert_not_called()

    # ------------------------------------------------------------------
    # update_assessment
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_assessment_success(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()

        existing = make_internal_assessment(
            id=1, is_locked=False, marks_obtained=Decimal("15"),
            max_marks=Decimal("25"), change_log=[],
        )
        svc.assessment_repo.get_by_id = AsyncMock(return_value=existing)
        updated = make_internal_assessment(id=1, marks_obtained=Decimal("20"))
        svc.assessment_repo.update = AsyncMock(return_value=updated)

        payload = InternalAssessmentUpdate(marks_obtained=Decimal("20"))
        result = await svc.update_assessment(SCHOOL_ID, 1, payload, ACTOR_ID)

        assert result.id == 1
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_assessment_locked_raises(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()

        svc.assessment_repo.get_by_id = AsyncMock(
            return_value=make_internal_assessment(is_locked=True)
        )

        payload = InternalAssessmentUpdate(marks_obtained=Decimal("20"))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.update_assessment(SCHOOL_ID, 1, payload, ACTOR_ID)

        assert "locked" in str(exc_info.value).lower()

    # ------------------------------------------------------------------
    # compute_ia_total
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_compute_ia_total_with_marks(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(
                    component_key="test_1",
                    max_marks=Decimal("25"),
                    weightage=Decimal("10"),
                    display_order=1,
                )
            ]
        )
        svc.assessment_repo.get_student_ia = AsyncMock(
            return_value=[
                make_internal_assessment(
                    component_key="test_1",
                    max_marks=Decimal("25"),
                    marks_obtained=Decimal("20"),
                )
            ]
        )

        result = await svc.compute_ia_total(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        # (20/25) * 10 = 8.00
        assert result.total_ia_marks == Decimal("8.00")
        assert result.is_complete is True

    @pytest.mark.asyncio
    async def test_compute_ia_total_no_configs_returns_zeros(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(return_value=[])

        result = await svc.compute_ia_total(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        assert result.total_ia_marks == Decimal("0.00")
        assert result.max_possible_marks == Decimal("0.00")
        assert result.is_complete is True
        assert result.components == []

    @pytest.mark.asyncio
    async def test_compute_ia_total_missing_marks_incomplete(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.ia_config_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()

        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(
                    component_key="test_1",
                    max_marks=Decimal("25"),
                    weightage=Decimal("10"),
                    display_order=1,
                )
            ]
        )
        # No assessment records → marks are missing
        svc.assessment_repo.get_student_ia = AsyncMock(return_value=[])

        result = await svc.compute_ia_total(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        assert result.total_ia_marks == Decimal("0.00")
        assert result.is_complete is False

    # ------------------------------------------------------------------
    # get_student_ia
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_student_ia_returns_list(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()

        svc.assessment_repo.get_student_ia = AsyncMock(
            return_value=[
                make_internal_assessment(id=1),
                make_internal_assessment(id=2),
            ]
        )

        result = await svc.get_student_ia(SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID)

        assert len(result) == 2
