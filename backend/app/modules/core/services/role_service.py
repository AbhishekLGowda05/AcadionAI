"""
Role Service — RBAC Management

Handles role lookups, user-role assignment/revocation, and
cross-school admin access grants.

Business rules
--------------
- Roles are **global** (no ``school_id``).  They are system-seeded
  and read-only through the API.
- ``UserRole`` assignment respects duplicate checks and enforces the
  rule that a user must always keep at least one role.
- Admin school access uses ``AdminSchoolAccess`` to grant super-admins
  cross-school management rights.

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
from app.modules.core.repositories import (
    AdminAccessRepository,
    AuditRepository,
    RoleRepository,
)
from app.modules.core.schemas import (
    AdminAccessResponse,
    ProfileResponse,
    RoleResponse,
    UserRoleResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class RoleService:
    """Manages role definitions, user-role assignments, and admin access."""

    __slots__ = ("session", "role_repo", "admin_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.role_repo = RoleRepository(session)
        self.admin_repo = AdminAccessRepository(session)
        self.audit_repo = AuditRepository(session)

    # ------------------------------------------------------------------
    # Role Queries (global — read-only)
    # ------------------------------------------------------------------

    async def list_roles(
        self,
        is_system_role: bool | None = None,
    ) -> list[RoleResponse]:
        """List all platform roles with optional system-role filter."""
        roles = await self.role_repo.list_roles(is_system_role=is_system_role)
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
                "assigned_at": ur.assigned_at,
                "assigned_by": ur.assigned_by,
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
                assigned_by=assigner_id,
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
            return UserRoleResponse.model_validate({
                "user_id": user_role.user_id,
                "role_id": user_role.role_id,
                "role_name": role.role_name,
                "assigned_at": user_role.assigned_at,
                "assigned_by": user_role.assigned_by,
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

    # ------------------------------------------------------------------
    # Admin School Access
    # ------------------------------------------------------------------

    async def grant_admin_access(
        self,
        user_id: UUID,
        school_id: int,
        current_user: dict[str, Any],
    ) -> AdminAccessResponse:
        """
        Grant cross-school admin access to a user.

        Only a super-admin should call this (enforced at the endpoint layer).
        """
        granter_id = UUID(current_user["user_id"])

        # Check for duplicate
        already = await self.admin_repo.has_access(user_id, school_id)
        if already:
            raise DuplicateResourceError(
                resource_type="AdminSchoolAccess",
                conflicting_field="user_id, school_id",
                details={"user_id": str(user_id), "school_id": school_id},
            )

        try:
            access = await self.admin_repo.grant_access(
                user_id=user_id,
                school_id=school_id,
                granted_by=granter_id,
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": granter_id,
                "action": "GRANT_ADMIN_ACCESS",
                "table_name": "admin_school_access",
                "record_id": str(access.access_id),
                "new_data": {
                    "user_id": str(user_id),
                    "school_id": school_id,
                },
            })

            await self.session.commit()
            logger.info(
                "Admin access to school %d granted to user %s by %s",
                school_id, user_id, granter_id,
            )
            return AdminAccessResponse.model_validate(access)
        except DuplicateResourceError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to grant admin access to school %d for user %s",
                school_id, user_id,
            )
            raise

    async def revoke_admin_access(
        self,
        access_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Revoke a cross-school admin access grant."""
        access = await self.admin_repo.get_access(access_id)
        if access is None:
            raise ResourceNotFoundError(
                resource_type="AdminSchoolAccess",
                resource_id=str(access_id),
            )

        revoker_id = UUID(current_user["user_id"])

        try:
            await self.admin_repo.revoke_access(access_id)

            await self.audit_repo.log_action({
                "school_id": access.school_id,
                "user_id": revoker_id,
                "action": "REVOKE_ADMIN_ACCESS",
                "table_name": "admin_school_access",
                "record_id": str(access_id),
                "old_data": {
                    "user_id": str(access.user_id),
                    "school_id": access.school_id,
                },
            })

            await self.session.commit()
            logger.info(
                "Admin access %d revoked by %s", access_id, revoker_id,
            )
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to revoke admin access %d", access_id)
            raise

    async def check_admin_access(
        self, user_id: UUID, school_id: int,
    ) -> bool:
        """Check if a user has admin access to a specific school."""
        return await self.admin_repo.has_access(user_id, school_id)

    async def list_admin_schools(
        self, user_id: UUID,
    ) -> list[dict[str, Any]]:
        """List all schools a user has admin access to."""
        schools = await self.admin_repo.list_admin_schools(user_id)
        return [
            {"school_id": s.school_id, "name": s.name}
            for s in schools
        ]

    async def list_school_admins(
        self,
        current_user: dict[str, Any],
    ) -> list[ProfileResponse]:
        """List all admins who have access to the caller's school."""
        school_id: int = current_user["school_id"]
        profiles = await self.admin_repo.list_school_admins(school_id)
        return [ProfileResponse.model_validate(p) for p in profiles]
