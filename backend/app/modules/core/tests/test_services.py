"""Core module service layer unit tests."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import (
    AuthorizationError,
    DuplicateResourceError,
    EncryptionError,
    InvalidDataError,
    QuotaExceededError,
    ResourceNotFoundError,
)

from .conftest import (
    make_academic_year,
    make_admin_access,
    make_ai_quota,
    make_ai_usage_record,
    make_audit_log,
    make_feature_flag,
    make_login_attempt,
    make_module,
    make_profile,
    make_role,
    make_school,
    make_school_config_cache,
    make_school_feature_flag,
    make_school_module,
    make_school_setting,
    make_service_api_key,
    make_user,
    make_user_preference,
    make_user_role,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# =====================================================================
#  SchoolService
# =====================================================================

class TestSchoolService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis, mock_encryption):
        from app.modules.core.services import SchoolService
        self.session = mock_session
        self.redis = mock_redis
        self.encryption = mock_encryption
        self.service = SchoolService(mock_session, mock_redis, mock_encryption)
        self.service.school_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_get_school_success(self, admin_user):
        school = make_school(school_id=admin_user["school_id"])
        self.service.school_repo.get = AsyncMock(return_value=school)
        result = await self.service.get_school(admin_user["school_id"], admin_user)
        assert result.school_id == admin_user["school_id"]

    async def test_get_school_not_found(self, admin_user):
        self.service.school_repo.get = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_school(999, admin_user)

    async def test_get_school_wrong_school_raises_auth_error(self, admin_user):
        school = make_school(school_id=999)
        self.service.school_repo.get = AsyncMock(return_value=school)
        with pytest.raises(AuthorizationError):
            await self.service.get_school(999, admin_user)

    async def test_create_school_success(self, admin_user):
        new_school = make_school(school_id=10, name="New School")
        self.service.school_repo.create_school = AsyncMock(return_value=new_school)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import SchoolCreate
        payload = SchoolCreate(name="New School")
        result = await self.service.create_school(payload, admin_user)
        assert result.name == "New School"
        self.session.commit.assert_called()

    async def test_create_school_duplicate(self, admin_user):
        self.service.school_repo.create_school = AsyncMock(
            side_effect=DuplicateResourceError(resource_type="School", conflicting_field="name"),
        )
        from app.modules.core.schemas import SchoolCreate
        with pytest.raises(DuplicateResourceError):
            await self.service.create_school(SchoolCreate(name="Dup"), admin_user)

    async def test_update_school_success(self, admin_user):
        school = make_school(school_id=admin_user["school_id"])
        self.service.school_repo.get = AsyncMock(return_value=school)
        self.service.school_repo.update_school = AsyncMock(return_value=school)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import SchoolUpdate
        result = await self.service.update_school(SchoolUpdate(name="Updated"), admin_user)
        self.session.commit.assert_called()

    async def test_update_school_not_found(self, admin_user):
        self.service.school_repo.get = AsyncMock(return_value=None)
        from app.modules.core.schemas import SchoolUpdate
        with pytest.raises(ResourceNotFoundError):
            await self.service.update_school(SchoolUpdate(name="XX"), admin_user)

    async def test_update_payment_config_encrypts(self, admin_user):
        school = make_school(school_id=admin_user["school_id"])
        self.service.school_repo.get = AsyncMock(return_value=school)
        self.service.school_repo.update_school = AsyncMock(return_value=school)
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.update_payment_config(
            razorpay_key_id="rzp_test_key",
            razorpay_key_secret="rzp_test_secret",
            current_user=admin_user,
        )
        self.encryption.encrypt_payment_key.assert_called()
        self.session.commit.assert_called()

    async def test_config_summary_cache_hit(self, admin_user):
        cached = {"school_id": 1, "name": "Cached School"}
        self.redis.get_json = AsyncMock(return_value=cached)
        result = await self.service.get_school_config_summary(admin_user)
        assert result["name"] == "Cached School"
        self.service.school_repo.get_with_years.assert_not_called()

    async def test_config_summary_cache_miss(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        school = make_school(school_id=admin_user["school_id"])
        self.service.school_repo.get_with_years = AsyncMock(return_value=school)
        result = await self.service.get_school_config_summary(admin_user)
        assert result["school_id"] == admin_user["school_id"]
        self.redis.set_json.assert_called()

    async def test_config_summary_school_not_found(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        self.service.school_repo.get_with_years = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_school_config_summary(admin_user)

    async def test_create_academic_year(self, admin_user):
        year = make_academic_year(school_id=admin_user["school_id"])
        self.service.school_repo.list_academic_years = AsyncMock(return_value=[])
        self.service.school_repo.create_academic_year = AsyncMock(return_value=year)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import AcademicYearCreate
        payload = AcademicYearCreate(
            name="2025-26",
            start_date=dt.date(2025, 4, 1),
            end_date=dt.date(2026, 3, 31),
        )
        result = await self.service.create_academic_year(payload, admin_user)
        assert result.name == "2025-26"
        self.session.commit.assert_called()

    async def test_set_active_academic_year(self, admin_user):
        year = make_academic_year(id=1, school_id=admin_user["school_id"])
        self.service.school_repo.list_academic_years = AsyncMock(return_value=[year])
        self.service.school_repo.set_active_academic_year = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.set_active_academic_year(1, admin_user)
        self.service.school_repo.set_active_academic_year.assert_called_once()
        self.session.commit.assert_called()


# =====================================================================
#  ProfileService
# =====================================================================

class TestProfileService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis, mock_encryption, mock_storage):
        from app.modules.core.services import ProfileService
        self.session = mock_session
        self.service = ProfileService(mock_session, mock_redis, mock_encryption, mock_storage)
        self.service.profile_repo = AsyncMock()
        self.service.settings_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_get_own_profile(self, admin_user):
        profile = make_profile(user_id=UUID(admin_user["user_id"]), school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        result = await self.service.get_own_profile(admin_user)
        assert result.first_name == "Alice"

    async def test_get_profile_by_id(self, admin_user):
        profile = make_profile(user_id=UUID(admin_user["user_id"]), school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        result = await self.service.get_profile_by_id(UUID(admin_user["user_id"]), admin_user)
        assert result.first_name == "Alice"

    async def test_get_profile_by_id_not_found(self, admin_user):
        self.service.profile_repo.get_profile = AsyncMock(return_value=None)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        self.session.execute = AsyncMock(return_value=mock_result)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_profile_by_id(uuid4(), admin_user)

    async def test_update_own_profile(self, admin_user):
        profile = make_profile(user_id=UUID(admin_user["user_id"]), school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        self.service.profile_repo.update_profile = AsyncMock(return_value=profile)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import ProfileUpdate
        result = await self.service.update_own_profile(ProfileUpdate(first_name="Updated"), admin_user)
        self.session.commit.assert_called()

    async def test_update_aadhaar_encrypts(self, admin_user):
        profile = make_profile(user_id=UUID(admin_user["user_id"]), school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        self.service.profile_repo.update_profile = AsyncMock(return_value=profile)
        self.service.audit_repo.log_action = AsyncMock()
        self.service.encryption = MagicMock()
        self.service.encryption.encrypt_aadhaar.return_value = "enc_aadhaar:123456789012"
        await self.service.update_aadhaar(UUID(admin_user["user_id"]), "123456789012", admin_user)
        self.service.encryption.encrypt_aadhaar.assert_called_once_with("123456789012")
        self.session.commit.assert_called()

    async def test_upload_profile_photo(self, admin_user):
        profile = make_profile(user_id=UUID(admin_user["user_id"]), school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        self.service.profile_repo.update_profile = AsyncMock(return_value=profile)
        self.service.storage = MagicMock()
        self.service.storage.upload_file = AsyncMock(return_value="https://r2.example.com/photo.jpg")
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.upload_profile_photo(
            UUID(admin_user["user_id"]),
            file_data=b"fake_image_data",
            content_type="image/jpeg",
            current_user=admin_user,
        )
        self.service.storage.upload_file.assert_called_once()
        self.session.commit.assert_called()

    async def test_list_profiles(self, admin_user):
        profiles = [make_profile(school_id=admin_user["school_id"]) for _ in range(3)]
        self.service.profile_repo.list_profiles = AsyncMock(return_value=profiles)
        result = await self.service.list_profiles(admin_user)
        assert len(result) == 3

    async def test_deactivate_profile(self, admin_user):
        uid = UUID(admin_user["user_id"])
        profile = make_profile(user_id=uid, school_id=admin_user["school_id"])
        self.service.profile_repo.get_profile = AsyncMock(return_value=profile)
        self.service.profile_repo.deactivate_profile = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.deactivate_profile(uid, admin_user)
        self.session.commit.assert_called()

    async def test_get_or_create_preferences_existing(self, admin_user):
        pref = make_user_preference(user_id=UUID(admin_user["user_id"]))
        self.service.settings_repo.get_preferences = AsyncMock(return_value=pref)
        result = await self.service.get_or_create_preferences(admin_user)
        assert result.preferences["theme"] == "light"

    async def test_get_or_create_preferences_new(self, admin_user):
        new_pref = make_user_preference(user_id=UUID(admin_user["user_id"]))
        self.service.settings_repo.get_preferences = AsyncMock(return_value=None)
        self.service.settings_repo.upsert_preferences = AsyncMock(return_value=new_pref)
        result = await self.service.get_or_create_preferences(admin_user)
        self.service.settings_repo.upsert_preferences.assert_called_once()
        self.session.commit.assert_called()


# =====================================================================
#  RoleService
# =====================================================================

class TestRoleService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.services import RoleService
        self.session = mock_session
        self.service = RoleService(mock_session)
        self.service.role_repo = AsyncMock()
        self.service.admin_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_assign_role(self, admin_user):
        role = make_role(role_id=2, role_name="teacher")
        user_role = make_user_role(user_id=UUID(admin_user["user_id"]), role_id=2)
        user_role.role = role
        self.service.role_repo.get_role = AsyncMock(return_value=role)
        self.service.role_repo.assign_role = AsyncMock(return_value=user_role)
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.assign_role(UUID(admin_user["user_id"]), 2, admin_user)
        self.session.commit.assert_called()

    async def test_assign_role_not_found(self, admin_user):
        self.service.role_repo.get_role = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.assign_role(uuid4(), 999, admin_user)

    async def test_revoke_role_success(self, admin_user):
        uid = uuid4()
        role1 = make_user_role(user_id=uid, role_id=1)
        role2 = make_user_role(user_id=uid, role_id=2)
        self.service.role_repo.get_user_roles = AsyncMock(return_value=[role1, role2])
        self.service.role_repo.get_role = AsyncMock(return_value=make_role(role_id=1))
        self.service.role_repo.revoke_role = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.revoke_role(uid, 1, admin_user)
        self.service.role_repo.revoke_role.assert_called_once()
        self.session.commit.assert_called()

    async def test_revoke_last_role_rejected(self, admin_user):
        uid = uuid4()
        existing_roles = [make_user_role(user_id=uid, role_id=1)]
        self.service.role_repo.get_user_roles = AsyncMock(return_value=existing_roles)
        with pytest.raises(InvalidDataError):
            await self.service.revoke_role(uid, 1, admin_user)

    async def test_grant_admin_access(self, admin_user):
        access = make_admin_access(user_id=uuid4(), school_id=2)
        self.service.admin_repo.has_access = AsyncMock(return_value=False)
        self.service.admin_repo.grant_access = AsyncMock(return_value=access)
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.grant_admin_access(uuid4(), 2, admin_user)
        self.session.commit.assert_called()

    async def test_grant_admin_access_duplicate(self, admin_user):
        self.service.admin_repo.has_access = AsyncMock(return_value=True)
        with pytest.raises(DuplicateResourceError):
            await self.service.grant_admin_access(uuid4(), 2, admin_user)

    async def test_revoke_admin_access(self, admin_user):
        access = make_admin_access(access_id=5, user_id=uuid4(), school_id=2)
        self.service.admin_repo.get_access = AsyncMock(return_value=access)
        self.service.admin_repo.revoke_access = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.revoke_admin_access(5, admin_user)
        self.session.commit.assert_called()

    async def test_revoke_admin_access_not_found(self, admin_user):
        self.service.admin_repo.get_access = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.revoke_admin_access(999, admin_user)

    async def test_list_roles(self):
        roles = [make_role(role_id=i) for i in range(3)]
        self.service.role_repo.list_roles = AsyncMock(return_value=roles)
        result = await self.service.list_roles()
        assert len(result) == 3

    async def test_check_role(self, admin_user):
        self.service.role_repo.has_role = AsyncMock(return_value=True)
        result = await self.service.check_role(UUID(admin_user["user_id"]), "admin")
        assert result is True


# =====================================================================
#  ModuleService
# =====================================================================

class TestModuleService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis):
        from app.modules.core.services import ModuleService
        self.session = mock_session
        self.redis = mock_redis
        self.service = ModuleService(mock_session, mock_redis)
        self.service.module_repo = AsyncMock()
        self.service.ff_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_list_modules(self):
        modules = [make_module(id=i, slug=f"mod-{i}") for i in range(3)]
        self.service.module_repo.list_modules = AsyncMock(return_value=modules)
        result = await self.service.list_modules()
        assert len(result) == 3

    async def test_get_module_found(self):
        mod = make_module(id=1, slug="lms")
        self.service.module_repo.get_module = AsyncMock(return_value=mod)
        result = await self.service.get_module(1)
        assert result.slug == "lms"

    async def test_get_module_not_found(self):
        self.service.module_repo.get_module = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_module(999)

    async def test_get_module_by_slug(self):
        mod = make_module(id=1, slug="finance")
        self.service.module_repo.get_module_by_slug = AsyncMock(return_value=mod)
        result = await self.service.get_module_by_slug("finance")
        assert result.slug == "finance"

    async def test_get_module_by_slug_not_found(self):
        self.service.module_repo.get_module_by_slug = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_module_by_slug("nonexistent")

    async def test_list_school_modules_cache_hit(self, admin_user):
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        cached = [{"id": 1, "school_id": 1, "module_id": 1, "enabled": True,
                   "settings": {}, "auto_renew": False,
                   "created_at": now, "updated_at": now}]
        self.redis.get_json = AsyncMock(return_value=cached)
        result = await self.service.list_school_modules(admin_user, enabled_only=True)
        assert len(result) == 1
        self.service.module_repo.list_school_modules.assert_not_called()

    async def test_list_school_modules_cache_miss(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        sm = make_school_module(school_id=admin_user["school_id"])
        sm.module = make_module()
        self.service.module_repo.list_school_modules = AsyncMock(return_value=[sm])
        result = await self.service.list_school_modules(admin_user, enabled_only=True)
        assert len(result) == 1
        self.redis.set_json.assert_called()

    async def test_enable_module(self, admin_user):
        mod = make_module(id=5)
        sm = make_school_module(school_id=admin_user["school_id"], module_id=5)
        self.service.module_repo.get_module = AsyncMock(return_value=mod)
        self.service.module_repo.enable_module = AsyncMock(return_value=sm)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import SchoolModuleEnable
        result = await self.service.enable_module(
            SchoolModuleEnable(module_id=5, plan="pro"), admin_user,
        )
        self.session.commit.assert_called()
        self.redis.delete.assert_called()

    async def test_enable_module_not_found(self, admin_user):
        self.service.module_repo.get_module = AsyncMock(return_value=None)
        from app.modules.core.schemas import SchoolModuleEnable
        with pytest.raises(ResourceNotFoundError):
            await self.service.enable_module(
                SchoolModuleEnable(module_id=999, plan="pro"), admin_user,
            )

    async def test_disable_module_cascades_feature_flags(self, admin_user):
        self.service.module_repo.exists_school_module = AsyncMock(return_value=True)
        self.service.module_repo.disable_module = AsyncMock()
        flags = [make_feature_flag(id=1), make_feature_flag(id=2)]
        self.service.ff_repo.list_feature_flags = AsyncMock(return_value=flags)
        self.service.ff_repo.disable_feature = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.disable_module(5, admin_user)
        assert self.service.ff_repo.disable_feature.call_count == 2
        self.session.commit.assert_called()

    async def test_disable_module_not_found(self, admin_user):
        self.service.module_repo.exists_school_module = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.service.disable_module(999, admin_user)

    async def test_update_school_module(self, admin_user):
        sm = make_school_module(school_id=admin_user["school_id"])
        self.service.module_repo.get_school_module = AsyncMock(return_value=sm)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import SchoolModuleUpdate
        result = await self.service.update_school_module(
            1, SchoolModuleUpdate(plan="enterprise"), admin_user,
        )
        self.session.commit.assert_called()

    async def test_update_school_module_not_found(self, admin_user):
        self.service.module_repo.get_school_module = AsyncMock(return_value=None)
        from app.modules.core.schemas import SchoolModuleUpdate
        with pytest.raises(ResourceNotFoundError):
            await self.service.update_school_module(
                999, SchoolModuleUpdate(plan="pro"), admin_user,
            )

    async def test_update_school_module_empty_update(self, admin_user):
        sm = make_school_module()
        self.service.module_repo.get_school_module = AsyncMock(return_value=sm)
        from app.modules.core.schemas import SchoolModuleUpdate
        with pytest.raises(InvalidDataError, match="No fields"):
            await self.service.update_school_module(
                1, SchoolModuleUpdate(), admin_user,
            )

    async def test_is_module_enabled(self, admin_user):
        self.service.module_repo.is_module_enabled = AsyncMock(return_value=True)
        result = await self.service.is_module_enabled("lms", admin_user)
        assert result is True

    async def test_list_feature_flags(self):
        flags = [make_feature_flag(id=i) for i in range(3)]
        self.service.ff_repo.list_feature_flags = AsyncMock(return_value=flags)
        result = await self.service.list_feature_flags()
        assert len(result) == 3

    async def test_toggle_feature_enable(self, admin_user):
        flag = make_feature_flag(id=1, flag="ai_summarise")
        sf = make_school_feature_flag(
            school_id=admin_user["school_id"], feature_flag_id=1, enabled=True,
        )
        self.service.ff_repo.get_feature_flag = AsyncMock(return_value=flag)
        self.service.ff_repo.enable_feature = AsyncMock(return_value=sf)
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.toggle_feature(1, True, admin_user)
        self.session.commit.assert_called()

    async def test_toggle_feature_disable(self, admin_user):
        flag = make_feature_flag(id=1, flag="ai_summarise")
        sf = make_school_feature_flag(
            school_id=admin_user["school_id"], feature_flag_id=1,
            enabled=False, manually_disabled=True,
        )
        self.service.ff_repo.get_feature_flag = AsyncMock(return_value=flag)
        self.service.ff_repo.disable_feature = AsyncMock()
        self.service.ff_repo.get_school_feature_flag = AsyncMock(return_value=sf)
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.toggle_feature(1, False, admin_user)
        self.service.ff_repo.disable_feature.assert_called_once()
        self.session.commit.assert_called()

    async def test_toggle_feature_not_found(self, admin_user):
        self.service.ff_repo.get_feature_flag = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.toggle_feature(999, True, admin_user)

    async def test_is_feature_enabled(self, admin_user):
        self.service.ff_repo.is_feature_enabled = AsyncMock(return_value=True)
        result = await self.service.is_feature_enabled("ai_summarise", admin_user)
        assert result is True

    async def test_list_school_feature_flags_cache_hit(self, admin_user):
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        cached = [{"id": 1, "school_id": 1, "feature_flag_id": 1, "enabled": True,
                   "manually_disabled": False, "updated_at": now}]
        self.redis.get_json = AsyncMock(return_value=cached)
        result = await self.service.list_school_feature_flags(admin_user, enabled_only=True)
        assert len(result) == 1

    async def test_list_school_feature_flags_cache_miss(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        sf = make_school_feature_flag()
        sf.feature_flag = make_feature_flag()
        self.service.ff_repo.list_school_feature_flags = AsyncMock(return_value=[sf])
        result = await self.service.list_school_feature_flags(admin_user, enabled_only=True)
        assert len(result) == 1
        self.redis.set_json.assert_called()


# =====================================================================
#  AIQuotaService
# =====================================================================

class TestAIQuotaService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis):
        from app.modules.core.services import AIQuotaService
        self.session = mock_session
        self.redis = mock_redis
        self.service = AIQuotaService(mock_session, mock_redis)
        self.service.quota_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_get_quota(self, admin_user):
        quota = make_ai_quota(school_id=admin_user["school_id"])
        self.service.quota_repo.get_quota = AsyncMock(return_value=quota)
        result = await self.service.get_quota(admin_user)
        assert result.ai_credits_monthly == 1000

    async def test_get_quota_not_found(self, admin_user):
        self.service.quota_repo.get_quota = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_quota(admin_user)

    async def test_create_quota(self, admin_user):
        quota = make_ai_quota(school_id=admin_user["school_id"])
        self.service.quota_repo.create_quota = AsyncMock(return_value=quota)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import AIQuotaCreate
        result = await self.service.create_quota(
            AIQuotaCreate(ai_credits_monthly=500), admin_user,
        )
        self.session.commit.assert_called()

    async def test_record_usage_success(self, admin_user):
        quota = make_ai_quota(
            school_id=admin_user["school_id"],
            ai_credits_monthly=1000,
            credits_used_current_month=100,
        )
        self.service.quota_repo.get_quota = AsyncMock(return_value=quota)
        self.service.quota_repo.increment_usage = AsyncMock(return_value=quota)
        self.service.quota_repo.log_usage = AsyncMock(return_value=make_ai_usage_record())
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.record_usage(
            "ai_summarise", 10, admin_user,
            estimated_cost_usd=0.002, model="gemini-pro",
            prompt_tokens=100, completion_tokens=50, ip_address="127.0.0.1",
        )
        self.service.quota_repo.increment_usage.assert_called_once()
        self.session.commit.assert_called()

    async def test_record_usage_quota_exceeded(self, admin_user):
        quota = make_ai_quota(
            school_id=admin_user["school_id"],
            ai_credits_monthly=100,
            credits_used_current_month=100,
            auto_disable_on_limit=True,
        )
        self.service.quota_repo.get_quota = AsyncMock(return_value=quota)
        with pytest.raises(QuotaExceededError):
            await self.service.record_usage(
                "ai_summarise", 10, admin_user, estimated_cost_usd=0.002,
            )

    async def test_get_remaining_credits_redis_hit(self, admin_user):
        self.redis.get_int = AsyncMock(return_value=800)
        result = await self.service.get_remaining_credits(admin_user)
        assert result == 800
        self.service.quota_repo.get_quota.assert_not_called()

    async def test_get_remaining_credits_redis_miss(self, admin_user):
        self.redis.get_int = AsyncMock(return_value=None)
        quota = make_ai_quota(ai_credits_monthly=1000, credits_used_current_month=200)
        self.service.quota_repo.get_quota = AsyncMock(return_value=quota)
        result = await self.service.get_remaining_credits(admin_user)
        assert result == 800
        self.redis.setex.assert_called()

    async def test_check_quota_available(self, admin_user):
        self.service.quota_repo.check_quota_available = AsyncMock(return_value=True)
        result = await self.service.check_quota_available(10, admin_user)
        assert result is True

    async def test_get_monthly_summary(self, admin_user):
        summary = {
            "total_requests": 100,
            "total_credits": 5000,
            "total_cost_usd": 1.50,
        }
        self.service.quota_repo.get_monthly_usage_summary = AsyncMock(return_value=summary)
        result = await self.service.get_monthly_summary(2025, 1, admin_user)
        assert result.total_requests == 100

    async def test_update_quota(self, admin_user):
        quota = make_ai_quota(school_id=admin_user["school_id"])
        self.service.quota_repo.update_quota = AsyncMock(return_value=quota)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import AIQuotaUpdate
        result = await self.service.update_quota(
            AIQuotaUpdate(ai_credits_monthly=2000), admin_user,
        )
        self.session.commit.assert_called()


# =====================================================================
#  AuditService
# =====================================================================

class TestAuditService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.services import AuditService
        self.session = mock_session
        self.service = AuditService(mock_session)
        self.service.audit_repo = AsyncMock()

    async def test_list_audit_logs(self, admin_user):
        logs = [make_audit_log() for _ in range(5)]
        self.service.audit_repo.list_audit_logs = AsyncMock(return_value=logs)
        from app.modules.core.schemas import AuditLogFilter
        result = await self.service.list_audit_logs(AuditLogFilter(), admin_user)
        assert len(result) == 5

    async def test_list_audit_logs_default_date_range(self, admin_user):
        self.service.audit_repo.list_audit_logs = AsyncMock(return_value=[])
        from app.modules.core.schemas import AuditLogFilter
        await self.service.list_audit_logs(AuditLogFilter(), admin_user)
        call_kwargs = self.service.audit_repo.list_audit_logs.call_args
        assert call_kwargs is not None

    async def test_count_audit_logs(self, admin_user):
        self.service.audit_repo.count_audit_logs = AsyncMock(return_value=42)
        from app.modules.core.schemas import AuditLogFilter
        result = await self.service.count_audit_logs(AuditLogFilter(), admin_user)
        assert result == 42

    async def test_get_record_history(self, admin_user):
        logs = [make_audit_log(table_name="schools", record_id="1")]
        self.service.audit_repo.get_record_history = AsyncMock(return_value=logs)
        result = await self.service.get_record_history("schools", "1", admin_user)
        assert len(result) == 1

    async def test_get_record_history_not_found(self, admin_user):
        self.service.audit_repo.get_record_history = AsyncMock(return_value=[])
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_record_history("schools", "999", admin_user)

    async def test_list_user_actions(self, admin_user):
        logs = [make_audit_log()]
        self.service.audit_repo.list_user_actions = AsyncMock(return_value=logs)
        result = await self.service.list_user_actions(
            UUID(admin_user["user_id"]), admin_user,
        )
        assert len(result) == 1

    async def test_log_login_attempt_success(self):
        attempt = make_login_attempt(success=True)
        self.service.audit_repo.log_login_attempt = AsyncMock(return_value=attempt)
        result = await self.service.log_login_attempt(
            email="user@test.com", ip_address="1.2.3.4", success=True,
        )
        assert result.success is True
        self.session.commit.assert_called()

    async def test_log_login_attempt_failure(self):
        attempt = make_login_attempt(success=False)
        self.service.audit_repo.log_login_attempt = AsyncMock(return_value=attempt)
        result = await self.service.log_login_attempt(
            email="user@test.com", ip_address="1.2.3.4", success=False,
        )
        assert result.success is False

    async def test_log_login_attempt_rollback_on_error(self):
        self.service.audit_repo.log_login_attempt = AsyncMock(
            side_effect=Exception("DB error"),
        )
        with pytest.raises(Exception, match="DB error"):
            await self.service.log_login_attempt(
                email="user@test.com", ip_address="1.2.3.4", success=False,
            )
        self.session.rollback.assert_called()

    async def test_count_failed_attempts(self):
        self.service.audit_repo.count_failed_attempts = AsyncMock(return_value=5)
        result = await self.service.count_failed_attempts(
            email="user@test.com", ip_address="1.2.3.4",
        )
        assert result == 5

    async def test_list_recent_login_attempts(self):
        attempts = [make_login_attempt() for _ in range(3)]
        self.service.audit_repo.list_recent_login_attempts = AsyncMock(return_value=attempts)
        result = await self.service.list_recent_login_attempts("user@test.com")
        assert len(result) == 3

    async def test_write_audit_log(self, admin_user):
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.write_audit_log(
            school_id=1, user_id=UUID(admin_user["user_id"]),
            action="CREATE", table_name="schools", record_id="1",
        )
        self.service.audit_repo.log_action.assert_called_once()

    async def test_write_audit_log_empty_action_rejected(self, admin_user):
        with pytest.raises(InvalidDataError):
            await self.service.write_audit_log(
                school_id=1, user_id=UUID(admin_user["user_id"]),
                action="", table_name="schools",
            )

    async def test_write_audit_log_redacts_sensitive_fields(self, admin_user):
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.write_audit_log(
            school_id=1, user_id=UUID(admin_user["user_id"]),
            action="UPDATE", table_name="service_api_keys",
            old_data={"api_key_encrypted": "secret", "key_name": "Test"},
        )
        call_args = self.service.audit_repo.log_action.call_args[0][0]
        old = call_args["old_data"]
        assert old["api_key_encrypted"] == "***REDACTED***"
        assert old["key_name"] == "Test"


# =====================================================================
#  APIKeyService
# =====================================================================

class TestAPIKeyService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.services import APIKeyService
        self.session = mock_session
        self.service = APIKeyService(mock_session)
        self.service.key_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_list_keys(self, admin_user):
        keys = [make_service_api_key(id=i) for i in range(3)]
        self.service.key_repo.list_keys = AsyncMock(return_value=keys)
        result = await self.service.list_keys(admin_user)
        assert len(result) == 3

    async def test_get_key(self, admin_user):
        key = make_service_api_key(id=1, school_id=admin_user["school_id"])
        self.service.key_repo.get_key = AsyncMock(return_value=key)
        result = await self.service.get_key(1, admin_user)
        assert result.key_name == "OpenRouter API"

    async def test_get_key_not_found(self, admin_user):
        self.service.key_repo.get_key = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_key(999, admin_user)

    async def test_get_key_wrong_school(self, admin_user):
        key = make_service_api_key(id=1, school_id=999)
        self.service.key_repo.get_key = AsyncMock(return_value=key)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_key(1, admin_user)

    @patch("app.modules.core.services.api_key_service.encryption_service")
    async def test_create_key(self, mock_enc, admin_user):
        mock_enc.encrypt.side_effect = lambda v: f"enc:{v}"
        key = make_service_api_key(id=10, school_id=admin_user["school_id"])
        self.service.key_repo.create_key = AsyncMock(return_value=key)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import ServiceAPIKeyCreate
        result = await self.service.create_key(
            ServiceAPIKeyCreate(key_name="Test Key", key_type="openrouter", api_key="sk-test-key-12345"),
            admin_user,
        )
        self.session.commit.assert_called()
        mock_enc.encrypt.assert_called()

    @patch("app.modules.core.services.api_key_service.encryption_service")
    async def test_create_key_encryption_error(self, mock_enc, admin_user):
        mock_enc.encrypt.side_effect = EncryptionError(details={"error": "encryption failed"})
        from app.modules.core.schemas import ServiceAPIKeyCreate
        with pytest.raises(EncryptionError):
            await self.service.create_key(
                ServiceAPIKeyCreate(key_name="Bad", key_type="openrouter", api_key="sk-bad-key-12345"),
                admin_user,
            )
        self.session.rollback.assert_called()

    @patch("app.modules.core.services.api_key_service.encryption_service")
    async def test_rotate_key(self, mock_enc, admin_user):
        mock_enc.encrypt.side_effect = lambda v: f"enc:{v}"
        existing = make_service_api_key(id=1, school_id=admin_user["school_id"], is_active=True)
        rotated = make_service_api_key(
            id=1, school_id=admin_user["school_id"],
            is_active=True, previous_key=b"old_enc",
        )
        self.service.key_repo.get_key = AsyncMock(return_value=existing)
        self.service.key_repo.rotate_key = AsyncMock(return_value=rotated)
        self.service.audit_repo.log_action = AsyncMock()
        from app.modules.core.schemas import ServiceAPIKeyRotate
        result = await self.service.rotate_key(
            1, ServiceAPIKeyRotate(new_api_key="sk-new-key-12345"), admin_user,
        )
        self.session.commit.assert_called()

    async def test_rotate_inactive_key_rejected(self, admin_user):
        existing = make_service_api_key(id=1, school_id=admin_user["school_id"], is_active=False)
        self.service.key_repo.get_key = AsyncMock(return_value=existing)
        from app.modules.core.schemas import ServiceAPIKeyRotate
        with pytest.raises(ResourceNotFoundError):
            await self.service.rotate_key(
                1, ServiceAPIKeyRotate(new_api_key="sk-new-key-12345"), admin_user,
            )

    async def test_deactivate_key(self, admin_user):
        key = make_service_api_key(id=1, school_id=admin_user["school_id"])
        self.service.key_repo.get_key = AsyncMock(return_value=key)
        self.service.key_repo.deactivate_key = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        await self.service.deactivate_key(1, admin_user)
        self.service.key_repo.deactivate_key.assert_called_once()
        self.session.commit.assert_called()

    async def test_deactivate_key_not_found(self, admin_user):
        self.service.key_repo.get_key = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.deactivate_key(999, admin_user)

    @patch("app.modules.core.services.api_key_service.encryption_service")
    async def test_get_decrypted_key(self, mock_enc, admin_user):
        mock_enc.decrypt.side_effect = lambda v: f"dec:{v}"
        key = make_service_api_key(
            id=1, api_key_encrypted=b"enc_key",
            api_secret_encrypted=b"enc_secret", webhook_secret_encrypted=None,
        )
        self.service.key_repo.get_active_key = AsyncMock(return_value=key)
        result = await self.service.get_decrypted_key(1, "openrouter")
        assert "api_key" in result
        assert result["webhook_secret"] is None

    @patch("app.modules.core.services.api_key_service.encryption_service")
    async def test_get_decrypted_key_not_found(self, mock_enc, admin_user):
        self.service.key_repo.get_active_key = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_decrypted_key(1, "openrouter")

    async def test_platform_wide_key_no_school_check(self, admin_user):
        key = make_service_api_key(id=1, school_id=None)
        self.service.key_repo.get_key = AsyncMock(return_value=key)
        result = await self.service.get_key(1, admin_user)
        assert result.key_name == "OpenRouter API"


# =====================================================================
#  SettingsService
# =====================================================================

class TestSettingsService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis):
        from app.modules.core.services import SettingsService
        self.session = mock_session
        self.redis = mock_redis
        self.service = SettingsService(mock_session, mock_redis)
        self.service.settings_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_list_settings(self, admin_user):
        settings = [make_school_setting(id=i) for i in range(3)]
        self.service.settings_repo.list_settings = AsyncMock(return_value=settings)
        result = await self.service.list_settings(admin_user)
        assert len(result) == 3

    async def test_get_setting(self, admin_user):
        setting = make_school_setting(setting_key="theme", setting_value={"value": "dark"})
        self.service.settings_repo.get_setting = AsyncMock(return_value=setting)
        result = await self.service.get_setting("theme", admin_user)
        assert result.setting_value == {"value": "dark"}

    async def test_get_setting_not_found(self, admin_user):
        self.service.settings_repo.get_setting = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_setting("nonexistent", admin_user)

    async def test_upsert_setting(self, admin_user):
        setting = make_school_setting(setting_key="theme", setting_value={"value": "dark"})
        self.service.settings_repo.upsert_setting = AsyncMock(return_value=setting)
        self.service.audit_repo.log_action = AsyncMock()
        self.service.settings_repo.invalidate_cache = AsyncMock()
        from app.modules.core.schemas import SchoolSettingUpsert
        result = await self.service.upsert_setting(
            SchoolSettingUpsert(setting_key="theme", setting_value="dark"), admin_user,
        )
        assert result.setting_key == "theme"
        self.session.commit.assert_called()
        self.redis.delete.assert_called()

    async def test_upsert_setting_rollback_on_error(self, admin_user):
        self.service.settings_repo.upsert_setting = AsyncMock(side_effect=Exception("DB error"))
        from app.modules.core.schemas import SchoolSettingUpsert
        with pytest.raises(Exception, match="DB error"):
            await self.service.upsert_setting(
                SchoolSettingUpsert(setting_key="bad", setting_value="x"), admin_user,
            )
        self.session.rollback.assert_called()

    async def test_bulk_upsert_settings(self, admin_user):
        settings = [make_school_setting(id=i, setting_key=f"key{i}") for i in range(2)]
        self.service.settings_repo.bulk_upsert_settings = AsyncMock(return_value=settings)
        self.service.audit_repo.log_action = AsyncMock()
        self.service.settings_repo.invalidate_cache = AsyncMock()
        from app.modules.core.schemas import BulkSchoolSettingUpsert
        result = await self.service.bulk_upsert_settings(
            BulkSchoolSettingUpsert(settings={"key0": "val0", "key1": "val1"}), admin_user,
        )
        assert len(result) == 2
        self.session.commit.assert_called()
        self.redis.delete.assert_called()

    async def test_delete_setting(self, admin_user):
        self.service.settings_repo.exists_setting = AsyncMock(return_value=True)
        self.service.settings_repo.delete_setting = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        self.service.settings_repo.invalidate_cache = AsyncMock()
        await self.service.delete_setting("theme", admin_user)
        self.session.commit.assert_called()
        self.redis.delete.assert_called()

    async def test_delete_setting_not_found(self, admin_user):
        self.service.settings_repo.exists_setting = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.service.delete_setting("nonexistent", admin_user)

    async def test_get_preferences_existing(self, admin_user):
        pref = make_user_preference(user_id=UUID(admin_user["user_id"]))
        self.service.settings_repo.get_preferences = AsyncMock(return_value=pref)
        result = await self.service.get_preferences(admin_user)
        assert result.preferences["theme"] == "light"

    async def test_get_preferences_creates_default(self, admin_user):
        new_pref = make_user_preference(user_id=UUID(admin_user["user_id"]))
        self.service.settings_repo.get_preferences = AsyncMock(return_value=None)
        self.service.settings_repo.upsert_preferences = AsyncMock(return_value=new_pref)
        result = await self.service.get_preferences(admin_user)
        self.service.settings_repo.upsert_preferences.assert_called_once()
        self.session.commit.assert_called()

    async def test_update_preferences(self, admin_user):
        existing = make_user_preference(
            user_id=UUID(admin_user["user_id"]),
            preferences={"theme": "light", "language": "en"},
        )
        updated = make_user_preference(
            user_id=UUID(admin_user["user_id"]),
            preferences={"theme": "dark", "language": "en"},
        )
        self.service.settings_repo.get_preferences = AsyncMock(return_value=existing)
        self.service.settings_repo.upsert_preferences = AsyncMock(return_value=updated)
        from app.modules.core.schemas import UserPreferenceUpdate
        result = await self.service.update_preferences(
            UserPreferenceUpdate(preferences={"theme": "dark"}), admin_user,
        )
        call_args = self.service.settings_repo.upsert_preferences.call_args[0]
        merged_prefs = call_args[1]
        assert merged_prefs["theme"] == "dark"
        assert merged_prefs["language"] == "en"
        self.session.commit.assert_called()

    async def test_update_preferences_no_existing(self, admin_user):
        new_pref = make_user_preference(
            user_id=UUID(admin_user["user_id"]),
            preferences={"theme": "dark"},
        )
        self.service.settings_repo.get_preferences = AsyncMock(return_value=None)
        self.service.settings_repo.upsert_preferences = AsyncMock(return_value=new_pref)
        from app.modules.core.schemas import UserPreferenceUpdate
        result = await self.service.update_preferences(
            UserPreferenceUpdate(preferences={"theme": "dark"}), admin_user,
        )
        self.session.commit.assert_called()

    async def test_get_config_cache_redis_hit(self, admin_user):
        cached = {
            "school_id": 1,
            "config_json": {"theme": "light"},
            "config_version": "v1",
            "last_updated": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        self.redis.get_json = AsyncMock(return_value=cached)
        result = await self.service.get_config_cache(admin_user)
        assert result.school_id == 1
        self.service.settings_repo.get_config_cache.assert_not_called()

    async def test_get_config_cache_redis_miss(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        cache = make_school_config_cache(school_id=admin_user["school_id"])
        self.service.settings_repo.get_config_cache = AsyncMock(return_value=cache)
        result = await self.service.get_config_cache(admin_user)
        assert result.school_id == admin_user["school_id"]
        self.redis.set_json.assert_called()

    async def test_get_config_cache_not_found(self, admin_user):
        self.redis.get_json = AsyncMock(return_value=None)
        self.service.settings_repo.get_config_cache = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.service.get_config_cache(admin_user)

    async def test_refresh_config_cache(self, admin_user):
        cache = make_school_config_cache(school_id=admin_user["school_id"])
        self.service.settings_repo.refresh_config_cache = AsyncMock(return_value=cache)
        result = await self.service.refresh_config_cache({"modules": ["lms"]}, admin_user)
        assert result.school_id == admin_user["school_id"]
        self.session.commit.assert_called()
        self.redis.set_json.assert_called()

    async def test_refresh_config_cache_rollback_on_error(self, admin_user):
        self.service.settings_repo.refresh_config_cache = AsyncMock(
            side_effect=Exception("DB fail"),
        )
        with pytest.raises(Exception, match="DB fail"):
            await self.service.refresh_config_cache({}, admin_user)
        self.session.rollback.assert_called()

    async def test_invalidate_config_cache(self, admin_user):
        self.service.settings_repo.invalidate_cache = AsyncMock()
        await self.service._invalidate_config_cache(admin_user["school_id"])
        self.redis.delete.assert_called()
        self.service.settings_repo.invalidate_cache.assert_called_once()


# =====================================================================
#  Cross-cutting concerns
# =====================================================================

class TestTransactionRollback:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis, mock_encryption):
        from app.modules.core.services import SchoolService
        self.session = mock_session
        self.service = SchoolService(mock_session, mock_redis, mock_encryption)
        self.service.school_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_create_school_generic_error_rolls_back(self, admin_user):
        self.service.school_repo.create_school = AsyncMock(
            side_effect=RuntimeError("unexpected"),
        )
        from app.modules.core.schemas import SchoolCreate
        with pytest.raises(RuntimeError):
            await self.service.create_school(SchoolCreate(name="Boom"), admin_user)
        self.session.rollback.assert_called()


class TestCacheInvalidation:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis):
        from app.modules.core.services import SettingsService
        self.session = mock_session
        self.redis = mock_redis
        self.service = SettingsService(mock_session, mock_redis)
        self.service.settings_repo = AsyncMock()
        self.service.audit_repo = AsyncMock()

    async def test_upsert_invalidates_cache(self, admin_user):
        setting = make_school_setting()
        self.service.settings_repo.upsert_setting = AsyncMock(return_value=setting)
        self.service.audit_repo.log_action = AsyncMock()
        self.service.settings_repo.invalidate_cache = AsyncMock()
        from app.modules.core.schemas import SchoolSettingUpsert
        await self.service.upsert_setting(
            SchoolSettingUpsert(setting_key="x", setting_value="y"), admin_user,
        )
        self.redis.delete.assert_called()

    async def test_delete_invalidates_cache(self, admin_user):
        self.service.settings_repo.exists_setting = AsyncMock(return_value=True)
        self.service.settings_repo.delete_setting = AsyncMock()
        self.service.audit_repo.log_action = AsyncMock()
        self.service.settings_repo.invalidate_cache = AsyncMock()
        await self.service.delete_setting("x", admin_user)
        self.redis.delete.assert_called()
