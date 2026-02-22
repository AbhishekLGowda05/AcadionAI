"""
Core Module — Service Layer

Public re-exports for all core domain services.  API endpoints and
other modules should import from here::

    from app.modules.core.services import SchoolService, ProfileService

Service inventory (8 services):
    - ``SchoolService``     — school CRUD, academic years, payment config
    - ``ProfileService``    — profile CRUD, aadhaar encryption, photo upload
    - ``RoleService``       — RBAC roles, user-role assignment, admin access
    - ``ModuleService``     — module subscriptions, feature flags
    - ``AIQuotaService``    — AI credit quotas, usage recording
    - ``AuditService``      — audit trail queries, login attempt tracking
    - ``APIKeyService``     — encrypted API key vault management
    - ``SettingsService``   — school settings, user preferences, config cache
"""

from app.modules.core.services.ai_quota_service import AIQuotaService
from app.modules.core.services.api_key_service import APIKeyService
from app.modules.core.services.audit_service import AuditService
from app.modules.core.services.module_service import ModuleService
from app.modules.core.services.profile_service import ProfileService
from app.modules.core.services.role_service import RoleService
from app.modules.core.services.school_service import SchoolService
from app.modules.core.services.settings_service import SettingsService

__all__ = [
    "SchoolService",
    "ProfileService",
    "RoleService",
    "ModuleService",
    "AIQuotaService",
    "AuditService",
    "APIKeyService",
    "SettingsService",
]
