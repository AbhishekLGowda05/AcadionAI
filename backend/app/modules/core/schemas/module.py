"""
Module & School-Module Schemas — Subscription Management API Contracts

``Module`` is the global catalogue of platform modules.
``SchoolModule`` records per-school subscriptions with plan metadata.

Schema inventory:
    - ``ModuleResponse``        — read-only module catalogue entry
    - ``SchoolModuleEnable``    — payload to enable a module for a school
    - ``SchoolModuleDisable``   — payload to disable a module for a school
    - ``SchoolModuleUpdate``    — update plan / settings for an enabled module
    - ``SchoolModuleResponse``  — per-school subscription representation
"""

import datetime as dt
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ======================================================================
# Allowed plan tiers (matches DB CHECK constraint)
# ======================================================================

PLAN_TIERS = ("basic", "pro", "enterprise", "trial", "custom")


# ======================================================================
# Module (global catalogue — read-only)
# ======================================================================

class ModuleResponse(BaseModel):
    """Platform module catalogue entry (read-only)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    description: str | None = None
    category: str | None = None
    base_cost_monthly: Decimal
    is_ai_powered: bool
    default_enabled: bool
    created_at: dt.datetime


# ======================================================================
# Enable / Subscribe a module for a school
# ======================================================================

class SchoolModuleEnable(BaseModel):
    """
    Payload to enable (subscribe) a module for a school.

    ``school_id`` comes from JWT — never from the client.
    ``enabled_by`` is set by the service layer from the current user.
    """

    model_config = ConfigDict(extra="forbid")

    module_id: int = Field(
        ...,
        gt=0,
        description="Module catalogue ID to enable",
    )
    plan: str = Field(
        ...,
        description="Subscription tier: basic | pro | enterprise | trial | custom",
    )
    settings: dict[str, Any] | None = Field(
        default=None,
        description="Per-school module configuration overrides",
    )
    expires_at: dt.datetime | None = Field(
        default=None,
        description="Subscription expiry (NULL = no expiry)",
    )
    auto_renew: bool = Field(
        default=True,
        description="Auto-renew on expiry",
    )

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v: str) -> str:
        v_lower = v.lower().strip()
        if v_lower not in PLAN_TIERS:
            msg = f"plan must be one of {PLAN_TIERS}"
            raise ValueError(msg)
        return v_lower

    @field_validator("settings")
    @classmethod
    def validate_settings_size(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None and len(v) > 50:
            raise ValueError("settings may contain at most 50 top-level keys")
        return v


class SchoolModuleDisable(BaseModel):
    """Payload to disable a module subscription for the current school."""

    model_config = ConfigDict(extra="forbid")

    module_id: int = Field(
        ...,
        gt=0,
        description="Module catalogue ID to disable",
    )


# ======================================================================
# Update an enabled module's plan / settings
# ======================================================================

class SchoolModuleUpdate(BaseModel):
    """Partial update for a school's module subscription."""

    model_config = ConfigDict(extra="forbid")

    plan: str | None = None
    settings: dict[str, Any] | None = None
    expires_at: dt.datetime | None = None
    auto_renew: bool | None = None

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v: str | None) -> str | None:
        if v is not None:
            v_lower = v.lower().strip()
            if v_lower not in PLAN_TIERS:
                msg = f"plan must be one of {PLAN_TIERS}"
                raise ValueError(msg)
            return v_lower
        return v

    @field_validator("settings")
    @classmethod
    def validate_settings_size(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None and len(v) > 50:
            raise ValueError("settings may contain at most 50 top-level keys")
        return v


# ======================================================================
# School-Module Response
# ======================================================================

class SchoolModuleResponse(BaseModel):
    """Per-school module subscription representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    module_id: int
    enabled: bool
    plan: str | None = None
    settings: dict[str, Any]
    enabled_at: dt.datetime | None = None
    expires_at: dt.datetime | None = None
    auto_renew: bool
    enabled_by: UUID | None = None
    created_at: dt.datetime
    updated_at: dt.datetime

    # Resolved module metadata (populated by service layer)
    module_name: str | None = Field(
        default=None,
        description="Resolved module name from catalogue",
    )
    module_slug: str | None = Field(
        default=None,
        description="Resolved module slug from catalogue",
    )
