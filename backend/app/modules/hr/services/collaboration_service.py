"""
Collaboration Service — Business Logic for Wall Posts, Comments, Likes,
Tasks, and Inventory Assignments

Handles:
- Staff social wall: posts, comments, likes with ownership enforcement
- Task management with state-machine transitions
- Inventory item assignment / return lifecycle

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from uuid import UUID

from app.core.exceptions import (
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.hr.repositories import CollaborationRepository
from app.modules.hr.schemas import (
    InventoryAssignRequest,
    InventoryReturnRequest,
    LikeToggleResponse,
    StaffInventoryAssignmentResponse,
    StaffTaskCreate,
    StaffTaskResponse,
    StaffTaskSummary,
    StaffTaskUpdate,
    StaffWallCommentCreate,
    StaffWallCommentResponse,
    StaffWallPostCreate,
    StaffWallPostResponse,
    StaffWallPostSummary,
    StaffWallPostUpdate,
    TaskListResponse,
    TaskStatusUpdateRequest,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Valid task status transitions: (current_status) → {allowed next statuses}
_TASK_TRANSITIONS: dict[str, set[str]] = {
    "assigned": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
}


class CollaborationService:
    """
    Service layer for Staff Wall Posts, Comments, Likes, Tasks,
    and Inventory Assignments.

    Responsibilities:
    - Ownership enforcement (post/comment/task)
    - Task state-machine validation
    - Inventory lifecycle (assign → return)
    - Converts ORM instances to Pydantic response schemas
    - Owns transaction boundaries (commit)
    """

    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CollaborationRepository(session)

    # ==================================================================
    # Wall Post — Read
    # ==================================================================

    async def list_posts(
        self,
        current_user: dict[str, Any],
        visibility_filter: str | None = None,
        department_filter: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffWallPostSummary]:
        """List posts with like/comment counts populated.

        NOTE: This performs N+1 queries for like counts. Acceptable for
        initial implementation; a batch CTE can optimise this later.
        """
        school_id: int = current_user["school_id"]

        posts = await self.repo.list_posts(
            school_id,
            visibility_filter=visibility_filter,
            department_filter=department_filter,
            limit=limit,
            offset=offset,
        )

        summaries: list[StaffWallPostSummary] = []
        for post in posts:
            like_count = await self.repo.get_like_count(school_id, post.id)
            comment_count = len(post.comments) if hasattr(post, "comments") and post.comments else 0

            summary = StaffWallPostSummary.model_validate(post)
            summary.like_count = like_count
            summary.comment_count = comment_count
            summaries.append(summary)

        return summaries

    async def get_post(
        self,
        post_id: int,
        current_user: dict[str, Any],
    ) -> StaffWallPostResponse:
        """Get full post with comments. Raises ResourceNotFoundError if not found."""
        school_id: int = current_user["school_id"]

        post = await self.repo.get_post(school_id, post_id)
        if post is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        like_count = await self.repo.get_like_count(school_id, post_id)
        comment_count = len(post.comments) if hasattr(post, "comments") and post.comments else 0

        response = StaffWallPostResponse.model_validate(post)
        response.like_count = like_count
        response.comment_count = comment_count
        return response

    # ==================================================================
    # Wall Post — Write
    # ==================================================================

    async def create_post(
        self,
        data: StaffWallPostCreate,
        current_user: dict[str, Any],
    ) -> StaffWallPostResponse:
        """Create a wall post. ``posted_by`` = current_user."""
        school_id: int = current_user["school_id"]

        post = await self.repo.create_post(
            school_id=school_id,
            posted_by=current_user["user_id"],
            post_type=data.post_type,
            content=data.content,
            image_urls=data.image_urls,
            document_urls=data.document_urls,
            visibility=data.visibility,
            target_department=data.target_department,
            is_pinned=data.is_pinned,
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::create_post school_id=%d user_id=%s post_id=%d",
            school_id, str(current_user["user_id"]), post.id,
        )
        return StaffWallPostResponse.model_validate(post)

    async def update_post(
        self,
        post_id: int,
        data: StaffWallPostUpdate,
        current_user: dict[str, Any],
    ) -> StaffWallPostResponse:
        """Update a post.

        Only the author or an admin may update.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        post = await self.repo.get_post(school_id, post_id)
        if post is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        if post.posted_by != current_user["user_id"] and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        await self.repo.update_post(school_id, post_id, updates)
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::update_post school_id=%d user_id=%s post_id=%d",
            school_id, str(current_user["user_id"]), post_id,
        )

        # Re-fetch for full response with comments/likes
        return await self.get_post(post_id, current_user)

    async def delete_post(
        self,
        post_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Delete a post. Only the author or an admin may delete."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        post = await self.repo.get_post(school_id, post_id)
        if post is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        if post.posted_by != current_user["user_id"] and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        await self.repo.delete_post(school_id, post_id)
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::delete_post school_id=%d user_id=%s post_id=%d",
            school_id, str(current_user["user_id"]), post_id,
        )

    async def pin_post(
        self,
        post_id: int,
        pin: bool,
        current_user: dict[str, Any],
    ) -> StaffWallPostResponse:
        """Pin or unpin a post. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        result = await self.repo.pin_post(school_id, post_id, pin)
        if result is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        await self.session.commit()

        logger.info(
            "HR::CollaborationService::pin_post school_id=%d user_id=%s post_id=%d pin=%s",
            school_id, str(current_user["user_id"]), post_id, pin,
        )
        return await self.get_post(post_id, current_user)

    # ==================================================================
    # Comments
    # ==================================================================

    async def add_comment(
        self,
        post_id: int,
        data: StaffWallCommentCreate,
        current_user: dict[str, Any],
    ) -> StaffWallCommentResponse:
        """Add a comment. ``commented_by`` = current_user.

        ``repo.add_comment()`` verifies the post exists.
        """
        school_id: int = current_user["school_id"]

        comment = await self.repo.add_comment(
            school_id=school_id,
            post_id=post_id,
            commented_by=current_user["user_id"],
            comment_text=data.comment_text,
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::add_comment school_id=%d user_id=%s post_id=%d comment_id=%d",
            school_id, str(current_user["user_id"]), post_id, comment.id,
        )
        return StaffWallCommentResponse.model_validate(comment)

    async def delete_comment(
        self,
        comment_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Delete a comment. Only the author or an admin may delete.

        Since the repository has no ``get_comment()`` method, we fetch
        comments for the post via ``list_comments`` and check ownership.
        For large-scale usage a dedicated ``get_comment`` repo method
        should be added. For now, we use a lightweight SELECT on the
        session directly.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        # Direct fetch for ownership check
        from sqlalchemy import select

        from app.modules.hr.models.collaboration import StaffWallComment

        stmt = (
            select(StaffWallComment)
            .where(StaffWallComment.school_id == school_id)
            .where(StaffWallComment.id == comment_id)
        )
        result = await self.session.execute(stmt)
        comment = result.scalar_one_or_none()

        if comment is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallComment",
                resource_id=str(comment_id),
            )

        if comment.commented_by != current_user["user_id"] and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        await self.repo.delete_comment(school_id, comment_id)
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::delete_comment school_id=%d user_id=%s comment_id=%d",
            school_id, str(current_user["user_id"]), comment_id,
        )

    # ==================================================================
    # Likes
    # ==================================================================

    async def toggle_like(
        self,
        post_id: int,
        current_user: dict[str, Any],
    ) -> LikeToggleResponse:
        """Toggle like state on a post.

        1. Verify the post exists.
        2. Toggle via repo.
        3. Fetch updated count.
        4. Commit and return.
        """
        school_id: int = current_user["school_id"]

        # Verify post exists
        post = await self.repo.get_post(school_id, post_id)
        if post is None:
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        liked = await self.repo.toggle_like(
            school_id, post_id, current_user["user_id"],
        )
        like_count = await self.repo.get_like_count(school_id, post_id)
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::toggle_like school_id=%d user_id=%s post_id=%d liked=%s",
            school_id, str(current_user["user_id"]), post_id, liked,
        )
        return LikeToggleResponse(
            post_id=post_id, liked=liked, like_count=like_count,
        )

    # ==================================================================
    # Tasks — Read
    # ==================================================================

    async def list_my_tasks(
        self,
        current_user: dict[str, Any],
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> TaskListResponse:
        """List tasks assigned TO the current user."""
        school_id: int = current_user["school_id"]
        user_id: UUID = current_user["user_id"]

        total = await self.repo.count_tasks(
            school_id, assigned_to=user_id, status=status,
        )
        tasks = await self.repo.list_tasks(
            school_id, assigned_to=user_id, status=status,
            limit=limit, offset=offset,
        )
        items = [StaffTaskSummary.model_validate(t) for t in tasks]
        return TaskListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def list_assigned_tasks(
        self,
        current_user: dict[str, Any],
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> TaskListResponse:
        """List tasks assigned BY the current user."""
        school_id: int = current_user["school_id"]
        user_id: UUID = current_user["user_id"]

        total = await self.repo.count_tasks(school_id, assigned_to=None, status=status)
        tasks = await self.repo.list_tasks(
            school_id, assigned_by=user_id, status=status,
            limit=limit, offset=offset,
        )
        items = [StaffTaskSummary.model_validate(t) for t in tasks]
        return TaskListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def list_all_tasks(
        self,
        current_user: dict[str, Any],
        assigned_to: UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> TaskListResponse:
        """List all tasks for the school. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        total = await self.repo.count_tasks(
            school_id, assigned_to=assigned_to, status=status,
        )
        tasks = await self.repo.list_tasks(
            school_id, assigned_to=assigned_to, status=status,
            limit=limit, offset=offset,
        )
        items = [StaffTaskSummary.model_validate(t) for t in tasks]
        return TaskListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def get_task(
        self,
        task_id: int,
        current_user: dict[str, Any],
    ) -> StaffTaskResponse:
        """Get a task. Non-admin can only see tasks assigned to/by them."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        task = await self.repo.get_task(school_id, task_id)
        if task is None:
            raise ResourceNotFoundError(
                resource_type="StaffTask",
                resource_id=str(task_id),
            )

        is_admin = role in ("admin", "super_admin")
        is_involved = (
            task.assigned_to == current_user["user_id"]
            or task.assigned_by == current_user["user_id"]
        )
        if not is_admin and not is_involved:
            raise InsufficientPermissionsError(
                    required_role="admin",
                    user_role=role,
                )

        return StaffTaskResponse.model_validate(task)

    # ==================================================================
    # Tasks — Write
    # ==================================================================

    async def create_task(
        self,
        data: StaffTaskCreate,
        current_user: dict[str, Any],
    ) -> StaffTaskResponse:
        """Create a task. ``assigned_by`` = current_user."""
        school_id: int = current_user["school_id"]

        task = await self.repo.create_task(
            school_id=school_id,
            title=data.title,
            description=data.description,
            assigned_to=data.assigned_to,
            assigned_by=current_user["user_id"],
            priority=data.priority,
            due_date=data.due_date,
            attachment_urls=data.attachment_urls,
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::create_task school_id=%d user_id=%s task_id=%d",
            school_id, str(current_user["user_id"]), task.id,
        )
        return StaffTaskResponse.model_validate(task)

    async def update_task_status(
        self,
        task_id: int,
        data: TaskStatusUpdateRequest,
        current_user: dict[str, Any],
    ) -> StaffTaskResponse:
        """Update task status with state-machine enforcement.

        Allowed transitions:
        - assigned   → in_progress | cancelled
        - in_progress → completed   | cancelled

        Only the assigned user or an admin may change status.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        task = await self.repo.get_task(school_id, task_id)
        if task is None:
            raise ResourceNotFoundError(
                resource_type="StaffTask",
                resource_id=str(task_id),
            )

        # Permission: only assignee or admin
        if task.assigned_to != current_user["user_id"] and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        # State-machine enforcement
        allowed = _TASK_TRANSITIONS.get(task.status)
        if allowed is None or data.status not in allowed:
            raise InvalidDataError(
                message=(
                    f"Invalid status transition: '{task.status}' → '{data.status}'. "
                    f"Allowed transitions from '{task.status}': "
                    f"{sorted(allowed) if allowed else 'none (terminal state)'}"
                ),
            )

        completed_at = (
            dt.datetime.now(tz=dt.timezone.utc) if data.status == "completed" else None
        )

        result = await self.repo.update_task_status(
            school_id, task_id, data.status, completed_at=completed_at,
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::update_task_status school_id=%d user_id=%s "
            "task_id=%d %s→%s",
            school_id, str(current_user["user_id"]), task_id, task.status, data.status,
        )
        return StaffTaskResponse.model_validate(result)

    async def update_task(
        self,
        task_id: int,
        data: StaffTaskUpdate,
        current_user: dict[str, Any],
    ) -> StaffTaskResponse:
        """Update task metadata. Only the creator (assigned_by) or admin may update."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        task = await self.repo.get_task(school_id, task_id)
        if task is None:
            raise ResourceNotFoundError(
                resource_type="StaffTask",
                resource_id=str(task_id),
            )

        if task.assigned_by != current_user["user_id"] and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        if not updates:
            return StaffTaskResponse.model_validate(task)

        result = await self.repo.update_task(school_id, task_id, updates)
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::update_task school_id=%d user_id=%s task_id=%d",
            school_id, str(current_user["user_id"]), task_id,
        )
        return StaffTaskResponse.model_validate(result)

    # ==================================================================
    # Inventory Assignments
    # ==================================================================

    async def assign_inventory(
        self,
        data: InventoryAssignRequest,
        current_user: dict[str, Any],
    ) -> StaffInventoryAssignmentResponse:
        """Assign an inventory item to a staff member. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        assignment = await self.repo.create_inventory_assignment(
            school_id=school_id,
            user_id=data.user_id,
            inventory_item_id=data.inventory_item_id,
            inventory_serial_number=data.inventory_serial_number,
            assigned_date=data.assigned_date,
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::assign_inventory school_id=%d user_id=%s assignment_id=%d",
            school_id, str(current_user["user_id"]), assignment.id,
        )
        return StaffInventoryAssignmentResponse.model_validate(assignment)

    async def return_inventory(
        self,
        assignment_id: int,
        data: InventoryReturnRequest,
        current_user: dict[str, Any],
    ) -> StaffInventoryAssignmentResponse:
        """Mark an inventory assignment as returned. Admin only.

        The assignment must be in ``assigned`` status.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin",
                user_role=role,
            )

        # Fetch existing assignment to validate status
        result = await self.repo.update_inventory_assignment(
            school_id, assignment_id, {},
        )
        if result is None:
            raise ResourceNotFoundError(
                resource_type="StaffInventoryAssignment",
                resource_id=str(assignment_id),
            )

        if result.status != "assigned":
            raise InvalidDataError(
                message=(
                    f"Inventory assignment is not in 'assigned' status. "
                    f"Current status: '{result.status}'"
                ),
            )

        return_date = data.return_date or dt.datetime.now(tz=dt.timezone.utc).date()
        updated = await self.repo.update_inventory_assignment(
            school_id, assignment_id,
            {"status": "returned", "return_date": return_date},
        )
        await self.session.commit()

        logger.info(
            "HR::CollaborationService::return_inventory school_id=%d user_id=%s assignment_id=%d",
            school_id, str(current_user["user_id"]), assignment_id,
        )
        return StaffInventoryAssignmentResponse.model_validate(updated)

    async def list_inventory_assignments(
        self,
        current_user: dict[str, Any],
        user_id: UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffInventoryAssignmentResponse]:
        """List inventory assignments.

        Non-admin users can only see their own assignments.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        # Non-admin can only see own assignments
        if role not in ("admin", "super_admin"):
            user_id = current_user["user_id"]

        assignments = await self.repo.list_inventory_assignments(
            school_id, user_id=user_id, status=status,
            limit=limit, offset=offset,
        )
        return [
            StaffInventoryAssignmentResponse.model_validate(a)
            for a in assignments
        ]
