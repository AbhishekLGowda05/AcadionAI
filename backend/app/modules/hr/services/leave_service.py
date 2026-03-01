"""
Leave & Development Service — Business Logic for Leaves, PD, and Feedback

Handles:
- Leave application with overlap detection
- Leave approval / rejection / cancellation workflow
- Professional development activity CRUD
- Feedback cycle management (admin-only)
- 360-degree feedback submission with cycle validation

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    DuplicateResourceError,
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.hr.repositories import LeaveAndDevelopmentRepository
from app.modules.hr.schemas import (
    FeedbackCycleCreate,
    FeedbackCycleResponse,
    FeedbackCycleUpdate,
    FeedbackSubmitRequest,
    LeaveApplyRequest,
    LeaveDecisionRequest,
    LeaveListResponse,
    ProfessionalDevelopmentCreate,
    ProfessionalDevelopmentResponse,
    ProfessionalDevelopmentUpdate,
    StaffFeedbackResponse,
    StaffLeaveResponse,
    StaffLeaveSummary,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class LeaveAndDevelopmentService:
    """
    Service layer for StaffLeave, StaffProfessionalDevelopment,
    StaffFeedbackCycle, and StaffFeedback entities.
    """

    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = LeaveAndDevelopmentRepository(session)

    # ==================================================================
    # Leaves
    # ==================================================================

    async def apply_for_leave(
        self,
        data: LeaveApplyRequest,
        current_user: dict[str, Any],
    ) -> StaffLeaveResponse:
        """Staff member applies for leave. Checks for overlapping requests."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Check for overlapping leave
        existing = await self.repo.list_leaves(
            school_id, user_id=user_id, limit=500,
        )
        for leave in existing:
            if leave.status not in ("pending", "approved"):
                continue
            # Overlap: existing.start <= data.end AND existing.end >= data.start
            if leave.start_date <= data.end_date and leave.end_date >= data.start_date:
                raise InvalidDataError(
                    message="You already have a leave request covering this date range",
                )

        leave = await self.repo.create_leave(
            school_id=school_id,
            user_id=user_id,
            leave_type=data.leave_type,
            start_date=data.start_date,
            end_date=data.end_date,
            reason=data.reason,
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::apply_for_leave school_id=%d user_id=%s",
            school_id, str(user_id),
        )
        return StaffLeaveResponse.model_validate(leave)

    async def get_leave(
        self,
        leave_id: int,
        current_user: dict[str, Any],
    ) -> StaffLeaveResponse:
        """Get a leave record. Non-admin users can only view their own."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        caller_id = UUID(current_user["user_id"])

        leave = await self.repo.get_leave(school_id, leave_id)
        if leave is None:
            raise ResourceNotFoundError(
                resource_type="StaffLeave",
                resource_id=str(leave_id),
            )

        if leave.user_id != caller_id and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        return StaffLeaveResponse.model_validate(leave)

    async def list_my_leaves(
        self,
        current_user: dict[str, Any],
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> LeaveListResponse:
        """List the current user's own leaves."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        total = await self.repo.count_leaves(
            school_id, user_id=user_id, status=status,
        )
        leaves = await self.repo.list_leaves(
            school_id, user_id=user_id, status=status,
            limit=limit, offset=offset,
        )
        items = [StaffLeaveSummary.model_validate(lv) for lv in leaves]
        return LeaveListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def list_all_leaves(
        self,
        current_user: dict[str, Any],
        user_id: UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> LeaveListResponse:
        """Admin-only. List all leaves for the school with optional filters."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        total = await self.repo.count_leaves(
            school_id, user_id=user_id, status=status,
        )
        leaves = await self.repo.list_leaves(
            school_id, user_id=user_id, status=status,
            limit=limit, offset=offset,
        )
        items = [StaffLeaveSummary.model_validate(lv) for lv in leaves]
        return LeaveListResponse(
            total=total, limit=limit, offset=offset, items=items,
        )

    async def approve_leave(
        self,
        leave_id: int,
        data: LeaveDecisionRequest,
        current_user: dict[str, Any],
    ) -> StaffLeaveResponse:
        """Approve a pending leave request. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        leave = await self.repo.get_leave(school_id, leave_id)
        if leave is None:
            raise ResourceNotFoundError(
                resource_type="StaffLeave",
                resource_id=str(leave_id),
            )

        if leave.status != "pending":
            raise InvalidDataError(
                message=f"Leave request is not in pending status. Current status: {leave.status}",
            )

        result = await self.repo.update_leave_status(
            school_id=school_id,
            leave_id=leave_id,
            status="approved",
            approved_by=UUID(current_user["user_id"]),
            approved_at=dt.datetime.now(tz=dt.timezone.utc),
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::approve_leave school_id=%d user_id=%s leave_id=%d",
            school_id, str(current_user["user_id"]), leave_id,
        )
        return StaffLeaveResponse.model_validate(result)

    async def reject_leave(
        self,
        leave_id: int,
        data: LeaveDecisionRequest,
        current_user: dict[str, Any],
    ) -> StaffLeaveResponse:
        """Reject a pending leave request. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        leave = await self.repo.get_leave(school_id, leave_id)
        if leave is None:
            raise ResourceNotFoundError(
                resource_type="StaffLeave",
                resource_id=str(leave_id),
            )

        if leave.status != "pending":
            raise InvalidDataError(
                message=f"Leave request is not in pending status. Current status: {leave.status}",
            )

        result = await self.repo.update_leave_status(
            school_id=school_id,
            leave_id=leave_id,
            status="rejected",
            approved_by=UUID(current_user["user_id"]),
            approved_at=dt.datetime.now(tz=dt.timezone.utc),
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::reject_leave school_id=%d user_id=%s leave_id=%d",
            school_id, str(current_user["user_id"]), leave_id,
        )
        return StaffLeaveResponse.model_validate(result)

    async def cancel_leave(
        self,
        leave_id: int,
        current_user: dict[str, Any],
    ) -> StaffLeaveResponse:
        """Staff member cancels their own pending leave."""
        school_id: int = current_user["school_id"]
        caller_id = UUID(current_user["user_id"])

        leave = await self.repo.get_leave(school_id, leave_id)
        if leave is None:
            raise ResourceNotFoundError(
                resource_type="StaffLeave",
                resource_id=str(leave_id),
            )

        if leave.user_id != caller_id:
            raise InsufficientPermissionsError(
                required_role="owner",
                user_role=current_user["role"],
            )

        if leave.status != "pending":
            raise InvalidDataError(
                message="Only pending leave requests can be cancelled",
            )

        result = await self.repo.update_leave_status(
            school_id=school_id,
            leave_id=leave_id,
            status="cancelled",
            approved_by=caller_id,
            approved_at=dt.datetime.now(tz=dt.timezone.utc),
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::cancel_leave school_id=%d user_id=%s leave_id=%d",
            school_id, str(caller_id), leave_id,
        )
        return StaffLeaveResponse.model_validate(result)

    # ==================================================================
    # Professional Development
    # ==================================================================

    async def log_development_activity(
        self,
        data: ProfessionalDevelopmentCreate,
        current_user: dict[str, Any],
    ) -> ProfessionalDevelopmentResponse:
        """Log a professional development activity for the current user."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        activity = await self.repo.create_development(
            school_id=school_id,
            user_id=user_id,
            **data.model_dump(exclude_unset=True),
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::log_development_activity school_id=%d user_id=%s",
            school_id, str(user_id),
        )
        return ProfessionalDevelopmentResponse.model_validate(activity)

    async def list_development_activities(
        self,
        current_user: dict[str, Any],
        user_id: UUID | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ProfessionalDevelopmentResponse]:
        """Non-admin users can only see their own. Admin can see any user's."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        caller_id = UUID(current_user["user_id"])

        if user_id is not None and user_id != caller_id and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        target_user = user_id if user_id is not None else caller_id
        activities = await self.repo.list_development(
            school_id, user_id=target_user, limit=limit, offset=offset,
        )
        return [ProfessionalDevelopmentResponse.model_validate(a) for a in activities]

    async def update_development_activity(
        self,
        activity_id: int,
        data: ProfessionalDevelopmentUpdate,
        current_user: dict[str, Any],
    ) -> ProfessionalDevelopmentResponse:
        """Update a professional development activity.

        User can only update their own. Admin can update any.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        caller_id = UUID(current_user["user_id"])

        # Fetch to check ownership
        activities = await self.repo.list_development(
            school_id, user_id=None, limit=500,
        )
        target = None
        for a in activities:
            if a.id == activity_id:
                target = a
                break

        if target is None:
            raise ResourceNotFoundError(
                resource_type="ProfessionalDevelopment",
                resource_id=str(activity_id),
            )

        if target.user_id != caller_id and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        result = await self.repo.update_development(school_id, activity_id, updates)
        if result is None:
            raise ResourceNotFoundError(
                resource_type="ProfessionalDevelopment",
                resource_id=str(activity_id),
            )

        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::update_development_activity school_id=%d user_id=%s dev_id=%d",
            school_id, str(caller_id), activity_id,
        )
        return ProfessionalDevelopmentResponse.model_validate(result)

    # ==================================================================
    # Feedback Cycles
    # ==================================================================

    async def create_feedback_cycle(
        self,
        data: FeedbackCycleCreate,
        current_user: dict[str, Any],
    ) -> FeedbackCycleResponse:
        """Create a feedback cycle. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        cycle = await self.repo.create_feedback_cycle(
            school_id=school_id,
            cycle_name=data.cycle_name,
            start_date=data.start_date,
            end_date=data.end_date,
            is_active=data.is_active,
        )
        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::create_feedback_cycle school_id=%d user_id=%s",
            school_id, str(current_user["user_id"]),
        )
        return FeedbackCycleResponse.model_validate(cycle)

    async def list_feedback_cycles(
        self,
        current_user: dict[str, Any],
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[FeedbackCycleResponse]:
        """List all feedback cycles for the school."""
        school_id: int = current_user["school_id"]
        cycles = await self.repo.list_feedback_cycles(
            school_id, limit=limit, offset=offset,
        )
        return [FeedbackCycleResponse.model_validate(c) for c in cycles]

    async def get_active_feedback_cycle(
        self,
        current_user: dict[str, Any],
    ) -> FeedbackCycleResponse:
        """Returns the active cycle or raises ResourceNotFoundError."""
        school_id: int = current_user["school_id"]
        cycle = await self.repo.get_active_cycle(school_id)
        if cycle is None:
            raise ResourceNotFoundError(
                resource_type="FeedbackCycle",
                resource_id="active",
            )
        return FeedbackCycleResponse.model_validate(cycle)

    async def update_feedback_cycle(
        self,
        cycle_id: int,
        data: FeedbackCycleUpdate,
        current_user: dict[str, Any],
    ) -> FeedbackCycleResponse:
        """Update a feedback cycle. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        result = await self.repo.update_feedback_cycle(
            school_id, cycle_id, updates,
        )
        if result is None:
            raise ResourceNotFoundError(
                resource_type="FeedbackCycle",
                resource_id=str(cycle_id),
            )

        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::update_feedback_cycle school_id=%d user_id=%s cycle_id=%d",
            school_id, str(current_user["user_id"]), cycle_id,
        )
        return FeedbackCycleResponse.model_validate(result)

    # ==================================================================
    # Feedback Submission
    # ==================================================================

    async def submit_feedback(
        self,
        data: FeedbackSubmitRequest,
        current_user: dict[str, Any],
    ) -> StaffFeedbackResponse:
        """Submit 360-degree feedback.

        Validates cycle is active and enforces self-feedback constraint.
        reviewer_id is ALWAYS current_user.user_id — never from request.
        """
        school_id: int = current_user["school_id"]
        reviewer_id = UUID(current_user["user_id"])

        # Verify cycle exists and belongs to school
        cycle = await self.repo.get_feedback_cycle(school_id, data.cycle_id)
        if cycle is None:
            raise ResourceNotFoundError(
                resource_type="FeedbackCycle",
                resource_id=str(data.cycle_id),
            )

        if not cycle.is_active:
            raise InvalidDataError(
                message="Feedback cycle is not active",
            )

        # Self-feedback constraint
        if data.feedback_type == "self" and data.reviewee_id != reviewer_id:
            raise InvalidDataError(
                message="Self-feedback must be submitted for yourself",
            )

        try:
            feedback = await self.repo.submit_feedback(
                school_id=school_id,
                cycle_id=data.cycle_id,
                reviewee_id=data.reviewee_id,
                reviewer_id=reviewer_id,
                feedback_type=data.feedback_type,
                ratings=data.ratings,
                qualitative_feedback=data.qualitative_feedback,
            )
        except DuplicateResourceError:
            raise DuplicateResourceError(
                resource_type="StaffFeedback",
                conflicting_field="reviewer_id",
                details={"message": "You have already submitted feedback for this reviewee in this cycle"},
            ) from None

        await self.session.commit()

        logger.info(
            "HR::LeaveAndDevelopmentService::submit_feedback school_id=%d reviewer=%s reviewee=%s cycle=%d",
            school_id, str(reviewer_id), str(data.reviewee_id), data.cycle_id,
        )
        return StaffFeedbackResponse.model_validate(feedback)

    async def get_my_feedback_received(
        self,
        cycle_id: int,
        current_user: dict[str, Any],
    ) -> list[StaffFeedbackResponse]:
        """Get all feedback received by the current user in a cycle."""
        school_id: int = current_user["school_id"]
        reviewee_id = UUID(current_user["user_id"])
        feedbacks = await self.repo.get_feedback_for_reviewee(
            school_id, cycle_id, reviewee_id,
        )
        return [StaffFeedbackResponse.model_validate(f) for f in feedbacks]

    async def get_feedback_given(
        self,
        cycle_id: int,
        current_user: dict[str, Any],
    ) -> list[StaffFeedbackResponse]:
        """Get all feedback the current user has given in a cycle."""
        school_id: int = current_user["school_id"]
        reviewer_id = UUID(current_user["user_id"])
        feedbacks = await self.repo.get_feedback_by_reviewer(
            school_id, cycle_id, reviewer_id,
        )
        return [StaffFeedbackResponse.model_validate(f) for f in feedbacks]
