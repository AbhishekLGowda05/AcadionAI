"""
Module Service — Module & Feature-Flag Management

Manages the module catalogue, per-school module subscriptions, and
per-school feature flags.

Business rules
--------------
- Modules are **global** — the catalogue is read-only for schools.
- ``SchoolModule`` subscriptions are school-scoped.  Enabling a module
  creates or re-enables the subscription row.
- **Disabling** a module cascades: all related feature flags for the
  school are deactivated.
- Feature flags can be independently toggled per school.
- Redis cache keys:
    - ``school:{id}:modules``  — invalidated on module enable/disable.
    - ``school:{id}:features`` — invalidated on feature toggle.

Transaction ownership
---------------------
This service **commits** on success and **rolls back** on failure.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.constants import CACHE_TTL_FEATURE_FLAGS
from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.core.repositories import (
    AuditRepository,
    FeatureFlagRepository,
    ModuleRepository,
)
from app.modules.core.schemas import (
    FeatureFlagResponse,
    ModuleResponse,
    SchoolFeatureFlagResponse,
    SchoolModuleEnable,
    SchoolModuleResponse,
    SchoolModuleUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.redis_client import RedisClient

logger = logging.getLogger(__name__)

# Cache TTL for module list (reuse feature-flag TTL as similar volatility)
_CACHE_TTL_MODULES = CACHE_TTL_FEATURE_FLAGS  # 1 800 s


class ModuleService:
    """Manages module subscriptions and feature-flag toggles."""

    __slots__ = (
        "session",
        "module_repo",
        "ff_repo",
        "audit_repo",
        "redis",
    )

    def __init__(
        self,
        session: AsyncSession,
        redis: RedisClient | None = None,
    ) -> None:
        self.session = session
        self.module_repo = ModuleRepository(session)
        self.ff_repo = FeatureFlagRepository(session)
        self.audit_repo = AuditRepository(session)
        self.redis = redis

    # ==================================================================
    # Module catalogue (global — read-only)
    # ==================================================================

    async def list_modules(
        self,
        is_ai_powered: bool | None = None,
        default_enabled: bool | None = None,
    ) -> list[ModuleResponse]:
        """List all platform modules."""
        modules = await self.module_repo.list_modules(
            is_ai_powered=is_ai_powered,
            default_enabled=default_enabled,
        )
        return [ModuleResponse.model_validate(m) for m in modules]

    async def get_module(self, module_id: int) -> ModuleResponse:
        """Get a single module by ID."""
        module = await self.module_repo.get_module(module_id)
        if module is None:
            raise ResourceNotFoundError(
                resource_type="Module",
                resource_id=str(module_id),
            )
        return ModuleResponse.model_validate(module)

    async def get_module_by_slug(self, slug: str) -> ModuleResponse:
        """Get a single module by slug."""
        module = await self.module_repo.get_module_by_slug(slug)
        if module is None:
            raise ResourceNotFoundError(
                resource_type="Module",
                resource_id=slug,
            )
        return ModuleResponse.model_validate(module)

    # ==================================================================
    # School-Module subscriptions
    # ==================================================================

    async def list_school_modules(
        self,
        current_user: dict[str, Any],
        enabled_only: bool = True,
    ) -> list[SchoolModuleResponse]:
        """List all module subscriptions for the caller's school."""
        school_id: int = current_user["school_id"]

        # Try Redis cache
        cache_key = f"school:{school_id}:modules"
        if self.redis and enabled_only:
            cached = await self.redis.get_json(cache_key)
            if cached is not None:
                return [SchoolModuleResponse.model_validate(c) for c in cached]

        school_modules = await self.module_repo.list_school_modules(
            school_id, enabled_only=enabled_only,
        )

        results: list[SchoolModuleResponse] = []
        for sm in school_modules:
            data = self._enrich_school_module(sm)
            results.append(SchoolModuleResponse.model_validate(data))

        # Populate cache
        if self.redis and enabled_only:
            await self.redis.set_json(
                cache_key,
                [r.model_dump(mode="json") for r in results],
                ex=_CACHE_TTL_MODULES,
            )

        return results

    async def enable_module(
        self,
        payload: SchoolModuleEnable,
        current_user: dict[str, Any],
    ) -> SchoolModuleResponse:
        """Enable a module for the caller's school."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Verify module exists
        module = await self.module_repo.get_module(payload.module_id)
        if module is None:
            raise ResourceNotFoundError(
                resource_type="Module",
                resource_id=str(payload.module_id),
            )

        try:
            sm = await self.module_repo.enable_module(
                school_id=school_id,
                module_id=payload.module_id,
                plan=payload.plan,
                enabled_by=user_id,
                settings=payload.settings,
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "ENABLE_MODULE",
                "table_name": "school_modules",
                "record_id": str(sm.id),
                "new_data": {
                    "module_id": payload.module_id,
                    "module_slug": module.slug,
                    "plan": payload.plan,
                },
            })

            await self.session.commit()

            # Invalidate cache
            if self.redis:
                await self.redis.delete(f"school:{school_id}:modules")

            logger.info(
                "Module %s enabled for school %d by %s",
                module.slug, school_id, user_id,
            )

            data = self._enrich_school_module(sm)
            return SchoolModuleResponse.model_validate(data)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to enable module %d for school %d",
                payload.module_id, school_id,
            )
            raise

    async def disable_module(
        self,
        module_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """
        Disable a module for the caller's school.

        Cascades: all related feature flags for the school are deactivated.
        """
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Verify subscription exists
        exists = await self.module_repo.exists_school_module(school_id, module_id)
        if not exists:
            raise ResourceNotFoundError(
                resource_type="SchoolModule",
                resource_id=f"{school_id}:{module_id}",
            )

        try:
            # Disable the module
            await self.module_repo.disable_module(school_id, module_id)

            # Cascade: deactivate all feature flags belonging to this module
            all_flags = await self.ff_repo.list_feature_flags(module_id=module_id)
            for flag in all_flags:
                await self.ff_repo.disable_feature(
                    school_id, flag.id, reason=f"Parent module {module_id} disabled",
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "DISABLE_MODULE",
                "table_name": "school_modules",
                "record_id": f"{school_id}:{module_id}",
                "old_data": {"module_id": module_id, "enabled": True},
                "new_data": {"module_id": module_id, "enabled": False},
            })

            await self.session.commit()

            # Invalidate caches
            if self.redis:
                await self.redis.delete(f"school:{school_id}:modules")
                await self.redis.delete(f"school:{school_id}:features")

            logger.info(
                "Module %d disabled for school %d by %s (cascaded feature flags)",
                module_id, school_id, user_id,
            )
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to disable module %d for school %d",
                module_id, school_id,
            )
            raise

    async def update_school_module(
        self,
        module_id: int,
        payload: SchoolModuleUpdate,
        current_user: dict[str, Any],
    ) -> SchoolModuleResponse:
        """Update a school's module subscription (plan, settings, etc.)."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        sm = await self.module_repo.get_school_module(school_id, module_id)
        if sm is None:
            raise ResourceNotFoundError(
                resource_type="SchoolModule",
                resource_id=f"{school_id}:{module_id}",
            )

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            raise InvalidDataError(
                message="No fields to update",
            )

        try:
            for key, value in updates.items():
                setattr(sm, key, value)
            await self.session.flush()
            await self.session.refresh(sm)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "UPDATE_MODULE",
                "table_name": "school_modules",
                "record_id": str(sm.id),
                "changes": updates,
            })

            await self.session.commit()

            if self.redis:
                await self.redis.delete(f"school:{school_id}:modules")

            data = self._enrich_school_module(sm)
            return SchoolModuleResponse.model_validate(data)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to update module %d for school %d",
                module_id, school_id,
            )
            raise

    async def is_module_enabled(
        self,
        module_slug: str,
        current_user: dict[str, Any],
    ) -> bool:
        """Check whether a module is enabled for the caller's school."""
        school_id: int = current_user["school_id"]
        return await self.module_repo.is_module_enabled(school_id, module_slug)

    # ==================================================================
    # Feature Flags
    # ==================================================================

    async def list_feature_flags(
        self,
        module_id: int | None = None,
        requires_credits: bool | None = None,
    ) -> list[FeatureFlagResponse]:
        """List all global feature flags with optional filters."""
        flags = await self.ff_repo.list_feature_flags(
            module_id=module_id,
            requires_credits=requires_credits,
        )
        return [FeatureFlagResponse.model_validate(f) for f in flags]

    async def list_school_feature_flags(
        self,
        current_user: dict[str, Any],
        enabled_only: bool = True,
    ) -> list[SchoolFeatureFlagResponse]:
        """List feature flag states for the caller's school."""
        school_id: int = current_user["school_id"]

        # Try Redis cache
        cache_key = f"school:{school_id}:features"
        if self.redis and enabled_only:
            cached = await self.redis.get_json(cache_key)
            if cached is not None:
                return [SchoolFeatureFlagResponse.model_validate(c) for c in cached]

        school_flags = await self.ff_repo.list_school_feature_flags(
            school_id, enabled_only=enabled_only,
        )

        results: list[SchoolFeatureFlagResponse] = []
        for sf in school_flags:
            data = self._enrich_school_feature_flag(sf)
            results.append(SchoolFeatureFlagResponse.model_validate(data))

        if self.redis and enabled_only:
            await self.redis.set_json(
                cache_key,
                [r.model_dump(mode="json") for r in results],
                ex=CACHE_TTL_FEATURE_FLAGS,
            )

        return results

    async def toggle_feature(
        self,
        flag_id: int,
        enabled: bool,
        current_user: dict[str, Any],
        reason: str | None = None,
    ) -> SchoolFeatureFlagResponse:
        """Enable or disable a feature flag for the caller's school."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Verify flag exists
        flag = await self.ff_repo.get_feature_flag(flag_id)
        if flag is None:
            raise ResourceNotFoundError(
                resource_type="FeatureFlag",
                resource_id=str(flag_id),
            )

        # If disabling, reason is recommended
        if not enabled and not reason:
            reason = "Manually disabled"

        try:
            if enabled:
                sf = await self.ff_repo.enable_feature(
                    school_id=school_id,
                    flag_id=flag_id,
                    enabled_by=user_id,
                )
            else:
                await self.ff_repo.disable_feature(
                    school_id=school_id,
                    flag_id=flag_id,
                    reason=reason or "Manually disabled",
                )
                # Re-fetch the updated record
                sf = await self.ff_repo.get_school_feature_flag(school_id, flag_id)
                if sf is None:
                    raise ResourceNotFoundError(
                        resource_type="SchoolFeatureFlag",
                        resource_id=f"{school_id}:{flag_id}",
                    )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "ENABLE_FEATURE" if enabled else "DISABLE_FEATURE",
                "table_name": "school_feature_flags",
                "record_id": str(sf.id),
                "new_data": {
                    "flag_id": flag_id,
                    "flag_name": flag.flag,
                    "enabled": enabled,
                },
            })

            await self.session.commit()

            if self.redis:
                await self.redis.delete(f"school:{school_id}:features")

            logger.info(
                "Feature %s %s for school %d by %s",
                flag.flag, "enabled" if enabled else "disabled",
                school_id, user_id,
            )

            data = self._enrich_school_feature_flag(sf)
            return SchoolFeatureFlagResponse.model_validate(data)
        except ResourceNotFoundError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to toggle feature %d for school %d", flag_id, school_id,
            )
            raise

    async def is_feature_enabled(
        self,
        flag_name: str,
        current_user: dict[str, Any],
    ) -> bool:
        """Check whether a feature flag is enabled for the caller's school."""
        school_id: int = current_user["school_id"]
        return await self.ff_repo.is_feature_enabled(school_id, flag_name)

    # ==================================================================
    # Private helpers
    # ==================================================================

    @staticmethod
    def _enrich_school_module(sm: Any) -> dict[str, Any]:
        """Convert a SchoolModule ORM object to a dict with resolved module metadata."""
        data: dict[str, Any] = {
            "id": sm.id,
            "school_id": sm.school_id,
            "module_id": sm.module_id,
            "enabled": sm.enabled,
            "plan": sm.plan,
            "settings": sm.settings,
            "enabled_at": sm.enabled_at,
            "expires_at": sm.expires_at,
            "auto_renew": sm.auto_renew,
            "enabled_by": sm.enabled_by,
            "created_at": sm.created_at,
            "updated_at": sm.updated_at,
        }
        # Resolve from eagerly loaded relationship
        if hasattr(sm, "module") and sm.module is not None:
            data["module_name"] = sm.module.name
            data["module_slug"] = sm.module.slug
        return data

    @staticmethod
    def _enrich_school_feature_flag(sf: Any) -> dict[str, Any]:
        """Convert a SchoolFeatureFlag ORM object to a dict with resolved flag metadata."""
        data: dict[str, Any] = {
            "id": sf.id,
            "school_id": sf.school_id,
            "feature_flag_id": sf.feature_flag_id,
            "enabled": sf.enabled,
            "manually_disabled": sf.manually_disabled,
            "disabled_reason": sf.disabled_reason,
            "enabled_by": sf.enabled_by,
            "updated_at": sf.updated_at,
        }
        # Resolve from eagerly loaded relationship
        if hasattr(sf, "feature_flag") and sf.feature_flag is not None:
            data["flag_name"] = sf.feature_flag.flag
            data["requires_credits"] = sf.feature_flag.requires_credits
        return data
