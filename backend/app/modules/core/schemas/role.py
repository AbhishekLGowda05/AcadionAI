"""
Role & User-Role Schemas — RBAC API Contracts

``Role`` is a platform-wide (global) entity — no ``school_id``.
``UserRole`` is the many-to-many join linking profiles to roles.

Schema inventory:
    - ``RoleResponse``      — read-only role definition
    - ``AssignRoleRequest``  — payload to assign a role to a user
    - ``UserRoleResponse``   — representation of an assigned role
    - ``AdminAccessResponse`` — cross-school admin access grant
    - ``GrantAdminAccessRequest`` — payload to grant cross-school access
"""

import datetime as dt
from typing import Any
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
    description: str | None = None
    permissions: list[Any]
    is_system_role: bool
    created_at: dt.datetime


# ======================================================================
# Assign / Revoke Role
# ======================================================================

class AssignRoleRequest(BaseModel):
    """Payload to assign a role to a user."""

    model_config = ConfigDict(strict=True, extra="forbid")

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

    model_config = ConfigDict(strict=True, extra="forbid")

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
    assigned_at: dt.datetime
    assigned_by: UUID | None = None


# ======================================================================
# Admin School Access
# ======================================================================

class GrantAdminAccessRequest(BaseModel):
    """Payload to grant a super-admin cross-school access."""

    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID = Field(
        ...,
        description="Admin user receiving cross-school access",
    )
    school_id: int = Field(
        ...,
        gt=0,
        description="School to grant access to",
    )


class AdminAccessResponse(BaseModel):
    """Represents a cross-school admin access grant."""

    model_config = ConfigDict(from_attributes=True)

    access_id: int
    user_id: UUID
    school_id: int
    granted_at: dt.datetime
    granted_by: UUID | None = None
