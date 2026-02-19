"""
Core Module - Repository Unit Tests

Tests all 10 repository classes against a fully mocked AsyncSession.

NOTE:
  - BaseRepository.get()    uses  result.scalar_one_or_none()
  - BaseRepository.list()   uses  result.scalars().all()
  - BaseRepository.count()  uses  result.scalar_one()
  - BaseRepository.exists() uses  result.scalar_one() > 0
  - BaseRepository.update() calls self.get() internally
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import DuplicateResourceError

from .conftest import (
    make_academic_year,
    make_admin_access,
    make_ai_quota,
    make_audit_log,
    make_feature_flag,
    make_module,
    make_profile,
    make_role,
    make_school,
    make_school_config_cache,
    make_school_setting,
    make_service_api_key,
    make_user_preference,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


class TestSchoolRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import SchoolRepository
        self.session = mock_session
        self.repo = SchoolRepository(mock_session)

    async def test_get_school_found(self):
        school = make_school(school_id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=school),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.school_id == 1

    async def test_get_school_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None

    async def test_list_schools(self):
        schools = [make_school(school_id=i) for i in range(3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=schools),
        )
        result = await self.repo.list()
        assert len(result) == 3

    async def test_create_school(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        result = await self.repo.create({"name": "New School"})
        self.session.add.assert_called_once()

    async def test_create_school_duplicate(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({"name": "Duplicate School"})

    async def test_suspend_school(self):
        school = make_school(is_suspended=False)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=school),
        )
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        result = await self.repo.update(
            1, {"is_suspended": True, "suspension_reason": "Non-payment"},
        )
        self.session.flush.assert_called()

    async def test_activate_school(self):
        school = make_school(is_suspended=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=school),
        )
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        result = await self.repo.update(1, {"is_suspended": False})
        self.session.flush.assert_called()

    async def test_get_with_years(self):
        year = make_academic_year(school_id=1)
        school = make_school(school_id=1, academic_years=[year])
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=school),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert len(result.academic_years) == 1

    async def test_count(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=5),
        )
        count = await self.repo.count()
        assert count == 5

    async def test_exists(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=1),
        )
        result = await self.repo.exists(1)
        assert result is True

    async def test_not_exists(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=0),
        )
        result = await self.repo.exists(999)
        assert result is False


class TestProfileRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import ProfileRepository
        self.session = mock_session
        self.repo = ProfileRepository(mock_session)

    async def test_get_profile(self):
        profile = make_profile()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=profile),
        )
        result = await self.repo.get(profile.user_id)
        assert result is not None
        assert result.first_name == "Alice"

    async def test_get_profile_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(uuid4())
        assert result is None

    async def test_list_profiles(self):
        profiles = [make_profile() for _ in range(5)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=profiles),
        )
        result = await self.repo.list(school_id=1)
        assert len(result) == 5

    async def test_create_profile(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        uid = uuid4()
        await self.repo.create({
            "user_id": uid,
            "school_id": 1,
            "first_name": "Bob",
        })
        self.session.add.assert_called_once()

    async def test_create_duplicate_profile(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({
                "user_id": uuid4(),
                "school_id": 1,
            })

    async def test_update_profile(self):
        profile = make_profile()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=profile),
        )
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        result = await self.repo.update(profile.user_id, {"first_name": "Eve"})
        self.session.flush.assert_called()

    async def test_count_profiles(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=10),
        )
        result = await self.repo.count(school_id=1)
        assert result == 10

    async def test_bulk_create(self):
        self.session.add_all = MagicMock()
        self.session.flush = AsyncMock()
        profiles_data = [
            {"user_id": uuid4(), "school_id": 1, "first_name": f"User{i}"}
            for i in range(3)
        ]
        await self.repo.bulk_create(profiles_data)
        self.session.add_all.assert_called_once()


class TestRoleRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import RoleRepository
        self.session = mock_session
        self.repo = RoleRepository(mock_session)

    async def test_get_role(self):
        role = make_role(role_id=1, role_name="admin")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=role),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.role_name == "admin"

    async def test_list_roles(self):
        roles = [make_role(role_id=i) for i in range(3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=roles),
        )
        result = await self.repo.list()
        assert len(result) == 3

    async def test_create_role(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({"role_name": "counsellor", "description": "School counsellor"})
        self.session.add.assert_called_once()

    async def test_create_role_duplicate(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({"role_name": "admin"})

    async def test_get_role_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None

    async def test_exists_role(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=1),
        )
        result = await self.repo.exists(1)
        assert result is True


class TestAdminAccessRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import AdminAccessRepository
        self.session = mock_session
        self.repo = AdminAccessRepository(mock_session)

    async def test_create_access(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({
            "user_id": uuid4(),
            "school_id": 1,
            "granted_by": uuid4(),
        })
        self.session.add.assert_called_once()

    async def test_duplicate_access(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({
                "user_id": uuid4(),
                "school_id": 1,
            })

    async def test_list_access(self):
        accesses = [make_admin_access(access_id=i) for i in range(2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=accesses),
        )
        result = await self.repo.list(school_id=1)
        assert len(result) == 2


class TestModuleRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import ModuleRepository
        self.session = mock_session
        self.repo = ModuleRepository(mock_session)

    async def test_get_module(self):
        mod = make_module(id=1, slug="lms")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=mod),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.slug == "lms"

    async def test_list_modules(self):
        mods = [make_module(id=i, slug=f"mod-{i}") for i in range(4)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=mods),
        )
        result = await self.repo.list()
        assert len(result) == 4

    async def test_get_module_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None

    async def test_create_module(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({"name": "Test Module", "slug": "test-mod"})
        self.session.add.assert_called_once()


class TestFeatureFlagRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import FeatureFlagRepository
        self.session = mock_session
        self.repo = FeatureFlagRepository(mock_session)

    async def test_get_flag(self):
        flag = make_feature_flag(id=1, flag="ai_translate")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=flag),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.flag == "ai_translate"

    async def test_list_flags(self):
        flags = [make_feature_flag(id=i) for i in range(3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=flags),
        )
        result = await self.repo.list()
        assert len(result) == 3

    async def test_flag_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None


class TestAIQuotaRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import AIQuotaRepository
        self.session = mock_session
        self.repo = AIQuotaRepository(mock_session)

    async def test_get_quota(self):
        quota = make_ai_quota(school_id=1, ai_credits_monthly=1000)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=quota),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.ai_credits_monthly == 1000

    async def test_get_quota_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None

    async def test_create_quota(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({
            "school_id": 1,
            "ai_credits_monthly": 500,
        })
        self.session.add.assert_called_once()

    async def test_duplicate_quota(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({"school_id": 1})

    async def test_count_quotas(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=3),
        )
        result = await self.repo.count()
        assert result == 3


class TestServiceAPIKeyRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import ServiceAPIKeyRepository
        self.session = mock_session
        self.repo = ServiceAPIKeyRepository(mock_session)

    async def test_get_key(self):
        key = make_service_api_key(id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=key),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.key_name == "OpenRouter API"

    async def test_key_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get(999)
        assert result is None

    async def test_create_key(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({
            "school_id": 1,
            "key_name": "Razorpay",
            "key_type": "razorpay",
            "api_key_encrypted": b"enc",
            "active_key": b"enc",
        })
        self.session.add.assert_called_once()

    async def test_create_duplicate_key(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create({
                "school_id": 1,
                "key_name": "Dup",
                "key_type": "razorpay",
            })

    async def test_list_keys(self):
        keys = [make_service_api_key(id=i) for i in range(3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=keys),
        )
        result = await self.repo.list()
        assert len(result) == 3


class TestAuditRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import AuditRepository
        self.session = mock_session
        self.repo = AuditRepository(mock_session)

    async def test_create_audit_log(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({
            "school_id": 1,
            "user_id": uuid4(),
            "action": "CREATE",
            "table_name": "schools",
        })
        self.session.add.assert_called_once()

    async def test_list_audit_logs(self):
        logs = [make_audit_log() for _ in range(5)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=logs),
        )
        result = await self.repo.list()
        assert len(result) == 5

    async def test_count_audit_logs(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=42),
        )
        result = await self.repo.count()
        assert result == 42


class TestSettingsRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import SettingsRepository
        self.session = mock_session
        self.repo = SettingsRepository(mock_session)

    async def test_create_setting(self):
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        self.session.add = MagicMock()
        await self.repo.create({
            "school_id": 1,
            "setting_key": "theme",
            "setting_value": {"value": "dark"},
        })
        self.session.add.assert_called_once()

    async def test_list_settings(self):
        settings = [make_school_setting(id=i) for i in range(3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=settings),
        )
        result = await self.repo.list()
        assert len(result) == 3

    async def test_get_preference(self):
        pref = make_user_preference()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=pref),
        )
        result = await self.repo.get(pref.user_id)
        assert result is not None
        assert "theme" in result.preferences

    async def test_get_config_cache(self):
        cache = make_school_config_cache(school_id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=cache),
        )
        result = await self.repo.get(1)
        assert result is not None
        assert result.school_id == 1


class TestMultiTenantIsolation:

    def test_profile_repo_has_school_id_field(self):
        from app.modules.core.repositories import ProfileRepository
        assert ProfileRepository.school_id_field == "school_id"

    def test_school_repo_no_school_id_field(self):
        from app.modules.core.repositories import SchoolRepository
        assert SchoolRepository.school_id_field is None

    def test_role_repo_no_school_id_field(self):
        from app.modules.core.repositories import RoleRepository
        assert RoleRepository.school_id_field is None

    def test_module_repo_no_school_id_field(self):
        from app.modules.core.repositories import ModuleRepository
        assert ModuleRepository.school_id_field is None

    def test_admin_access_repo_has_school_id_field(self):
        from app.modules.core.repositories import AdminAccessRepository
        assert AdminAccessRepository.school_id_field == "school_id"

    def test_profile_repo_pk_field(self):
        from app.modules.core.repositories import ProfileRepository
        assert ProfileRepository.pk_field == "user_id"

    def test_school_repo_pk_field(self):
        from app.modules.core.repositories import SchoolRepository
        assert SchoolRepository.pk_field == "school_id"

    def test_role_repo_pk_field(self):
        from app.modules.core.repositories import RoleRepository
        assert RoleRepository.pk_field == "role_id"
