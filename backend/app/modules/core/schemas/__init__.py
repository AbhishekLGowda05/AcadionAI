"""
Core Module — Pydantic Schemas (API Contracts)

Public re-exports for all core domain schemas.  Services and API
endpoints should import from here::

    from app.modules.core.schemas import SchoolCreate, SchoolResponse

Schema inventory (40 schemas across 10 files):

**School**
    - ``SchoolCreate``            — register a new school
    - ``SchoolUpdate``            — partial school update
    - ``SchoolResponse``          — full school representation
    - ``SchoolSummary``           — lightweight projection
    - ``SuspendSchoolRequest``    — suspend action payload

**Academic Year**
    - ``AcademicYearCreate``      — create academic year
    - ``AcademicYearUpdate``      — partial year update
    - ``AcademicYearResponse``    — full year representation

**Profile (User Identity)**
    - ``ProfileCreate``           — admin-only profile creation
    - ``ProfileUpdate``           — self-service / admin update
    - ``ProfileResponse``         — full authenticated profile
    - ``ProfilePublic``           — safe public projection

**Roles & Access**
    - ``RoleResponse``            — role definition (read-only)
    - ``AssignRoleRequest``       — assign role to user
    - ``RevokeRoleRequest``       — revoke role from user
    - ``UserRoleResponse``        — assigned role representation
    - ``GrantAdminAccessRequest`` — grant cross-school access
    - ``AdminAccessResponse``     — admin access grant

**Modules**
    - ``ModuleResponse``          — module catalogue entry
    - ``SchoolModuleEnable``      — enable module for school
    - ``SchoolModuleUpdate``      — update module subscription
    - ``SchoolModuleResponse``    — school module subscription

**Feature Flags**
    - ``FeatureFlagResponse``       — feature flag definition
    - ``SchoolFeatureToggle``       — toggle feature for school
    - ``SchoolFeatureFlagResponse`` — per-school feature state

**AI Quota & Usage**
    - ``AIQuotaCreate``           — initial quota setup
    - ``AIQuotaUpdate``           — partial quota update
    - ``AIQuotaResponse``         — full quota state
    - ``AIUsageResponse``         — single usage record
    - ``AIUsageSummary``          — aggregated monthly summary

**API Keys**
    - ``ServiceAPIKeyCreate``     — register new API key
    - ``ServiceAPIKeyRotate``     — rotate existing key
    - ``ServiceAPIKeyResponse``   — safe key metadata

**Audit & Login**
    - ``AuditLogResponse``        — audit trail entry
    - ``AuditLogFilter``          — audit query filters
    - ``LoginAttemptResponse``    — login attempt record

**Settings & Preferences**
    - ``SchoolSettingUpsert``         — create/update setting
    - ``BulkSchoolSettingUpsert``     — batch upsert settings
    - ``SchoolSettingResponse``       — single setting entry
    - ``UserPreferenceUpdate``        — update preferences
    - ``UserPreferenceResponse``      — current preferences
    - ``SchoolConfigCacheResponse``   — config cache snapshot
"""

# -- School ---------------------------------------------------------------
# -- Academic Year --------------------------------------------------------
from app.modules.core.schemas.academic_year import (
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
)

# -- AI Quota & Usage -----------------------------------------------------
from app.modules.core.schemas.ai_usage import (
    AIQuotaCreate,
    AIQuotaResponse,
    AIQuotaUpdate,
    AIUsageResponse,
    AIUsageSummary,
)

# -- API Keys -------------------------------------------------------------
from app.modules.core.schemas.api_key import (
    ServiceAPIKeyCreate,
    ServiceAPIKeyResponse,
    ServiceAPIKeyRotate,
)

# -- Audit & Login --------------------------------------------------------
from app.modules.core.schemas.audit import (
    AuditLogFilter,
    AuditLogResponse,
    LoginAttemptResponse,
)

# -- Feature Flags --------------------------------------------------------
from app.modules.core.schemas.feature_flag import (
    FeatureFlagResponse,
    SchoolFeatureFlagResponse,
    SchoolFeatureToggle,
)

# -- Modules --------------------------------------------------------------
from app.modules.core.schemas.module import (
    ModuleResponse,
    SchoolModuleEnable,
    SchoolModuleResponse,
    SchoolModuleUpdate,
)

# -- Profile (User Identity) ---------------------------------------------
from app.modules.core.schemas.profile import (
    ProfileCreate,
    ProfilePublic,
    ProfileResponse,
    ProfileUpdate,
)

# -- Roles & Access -------------------------------------------------------
from app.modules.core.schemas.role import (
    AdminAccessResponse,
    AssignRoleRequest,
    GrantAdminAccessRequest,
    RevokeRoleRequest,
    RoleResponse,
    UserRoleResponse,
)
from app.modules.core.schemas.school import (
    SchoolCreate,
    SchoolResponse,
    SchoolSummary,
    SchoolUpdate,
    SuspendSchoolRequest,
)

# -- Settings & Preferences -----------------------------------------------
from app.modules.core.schemas.settings import (
    BulkSchoolSettingUpsert,
    SchoolConfigCacheResponse,
    SchoolSettingResponse,
    SchoolSettingUpsert,
    UserPreferenceResponse,
    UserPreferenceUpdate,
)

__all__ = [
    # School
    "SchoolCreate",
    "SchoolUpdate",
    "SchoolResponse",
    "SchoolSummary",
    "SuspendSchoolRequest",
    # Academic Year
    "AcademicYearCreate",
    "AcademicYearUpdate",
    "AcademicYearResponse",
    # Profile
    "ProfileCreate",
    "ProfileUpdate",
    "ProfileResponse",
    "ProfilePublic",
    # Roles & Access
    "RoleResponse",
    "AssignRoleRequest",
    "RevokeRoleRequest",
    "UserRoleResponse",
    "GrantAdminAccessRequest",
    "AdminAccessResponse",
    # Modules
    "ModuleResponse",
    "SchoolModuleEnable",
    "SchoolModuleUpdate",
    "SchoolModuleResponse",
    # Feature Flags
    "FeatureFlagResponse",
    "SchoolFeatureToggle",
    "SchoolFeatureFlagResponse",
    # AI Quota & Usage
    "AIQuotaCreate",
    "AIQuotaUpdate",
    "AIQuotaResponse",
    "AIUsageResponse",
    "AIUsageSummary",
    # API Keys
    "ServiceAPIKeyCreate",
    "ServiceAPIKeyRotate",
    "ServiceAPIKeyResponse",
    # Audit & Login
    "AuditLogResponse",
    "AuditLogFilter",
    "LoginAttemptResponse",
    # Settings & Preferences
    "SchoolSettingUpsert",
    "BulkSchoolSettingUpsert",
    "SchoolSettingResponse",
    "UserPreferenceUpdate",
    "UserPreferenceResponse",
    "SchoolConfigCacheResponse",
]
