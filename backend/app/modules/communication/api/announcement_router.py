"""
Communication Module — Announcement Router
==========================================

Endpoints:
    POST   /announcements
    GET    /announcements               → AnnouncementPage (paginated)
    GET    /announcements/{announcement_id}
    PATCH  /announcements/{announcement_id}
    DELETE /announcements/{announcement_id}
    POST   /announcements/{announcement_id}/publish
    POST   /announcements/{announcement_id}/approve

All endpoints require a valid Supabase JWT and module="communication" subscription.
Role requirements are noted per endpoint.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.dependencies.pagination import get_pagination_params
from app.modules.communication.dependencies import (
    get_announcement_service,
    get_comm_admin_user,
    get_comm_staff_user,
    get_comm_user,
)
from app.modules.communication.schemas.announcement import (
    AnnouncementCreate,
    AnnouncementPage,
    AnnouncementQuery,
    AnnouncementResponse,
    AnnouncementUpdate,
)
from app.modules.communication.services.announcement_service import AnnouncementService

router = APIRouter(tags=["Communication: Announcements"])


# ═══════════════════════════════════════════════════════════════════════════
# CREATE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new announcement",
)
async def create_announcement(
    data: AnnouncementCreate,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementResponse:
    """Create a new announcement in draft state.

    school_id and created_by are sourced from the verified JWT.
    Announcement starts in 'draft' approval_status. Staff, teachers, admins only.
    """
    return await svc.create_announcement(
        payload=data,
        school_id=current_user["school_id"],
        created_by=current_user["user_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# LIST
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "",
    response_model=AnnouncementPage,
    summary="List announcements with optional filters",
)
async def list_announcements(
    class_id: int | None = Query(default=None, description="Filter by class"),
    target_audience: str | None = Query(default=None, description="Filter by audience"),
    priority: str | None = Query(default=None, description="Filter by priority"),
    academic_year_id: int | None = Query(default=None, description="Filter by academic year"),
    pagination: dict = Depends(get_pagination_params),
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementPage:
    """Return a paginated, filtered list of announcements for the school.

    Reactions not loaded on list view — only on detail view.
    Pagination driven by page / page_size query params. Any authenticated user.
    """
    filters = AnnouncementQuery(
        class_id=class_id,
        target_audience=target_audience,
        priority=priority,
        academic_year_id=academic_year_id,
        limit=pagination["limit"],
        offset=pagination["offset"],
    )
    return await svc.list_announcements(
        filters=filters,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# GET SINGLE
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{announcement_id}",
    response_model=AnnouncementResponse,
    summary="Get announcement detail",
)
async def get_announcement(
    announcement_id: int,
    increment_view: bool = Query(
        default=True,
        description="Set to false to suppress view counter increment (admin reads).",
    ),
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementResponse:
    """Fetch a single announcement with reactions loaded.

    Increments view_count by default. Pass ?increment_view=false to suppress.
    Any authenticated user with the communication module enabled.
    """
    return await svc.get_announcement(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
        increment_view=increment_view,
    )


# ═══════════════════════════════════════════════════════════════════════════
# UPDATE
# ═══════════════════════════════════════════════════════════════════════════


@router.patch(
    "/{announcement_id}",
    response_model=AnnouncementResponse,
    summary="Partial update of an announcement",
)
async def update_announcement(
    announcement_id: int,
    data: AnnouncementUpdate,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementResponse:
    """Partial update of an announcement. Only fields in the request body are written.

    approval_status transitions use /approve and /publish endpoints — not this method.
    Service enforces ownership for non-admins. Staff, teachers, admins only.
    """
    return await svc.update_announcement(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
        updates=data.model_dump(exclude_unset=True),
    )


# ═══════════════════════════════════════════════════════════════════════════
# DELETE
# ═══════════════════════════════════════════════════════════════════════════


@router.delete(
    "/{announcement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Soft-delete an announcement",
)
async def delete_announcement(
    announcement_id: int,
    current_user: dict[str, Any] = Depends(get_comm_admin_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> None:
    """Soft-delete an announcement (sets is_active = False). Record retained for audit. Admin only."""
    await svc.delete_announcement(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# APPROVAL WORKFLOW ACTIONS
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{announcement_id}/publish",
    response_model=AnnouncementResponse,
    summary="Publish an approved announcement",
)
async def publish_announcement(
    announcement_id: int,
    current_user: dict[str, Any] = Depends(get_comm_admin_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementResponse:
    """Transition an announcement to 'published' state.

    Only approved announcements may be published. Service enforces valid state transition. Admin only.
    """
    return await svc.update_announcement(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
        updates={"approval_status": "published"},
    )


@router.post(
    "/{announcement_id}/approve",
    response_model=AnnouncementResponse,
    summary="Approve a pending announcement",
)
async def approve_announcement(
    announcement_id: int,
    current_user: dict[str, Any] = Depends(get_comm_admin_user),
    svc: AnnouncementService = Depends(get_announcement_service),
) -> AnnouncementResponse:
    """Approve a pending announcement. Service records the approver's user_id. Admin only."""
    return await svc.update_announcement(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
        updates={
            "approval_status": "approved",
            "approved_by": current_user["user_id"],
        },
    )