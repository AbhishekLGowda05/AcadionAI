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
    - ``AadhaarUpdateRequest``    — full Aadhaar encrypt payload
    - ``ProfileResponse``         — full authenticated profile
    - ``ProfilePublic``           — safe public projection

**Roles & Access**
    - ``RoleResponse``            — role definition (read-only)
    - ``AssignRoleRequest``       — assign role to user
    - ``RevokeRoleRequest``       — revoke role from user
    - ``UserRoleResponse``        — assigned role representation

**Modules**
    - ``ModuleResponse``          — module catalogue entry
    - ``SchoolModuleEnable``      — enable module for school
    - ``SchoolModuleDisable``     — disable module for school
    - ``SchoolModuleUpdate``      — update module subscription
    - ``SchoolModuleResponse``    — school module subscription

**AI Quota & Usage**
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
    AIQuotaResponse,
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

# -- Modules --------------------------------------------------------------
from app.modules.core.schemas.module import (
    ModuleResponse,
    SchoolModuleDisable,
    SchoolModuleEnable,
    SchoolModuleResponse,
    SchoolModuleUpdate,
)

# -- Profile (User Identity) ---------------------------------------------
from app.modules.core.schemas.profile import (
    AadhaarUpdateRequest,
    BulkImportJobResponse,
    BulkImportRequest,
    BulkImportStatusResponse,
    BulkImportUserRecord,
    CreateStaffRequest,
    CreateUserWithAuthRequest,
    DeactivateAndRevokeResponse,
    ProfileCreate,
    ProfilePublic,
    ProfileResponse,
    ProfileUpdate,
)

# -- Roles & Access -------------------------------------------------------
from app.modules.core.schemas.role import (
    AssignRoleRequest,
    PermissionsMapResponse,
    RevokeRoleRequest,
    RoleResponse,
    UserRoleResponse,
)
from app.modules.core.schemas.school import (
    ActivityFeedItem,
    DashboardKPIResponse,
    OnboardingStatusResponse,
    PaymentConfigStatusResponse,
    PaymentConfigUpdate,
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
    "PaymentConfigUpdate",
    "DashboardKPIResponse",
    "OnboardingStatusResponse",
    "PaymentConfigStatusResponse",
    "ActivityFeedItem",
    # Academic Year
    "AcademicYearCreate",
    "AcademicYearUpdate",
    "AcademicYearResponse",
    # Profile
    "ProfileCreate",
    "ProfileUpdate",
    "AadhaarUpdateRequest",
    "ProfileResponse",
    "ProfilePublic",
    "CreateStaffRequest",
    "DeactivateAndRevokeResponse",
    "CreateUserWithAuthRequest",
    "BulkImportUserRecord",
    "BulkImportRequest",
    "BulkImportJobResponse",
    "BulkImportStatusResponse",
    # Roles & Access
    "RoleResponse",
    "AssignRoleRequest",
    "RevokeRoleRequest",
    "UserRoleResponse",
    "PermissionsMapResponse",
    # Modules
    "ModuleResponse",
    "SchoolModuleEnable",
    "SchoolModuleDisable",
    "SchoolModuleUpdate",
    "SchoolModuleResponse",
    # AI Quota & Usage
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
