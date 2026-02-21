"""
Feature Flag Schemas — Feature Gating API Contracts

``FeatureFlag`` defines individual toggleable features within modules.
``SchoolFeatureFlag`` controls per-school enablement with audit trail.

Schema inventory:
    - ``FeatureFlagResponse``       — global feature flag definition (read-only)
    - ``SchoolFeatureToggle``       — payload to enable/disable a feature
    - ``SchoolFeatureFlagResponse`` — per-school feature flag state
"""

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Feature Flag (global catalogue — read-only)
# ======================================================================

class FeatureFlagResponse(BaseModel):
    """Global feature flag definition (read-only)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    module_id: int | None = None
    flag: str
    description: str | None = None
    default_enabled: bool
    requires_credits: bool
    estimated_cost_per_use: Decimal


# ======================================================================
# Toggle a feature for a school
# ======================================================================

class SchoolFeatureToggle(BaseModel):
    """
    Payload to enable or disable a feature for a school.

    ``school_id`` and ``enabled_by`` are set by the service layer
    from the JWT context — never from the client.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    flag_id: int = Field(
        ...,
        gt=0,
        description="Feature flag ID to toggle",
    )
    enabled: bool = Field(
        ...,
        description="True to enable, False to disable",
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Reason for disabling (required when enabled=False)",
    )


# ======================================================================
# School Feature Flag Response
# ======================================================================

class SchoolFeatureFlagResponse(BaseModel):
    """Per-school feature flag state."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    feature_flag_id: int
    enabled: bool
    manually_disabled: bool
    disabled_reason: str | None = None
    enabled_by: UUID | None = None
    updated_at: dt.datetime

    # Resolved flag metadata (populated by service layer)
    flag_name: str | None = Field(
        default=None,
        description="Resolved feature flag key",
    )
    requires_credits: bool | None = Field(
        default=None,
        description="Whether the feature consumes AI credits",
    )
