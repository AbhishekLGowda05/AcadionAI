"""
Profile Service — Business Logic for User Identity & Preferences

Handles:
- Profile CRUD with multi-tenant isolation
- Aadhaar encryption/decryption with audit logging
- Profile photo uploads to Cloudflare R2
- User preference upsert pattern
- Profile activation / deactivation
- Dual-path user creation (legacy DB-only vs. new Supabase Auth + DB)

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any

from app.core.config import settings
from app.core.exceptions import (
    AuthorizationError,
    EncryptionError,
    ExternalServiceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.core.repositories import (
    AuditRepository,
    ProfileRepository,
    SettingsRepository,
)
from app.modules.core.schemas import (
    ProfileResponse,
    ProfileUpdate,
    UserPreferenceResponse,
    UserPreferenceUpdate,
)

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.encryption import EncryptionService
    from app.infrastructure.redis_client import RedisClient
    from app.infrastructure.storage_client import StorageClient
    from app.modules.core.schemas import CreateUserWithAuthRequest

logger = logging.getLogger(__name__)

# Default preferences for new users (matches DB server_default)
_DEFAULT_PREFERENCES: dict[str, Any] = {
    "theme": "light",
    "language": "en",
    "timezone": "Asia/Kolkata",
    "notifications": {"sms": True, "push": True, "email": True},
}


class ProfileService:
    """
    Service layer for :class:`Profile` and :class:`UserPreference` entities.

    Responsibilities:
    - Multi-tenant profile access with school_id validation
    - Aadhaar encryption before storage, decryption only for verification
    - Profile photo upload/serving via R2
    - User preference upsert (create on first access)
    - Audit logging for sensitive profile mutations
    """

    def __init__(
        self,
        session: AsyncSession,
        redis: RedisClient,
        encryption: EncryptionService,
        storage: StorageClient,
    ) -> None:
        self.session = session
        self.redis = redis
        self.encryption = encryption
        self.storage = storage
        self.profile_repo = ProfileRepository(session)
        self.settings_repo = SettingsRepository(session)
        self.audit_repo = AuditRepository(session)

    # ------------------------------------------------------------------
    # Profile — Read
    # ------------------------------------------------------------------

    async def get_own_profile(
        self,
        current_user: dict[str, Any],
    ) -> ProfileResponse:
        """
        Get the authenticated user's own profile.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            Profile response schema (without encrypted PII).

        Raises:
            ResourceNotFoundError: If the profile does not exist.
        """
        profile = await self.profile_repo.get_profile(
            user_id=current_user["user_id"],
            school_id=current_user["school_id"],
        )
        if profile is None:
            raise ResourceNotFoundError(
                resource_type="Profile",
                resource_id=str(current_user["user_id"]),
            )
        return ProfileResponse.model_validate(profile)

    async def get_profile_by_id(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
    ) -> ProfileResponse:
        """
        Get a profile by ID (admin use — validates school ownership).

        Args:
            user_id: Target user's UUID.
            current_user: Authenticated user context from JWT.

        Returns:
            Profile response schema.

        Raises:
            ResourceNotFoundError: If the profile does not exist.
            AuthorizationError: If the profile belongs to a different school.
        """
        profile = await self.profile_repo.get_profile(
            user_id=user_id,
            school_id=current_user["school_id"],
        )
        if profile is None:
            # Check if profile exists at all (different school)
            from sqlalchemy import select  # noqa: E402

            from app.modules.core.models import Profile as ProfileModel

            stmt = select(ProfileModel).where(ProfileModel.user_id == user_id)
            result = await self.session.execute(stmt)
            exists_elsewhere = result.scalar_one_or_none()
            if exists_elsewhere is not None:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )
            raise ResourceNotFoundError(
                resource_type="Profile",
                resource_id=str(user_id),
            )
        return ProfileResponse.model_validate(profile)

    async def list_profiles(
        self,
        current_user: dict[str, Any],
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list[ProfileResponse]:
        """
        List all profiles for the current user's school (admin use).

        Args:
            current_user: Authenticated user context from JWT.
            limit: Maximum number of results.
            offset: Number of results to skip.
            is_active: Optional filter by active status.

        Returns:
            Paginated list of profile response schemas.
        """
        school_id: int = current_user["school_id"]
        profiles = await self.profile_repo.list_profiles(
            school_id=school_id,
            limit=limit,
            offset=offset,
            is_active=is_active,
        )
        return [ProfileResponse.model_validate(p) for p in profiles]

    # ------------------------------------------------------------------
    # Profile — Write
    # ------------------------------------------------------------------

    async def update_own_profile(
        self,
        data: ProfileUpdate,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> ProfileResponse:
        """
        Update the authenticated user's own profile.

        Args:
            data: Partial update payload.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated profile response.

        Raises:
            ResourceNotFoundError: If the profile does not exist.
        """
        user_id = current_user["user_id"]
        school_id: int = current_user["school_id"]

        try:
            old_profile = await self.profile_repo.get_profile(user_id, school_id)
            if old_profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            old_data = {
                "first_name": old_profile.first_name,
                "last_name": old_profile.last_name,
                "phone_number": old_profile.phone_number,
                "gender": old_profile.gender,
            }

            updates = data.model_dump(exclude_none=True)
            if not updates:
                return ProfileResponse.model_validate(old_profile)

            updated_profile = await self.profile_repo.update_profile(
                user_id, school_id, updates,
            )
            if updated_profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            new_data = {
                "first_name": updated_profile.first_name,
                "last_name": updated_profile.last_name,
                "phone_number": updated_profile.phone_number,
                "gender": updated_profile.gender,
            }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "UPDATE",
                "table_name": "profiles",
                "record_id": str(user_id),
                "old_data": old_data,
                "new_data": new_data,
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(updated_profile)
        except ResourceNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def update_aadhaar(
        self,
        user_id: UUID,
        aadhaar_number: str,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> ProfileResponse:
        """
        Encrypt and store an Aadhaar number for a profile.

        Only the last 4 digits are logged in the audit trail.

        Args:
            user_id: Target user whose Aadhaar to update.
            aadhaar_number: Raw 12-digit Aadhaar number.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated profile response (without encrypted Aadhaar).

        Raises:
            ResourceNotFoundError: If the profile does not exist.
            AuthorizationError: If the profile belongs to a different school.
            EncryptionError: If encryption fails.
            InvalidDataError: If the Aadhaar format is invalid.
        """
        school_id: int = current_user["school_id"]

        try:
            profile = await self.profile_repo.get_profile(user_id, school_id)
            if profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            if profile.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            # Encrypt — validates format internally
            encrypted = self.encryption.encrypt_aadhaar(aadhaar_number)
            clean_aadhaar = aadhaar_number.replace(" ", "").replace("-", "")
            last4 = clean_aadhaar[-4:]

            updated = await self.profile_repo.update_profile(
                user_id,
                school_id,
                {
                    "aadhaar_encrypted": encrypted.encode("utf-8"),
                    "aadhaar_last4": last4,
                },
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "UPDATE_AADHAAR",
                "table_name": "profiles",
                "record_id": str(user_id),
                "old_data": {"aadhaar_last4": profile.aadhaar_last4},
                "new_data": {"aadhaar_last4": f"****{last4}"},
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(updated)
        except (ResourceNotFoundError, AuthorizationError, EncryptionError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def upload_profile_photo(
        self,
        user_id: UUID,
        file_data: bytes,
        content_type: str,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> ProfileResponse:
        """
        Upload a profile photo to R2 and update the profile URL.

        Args:
            user_id: Target user.
            file_data: Raw image bytes.
            content_type: MIME type (e.g. ``image/jpeg``).
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated profile response with new photo URL.

        Raises:
            ResourceNotFoundError: If the profile does not exist.
            AuthorizationError: If the profile belongs to a different school.
            InvalidDataError: If the file fails validation.
        """
        school_id: int = current_user["school_id"]

        try:
            profile = await self.profile_repo.get_profile(user_id, school_id)
            if profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            if profile.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            # Upload to R2
            file_path = f"student-photos/{user_id}.jpg"
            photo_url = await self.storage.upload_file(
                file_data=file_data,
                file_path=file_path,
                content_type=content_type,
                school_id=school_id,
                max_size_mb=2,
            )

            updated = await self.profile_repo.update_profile(
                user_id,
                school_id,
                {"profile_picture_url": photo_url},
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "UPLOAD_PHOTO",
                "table_name": "profiles",
                "record_id": str(user_id),
                "old_data": {"profile_picture_url": profile.profile_picture_url},
                "new_data": {"profile_picture_url": photo_url},
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(updated)
        except (ResourceNotFoundError, AuthorizationError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def activate_profile(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> ProfileResponse:
        """
        Activate a user profile (admin action).

        Args:
            user_id: Target user to activate.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated profile response.

        Raises:
            ResourceNotFoundError: If the profile does not exist.
            AuthorizationError: If the profile belongs to a different school.
        """
        school_id: int = current_user["school_id"]

        try:
            profile = await self.profile_repo.get_profile(user_id, school_id)
            if profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            if profile.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            updated = await self.profile_repo.update_profile(
                user_id, school_id, {"is_active": True},
            )

            # Clear Redis deactivation flag so user can log in again
            try:
                await self.redis.delete(f"user:{user_id}:is_active")
            except Exception:
                logger.warning(
                    "Failed to clear is_active Redis flag for user %s", user_id,
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "ACTIVATE_PROFILE",
                "table_name": "profiles",
                "record_id": str(user_id),
                "old_data": {"is_active": False},
                "new_data": {"is_active": True},
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(updated)
        except (ResourceNotFoundError, AuthorizationError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def deactivate_profile(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> ProfileResponse:
        """
        Deactivate a user profile (admin action).

        Args:
            user_id: Target user to deactivate.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated profile response.

        Raises:
            ResourceNotFoundError: If the profile does not exist.
            AuthorizationError: If the profile belongs to a different school.
        """
        school_id: int = current_user["school_id"]

        try:
            profile = await self.profile_repo.get_profile(user_id, school_id)
            if profile is None:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            if profile.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            await self.profile_repo.deactivate_profile(user_id, school_id)

            # Refresh to get updated state
            deactivated = await self.profile_repo.get_profile(user_id, school_id)

            # Write Redis flag so get_current_user blocks this user immediately
            try:
                await self.redis.set(f"user:{user_id}:is_active", "0", ttl=3600)
            except Exception:
                logger.warning(
                    "Failed to set is_active Redis flag for user %s", user_id,
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "DEACTIVATE_PROFILE",
                "table_name": "profiles",
                "record_id": str(user_id),
                "old_data": {"is_active": True},
                "new_data": {"is_active": False},
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(deactivated)
        except (ResourceNotFoundError, AuthorizationError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # User Preferences
    # ------------------------------------------------------------------

    async def get_or_create_preferences(
        self,
        current_user: dict[str, Any],
    ) -> UserPreferenceResponse:
        """
        Get user preferences, creating defaults if none exist.

        Implements the upsert pattern: returns existing preferences or
        creates a new record with default values on first access.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            User preference response schema.
        """
        user_id = current_user["user_id"]

        try:
            prefs = await self.settings_repo.get_preferences(user_id)
            if prefs is not None:
                return UserPreferenceResponse.model_validate(prefs)

            # Create with defaults
            prefs = await self.settings_repo.upsert_preferences(
                user_id, _DEFAULT_PREFERENCES,
            )
            await self.session.commit()
            return UserPreferenceResponse.model_validate(prefs)
        except Exception:
            await self.session.rollback()
            raise

    async def update_preferences(
        self,
        data: UserPreferenceUpdate,
        current_user: dict[str, Any],
    ) -> UserPreferenceResponse:
        """
        Update the authenticated user's preferences.

        Args:
            data: Preference update payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated user preference response.
        """
        user_id = current_user["user_id"]

        try:
            # Get existing or defaults
            existing = await self.settings_repo.get_preferences(user_id)
            if existing is not None:
                # Merge: update only provided keys
                merged = {**existing.preferences, **data.preferences}
            else:
                merged = {**_DEFAULT_PREFERENCES, **data.preferences}

            prefs = await self.settings_repo.upsert_preferences(
                user_id, merged,
            )
            await self.session.commit()
            return UserPreferenceResponse.model_validate(prefs)
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # Staff creation, filtered listing, deactivate & revoke
    # ------------------------------------------------------------------

    async def create_staff_profile(
        self,
        role_name: str,
        current_user: dict[str, Any],
        *,
        user_id: UUID | None = None,
        username: str | None = None,
        initial_password: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        phone_number: str | None = None,
        gender: str | None = None,
        date_of_birth: Any | None = None,
        ip_address: str | None = None,
    ) -> ProfileResponse:
        """
        Create a profile and assign a role in a single transaction.

        Supports two creation paths:

        **Case A — Legacy (user_id provided):**
            The Supabase auth user already exists.  Only the database
            profile row and role assignment are created.  This preserves
            backward compatibility for the platform team's import workflow.

        **Case B — New (username + initial_password provided):**
            A new Supabase auth user is created first, then the database
            profile and role assignment.  If any DB operation fails, the
            Supabase user is deleted as a compensating action to prevent
            orphaned auth users.

        Args:
            role_name: Role to assign (must already exist).
            current_user: Authenticated user context from JWT.
            user_id: Pre-existing Supabase auth.users ID (Case A).
            username: Username for new auth user (Case B).
            initial_password: Password for new auth user (Case B).
            first_name: Optional first name.
            last_name: Optional last name.
            phone_number: Optional phone number.
            gender: Optional gender.
            date_of_birth: Optional date of birth.
            ip_address: Caller IP for audit.

        Returns:
            Newly created profile response.

        Raises:
            InvalidDataError: If the role does not exist.
            ExternalServiceError: If Supabase admin API call fails.
        """
        from app.modules.core.repositories import RoleRepository

        school_id: int = current_user["school_id"]
        supabase_user_created = False
        created_supabase_user_id: str | None = None

        try:
            # Determine creation path
            if user_id is not None:
                # ---- Case A: Legacy path — user_id provided ----
                effective_user_id = user_id
            elif username is not None and initial_password is not None:
                # ---- Case B: New path — create Supabase auth user ----
                import httpx

                dummy_email = f"{username}.{school_id}@acadion.internal"
                supabase_url = settings.SUPABASE_URL
                service_role_key = settings.SUPABASE_SERVICE_ROLE_KEY

                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{supabase_url}/auth/v1/admin/users",
                        json={
                            "email": dummy_email,
                            "password": initial_password,
                            "email_confirm": True,
                            "app_metadata": {
                                "school_id": school_id,
                                "role": role_name,
                            },
                        },
                        headers={
                            "Authorization": f"Bearer {service_role_key}",
                            "apikey": service_role_key,
                            "Content-Type": "application/json",
                        },
                        timeout=15.0,
                    )

                if resp.status_code not in (200, 201):
                    error_detail = resp.text[:200] if resp.text else "Unknown error"
                    logger.error(
                        "Supabase admin create_user failed: status=%d",
                        resp.status_code,
                    )
                    raise ExternalServiceError(
                        service_name="supabase_auth",
                        message="Failed to create authentication user",
                        details={"status": resp.status_code, "error": error_detail},
                    )

                supabase_data = resp.json()
                created_supabase_user_id = supabase_data.get("id")
                if not created_supabase_user_id:
                    raise ExternalServiceError(
                        service_name="supabase_auth",
                        message="Supabase response missing user ID",
                    )
                supabase_user_created = True
                effective_user_id = created_supabase_user_id
                logger.info(
                    "Supabase auth user created for school=%d (auth path)",
                    school_id,
                )
            else:
                raise InvalidDataError(
                    message=(
                        "Either 'user_id' or both 'username' and "
                        "'initial_password' must be provided"
                    ),
                )

            # ---- DB operations (both paths converge here) ----
            profile_data: dict[str, Any] = {
                "first_name": first_name,
                "last_name": last_name,
            }
            if username is not None:
                profile_data["username"] = username
            if phone_number is not None:
                profile_data["phone_number"] = phone_number
            if gender is not None:
                profile_data["gender"] = gender
            if date_of_birth is not None:
                profile_data["date_of_birth"] = date_of_birth

            profile = await self.profile_repo.create_profile(
                user_id=effective_user_id,
                school_id=school_id,
                profile_data=profile_data,
            )

            role_repo = RoleRepository(self.session)
            role = await role_repo.get_role_by_name(role_name)
            if role is None:
                raise InvalidDataError(
                    message=f"Role '{role_name}' does not exist",
                )
            await role_repo.assign_role(
                user_id=effective_user_id,
                role_id=role.role_id,
            )

            # Determine audit action name
            action_name = (
                "CREATE_USER_WITH_AUTH" if supabase_user_created
                else "CREATE_STAFF"
            )
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": action_name,
                "table_name": "profiles",
                "record_id": str(effective_user_id),
                "new_data": {
                    "first_name": first_name,
                    "last_name": last_name,
                    "role_name": role_name,
                },
                "ip_address": ip_address,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return ProfileResponse.model_validate(profile)

        except Exception:
            try:
                await self.session.rollback()
            except Exception:
                pass
            try:
                await self.session.close()
            except Exception:
                pass
            # Compensating action: delete Supabase user if it was created
            # but the DB transaction failed
            if supabase_user_created and created_supabase_user_id:
                try:
                    import httpx

                    supabase_url = settings.SUPABASE_URL
                    service_role_key = settings.SUPABASE_SERVICE_ROLE_KEY
                    async with httpx.AsyncClient() as client:
                        delete_resp = await client.delete(
                            f"{supabase_url}/auth/v1/admin/users/{created_supabase_user_id}",
                            headers={
                                "Authorization": f"Bearer {service_role_key}",
                                "apikey": service_role_key,
                            },
                            timeout=15.0,
                        )
                    logger.warning(
                        "Compensating action: deleted Supabase user %s (status=%d) "
                        "after DB failure",
                        created_supabase_user_id,
                        delete_resp.status_code,
                    )
                except Exception as cleanup_err:
                    logger.error(
                        "CRITICAL: Failed to delete orphaned Supabase user %s: %s",
                        created_supabase_user_id,
                        cleanup_err,
                    )
            raise

    async def create_user_with_auth(
        self,
        request: CreateUserWithAuthRequest,
        current_user: dict[str, Any],
        ip_address: str | None = None,
    ) -> ProfileResponse:
        """
        Create a complete user across Supabase Auth and the database.

        This is the clean public interface for the Auth module to call.
        Delegates entirely to the refactored ``create_staff_profile``
        using the new username + initial_password creation path.

        Args:
            request: Validated user creation request.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.

        Returns:
            Newly created profile response.
        """
        return await self.create_staff_profile(
            role_name=request.role_name,
            current_user=current_user,
            username=request.username,
            initial_password=request.initial_password,
            first_name=request.first_name,
            last_name=request.last_name,
            phone_number=request.phone_number,
            gender=request.gender,
            date_of_birth=request.date_of_birth,
            ip_address=ip_address,
        )

    async def deactivate_and_revoke(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """
        Deactivate a profile and revoke all its roles atomically.

        Args:
            user_id: Profile to deactivate.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit.

        Returns:
            Dict with ``user_id``, ``is_active``, ``roles_revoked`` keys.
        """
        school_id: int = current_user["school_id"]
        try:
            success = await self.profile_repo.deactivate_and_revoke_all_roles(
                user_id, school_id,
            )
            if not success:
                raise ResourceNotFoundError(
                    resource_type="Profile",
                    resource_id=str(user_id),
                )

            # Write Redis flag so get_current_user blocks this user immediately
            try:
                await self.redis.set(f"user:{user_id}:is_active", "0", ttl=3600)
            except Exception:
                logger.warning(
                    "Failed to set is_active Redis flag for user %s", user_id,
                )
            await self.redis.delete(f"user:{user_id}:role_override")
            await self.redis.delete(f"user:{user_id}:me")

            await self.audit_repo.log_action({
                "user_id": current_user["user_id"],
                "action": "DEACTIVATE_AND_REVOKE",
                "table_name": "profiles",
                "record_id": str(user_id),
                "new_data": {"is_active": False, "roles_revoked": True},
                "ip_address": ip_address,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return {
                "user_id": str(user_id),
                "is_active": False,
                "roles_revoked": True,
            }
        except ResourceNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def list_profiles_with_filters(
        self,
        current_user: dict[str, Any],
        *,
        is_active: bool | None = None,
        role_name: str | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ProfileResponse]:
        """
        List profiles with optional filters.

        Args:
            current_user: Authenticated user context from JWT.
            is_active: Filter by active status.
            role_name: Filter by role.
            search: Free-text search on name fields.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            Filtered list of profile responses.
        """
        school_id: int = current_user["school_id"]
        profiles = await self.profile_repo.list_profiles_filtered(
            school_id,
            is_active=is_active,
            role_name=role_name,
            search=search,
            limit=limit,
            offset=offset,
        )
        return [ProfileResponse.model_validate(p) for p in profiles]
