"""
Student Management Module — Pydantic Schemas (API Contracts)

Public surface for the schema layer. API routes and service tests should
import from here, not from individual schema files.

Layout
------
Each entity has its schemas grouped and labelled:
- REQUEST-FACING: Create, Update, and action schemas (client → server)
- RESPONSE-FACING: Response and ListItem schemas (server → client)

Generic utilities defined here
-------------------------------
- ``PaginatedResponse[T]`` — generic paginated list wrapper used as the
  response model for all list endpoints (e.g. GET /students/).

Tenant safety reminder
-----------------------
``school_id`` appears in **zero** Create or Update schemas.
It is injected by the service layer from the verified JWT on every write.
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, RootModel

# ── Entity schema imports ────────────────────────────────────────────────────
from app.modules.student_management.schemas.class_history import (
    ClassHistoryCreate,
    ClassHistoryListItem,
    ClassHistoryResponse,
)
from app.modules.student_management.schemas.student import (
    AcademicStatus,
    ProfileSummary,
    StudentCreate,
    StudentListItem,
    StudentResponse,
    StudentStatusUpdate,
    StudentUpdate,
    # Achievement schemas
    AchievementCreate,
    AchievementResponse,
    AchievementVerifyResponse,
)
from app.modules.student_management.schemas.student_contact import (
    RelationshipType,
    StudentContactCreate,
    StudentContactListItem,
    StudentContactResponse,
    StudentContactSetPrimary,
    StudentContactUpdate,
)
from app.modules.student_management.schemas.student_document import (
    DocumentType,
    StudentDocumentCreate,
    StudentDocumentListItem,
    StudentDocumentResponse,
    StudentDocumentVerify,
)
from app.modules.student_management.schemas.student_measurement import (
    StudentMeasurementResponse,
    StudentMeasurementUpsert,
)

# Resolve deferred forward references now that all schemas are imported.
# StudentResponse.contacts is typed as list[StudentContactResponse] via a
# string annotation; Pydantic needs an explicit rebuild to resolve it.
StudentResponse.model_rebuild()

# ── Generic type variable for paginated response ─────────────────────────────
T = TypeVar("T")


# ======================================================================
# Generic pagination wrapper
# ======================================================================

class PaginatedResponse(BaseModel, Generic[T]):
    """
    Generic paginated list response wrapper.

    Use as ``PaginatedResponse[StudentListItem]`` for the ``response_model``
    on list endpoints. Provides the metadata frontend developers need for
    infinite scroll and pagination UI.

    Example::

        @router.get("/students/", response_model=PaginatedResponse[StudentListItem])
        async def list_students(...):
            ...
    """

    model_config = ConfigDict(from_attributes=True)

    data: list[T] = Field(description="The page of items for this request")
    total: int = Field(
        ge=0,
        description="Total number of records matching the query (across all pages)",
    )
    limit: int = Field(
        ge=1,
        description="Maximum number of records returned in this response",
    )
    offset: int = Field(
        ge=0,
        description="Zero-based offset from the start of the result set",
    )


class JsonObjectResponse(RootModel[dict[str, Any]]):
    """Arbitrary JSON object (reports, dashboards) — validated as a mapping."""


class ParentLinkedStudentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    admission_number: str | None = None
    current_class_id: int | None = None
    academic_status: str | None = None
    is_active: bool = True


# ======================================================================
# Public API
# ======================================================================

__all__ = [
    # ── Generic ─────────────────────────────────────────────────────
    "PaginatedResponse",
    "JsonObjectResponse",
    "ParentLinkedStudentItem",

    # ── Enums ───────────────────────────────────────────────────────
    "AcademicStatus",
    "RelationshipType",
    "DocumentType",

    # ── Student ─────────────────────────────────────────────────────
    # Helper
    "ProfileSummary",
    # Request-facing
    "StudentCreate",
    "StudentUpdate",
    "StudentStatusUpdate",
    # Response-facing
    "StudentListItem",
    "StudentResponse",

    # ── StudentContact ──────────────────────────────────────────────
    # Request-facing
    "StudentContactCreate",
    "StudentContactUpdate",
    "StudentContactSetPrimary",
    # Response-facing
    "StudentContactResponse",
    "StudentContactListItem",

    # ── StudentDocument ─────────────────────────────────────────────
    # Request-facing
    "StudentDocumentCreate",
    "StudentDocumentVerify",
    # Response-facing
    "StudentDocumentResponse",
    "StudentDocumentListItem",

    # ── ClassHistory ────────────────────────────────────────────────
    # Request-facing  (no ClassHistoryUpdate — history is immutable)
    "ClassHistoryCreate",
    # Response-facing
    "ClassHistoryResponse",
    "ClassHistoryListItem",

    # ── StudentMeasurement ──────────────────────────────────────────
    # Request-facing  (PUT upsert — all fields optional)
    "StudentMeasurementUpsert",
    # Response-facing
    "StudentMeasurementResponse",

    # ── StudentAchievement ────────────────────────────────────────
    # Request-facing
    "AchievementCreate",
    # Response-facing
    "AchievementResponse",
    "AchievementVerifyResponse",
]
