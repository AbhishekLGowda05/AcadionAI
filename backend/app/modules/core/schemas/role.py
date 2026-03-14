"""
Role & User-Role Schemas — RBAC API Contracts

``Role`` is a platform-wide (global) entity — no ``school_id``.
``UserRole`` is the many-to-many join linking profiles to roles.

Schema inventory:
    - ``RoleResponse``      — read-only role definition
    - ``AssignRoleRequest``  — payload to assign a role to a user
    - ``RevokeRoleRequest``  — payload to revoke a role from a user
    - ``UserRoleResponse``   — representation of an assigned role
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Role (read-only — roles are seeded, not user-created)
# ======================================================================

class RoleResponse(BaseModel):
    """
    Platform-wide role definition.

    Roles are system-seeded; the API exposes them as read-only.
    """

    model_config = ConfigDict(from_attributes=True)

    role_id: int
    role_name: str


# ======================================================================
# Assign / Revoke Role
# ======================================================================

class AssignRoleRequest(BaseModel):
    """Payload to assign a role to a user."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(
        ...,
        description="Target user to receive the role",
    )
    role_id: int = Field(
        ...,
        gt=0,
        description="ID of the role to assign",
    )


class RevokeRoleRequest(BaseModel):
    """Payload to revoke a role from a user."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(
        ...,
        description="Target user to lose the role",
    )
    role_id: int = Field(
        ...,
        gt=0,
        description="ID of the role to revoke",
    )


# ======================================================================
# User-Role Response
# ======================================================================

class UserRoleResponse(BaseModel):
    """Represents an assigned role for a user."""

    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    role_id: int
    role_name: str = Field(
        ...,
        description="Resolved from the related Role record",
    )


# ======================================================================
# Permissions
# ======================================================================

class PermissionsMapResponse(BaseModel):
    """Aggregated role list for the authenticated user."""

    roles: list[str] = Field(
        default_factory=list,
        description="Role names the caller currently holds",
    )
