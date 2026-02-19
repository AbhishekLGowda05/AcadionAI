"""
Core Module — FastAPI Router

Complete API surface for the core platform module covering:

- **Schools**        — School CRUD, payment config, suspend/activate
- **Academic Years** — Academic year lifecycle
- **Profiles**       — User identity, Aadhaar encryption, photo upload
- **Roles & RBAC**   — Role listing, assignment, revocation
- **Admin Access**   — Cross-school admin grants (super-admin)
- **Modules**        — Module subscriptions, feature flags
- **AI Quota**       — AI credit quotas and usage tracking
- **Audit**          — Audit log queries, login attempt tracking
- **API Keys**       — Encrypted API key vault management
- **Settings**       — School settings, user preferences, config cache

All endpoints follow the project conventions:
    - ``school_id`` comes from JWT — never from request body/params
    - Encrypted fields are never exposed in responses
    - Mutating endpoints extract ``ip_address`` and ``request_id`` for audit
    - Services handle all business logic; this layer is pure routing
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_PAGE_SIZE
from app.core.logging import get_logger
from app.core.security import generate_request_id
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.infrastructure import encryption_service, storage_client
from app.infrastructure.redis_client import RedisClient, get_redis
from app.modules.core.schemas import (
    # School
    SchoolCreate,
    SchoolResponse,
    SchoolSummary,
    SchoolUpdate,
    SuspendSchoolRequest,
    # Academic Year
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
    # Profile
    ProfileCreate,
    ProfilePublic,
    ProfileResponse,
    ProfileUpdate,
    # Roles & Access
    AdminAccessResponse,
    AssignRoleRequest,
    GrantAdminAccessRequest,
    RevokeRoleRequest,
    RoleResponse,
    UserRoleResponse,
    # Modules
    ModuleResponse,
    SchoolModuleEnable,
    SchoolModuleResponse,
    SchoolModuleUpdate,
    # Feature Flags
    FeatureFlagResponse,
    SchoolFeatureFlagResponse,
    SchoolFeatureToggle,
    # AI Quota & Usage
    AIQuotaCreate,
    AIQuotaResponse,
    AIQuotaUpdate,
    AIUsageResponse,
    AIUsageSummary,
    # API Keys
    ServiceAPIKeyCreate,
    ServiceAPIKeyResponse,
    ServiceAPIKeyRotate,
    # Audit & Login
    AuditLogFilter,
    AuditLogResponse,
    LoginAttemptResponse,
    # Settings & Preferences
    BulkSchoolSettingUpsert,
    SchoolConfigCacheResponse,
    SchoolSettingResponse,
    SchoolSettingUpsert,
    UserPreferenceResponse,
    UserPreferenceUpdate,
)
from app.modules.core.services import (
    AIQuotaService,
    APIKeyService,
    AuditService,
    ModuleService,
    ProfileService,
    RoleService,
    SchoolService,
    SettingsService,
)

logger = get_logger(__name__)

router = APIRouter()

# -- Reusable role dependencies -------------------------------------------
_any_authenticated = Depends(get_current_user)
_admin = Depends(require_role(["admin"]))
_super_admin = Depends(require_role(["super_admin"]))
_admin_teacher = Depends(require_role(["admin", "teacher"]))


# ======================================================================
# Helpers
# ======================================================================

def _extract_request_context(request: Request) -> tuple[str, str]:
    """Extract IP address and request ID from the incoming request."""
    ip_address = request.client.host if request.client else "unknown"
    request_id = request.headers.get("X-Request-ID") or generate_request_id()
    return ip_address, request_id


# ######################################################################
#                        SCHOOL MANAGEMENT
# ######################################################################


@router.post(
    "/schools",
    response_model=SchoolResponse,
    status_code=201,
    summary="Create a new school",
    tags=["Core — Schools"],
)
async def create_school(
    body: SchoolCreate,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """Create a new school on the platform. **Super-admin only.**"""
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.create_school(body, user, ip_address=ip, request_id=rid)


@router.get(
    "/schools/me/config",
    response_model=dict[str, Any],
    summary="Get school config summary (cached)",
    tags=["Core — Schools"],
)
async def get_my_school_config(
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, Any]:
    """
    Lightweight cached configuration summary for the dashboard.

    Uses a Redis cache (10 min TTL) for fast responses.
    """
    service = SchoolService(db, redis, encryption_service)
    return await service.get_school_config_summary(user)


@router.get(
    "/schools/me/with-active-year",
    summary="Get school with active academic year",
    tags=["Core — Schools"],
)
async def get_my_school_with_active_year(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, Any]:
    """Return the current user's school and its active academic year."""
    service = SchoolService(db, redis, encryption_service)
    return await service.get_school_with_active_year(user)


