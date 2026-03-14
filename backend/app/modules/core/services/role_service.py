"""
Role Service — RBAC Management

Handles role lookups and user-role assignment/revocation.

Business rules
--------------
- Roles are **global** (no ``school_id``).  They are system-seeded
  and read-only through the API.
- ``UserRole`` assignment respects duplicate checks and enforces the
  rule that a user must always keep at least one role.
- School ownership is tracked via ``School.created_by`` —
  no cross-school admin access table is required.

Transaction ownership
---------------------
This service **commits** on success and **rolls back** on failure.
The repository layer only **flushes**.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.infrastructure.redis_client import RedisClient
from app.modules.core.repositories import (
    AuditRepository,
    RoleRepository,
)
from app.modules.core.schemas import (
    ProfileResponse,
    RoleResponse,
    UserRoleResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class RoleService:
    """Manages role definitions, user-role assignments, and admin access."""

    __slots__ = ("session", "redis", "role_repo", "audit_repo")

    def __init__(self, session: AsyncSession, redis: RedisClient | None = None) -> None:
        self.session = session
        self.redis = redis
        self.role_repo = RoleRepository(session)
        self.audit_repo = AuditRepository(session)

    # ------------------------------------------------------------------
    # Role Queries (global — read-only)
    # ------------------------------------------------------------------

    async def list_roles(self) -> list[RoleResponse]:
        """List all platform roles."""
        roles = await self.role_repo.list_roles()
        return [RoleResponse.model_validate(r) for r in roles]

    async def get_role(self, role_id: int) -> RoleResponse:
        """Get a single role by ID."""
        role = await self.role_repo.get_role(role_id)
        if role is None:
            raise ResourceNotFoundError(
                resource_type="Role",
                resource_id=str(role_id),
            )
        return RoleResponse.model_validate(role)

    async def get_role_by_name(self, role_name: str) -> RoleResponse:
        """Get a single role by its unique name."""
        role = await self.role_repo.get_role_by_name(role_name)
        if role is None:
            raise ResourceNotFoundError(
                resource_type="Role",
                resource_id=role_name,
            )
        return RoleResponse.model_validate(role)

    # ------------------------------------------------------------------
    # User-Role Assignment
    # ------------------------------------------------------------------

    async def list_user_roles(self, user_id: UUID) -> list[UserRoleResponse]:
        """List all roles assigned to a user."""
        user_roles = await self.role_repo.get_user_roles(user_id)
        results: list[UserRoleResponse] = []
        for ur in user_roles:
            data = {
                "user_id": ur.user_id,
                "role_id": ur.role_id,
                "role_name": ur.role.role_name if ur.role else "",
            }
            results.append(UserRoleResponse.model_validate(data))
        return results

    async def assign_role(
        self,
        user_id: UUID,
        role_id: int,
        current_user: dict[str, Any],
    ) -> UserRoleResponse:
        """
        Assign a role to a user.

        Validates that the role exists, then delegates to the repository.
        Writes an audit log entry on success.
        """
        # Validate role exists
        role = await self.role_repo.get_role(role_id)
        if role is None:
            raise ResourceNotFoundError(
                resource_type="Role",
                resource_id=str(role_id),
            )

        assigner_id = UUID(current_user["user_id"])

        try:
            user_role = await self.role_repo.assign_role(
                user_id=user_id,
                role_id=role_id,
            )

            # Audit log
            await self.audit_repo.log_action({
                "school_id": current_user["school_id"],
                "user_id": assigner_id,
                "action": "ASSIGN_ROLE",
                "table_name": "user_roles",
                "record_id": f"{user_id}:{role_id}",
                "new_data": {
                    "user_id": str(user_id),
                    "role_id": role_id,
                    "role_name": role.role_name,
                },
            })

            await self.session.commit()
            logger.info(
                "Role %s assigned to user %s by %s",
                role.role_name, user_id, assigner_id,
            )

            # Propagate role change to Redis so get_current_user picks it up
            # before the JWT is reissued.
            if self.redis is not None:
                try:
                    cache_key = f"user:{user_id}:role_override"
                    await self.redis.set(cache_key, role.role_name, ttl=7200)
                except Exception:
                    logger.warning(
                        "Failed to set role_override cache for user %s",
                        user_id,
                    )

            return UserRoleResponse.model_validate({
                "user_id": user_role.user_id,
                "role_id": user_role.role_id,
                "role_name": role.role_name,
            })
        except DuplicateResourceError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to assign role %d to user %s", role_id, user_id)
            raise

    async def revoke_role(
        self,
        user_id: UUID,
        role_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """
        Revoke a role from a user.

        Enforces the rule that a user must retain at least one role.
        """
        # Check user has the role
        user_roles = await self.role_repo.get_user_roles(user_id)
        has_role = any(ur.role_id == role_id for ur in user_roles)
        if not has_role:
            raise ResourceNotFoundError(
                resource_type="UserRole",
                resource_id=f"{user_id}:{role_id}",
            )

        # Must keep at least one role
        if len(user_roles) <= 1:
            raise InvalidDataError(
                message="Cannot revoke the last role from a user",
                details={"user_id": str(user_id), "role_id": role_id},
            )

        # Resolve role name for audit
        role = await self.role_repo.get_role(role_id)
        role_name = role.role_name if role else str(role_id)
        revoker_id = UUID(current_user["user_id"])

        try:
            await self.role_repo.revoke_role(user_id, role_id)

            await self.audit_repo.log_action({
                "school_id": current_user["school_id"],
                "user_id": revoker_id,
                "action": "REVOKE_ROLE",
                "table_name": "user_roles",
                "record_id": f"{user_id}:{role_id}",
                "old_data": {
                    "user_id": str(user_id),
                    "role_id": role_id,
                    "role_name": role_name,
                },
            })

            await self.session.commit()
            logger.info(
                "Role %s revoked from user %s by %s",
                role_name, user_id, revoker_id,
            )

            # Update role_override cache to the first remaining role
            if self.redis is not None:
                try:
                    remaining = [
                        ur for ur in user_roles if ur.role_id != role_id
                    ]
                    if remaining and remaining[0].role:
                        cache_key = f"user:{user_id}:role_override"
                        await self.redis.set(
                            cache_key, remaining[0].role.role_name, ttl=7200,
                        )
                except Exception:
                    logger.warning(
                        "Failed to set role_override cache for user %s",
                        user_id,
                    )
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to revoke role %d from user %s", role_id, user_id)
            raise

    async def check_role(self, user_id: UUID, role_name: str) -> bool:
        """Check whether a user holds a specific role (by name)."""
        return await self.role_repo.has_role(user_id, role_name)

    async def list_users_with_role(
        self,
        role_name: str,
        current_user: dict[str, Any],
    ) -> list[ProfileResponse]:
        """List all users with a given role within the caller's school."""
        school_id: int = current_user["school_id"]
        profiles = await self.role_repo.list_users_with_role(role_name, school_id)
        return [ProfileResponse.model_validate(p) for p in profiles]

    async def get_my_permissions(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, list[str]]:
        """
        Return a mapping of the caller's role names to a static
        permissions list.

        Since the ``permissions`` JSONB column was removed from
        ``roles_definition``, this returns a simple map of
        ``{role_name: [role_name]}`` for each role the user holds.

        Frontend can use the role names to decide UI visibility.

        Returns:
            ``{"roles": ["admin", "teacher", ...]}``
        """
        user_id = UUID(current_user["user_id"])
        user_roles = await self.role_repo.get_user_roles(user_id)
        role_names = [
            ur.role.role_name for ur in user_roles if ur.role
        ]
        return {"roles": role_names}
