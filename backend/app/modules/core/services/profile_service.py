"""
Profile Service — Business Logic for User Identity & Preferences

Handles:
- Profile CRUD with multi-tenant isolation
- Aadhaar encryption/decryption with audit logging
- Profile photo uploads to Cloudflare R2
- User preference upsert pattern
- Profile activation / deactivation

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any

from app.core.exceptions import (
    AuthorizationError,
    EncryptionError,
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