@router.get(
    "/schools/{school_id}",
    response_model=SchoolResponse,
    summary="Get school by ID",
    tags=["Core — Schools"],
)
async def get_school(
    school_id: int,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """
    Fetch a school by ID.

    The service validates that the school belongs to the authenticated
    user, unless the user is a super-admin.
    """
    service = SchoolService(db, redis, encryption_service)
    return await service.get_school(school_id, user)


@router.patch(
    "/schools/{school_id}",
    response_model=SchoolResponse,
    summary="Update school profile",
    tags=["Core — Schools"],
)
async def update_school(
    school_id: int,  # noqa: ARG001  — path clarity; service uses JWT school_id
    body: SchoolUpdate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """Update the school's profile fields. **School admin only.**"""
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.update_school(body, user, ip_address=ip, request_id=rid)


@router.patch(
    "/schools/{school_id}/payment-config",
    response_model=SchoolResponse,
    summary="Update payment gateway config",
    tags=["Core — Schools"],
)
async def update_payment_config(
    school_id: int,  # noqa: ARG001
    body: dict[str, Any],
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """
    Update Razorpay payment gateway credentials.

    Raw keys are encrypted by the service before storage and are
    **never** returned in any API response.
    """
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.update_payment_config(
        razorpay_key_id=body.get("razorpay_key_id"),
        razorpay_key_secret=body.get("razorpay_key_secret"),
        razorpay_webhook_secret=body.get("razorpay_webhook_secret"),
        current_user=user,
        ip_address=ip,
        request_id=rid,
    )


@router.post(
    "/schools/{school_id}/suspend",
    response_model=SchoolResponse,
    summary="Suspend a school",
    tags=["Core — Schools"],
)
async def suspend_school(
    school_id: int,
    body: SuspendSchoolRequest,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """Suspend a school with a reason. **Super-admin only.**"""
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    # Suspend is handled at the repo level; use update_school to set flags
    from app.modules.core.repositories import AuditRepository, SchoolRepository

    repo = SchoolRepository(db)
    audit_repo = AuditRepository(db)

    await repo.suspend_school(school_id, body.reason)

    await audit_repo.log_action({
        "school_id": school_id,
        "user_id": user["user_id"],
        "action": "SUSPEND",
        "table_name": "schools",
        "record_id": str(school_id),
        "new_data": {"is_suspended": True, "suspension_reason": body.reason},
        "ip_address": ip,
        "request_id": rid,
        "created_at": dt.datetime.now(dt.timezone.utc),
    })

    await redis.delete(f"school:{school_id}:config")
    await db.commit()

    school = await repo.get(school_id)
    return SchoolResponse.model_validate(school)


@router.post(
    "/schools/{school_id}/activate",
    response_model=SchoolResponse,
    summary="Activate a suspended school",
    tags=["Core — Schools"],
)
async def activate_school(
    school_id: int,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolResponse:
    """Re-activate a suspended school. **Super-admin only.**"""
    ip, rid = _extract_request_context(request)

    from app.modules.core.repositories import AuditRepository, SchoolRepository

    repo = SchoolRepository(db)
    audit_repo = AuditRepository(db)

    await repo.activate_school(school_id)

    await audit_repo.log_action({
        "school_id": school_id,
        "user_id": user["user_id"],
        "action": "ACTIVATE",
        "table_name": "schools",
        "record_id": str(school_id),
        "new_data": {"is_suspended": False, "is_active": True},
        "ip_address": ip,
        "request_id": rid,
        "created_at": dt.datetime.now(dt.timezone.utc),
    })

    await redis.delete(f"school:{school_id}:config")
    await db.commit()

    school = await repo.get(school_id)
    return SchoolResponse.model_validate(school)


# ######################################################################
#                        ACADEMIC YEARS
# ######################################################################


@router.get(
    "/schools/{school_id}/academic-years",
    response_model=list[AcademicYearResponse],
    summary="List academic years",
    tags=["Core — Academic Years"],
)
async def list_academic_years(
    school_id: int,  # noqa: ARG001
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[AcademicYearResponse]:
    """List all academic years for the current user's school."""
    service = SchoolService(db, redis, encryption_service)
    return await service.list_academic_years(user)


@router.post(
    "/schools/{school_id}/academic-years",
    response_model=AcademicYearResponse,
    status_code=201,
    summary="Create academic year",
    tags=["Core — Academic Years"],
)
async def create_academic_year(
    school_id: int,  # noqa: ARG001
    body: AcademicYearCreate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AcademicYearResponse:
    """
    Create a new academic year. Validates no date overlap with existing years.

    If ``is_active`` is True, all other years are deactivated.
    """
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.create_academic_year(body, user, ip_address=ip, request_id=rid)


@router.patch(
    "/academic-years/{year_id}",
    response_model=AcademicYearResponse,
    summary="Update academic year",
    tags=["Core — Academic Years"],
)
async def update_academic_year(
    year_id: int,
    body: AcademicYearUpdate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AcademicYearResponse:
    """Update an existing academic year's metadata or activation status."""
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.update_academic_year(year_id, body, user, ip_address=ip, request_id=rid)


@router.post(
    "/academic-years/{year_id}/activate",
    response_model=AcademicYearResponse,
    summary="Set academic year as active",
    tags=["Core — Academic Years"],
)
async def activate_academic_year(
    year_id: int,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AcademicYearResponse:
    """Activate a specific academic year, deactivating all others."""
    ip, rid = _extract_request_context(request)
    service = SchoolService(db, redis, encryption_service)
    return await service.set_active_academic_year(year_id, user, ip_address=ip, request_id=rid)


# ######################################################################
#                            PROFILES
# ######################################################################


@router.get(
    "/profiles/me",
    response_model=ProfileResponse,
    summary="Get my profile",
    tags=["Core — Profiles"],
)
async def get_my_profile(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """Return the authenticated user's own profile."""
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.get_own_profile(user)


@router.get(
    "/profiles",
    response_model=list[ProfileResponse],
    summary="List profiles",
    tags=["Core — Profiles"],
)
async def list_profiles(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    is_active: bool | None = Query(default=None),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[ProfileResponse]:
    """List profiles within the current school. **Admin only.**"""
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.list_profiles(user, limit=limit, offset=offset, is_active=is_active)


@router.get(
    "/profiles/search",
    response_model=list[ProfileResponse],
    summary="Search profiles by name",
    tags=["Core — Profiles"],
)
async def search_profiles(
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    is_active: bool | None = Query(default=None),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[ProfileResponse]:
    """Search profiles by name within the current school. **Admin only.**"""
    from app.modules.core.repositories import ProfileRepository

    repo = ProfileRepository(db)
    profiles = await repo.search_profiles_by_name(
        school_id=user["school_id"],
        search_term=q,
        limit=limit,
        offset=offset,
    )
    return [ProfileResponse.model_validate(p) for p in profiles]


@router.get(
    "/profiles/{user_id}",
    response_model=ProfileResponse,
    summary="Get profile by user ID",
    tags=["Core — Profiles"],
)
async def get_profile(
    user_id: UUID,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """Get a specific user's profile. **Admin only** (same school)."""
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.get_profile_by_id(user_id, user)


@router.post(
    "/profiles",
    response_model=ProfileResponse,
    status_code=201,
    summary="Create a profile",
    tags=["Core — Profiles"],
)
async def create_profile(
    body: ProfileCreate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """Create a new user profile. **Admin only.**"""
    ip, rid = _extract_request_context(request)

    from app.modules.core.repositories import AuditRepository, ProfileRepository

    repo = ProfileRepository(db)
    audit_repo = AuditRepository(db)

    profile_data = body.model_dump(exclude_none=True)
    user_id_new = profile_data.pop("user_id")
    school_id = user["school_id"]

    profile = await repo.create_profile(user_id_new, school_id, profile_data)

    await audit_repo.log_action({
        "school_id": user["school_id"],
        "user_id": user["user_id"],
        "action": "CREATE",
        "table_name": "profiles",
        "record_id": str(profile.user_id),
        "new_data": {
            "user_id": str(profile.user_id),
            "first_name": profile.first_name,
            "last_name": profile.last_name,
        },
        "ip_address": ip,
        "request_id": rid,
        "created_at": dt.datetime.now(dt.timezone.utc),
    })

    await db.commit()
    return ProfileResponse.model_validate(profile)


@router.post(
    "/profiles/bulk",
    response_model=list[ProfileResponse],
    status_code=201,
    summary="Bulk create profiles",
    tags=["Core — Profiles"],
)
async def bulk_create_profiles(
    body: list[ProfileCreate],
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[ProfileResponse]:
    """Bulk create user profiles. **Admin only.**"""
    ip, rid = _extract_request_context(request)

    from app.modules.core.repositories import AuditRepository, ProfileRepository

    repo = ProfileRepository(db)
    audit_repo = AuditRepository(db)

    profiles_data = []
    for item in body:
        data = item.model_dump(exclude_none=True)
        data["school_id"] = user["school_id"]
        # bulk_create_profiles expects each dict to have user_id and school_id
        profiles_data.append(data)

    profiles = await repo.bulk_create_profiles(profiles_data)

    await audit_repo.log_action({
        "school_id": user["school_id"],
        "user_id": user["user_id"],
        "action": "BULK_CREATE",
        "table_name": "profiles",
        "new_data": {"count": len(profiles)},
        "ip_address": ip,
        "request_id": rid,
        "created_at": dt.datetime.now(dt.timezone.utc),
    })

    await db.commit()
    return [ProfileResponse.model_validate(p) for p in profiles]


@router.patch(
    "/profiles/{user_id}",
    response_model=ProfileResponse,
    summary="Update a profile",
    tags=["Core — Profiles"],
)
async def update_profile(
    user_id: UUID,
    body: ProfileUpdate,
    request: Request,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """
    Update a user profile.

    Allows self-update (user updating their own profile) or admin
    update of any profile within the same school.
    """
    ip, rid = _extract_request_context(request)
    service = ProfileService(db, redis, encryption_service, storage_client)

    # Self-update path
    if str(user["user_id"]) == str(user_id):
        return await service.update_own_profile(body, user, ip_address=ip, request_id=rid)

    # Admin path — re-validate role
    if user["role"] not in ("admin", "super_admin"):
        from app.core.exceptions import InsufficientPermissionsError

        raise InsufficientPermissionsError(
            required_role="admin",
            user_role=user["role"],
        )

    # Use profile_repo directly for admin-update of another user
    from app.modules.core.repositories import AuditRepository, ProfileRepository

    repo = ProfileRepository(db)
    audit_repo = AuditRepository(db)
    school_id = user["school_id"]

    old_profile = await repo.get_profile(user_id, school_id)
    if old_profile is None:
        from app.core.exceptions import ResourceNotFoundError

        raise ResourceNotFoundError(resource_type="Profile", resource_id=str(user_id))

    updates = body.model_dump(exclude_none=True)
    if not updates:
        return ProfileResponse.model_validate(old_profile)

    updated = await repo.update_profile(user_id, school_id, updates)

    await audit_repo.log_action({
        "school_id": school_id,
        "user_id": user["user_id"],
        "action": "UPDATE",
        "table_name": "profiles",
        "record_id": str(user_id),
        "new_data": updates,
        "ip_address": ip,
        "request_id": rid,
        "created_at": dt.datetime.now(dt.timezone.utc),
    })

    await db.commit()
    return ProfileResponse.model_validate(updated)


@router.post(
    "/profiles/{user_id}/deactivate",
    response_model=ProfileResponse,
    summary="Deactivate a profile",
    tags=["Core — Profiles"],
)
async def deactivate_profile(
    user_id: UUID,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """Deactivate a user profile. **Admin only.**"""
    ip, rid = _extract_request_context(request)
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.deactivate_profile(user_id, user, ip_address=ip, request_id=rid)


@router.post(
    "/profiles/{user_id}/activate",
    response_model=ProfileResponse,
    summary="Activate a profile",
    tags=["Core — Profiles"],
)
async def activate_profile(
    user_id: UUID,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """Re-activate a deactivated profile. **Admin only.**"""
    ip, rid = _extract_request_context(request)
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.activate_profile(user_id, user, ip_address=ip, request_id=rid)


@router.patch(
    "/profiles/{user_id}/aadhaar",
    response_model=ProfileResponse,
    summary="Update Aadhaar number",
    tags=["Core — Profiles"],
)
async def update_aadhaar(
    user_id: UUID,
    body: dict[str, str],
    request: Request,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """
    Encrypt and store an Aadhaar number.

    Accepts ``{"aadhaar": "123456789012"}``. The raw Aadhaar is
    encrypted before storage and **never** returned in responses.

    Allowed for self-update or admin update.
    """
    # Validate self-or-admin
    is_self = str(user["user_id"]) == str(user_id)
    if not is_self and user["role"] not in ("admin", "super_admin"):
        from app.core.exceptions import InsufficientPermissionsError

        raise InsufficientPermissionsError(
            required_role="admin",
            user_role=user["role"],
        )

    ip, rid = _extract_request_context(request)
    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.update_aadhaar(
        user_id=user_id,
        aadhaar_number=body["aadhaar"],
        current_user=user,
        ip_address=ip,
        request_id=rid,
    )


@router.post(
    "/profiles/{user_id}/photo",
    response_model=ProfileResponse,
    summary="Upload profile photo",
    tags=["Core — Profiles"],
)
async def upload_profile_photo(
    user_id: UUID,
    file: UploadFile,
    request: Request,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> ProfileResponse:
    """
    Upload a profile photo to R2 storage.

    Accepts ``multipart/form-data`` with a single file. Allowed for
    self-upload or admin upload.
    """
    # Validate self-or-admin
    is_self = str(user["user_id"]) == str(user_id)
    if not is_self and user["role"] not in ("admin", "super_admin"):
        from app.core.exceptions import InsufficientPermissionsError

        raise InsufficientPermissionsError(
            required_role="admin",
            user_role=user["role"],
        )

    ip, rid = _extract_request_context(request)

    # Stream-read file content (memory-efficient for small files)
    file_data = await file.read()
    content_type = file.content_type or "image/jpeg"

    service = ProfileService(db, redis, encryption_service, storage_client)
    return await service.upload_profile_photo(
        user_id=user_id,
        file_data=file_data,
        content_type=content_type,
        current_user=user,
        ip_address=ip,
        request_id=rid,
    )


# ######################################################################
#                        ROLES & RBAC
# ######################################################################


@router.get(
    "/roles",
    response_model=list[RoleResponse],
    summary="List all platform roles",
    tags=["Core — Roles"],
)
async def list_roles(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
) -> list[RoleResponse]:
    """List all platform-wide role definitions (read-only)."""
    service = RoleService(db)
    return await service.list_roles()


@router.get(
    "/roles/me",
    response_model=list[UserRoleResponse],
    summary="Get my roles",
    tags=["Core — Roles"],
)
async def get_my_roles(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
) -> list[UserRoleResponse]:
    """List all roles assigned to the current user."""
    service = RoleService(db)
    return await service.list_user_roles(UUID(user["user_id"]))


@router.post(
    "/roles/assign",
    response_model=UserRoleResponse,
    status_code=201,
    summary="Assign a role to a user",
    tags=["Core — Roles"],
)
async def assign_role(
    body: AssignRoleRequest,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> UserRoleResponse:
    """Assign a role to a user. **Admin only.**"""
    service = RoleService(db)
    return await service.assign_role(body.user_id, body.role_id, user)


@router.post(
    "/roles/revoke",
    response_model=dict[str, bool],
    summary="Revoke a role from a user",
    tags=["Core — Roles"],
)
async def revoke_role(
    body: RevokeRoleRequest,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """
    Revoke a role from a user. **Admin only.**

    Cannot revoke the last role — a user must always have at least one.
    """
    service = RoleService(db)
    await service.revoke_role(body.user_id, body.role_id, user)
    return {"success": True}


@router.post(
    "/roles/bulk-assign",
    response_model=list[UserRoleResponse],
    status_code=201,
    summary="Bulk assign roles",
    tags=["Core — Roles"],
)
async def bulk_assign_roles(
    body: list[AssignRoleRequest],
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[UserRoleResponse]:
    """Assign multiple roles in a single request. **Admin only.**"""
    service = RoleService(db)
    results: list[UserRoleResponse] = []
    for assignment in body:
        result = await service.assign_role(assignment.user_id, assignment.role_id, user)
        results.append(result)
    return results


@router.get(
    "/roles/{role_name}/users",
    response_model=list[ProfileResponse],
    summary="List users with a specific role",
    tags=["Core — Roles"],
)
async def list_users_with_role(
    role_name: str,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[ProfileResponse]:
    """List all users with a given role within the caller's school."""
    service = RoleService(db)
    return await service.list_users_with_role(role_name, user)


# ######################################################################
#                        ADMIN ACCESS
# ######################################################################


@router.post(
    "/admin-access/grant",
    response_model=AdminAccessResponse,
    status_code=201,
    summary="Grant cross-school admin access",
    tags=["Core — Admin Access"],
)
async def grant_admin_access(
    body: GrantAdminAccessRequest,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
) -> AdminAccessResponse:
    """Grant a user admin access to another school. **Super-admin only.**"""
    service = RoleService(db)
    return await service.grant_admin_access(body.user_id, body.school_id, user)


@router.post(
    "/admin-access/revoke",
    response_model=dict[str, bool],
    summary="Revoke cross-school admin access",
    tags=["Core — Admin Access"],
)
async def revoke_admin_access(
    body: dict[str, Any],
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """
    Revoke a cross-school admin access grant. **Super-admin only.**

    Accepts ``{"access_id": 123}`` — the primary key of the access grant.
    """
    service = RoleService(db)
    await service.revoke_admin_access(body["access_id"], user)
    return {"success": True}


@router.get(
    "/admin-access/users/{user_id}",
    response_model=list[dict[str, Any]],
    summary="List schools a user has admin access to",
    tags=["Core — Admin Access"],
)
async def list_admin_schools(
    user_id: UUID,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all schools a user has cross-school admin access to. **Super-admin only.**"""
    service = RoleService(db)
    return await service.list_admin_schools(user_id)


@router.get(
    "/admin-access/schools/{school_id}/admins",
    response_model=list[ProfileResponse],
    summary="List admins with access to a school",
    tags=["Core — Admin Access"],
)
async def list_school_admins(
    school_id: int,  # noqa: ARG001
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
) -> list[ProfileResponse]:
    """List all admins who have cross-school access to a specific school. **Super-admin only.**"""
    service = RoleService(db)
    return await service.list_school_admins(user)


# ######################################################################
#                      MODULES & FEATURE FLAGS
# ######################################################################


@router.get(
    "/modules",
    response_model=list[ModuleResponse],
    summary="List platform modules",
    tags=["Core — Modules"],
)
async def list_modules(
    is_ai_powered: bool | None = Query(default=None),
    default_enabled: bool | None = Query(default=None),
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[ModuleResponse]:
    """List the platform module catalogue."""
    service = ModuleService(db, redis)
    return await service.list_modules(
        is_ai_powered=is_ai_powered,
        default_enabled=default_enabled,
    )


@router.get(
    "/modules/school",
    response_model=list[SchoolModuleResponse],
    summary="List school module subscriptions",
    tags=["Core — Modules"],
)
async def list_school_modules(
    enabled_only: bool = Query(default=True),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[SchoolModuleResponse]:
    """List module subscriptions for the current school."""
    service = ModuleService(db, redis)
    return await service.list_school_modules(user, enabled_only=enabled_only)


@router.post(
    "/modules/enable",
    response_model=SchoolModuleResponse,
    status_code=201,
    summary="Enable a module for the school",
    tags=["Core — Modules"],
)
async def enable_module(
    body: SchoolModuleEnable,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolModuleResponse:
    """
    Enable (subscribe to) a module for the current school.

    Uses UPSERT — re-enabling a previously disabled module is idempotent.
    """
    service = ModuleService(db, redis)
    return await service.enable_module(body, user)


@router.post(
    "/modules/disable",
    response_model=dict[str, bool],
    summary="Disable a module for the school",
    tags=["Core — Modules"],
)
async def disable_module(
    body: dict[str, int],
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, bool]:
    """
    Disable a module for the current school.

    Cascades: all related feature flags are deactivated.
    """
    service = ModuleService(db, redis)
    await service.disable_module(body["module_id"], user)
    return {"success": True}


@router.patch(
    "/modules/plan",
    response_model=SchoolModuleResponse,
    summary="Update module subscription plan",
    tags=["Core — Modules"],
)
async def update_module_plan(
    body: SchoolModuleUpdate,
    request: Request,
    module_id: int = Query(..., gt=0, description="Module ID to update"),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolModuleResponse:
    """Update a school's module subscription (plan, settings, expiry)."""
    service = ModuleService(db, redis)
    return await service.update_school_module(module_id, body, user)


@router.get(
    "/modules/{module_id}/status",
    summary="Check module status",
    tags=["Core — Modules"],
)
async def get_module_status(
    module_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, Any]:
    """Check whether a module is enabled for the current school."""
    service = ModuleService(db, redis)
    try:
        sm = await service.list_school_modules(user, enabled_only=False)
        for module in sm:
            if module.module_id == module_id:
                return {
                    "enabled": module.enabled,
                    "plan": module.plan,
                    "expires_at": module.expires_at,
                }
    except Exception:
        pass
    return {"enabled": False, "plan": None, "expires_at": None}


@router.get(
    "/features",
    response_model=list[FeatureFlagResponse],
    summary="List feature flags",
    tags=["Core — Feature Flags"],
)
async def list_features(
    module_id: int | None = Query(default=None),
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[FeatureFlagResponse]:
    """List all global feature flag definitions, optionally filtered by module."""
    service = ModuleService(db, redis)
    return await service.list_feature_flags(module_id=module_id)


@router.get(
    "/features/school",
    response_model=list[SchoolFeatureFlagResponse],
    summary="List school feature flags",
    tags=["Core — Feature Flags"],
)
async def list_school_features(
    enabled_only: bool = Query(default=True),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[SchoolFeatureFlagResponse]:
    """List feature flag states for the current school."""
    service = ModuleService(db, redis)
    return await service.list_school_feature_flags(user, enabled_only=enabled_only)


@router.post(
    "/features/toggle",
    response_model=SchoolFeatureFlagResponse,
    summary="Toggle a feature flag",
    tags=["Core — Feature Flags"],
)
async def toggle_feature(
    body: SchoolFeatureToggle,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolFeatureFlagResponse:
    """Enable or disable a feature flag for the current school."""
    service = ModuleService(db, redis)
    return await service.toggle_feature(
        flag_id=body.flag_id,
        enabled=body.enabled,
        current_user=user,
        reason=body.reason,
    )


@router.get(
    "/features/{flag_key}/status",
    summary="Check feature flag status",
    tags=["Core — Feature Flags"],
)
async def get_feature_status(
    flag_key: str,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, bool]:
    """Check whether a feature flag is enabled for the current school."""
    service = ModuleService(db, redis)
    enabled = await service.is_feature_enabled(flag_key, user)
    return {"enabled": enabled}


# ######################################################################
#                       AI QUOTA & USAGE
# ######################################################################


@router.get(
    "/ai/quota",
    response_model=AIQuotaResponse,
    summary="Get AI quota",
    tags=["Core — AI Quota"],
)
async def get_ai_quota(
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AIQuotaResponse:
    """Get the AI quota configuration and current usage for the school."""
    service = AIQuotaService(db, redis)
    return await service.get_quota(user)


@router.post(
    "/ai/quota",
    response_model=AIQuotaResponse,
    status_code=201,
    summary="Create AI quota",
    tags=["Core — AI Quota"],
)
async def create_ai_quota(
    body: AIQuotaCreate,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AIQuotaResponse:
    """Create the initial AI quota for a school. **Super-admin only.**"""
    service = AIQuotaService(db, redis)
    return await service.create_quota(body, user)


@router.patch(
    "/ai/quota",
    response_model=AIQuotaResponse,
    summary="Update AI quota",
    tags=["Core — AI Quota"],
)
async def update_ai_quota(
    body: AIQuotaUpdate,
    request: Request,
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AIQuotaResponse:
    """Update AI quota configuration. **Super-admin only.**"""
    service = AIQuotaService(db, redis)
    return await service.update_quota(body, user)


@router.get(
    "/ai/remaining-credits",
    summary="Get remaining AI credits",
    tags=["Core — AI Quota"],
)
async def get_remaining_credits(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, Any]:
    """Get the remaining AI credits for the current school."""
    service = AIQuotaService(db, redis)
    return await service.get_remaining_credits(user)


@router.get(
    "/ai/usage",
    response_model=list[AIUsageResponse],
    summary="List AI usage records",
    tags=["Core — AI Usage"],
)
async def list_ai_usage(
    start_date: dt.datetime | None = Query(default=None),
    end_date: dt.datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[AIUsageResponse]:
    """List paginated AI usage records for the current school."""
    service = AIQuotaService(db, redis)
    return await service.list_usage(
        user,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/ai/usage/summary",
    response_model=AIUsageSummary,
    summary="Get AI usage summary",
    tags=["Core — AI Usage"],
)
async def get_ai_usage_summary(
    month: str = Query(
        ...,
        pattern=r"^\d{4}-\d{2}$",
        description="Month in YYYY-MM format",
        examples=["2026-02"],
    ),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> AIUsageSummary:
    """Get aggregated AI usage summary for a specific month."""
    year, month_num = month.split("-")
    service = AIQuotaService(db, redis)
    return await service.get_monthly_summary(int(year), int(month_num), user)


# ######################################################################
#                          AUDIT LOGS
# ######################################################################


@router.get(
    "/audit/logs",
    response_model=list[AuditLogResponse],
    summary="List audit logs",
    tags=["Core — Audit"],
)
async def list_audit_logs(
    table_name: str | None = Query(default=None),
    action: str | None = Query(default=None),
    user_id: UUID | None = Query(default=None),
    start_date: dt.datetime | None = Query(default=None),
    end_date: dt.datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    """
    Query audit logs for the current school.

    A date-range filter is recommended for efficient partition pruning.
    Defaults to the last 30 days if no dates are provided.
    """
    filters = AuditLogFilter(
        table_name=table_name,
        action=action,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )
    service = AuditService(db)
    return await service.list_audit_logs(filters, user)


@router.get(
    "/audit/logs/count",
    summary="Count audit logs",
    tags=["Core — Audit"],
)
async def count_audit_logs(
    table_name: str | None = Query(default=None),
    action: str | None = Query(default=None),
    user_id: UUID | None = Query(default=None),
    start_date: dt.datetime | None = Query(default=None),
    end_date: dt.datetime | None = Query(default=None),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """
    Count audit logs matching the given filters.

    Useful for pagination metadata or dashboard counters.
    """
    filters = AuditLogFilter(
        table_name=table_name,
        action=action,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
    )
    service = AuditService(db)
    count = await service.count_audit_logs(filters, user)
    return {"count": count}


@router.get(
    "/audit/records/{table_name}/{record_id}",
    response_model=list[AuditLogResponse],
    summary="Get record change history",
    tags=["Core — Audit"],
)
async def get_record_history(
    table_name: str,
    record_id: str,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    """Get the complete change history for a specific database record."""
    service = AuditService(db)
    return await service.get_record_history(table_name, record_id, user)


@router.get(
    "/audit/users/{user_id}/activity",
    response_model=list[AuditLogResponse],
    summary="Get user activity",
    tags=["Core — Audit"],
)
async def get_user_activity(
    user_id: UUID,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    """Get recent audit log entries for a specific user."""
    service = AuditService(db)
    return await service.list_user_actions(user_id, user, limit=limit)


@router.get(
    "/audit/login-attempts",
    response_model=list[LoginAttemptResponse],
    summary="List login attempts",
    tags=["Core — Audit"],
)
async def list_login_attempts(
    email: str | None = Query(default=None),
    hours: int = Query(default=24, ge=1, le=168),
    user: dict[str, Any] = _super_admin,
    db: AsyncSession = Depends(get_db),
) -> list[LoginAttemptResponse]:
    """
    List recent login attempts. **Super-admin only.**

    Optionally filter by email. Defaults to the last 24 hours.
    """
    service = AuditService(db)
    if email:
        return await service.list_recent_login_attempts(email, hours=hours)
    # List all recent attempts — use the repo directly
    return await service.list_recent_login_attempts("", hours=hours)


# ######################################################################
#                          API KEYS
# ######################################################################


@router.post(
    "/api-keys",
    response_model=ServiceAPIKeyResponse,
    status_code=201,
    summary="Create an API key",
    tags=["Core — API Keys"],
)
async def create_api_key(
    body: ServiceAPIKeyCreate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> ServiceAPIKeyResponse:
    """
    Register a new API key for an external service.

    Raw key and secret are encrypted before storage. The response
    contains **metadata only** — encrypted values are never returned.
    """
    service = APIKeyService(db)
    return await service.create_key(body, user)


@router.get(
    "/api-keys",
    response_model=list[ServiceAPIKeyResponse],
    summary="List API keys",
    tags=["Core — API Keys"],
)
async def list_api_keys(
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> list[ServiceAPIKeyResponse]:
    """List all API keys for the current school (metadata only)."""
    service = APIKeyService(db)
    return await service.list_keys(user)


@router.post(
    "/api-keys/{key_id}/rotate",
    response_model=ServiceAPIKeyResponse,
    summary="Rotate an API key",
    tags=["Core — API Keys"],
)
async def rotate_api_key(
    key_id: int,
    body: ServiceAPIKeyRotate,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> ServiceAPIKeyResponse:
    """
    Rotate an existing API key.

    The current key is preserved as ``previous_key`` for graceful rollover.
    """
    service = APIKeyService(db)
    return await service.rotate_key(key_id, body, user)


@router.post(
    "/api-keys/{key_id}/deactivate",
    response_model=dict[str, bool],
    summary="Deactivate an API key",
    tags=["Core — API Keys"],
)
async def deactivate_api_key(
    key_id: int,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Deactivate an API key (soft delete). The key remains for audit purposes."""
    service = APIKeyService(db)
    await service.deactivate_key(key_id, user)
    return {"success": True}


# ######################################################################
#                     SETTINGS & PREFERENCES
# ######################################################################


@router.get(
    "/settings",
    response_model=list[SchoolSettingResponse],
    summary="List school settings",
    tags=["Core — Settings"],
)
async def list_settings(
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[SchoolSettingResponse]:
    """List all settings for the current school."""
    service = SettingsService(db, redis)
    return await service.list_settings(user)


@router.get(
    "/settings/{setting_key}",
    response_model=SchoolSettingResponse,
    summary="Get a specific school setting",
    tags=["Core — Settings"],
)
async def get_setting(
    setting_key: str,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolSettingResponse:
    """Get a single school setting by its key."""
    service = SettingsService(db, redis)
    return await service.get_setting(setting_key, user)


@router.put(
    "/settings",
    response_model=SchoolSettingResponse,
    summary="Upsert a school setting",
    tags=["Core — Settings"],
)
async def upsert_setting(
    body: SchoolSettingUpsert,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolSettingResponse:
    """Create or update a single school setting."""
    service = SettingsService(db, redis)
    return await service.upsert_setting(body, user)


@router.put(
    "/settings/bulk",
    response_model=list[SchoolSettingResponse],
    summary="Bulk upsert settings",
    tags=["Core — Settings"],
)
async def bulk_upsert_settings(
    body: BulkSchoolSettingUpsert,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> list[SchoolSettingResponse]:
    """Batch upsert multiple school settings — all or nothing."""
    service = SettingsService(db, redis)
    return await service.bulk_upsert_settings(body, user)


@router.delete(
    "/settings/{setting_key}",
    response_model=dict[str, bool],
    summary="Delete a school setting",
    tags=["Core — Settings"],
)
async def delete_setting(
    setting_key: str,
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, bool]:
    """Delete a school setting by key."""
    service = SettingsService(db, redis)
    await service.delete_setting(setting_key, user)
    return {"success": True}


@router.get(
    "/preferences",
    response_model=UserPreferenceResponse,
    summary="Get user preferences",
    tags=["Core — Preferences"],
)
async def get_preferences(
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> UserPreferenceResponse:
    """Get the authenticated user's preferences (creates defaults if none exist)."""
    service = SettingsService(db, redis)
    return await service.get_preferences(user)


@router.patch(
    "/preferences",
    response_model=UserPreferenceResponse,
    summary="Update user preferences",
    tags=["Core — Preferences"],
)
async def update_preferences(
    body: UserPreferenceUpdate,
    request: Request,
    user: dict[str, Any] = _any_authenticated,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> UserPreferenceResponse:
    """Update the authenticated user's preferences (merge with existing)."""
    service = SettingsService(db, redis)
    return await service.update_preferences(body, user)


@router.get(
    "/config-cache",
    response_model=SchoolConfigCacheResponse,
    summary="Get config cache",
    tags=["Core — Settings"],
)
async def get_config_cache(
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolConfigCacheResponse:
    """Get the materialized school config cache snapshot."""
    service = SettingsService(db, redis)
    return await service.get_config_cache(user)


@router.post(
    "/config-cache/refresh",
    response_model=SchoolConfigCacheResponse,
    summary="Refresh config cache",
    tags=["Core — Settings"],
)
async def refresh_config_cache(
    request: Request,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
) -> SchoolConfigCacheResponse:
    """Force re-materialisation of the school config cache."""
    service = SettingsService(db, redis)
    # Build config data from the current school settings
    settings_service = SettingsService(db, redis)
    settings_list = await settings_service.list_settings(user)
    config_data = {s.setting_key: s.setting_value for s in settings_list}
    return await service.refresh_config_cache(config_data, user)
