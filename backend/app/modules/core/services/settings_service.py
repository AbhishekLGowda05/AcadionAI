"""
Settings Service — School Settings, User Preferences & Config Cache

Manages per-school key-value settings, per-user preference blobs,
and the materialized school config cache.

Business rules
--------------
- ``SchoolSetting`` is school-scoped.  All mutations invalidate the
  Redis key ``school:{id}:config``.
- ``UserPreference`` is user-scoped (no ``school_id``).
- ``SchoolConfigCache`` is a materialized snapshot rebuilt on demand.
- Batch upsert processes settings transactionally — all or nothing.

Transaction ownership
---------------------
This service **commits** on success and **rolls back** on failure.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.constants import CACHE_TTL_SCHOOL_CONFIG
from app.core.exceptions import ResourceNotFoundError
from app.modules.core.repositories import (
    AuditRepository,
    SettingsRepository,
)
from app.modules.core.schemas import (
    BulkSchoolSettingUpsert,
    SchoolConfigCacheResponse,
    SchoolSettingResponse,
    SchoolSettingUpsert,
    UserPreferenceResponse,
    UserPreferenceUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.redis_client import RedisClient

logger = logging.getLogger(__name__)


class SettingsService:
    """Manages school settings, user preferences, and config cache."""

    __slots__ = ("session", "settings_repo", "audit_repo", "redis")

    def __init__(
        self,
        session: AsyncSession,
        redis: RedisClient | None = None,
    ) -> None:
        self.session = session
        self.settings_repo = SettingsRepository(session)
        self.audit_repo = AuditRepository(session)
        self.redis = redis

    # ==================================================================
    # School Settings
    # ==================================================================

    async def list_settings(
        self,
        current_user: dict[str, Any],
    ) -> list[SchoolSettingResponse]:
        """List all settings for the caller's school."""
        school_id: int = current_user["school_id"]
        settings = await self.settings_repo.list_settings(school_id)
        return [SchoolSettingResponse.model_validate(s) for s in settings]

    async def get_setting(
        self,
        setting_key: str,
        current_user: dict[str, Any],
    ) -> SchoolSettingResponse:
        """Get a single school setting by key."""
        school_id: int = current_user["school_id"]
        setting = await self.settings_repo.get_setting(school_id, setting_key)
        if setting is None:
            raise ResourceNotFoundError(
                resource_type="SchoolSetting",
                resource_id=setting_key,
            )
        return SchoolSettingResponse.model_validate(setting)

    async def upsert_setting(
        self,
        payload: SchoolSettingUpsert,
        current_user: dict[str, Any],
    ) -> SchoolSettingResponse:
        """Create or update a single school setting."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        try:
            setting = await self.settings_repo.upsert_setting(
                school_id=school_id,
                key=payload.setting_key,
                value=payload.setting_value,
                updated_by=user_id,
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "UPSERT",
                "table_name": "school_settings",
                "record_id": str(setting.id),
                "new_data": {
                    "setting_key": payload.setting_key,
                    "setting_value": payload.setting_value,
                },
            })

            await self.session.commit()

            # Invalidate config cache
            await self._invalidate_config_cache(school_id)

            logger.info(
                "Setting %s upserted for school %d by %s",
                payload.setting_key, school_id, user_id,
            )
            return SchoolSettingResponse.model_validate(setting)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to upsert setting %s for school %d",
                payload.setting_key, school_id,
            )
            raise

    async def bulk_upsert_settings(
        self,
        payload: BulkSchoolSettingUpsert,
        current_user: dict[str, Any],
    ) -> list[SchoolSettingResponse]:
        """Batch upsert multiple school settings — all or nothing."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        try:
            settings = await self.settings_repo.bulk_upsert_settings(
                school_id=school_id,
                settings=payload.settings,
                updated_by=user_id,
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "BULK_UPSERT",
                "table_name": "school_settings",
                "new_data": {
                    "keys": list(payload.settings.keys()),
                    "count": len(payload.settings),
                },
            })

            await self.session.commit()

            await self._invalidate_config_cache(school_id)

            logger.info(
                "%d settings bulk-upserted for school %d by %s",
                len(payload.settings), school_id, user_id,
            )
            return [SchoolSettingResponse.model_validate(s) for s in settings]
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to bulk-upsert settings for school %d", school_id,
            )
            raise

    async def delete_setting(
        self,
        setting_key: str,
        current_user: dict[str, Any],
    ) -> None:
        """Delete a school setting by key."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Verify it exists
        exists = await self.settings_repo.exists_setting(school_id, setting_key)
        if not exists:
            raise ResourceNotFoundError(
                resource_type="SchoolSetting",
                resource_id=setting_key,
            )

        try:
            await self.settings_repo.delete_setting(school_id, setting_key)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "DELETE",
                "table_name": "school_settings",
                "old_data": {"setting_key": setting_key},
            })

            await self.session.commit()

            await self._invalidate_config_cache(school_id)

            logger.info(
                "Setting %s deleted for school %d by %s",
                setting_key, school_id, user_id,
            )
        except ResourceNotFoundError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to delete setting %s for school %d",
                setting_key, school_id,
            )
            raise

    # ==================================================================
    # User Preferences
    # ==================================================================

    async def get_preferences(
        self,
        current_user: dict[str, Any],
    ) -> UserPreferenceResponse:
        """
        Get the caller's preferences.

        If no preferences exist yet, creates a default entry.
        """
        user_id = UUID(current_user["user_id"])
        prefs = await self.settings_repo.get_preferences(user_id)

        if prefs is None:
            # Create default preferences
            try:
                prefs = await self.settings_repo.upsert_preferences(
                    user_id, {"theme": "light", "language": "en"},
                )
                await self.session.commit()
            except Exception:
                await self.session.rollback()
                logger.exception(
                    "Failed to create default preferences for user %s", user_id,
                )
                raise

        return UserPreferenceResponse.model_validate(prefs)

    async def update_preferences(
        self,
        payload: UserPreferenceUpdate,
        current_user: dict[str, Any],
    ) -> UserPreferenceResponse:
        """
        Update the caller's preferences.

        Merges the incoming payload with existing preferences so that
        partial updates are supported.
        """
        user_id = UUID(current_user["user_id"])

        try:
            existing = await self.settings_repo.get_preferences(user_id)
            merged = (
                {**existing.preferences, **payload.preferences}
                if existing is not None
                else payload.preferences
            )

            prefs = await self.settings_repo.upsert_preferences(user_id, merged)
            await self.session.commit()

            logger.debug("Preferences updated for user %s", user_id)
            return UserPreferenceResponse.model_validate(prefs)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to update preferences for user %s", user_id,
            )
            raise

    # ==================================================================
    # Config Cache
    # ==================================================================

    async def get_config_cache(
        self,
        current_user: dict[str, Any],
    ) -> SchoolConfigCacheResponse:
        """Get the materialized config cache for the caller's school."""
        school_id: int = current_user["school_id"]

        # Try Redis first
        if self.redis:
            cached = await self.redis.get_json(f"school:{school_id}:config")
            if cached is not None:
                return SchoolConfigCacheResponse.model_validate(cached)

        cache = await self.settings_repo.get_config_cache(school_id)
        if cache is None:
            raise ResourceNotFoundError(
                resource_type="SchoolConfigCache",
                resource_id=str(school_id),
            )

        response = SchoolConfigCacheResponse.model_validate(cache)

        # Populate Redis
        if self.redis:
            await self.redis.set_json(
                f"school:{school_id}:config",
                response.model_dump(mode="json"),
                ex=CACHE_TTL_SCHOOL_CONFIG,
            )

        return response

    async def refresh_config_cache(
        self,
        config_data: dict[str, Any],
        current_user: dict[str, Any],
    ) -> SchoolConfigCacheResponse:
        """Rebuild the config cache for the caller's school."""
        school_id: int = current_user["school_id"]

        try:
            cache = await self.settings_repo.refresh_config_cache(
                school_id, config_data,
            )
            await self.session.commit()

            response = SchoolConfigCacheResponse.model_validate(cache)

            # Update Redis
            if self.redis:
                await self.redis.set_json(
                    f"school:{school_id}:config",
                    response.model_dump(mode="json"),
                    ex=CACHE_TTL_SCHOOL_CONFIG,
                )

            logger.info("Config cache refreshed for school %d", school_id)
            return response
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to refresh config cache for school %d", school_id,
            )
            raise

    # ==================================================================
    # Private helpers
    # ==================================================================

    async def _invalidate_config_cache(self, school_id: int) -> None:
        """Invalidate both Redis and DB config cache for a school."""
        if self.redis:
            await self.redis.delete(f"school:{school_id}:config")

        # Mark DB cache as invalidated (downstream consumers re-read)
        try:
            await self.settings_repo.invalidate_cache(school_id)
        except Exception:
            logger.warning(
                "Failed to invalidate DB config cache for school %d",
                school_id,
                exc_info=True,
            )
