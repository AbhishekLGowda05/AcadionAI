"""
Core Module — SQLAlchemy ORM Models

Public re-exports for all core domain models.  Other modules and layers
(repositories, services, API) should import from here::

    from app.modules.core.models import School, Profile, AcademicYear

Model inventory (19 models across 9 files):

**School & Academic Year**
    - ``School``          — Multi-tenant root entity
    - ``AcademicYear``    — School's academic year definitions

**Identity & Access Control**
    - ``Profile``         — User identity (linked to auth.users)
    - ``Role``            — Platform-wide role definitions
    - ``UserRole``        — User ↔ Role many-to-many
    - ``AdminSchoolAccess`` — Cross-school admin access grants

**Module & Feature Management**
    - ``Module``          — Platform module catalogue
    - ``SchoolModule``    — School module subscriptions
    - ``FeatureFlag``     — Feature flag definitions
    - ``SchoolFeatureFlag`` — Per-school feature toggles

**AI Quota & Usage**
    - ``SchoolAIQuota``   — Per-school AI credit/spend limits
    - ``AIUsageRecord``   — AI invocation log (partitioned)

**API Key Vault**
    - ``ServiceAPIKey``   — Encrypted third-party API keys

**Audit & Security**
    - ``AuditLog``        — System-wide change audit trail (partitioned)
    - ``LoginAttempt``    — Authentication attempt log

**Settings & Cache**
    - ``SchoolSetting``   — Per-school key-value config
    - ``UserPreference``  — Per-user preference blob
    - ``SchoolConfigCache`` — Materialized config snapshot
"""

# -- School & Academic Year --------------------------------------------------
from app.modules.core.models.school import School
from app.modules.core.models.academic_year import AcademicYear

# -- Identity & Access Control -----------------------------------------------
from app.modules.core.models.profile import Profile
from app.modules.core.models.role import Role, UserRole
from app.modules.core.models.admin_access import AdminSchoolAccess

# -- Module & Feature Management ---------------------------------------------
from app.modules.core.models.module import Module, SchoolModule
from app.modules.core.models.feature_flag import FeatureFlag, SchoolFeatureFlag

# -- AI Quota & Usage --------------------------------------------------------
from app.modules.core.models.ai_usage import SchoolAIQuota, AIUsageRecord

# -- API Key Vault -----------------------------------------------------------
from app.modules.core.models.service_api_key import ServiceAPIKey

# -- Audit & Security --------------------------------------------------------
from app.modules.core.models.audit_log import AuditLog, LoginAttempt

# -- Settings & Cache --------------------------------------------------------
from app.modules.core.models.settings import SchoolSetting, UserPreference, SchoolConfigCache

__all__ = [
    # School & Academic Year
    "School",
    "AcademicYear",
    # Identity & Access Control
    "Profile",
    "Role",
    "UserRole",
    "AdminSchoolAccess",
    # Module & Feature Management
    "Module",
    "SchoolModule",
    "FeatureFlag",
    "SchoolFeatureFlag",
    # AI Quota & Usage
    "SchoolAIQuota",
    "AIUsageRecord",
    # API Key Vault
    "ServiceAPIKey",
    # Audit & Security
    "AuditLog",
    "LoginAttempt",
    # Settings & Cache
    "SchoolSetting",
    "UserPreference",
    "SchoolConfigCache",
]
