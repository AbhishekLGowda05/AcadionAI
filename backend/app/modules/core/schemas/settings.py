"""
Settings, Preferences & Config Cache Schemas — API Contracts

``SchoolSetting``      — per-school key-value config
``UserPreference``     — per-user preference blob
``SchoolConfigCache``  — materialized config snapshot (read-only)

Schema inventory:
    - ``SchoolSettingUpsert``       — create or update a setting
    - ``SchoolSettingResponse``     — single setting entry
    - ``BulkSchoolSettingUpsert``   — batch upsert multiple settings
    - ``UserPreferenceUpdate``      — update user preferences
    - ``UserPreferenceResponse``    — current user preferences
    - ``SchoolConfigCacheResponse`` — config cache snapshot (read-only)
"""

import datetime as dt
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# School Setting — Upsert (create or update)
# ======================================================================

class SchoolSettingUpsert(BaseModel):
    """
    Payload to create or update a single school setting.

    ``school_id`` and ``updated_by`` come from the JWT — never
    from the client.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    setting_key: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Configuration key, e.g. 'sms_provider'",
    )
    setting_value: Any = Field(
        ...,
        description="Configuration value (any JSON-serialisable type)",
    )
    description: str | None = Field(
        default=None,
        max_length=500,
        description="Human-readable description of this setting",
    )


# ======================================================================
# School Setting — Bulk Upsert
# ======================================================================

class BulkSchoolSettingUpsert(BaseModel):
    """Payload to create or update multiple school settings at once."""

    model_config = ConfigDict(strict=True, extra="forbid")

    settings: dict[str, Any] = Field(
        ...,
        description="Mapping of setting_key → setting_value",
    )


# ======================================================================
# School Setting — Response
# ======================================================================

class SchoolSettingResponse(BaseModel):
    """Single school setting entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    setting_key: str
    setting_value: dict[str, Any]
    description: str | None = None
    is_encrypted: bool
    updated_by: UUID | None = None
    updated_at: dt.datetime


# ======================================================================
# User Preference — Update
# ======================================================================

class UserPreferenceUpdate(BaseModel):
    """
    Payload to update a user's preferences.

    ``user_id`` comes from the JWT — never from the client.

    Preferences are a free-form JSON blob, but the service layer
    should validate expected keys (theme, language, timezone,
    notifications).
    """

    model_config = ConfigDict(extra="forbid")

    preferences: dict[str, Any] = Field(
        ...,
        description="Full or partial preference object to merge",
    )


# ======================================================================
# User Preference — Response
# ======================================================================

class UserPreferenceResponse(BaseModel):
    """Current user preferences."""

    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    preferences: dict[str, Any]
    updated_at: dt.datetime


# ======================================================================
# Config Cache — Response (read-only)
# ======================================================================

class SchoolConfigCacheResponse(BaseModel):
    """
    Materialized configuration cache snapshot (read-only).

    Used by the Redis cache layer for fast reads.
    """

    model_config = ConfigDict(from_attributes=True)

    school_id: int
    config_json: dict[str, Any]
    config_version: str
    last_updated: dt.datetime
    cache_invalidated_at: dt.datetime | None = None
