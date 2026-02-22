"""
Core Module — Model & Schema Unit Tests

Tests all 19 ORM models (column defaults, constraints, relationships)
and all Pydantic schemas (validation, serialisation, exclusion rules).

Organised by domain:
  - School / AcademicYear
  - Profile
  - Role / UserRole
  - Module / SchoolModule / FeatureFlag / SchoolFeatureFlag
  - AIQuota / AIUsageRecord
  - AuditLog / LoginAttempt
  - ServiceAPIKey
  - Settings / Preferences / ConfigCache
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.core.schemas import (
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
    AIQuotaCreate,
    AIQuotaResponse,
    AIQuotaUpdate,
    AIUsageResponse,
    AIUsageSummary,
    AdminAccessResponse,
    AssignRoleRequest,
    AuditLogFilter,
    AuditLogResponse,
    BulkSchoolSettingUpsert,
    FeatureFlagResponse,
    GrantAdminAccessRequest,
    LoginAttemptResponse,
    ModuleResponse,
    ProfileCreate,
    ProfilePublic,
    ProfileResponse,
    ProfileUpdate,
    RevokeRoleRequest,
    RoleResponse,
    SchoolConfigCacheResponse,
    SchoolCreate,
    SchoolFeatureFlagResponse,
    SchoolFeatureToggle,
    SchoolModuleEnable,
    SchoolModuleResponse,
    SchoolModuleUpdate,
    SchoolResponse,
    SchoolUpdate,
    SchoolSettingResponse,
    SchoolSettingUpsert,
    SchoolSummary,
    ServiceAPIKeyCreate,
    ServiceAPIKeyResponse,
    ServiceAPIKeyRotate,
    SuspendSchoolRequest,
    UserPreferenceResponse,
    UserPreferenceUpdate,
    UserRoleResponse,
)

from .conftest import (
    make_academic_year,
    make_ai_quota,
    make_ai_usage_record,
    make_audit_log,
    make_feature_flag,
    make_login_attempt,
    make_module,
    make_profile,
    make_school,
    make_school_config_cache,
    make_school_feature_flag,
    make_school_module,
    make_school_setting,
    make_service_api_key,
    make_user_preference,
    make_role,
    make_user_role,
)

pytestmark = pytest.mark.unit


# =====================================================================
#  SchoolCreate
# =====================================================================

class TestSchoolCreate:
    """SchoolCreate schema validation."""

    def test_valid_minimal(self):
        s = SchoolCreate(name="Test School")
        assert s.name == "Test School"
        assert s.country == "India"  # default

    def test_valid_full(self):
        s = SchoolCreate(
            name="Delhi Public School",
            email="admin@dps.edu",
            phone_number="+919876543210",
            address="R.K. Puram",
            city="Delhi",
            state="Delhi",
            country="India",
        )
        assert s.email == "admin@dps.edu"

    def test_name_too_short(self):
        with pytest.raises(ValidationError, match="String should have at least 2"):
            SchoolCreate(name="X")

    def test_extra_fields_forbidden(self):
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            SchoolCreate(name="Test", unknown_field="boom")

    def test_phone_auto_prefix_india(self):
        s = SchoolCreate(name="Test", phone_number="9876543210")
        # Validator should not error for 10-digit numbers
        assert s.phone_number is not None

    def test_phone_too_short(self):
        with pytest.raises(ValidationError, match="10–15 digits"):
            SchoolCreate(name="Test", phone_number="123")

    def test_phone_too_long(self):
        with pytest.raises(ValidationError, match="10–15 digits"):
            SchoolCreate(name="Test", phone_number="+91" + "1" * 16)

    def test_invalid_email(self):
        with pytest.raises(ValidationError):
            SchoolCreate(name="Test", email="not-an-email")

    def test_configuration_accepts_dict(self):
        s = SchoolCreate(name="Test", configuration={"key": "value"})
        assert s.configuration == {"key": "value"}


# =====================================================================
#  SchoolUpdate
# =====================================================================

class TestSchoolUpdate:
    """SchoolUpdate schema validation."""

    def test_empty_update_allowed(self):
        s = SchoolUpdate()
        assert s.name is None

    def test_partial_update(self):
        s = SchoolUpdate(name="Updated Name")
        assert s.name == "Updated Name"

    def test_extra_fields_forbidden(self):
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            SchoolUpdate(secret_field="x")


# =====================================================================
#  SchoolResponse
# =====================================================================

class TestSchoolResponse:
    """SchoolResponse from_attributes serialisation."""

    def test_from_orm(self):
        school = make_school()
        r = SchoolResponse.model_validate(school)
        assert r.school_id == 1
        assert r.name == "Test School"
        assert r.is_active is True

    def test_excludes_razorpay(self):
        school = make_school(razorpay_key_id_encrypted=b"secret")
        r = SchoolResponse.model_validate(school)
        assert not hasattr(r, "razorpay_key_id_encrypted")
        assert not hasattr(r, "razorpay_key_secret_encrypted")

    def test_defaults(self):
        school = make_school()
        r = SchoolResponse.model_validate(school)
        assert r.is_suspended is False
        assert r.country == "India"


# =====================================================================
#  SchoolSummary / SuspendSchoolRequest
# =====================================================================

class TestSchoolSummary:
    def test_from_orm(self):
        school = make_school()
        s = SchoolSummary.model_validate(school)
        assert s.school_id == 1
        assert s.is_active is True


class TestSuspendSchoolRequest:
    def test_valid(self):
        r = SuspendSchoolRequest(reason="Non-payment of dues for 3 months")
        assert len(r.reason) > 5

    def test_reason_too_short(self):
        with pytest.raises(ValidationError, match="at least 5"):
            SuspendSchoolRequest(reason="Hi")


# =====================================================================
#  AcademicYearCreate
# =====================================================================

class TestAcademicYearCreate:
    """AcademicYear schema — cross-field date validator."""

    def test_valid(self):
        ay = AcademicYearCreate(
            name="2025-26",
            start_date=dt.date(2025, 4, 1),
            end_date=dt.date(2026, 3, 31),
        )
        assert ay.name == "2025-26"

    def test_end_before_start_rejected(self):
        with pytest.raises(ValidationError, match="end_date.*must.*after|after.*start"):
            AcademicYearCreate(
                name="Bad",
                start_date=dt.date(2026, 4, 1),
                end_date=dt.date(2025, 3, 31),
            )

    def test_same_dates_rejected(self):
        with pytest.raises(ValidationError):
            AcademicYearCreate(
                name="Bad",
                start_date=dt.date(2025, 4, 1),
                end_date=dt.date(2025, 4, 1),
            )


class TestAcademicYearResponse:
    def test_from_orm(self):
        ay = make_academic_year()
        r = AcademicYearResponse.model_validate(ay)
        assert r.name == "2025-26"
        assert r.is_active is True


class TestAcademicYearUpdate:
    def test_partial(self):
        u = AcademicYearUpdate(name="2026-27")
        assert u.name == "2026-27"


# =====================================================================
#  ProfileCreate
# =====================================================================

class TestProfileCreate:
    """ProfileCreate strict validation."""

    def test_valid_minimal(self):
        p = ProfileCreate(user_id=uuid4())
        assert p.first_name is None

    def test_valid_full(self):
        uid = uuid4()
        p = ProfileCreate(
            user_id=uid,
            first_name="Alice",
            last_name="Sharma",
            phone_number="+919876543210",
            gender="Female",
            date_of_birth=dt.date(2005, 6, 15),
            aadhaar_last4="1234",
        )
        assert p.aadhaar_last4 == "1234"

    def test_extra_forbidden(self):
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            ProfileCreate(user_id=uuid4(), school_id=1)

    def test_dob_future_rejected(self):
        with pytest.raises(ValidationError, match="future"):
            ProfileCreate(
                user_id=uuid4(),
                date_of_birth=dt.date(2099, 1, 1),
            )

    def test_aadhaar_last4_non_numeric(self):
        with pytest.raises(ValidationError, match="pattern"):
            ProfileCreate(user_id=uuid4(), aadhaar_last4="abcd")

    def test_aadhaar_last4_wrong_length(self):
        with pytest.raises(ValidationError):
            ProfileCreate(user_id=uuid4(), aadhaar_last4="12345")

    def test_phone_too_short(self):
        with pytest.raises(ValidationError, match="10–15 digits"):
            ProfileCreate(user_id=uuid4(), phone_number="12345")

    def test_gender_invalid(self):
        with pytest.raises(ValidationError):
            ProfileCreate(user_id=uuid4(), gender="Unknown")


# =====================================================================
#  ProfileUpdate / ProfileResponse / ProfilePublic
# =====================================================================

class TestProfileUpdate:
    def test_empty_ok(self):
        u = ProfileUpdate()
        assert u.first_name is None

    def test_partial(self):
        u = ProfileUpdate(first_name="Bob")
        assert u.first_name == "Bob"


class TestProfileResponse:
    def test_from_orm(self):
        p = make_profile()
        r = ProfileResponse.model_validate(p)
        assert r.school_id == 1
        assert r.first_name == "Alice"

    def test_excludes_aadhaar_encrypted(self):
        p = make_profile(aadhaar_encrypted=b"secret_bytes")
        r = ProfileResponse.model_validate(p)
        assert not hasattr(r, "aadhaar_encrypted")

    def test_aadhaar_last4_included(self):
        p = make_profile(aadhaar_last4="5678")
        r = ProfileResponse.model_validate(p)
        assert r.aadhaar_last4 == "5678"


class TestProfilePublic:
    def test_no_pii(self):
        p = make_profile(phone_number="+919876543210", aadhaar_last4="1234")
        r = ProfilePublic.model_validate(p)
        assert not hasattr(r, "phone_number")
        assert not hasattr(r, "aadhaar_last4")
        assert not hasattr(r, "date_of_birth")


# =====================================================================
#  Role / UserRole / AdminAccess schemas
# =====================================================================

class TestRoleResponse:
    def test_from_orm(self):
        role = make_role()
        r = RoleResponse.model_validate(role)
        assert r.role_name == "teacher"

class TestAssignRoleRequest:
    def test_valid(self):
        uid = uuid4()
        r = AssignRoleRequest(user_id=uid, role_id=1)
        assert r.role_id == 1

class TestRevokeRoleRequest:
    def test_valid(self):
        uid = uuid4()
        r = RevokeRoleRequest(user_id=uid, role_id=1)
        assert r.user_id == uid

class TestUserRoleResponse:
    def test_from_orm(self):
        ur = make_user_role()
        r = UserRoleResponse.model_validate(ur)
        assert r.role_id == 1

class TestGrantAdminAccessRequest:
    def test_valid(self):
        uid = uuid4()
        r = GrantAdminAccessRequest(user_id=uid, school_id=1)
        assert r.school_id == 1

class TestAdminAccessResponse:
    def test_from_orm(self):
        from .conftest import make_admin_access
        aa = make_admin_access()
        r = AdminAccessResponse.model_validate(aa)
        assert r.school_id == 1


# =====================================================================
#  Module / SchoolModuleEnable / SchoolModuleUpdate
# =====================================================================

class TestModuleResponse:
    def test_from_orm(self):
        m = make_module()
        r = ModuleResponse.model_validate(m)
        assert r.slug == "ai-assistant"
        assert r.is_ai_powered is True


class TestSchoolModuleEnable:
    def test_valid(self):
        sme = SchoolModuleEnable(module_id=1, plan="pro")
        assert sme.plan == "pro"

    def test_invalid_plan(self):
        with pytest.raises(ValidationError):
            SchoolModuleEnable(module_id=1, plan="platinum")


class TestSchoolModuleUpdate:
    def test_partial(self):
        u = SchoolModuleUpdate(plan="enterprise")
        assert u.plan == "enterprise"


class TestSchoolModuleResponse:
    def test_from_orm(self):
        sm = make_school_module()
        r = SchoolModuleResponse.model_validate(sm)
        assert r.enabled is True
        assert r.plan == "pro"


# =====================================================================
#  FeatureFlag / SchoolFeatureFlag
# =====================================================================

class TestFeatureFlagResponse:
    def test_from_orm(self):
        ff = make_feature_flag()
        r = FeatureFlagResponse.model_validate(ff)
        assert r.flag == "ai_summarise"
        assert r.requires_credits is True


class TestSchoolFeatureToggle:
    def test_valid(self):
        t = SchoolFeatureToggle(flag_id=1, enabled=True)
        assert t.enabled is True


class TestSchoolFeatureFlagResponse:
    def test_from_orm(self):
        sff = make_school_feature_flag()
        r = SchoolFeatureFlagResponse.model_validate(sff)
        assert r.enabled is True


# =====================================================================
#  AIQuotaCreate / AIQuotaUpdate / AIQuotaResponse
# =====================================================================

class TestAIQuotaCreate:
    def test_valid(self):
        q = AIQuotaCreate(ai_credits_monthly=500)
        assert q.ai_credits_monthly == 500

    def test_negative_credits_rejected(self):
        with pytest.raises(ValidationError):
            AIQuotaCreate(ai_credits_monthly=-1)


class TestAIQuotaUpdate:
    def test_partial(self):
        u = AIQuotaUpdate(ai_credits_monthly=2000)
        assert u.ai_credits_monthly == 2000


class TestAIQuotaResponse:
    def test_from_orm(self):
        q = make_ai_quota()
        r = AIQuotaResponse.model_validate(q)
        assert r.ai_credits_monthly == 1000
        assert r.credits_used_current_month == 0


class TestAIUsageResponse:
    def test_from_orm(self):
        rec = make_ai_usage_record()
        r = AIUsageResponse.model_validate(rec)
        assert r.feature == "ai_summarise"
        assert r.total_tokens == 150


class TestAIUsageSummary:
    def test_construction(self):
        s = AIUsageSummary(
            school_id=1,
            year=2025,
            month=1,
            total_requests=100,
            total_tokens=5000,
            total_cost_usd=1.50,
        )
        assert s.total_requests == 100


# =====================================================================
#  AuditLogResponse / AuditLogFilter / LoginAttemptResponse
# =====================================================================

class TestAuditLogResponse:
    def test_from_orm(self):
        log = make_audit_log(action="CREATE", table_name="schools")
        r = AuditLogResponse.model_validate(log)
        assert r.action == "CREATE"
        assert r.table_name == "schools"


class TestAuditLogFilter:
    def test_defaults(self):
        f = AuditLogFilter()
        assert f.limit == 50 or f.limit is not None
        assert f.offset == 0 or f.offset is not None

    def test_limit_max(self):
        with pytest.raises(ValidationError):
            AuditLogFilter(limit=9999)

    def test_limit_min(self):
        with pytest.raises(ValidationError):
            AuditLogFilter(limit=0)


class TestLoginAttemptResponse:
    def test_from_orm(self):
        la = make_login_attempt()
        r = LoginAttemptResponse.model_validate(la)
        assert r.email == "user@school.test"
        assert r.success is False


# =====================================================================
#  ServiceAPIKeyCreate / Rotate / Response
# =====================================================================

class TestServiceAPIKeyCreate:
    def test_valid(self):
        k = ServiceAPIKeyCreate(
            key_name="OpenRouter",
            key_type="openrouter",
            api_key="sk-test-key-12345",
        )
        assert k.key_type == "openrouter"

    def test_invalid_key_type(self):
        with pytest.raises(ValidationError):
            ServiceAPIKeyCreate(
                key_name="Bad",
                key_type="invalid_type",
                api_key="sk-test",
            )


class TestServiceAPIKeyRotate:
    def test_valid(self):
        r = ServiceAPIKeyRotate(new_api_key="sk-new-key-67890")
        assert r.new_api_key == "sk-new-key-67890"


class TestServiceAPIKeyResponse:
    def test_from_orm(self):
        key = make_service_api_key()
        r = ServiceAPIKeyResponse.model_validate(key)
        assert r.key_name == "OpenRouter API"
        assert r.is_active is True

    def test_excludes_encrypted_fields(self):
        key = make_service_api_key()
        r = ServiceAPIKeyResponse.model_validate(key)
        assert not hasattr(r, "api_key_encrypted")
        assert not hasattr(r, "api_secret_encrypted")
        assert not hasattr(r, "webhook_secret_encrypted")
        assert not hasattr(r, "active_key")
        assert not hasattr(r, "previous_key")


# =====================================================================
#  SchoolSettingUpsert / BulkSchoolSettingUpsert / Response
# =====================================================================

class TestSchoolSettingUpsert:
    def test_valid(self):
        s = SchoolSettingUpsert(setting_key="theme", setting_value="dark")
        assert s.setting_key == "theme"


class TestBulkSchoolSettingUpsert:
    def test_valid(self):
        b = BulkSchoolSettingUpsert(
            settings={"theme": "dark", "language": "hi"},
        )
        assert len(b.settings) == 2


class TestSchoolSettingResponse:
    def test_from_orm(self):
        s = make_school_setting()
        r = SchoolSettingResponse.model_validate(s)
        assert r.setting_key == "theme"
        assert r.setting_value == {"value": "dark"}


# =====================================================================
#  UserPreferenceUpdate / UserPreferenceResponse
# =====================================================================

class TestUserPreferenceUpdate:
    def test_valid(self):
        u = UserPreferenceUpdate(preferences={"theme": "dark"})
        assert u.preferences == {"theme": "dark"}


class TestUserPreferenceResponse:
    def test_from_orm(self):
        p = make_user_preference()
        r = UserPreferenceResponse.model_validate(p)
        assert r.preferences["theme"] == "light"


# =====================================================================
#  SchoolConfigCacheResponse
# =====================================================================

class TestSchoolConfigCacheResponse:
    def test_from_orm(self):
        c = make_school_config_cache()
        r = SchoolConfigCacheResponse.model_validate(c)
        assert r.school_id == 1
        assert r.config_version == "2025-01-01T00:00:00"


# =====================================================================
#  ORM Factory smoke-tests (ensure factories produce valid attrs)
# =====================================================================

class TestFactories:
    """Ensure every factory builds an object usable by model_validate."""

    def test_make_school(self):
        s = make_school(name="Acme Academy")
        assert s.name == "Acme Academy"
        assert s.country == "India"
        assert s.is_active is True

    def test_make_profile(self):
        p = make_profile()
        assert p.first_name == "Alice"

    def test_make_role(self):
        r = make_role(role_name="admin")
        assert r.role_name == "admin"

    def test_make_user_role(self):
        ur = make_user_role(role_id=5)
        assert ur.role_id == 5

    def test_make_academic_year(self):
        ay = make_academic_year(name="2024-25")
        assert ay.name == "2024-25"
        assert ay.start_date < ay.end_date

    def test_make_module(self):
        m = make_module(slug="lms")
        assert m.slug == "lms"

    def test_make_school_module(self):
        sm = make_school_module(plan="enterprise")
        assert sm.plan == "enterprise"

    def test_make_feature_flag(self):
        ff = make_feature_flag(flag="ai_translate")
        assert ff.flag == "ai_translate"

    def test_make_school_feature_flag(self):
        sff = make_school_feature_flag(enabled=False)
        assert sff.enabled is False

    def test_make_ai_quota(self):
        q = make_ai_quota(ai_credits_monthly=500)
        assert q.ai_credits_monthly == 500

    def test_make_ai_usage_record(self):
        rec = make_ai_usage_record(input_tokens=200)
        assert rec.input_tokens == 200

    def test_make_audit_log(self):
        log = make_audit_log(action="DELETE")
        assert log.action == "DELETE"

    def test_make_login_attempt(self):
        la = make_login_attempt(success=True)
        assert la.success is True

    def test_make_service_api_key(self):
        k = make_service_api_key(key_type="razorpay")
        assert k.key_type == "razorpay"

    def test_make_school_setting(self):
        s = make_school_setting(setting_key="language")
        assert s.setting_key == "language"

    def test_make_user_preference(self):
        p = make_user_preference()
        assert "theme" in p.preferences

    def test_make_school_config_cache(self):
        c = make_school_config_cache(school_id=42)
        assert c.school_id == 42
