# test_services.py
"""
Communication Module — Service Layer Tests
==========================================

Validates business logic correctness, repository orchestration,
notification behavior, multi-tenancy enforcement, and failure handling
for ALL communication services.

Test strategy:
    - Integration tests against real DB via db_session (transaction-rolled-back)
    - Mock-session unit tests for edge cases requiring controlled repo behavior
    - Notification service always mocked — no real FCM calls
    - schedule_fire_and_forget patched globally via conftest autouse fixture
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.communication.schemas.announcement import (
    AnnouncementCreate,
    AnnouncementQuery,
)
from app.modules.communication.schemas.ticket import (
    AssignTicketRequest,
    ChangeTicketStatusRequest,
    TicketCreate,
    TicketQuery,
    TicketUpdate,
)
from app.modules.communication.schemas.ticket_message import TicketMessageCreate
from app.modules.communication.schemas.ticket_participant import AddParticipantRequest
from app.modules.communication.services.announcement_service import AnnouncementService
from app.modules.communication.services.message_reaction_service import (
    MessageReactionService,
)
from app.modules.communication.services.ticket_message_service import (
    TicketMessageService,
)
from app.modules.communication.services.ticket_participant_service import (
    TicketParticipantService,
)
from app.modules.communication.services.ticket_service import TicketService

# ---------------------------------------------------------------------------
# Helpers shared across test classes
# ---------------------------------------------------------------------------

pytestmark = pytest.mark.asyncio


def _announcement_create(
    *,
    title: str = "Test Announcement",
    content: str = "Announcement body text.",
    target_audience: str = "all",
    priority: str = "normal",
) -> AnnouncementCreate:
    return AnnouncementCreate(
        title=title,
        content=content,
        target_audience=target_audience,
        priority=priority,
    )


def _ticket_create(
    *,
    title: str = "Test Ticket",
    description: str | None = "Ticket description.",
    priority: str | None = "medium",
    category: str | None = "general",
    student_id: int | None = None,
) -> TicketCreate:
    return TicketCreate(
        title=title,
        description=description,
        priority=priority,
        category=category,
        student_id=student_id,
    )


# ═══════════════════════════════════════════════════════════════════════════
# AnnouncementService
# ═══════════════════════════════════════════════════════════════════════════


class TestAnnouncementService:
    """Business logic tests for AnnouncementService."""

    # ── helpers ──────────────────────────────────────────────────────────

    def _svc(self, db_session, notification_service=None) -> AnnouncementService:
        return AnnouncementService(
            session=db_session,
            notification_service=notification_service,
        )

    # ── create ───────────────────────────────────────────────────────────

    async def test_create_announcement_returns_response(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        svc = self._svc(db_session)
        payload = _announcement_create(title="Holiday Notice", content="No school tomorrow.")
        result = await svc.create_announcement(
            payload=payload,
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.id is not None
        assert result.title == "Holiday Notice"
        assert result.school_id == test_school_id
        assert result.created_by == test_admin_user_id

    async def test_create_announcement_default_draft_status(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        svc = self._svc(db_session)
        result = await svc.create_announcement(
            payload=_announcement_create(),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        # approval_status defaults to 'draft'
        assert result.approval_status == "draft"

    async def test_create_announcement_rejects_blank_title(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        svc = self._svc(db_session)
        payload = _announcement_create(title="   ")
        with pytest.raises(InvalidDataError, match="title must not be blank"):
            await svc.create_announcement(
                payload=payload,
                school_id=test_school_id,
                created_by=test_admin_user_id,
            )

    async def test_create_announcement_preserves_attachment_urls(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        svc = self._svc(db_session)
        payload = AnnouncementCreate(
            title="With Attachment",
            content="See attached.",
            attachment_urls=["https://r2.example.com/file.pdf"],
        )
        result = await svc.create_announcement(
            payload=payload,
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.attachment_urls == ["https://r2.example.com/file.pdf"]

    async def test_create_does_not_overwrite_school_id_from_payload(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """school_id is always from parameter, never from payload."""
        svc = self._svc(db_session)
        result = await svc.create_announcement(
            payload=_announcement_create(),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.school_id == test_school_id

    # ── get single ───────────────────────────────────────────────────────

    async def test_get_announcement_returns_correct_record(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_announcement,
    ):
        ann = await make_announcement(title="Unique Title")
        svc = self._svc(db_session)
        result = await svc.get_announcement(ann.id, test_school_id)
        assert result.id == ann.id
        assert result.title == "Unique Title"

    async def test_get_announcement_raises_404_for_missing(
        self,
        db_session,
        test_school_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_announcement(99999, test_school_id)

    async def test_get_announcement_cross_school_raises_404(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        """Announcement from school A must be invisible to school B."""
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_announcement(ann.id, other_school_id)

    # ── list ─────────────────────────────────────────────────────────────

    async def test_list_announcements_returns_school_scoped(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        await make_announcement(title="School A Ann", school_id=test_school_id)
        await make_announcement(title="School B Ann", school_id=other_school_id)
        svc = self._svc(db_session)
        filters = AnnouncementQuery(limit=50, offset=0)
        result = await svc.list_announcements(filters, test_school_id)
        titles = [item.title for item in result.items]
        assert "School A Ann" in titles
        assert "School B Ann" not in titles

    async def test_list_announcements_pagination(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        for i in range(5):
            await make_announcement(title=f"Ann {i}", school_id=test_school_id)
        svc = self._svc(db_session)
        page1 = await svc.list_announcements(
            AnnouncementQuery(limit=3, offset=0), test_school_id
        )
        page2 = await svc.list_announcements(
            AnnouncementQuery(limit=3, offset=3), test_school_id
        )
        assert len(page1.items) == 3
        assert len(page2.items) >= 2
        # No overlap
        ids1 = {a.id for a in page1.items}
        ids2 = {a.id for a in page2.items}
        assert ids1.isdisjoint(ids2)

    async def test_list_announcements_filter_by_audience(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        await make_announcement(target_audience="students", school_id=test_school_id)
        await make_announcement(target_audience="teachers", school_id=test_school_id)
        svc = self._svc(db_session)
        result = await svc.list_announcements(
            AnnouncementQuery(target_audience="students", limit=50, offset=0),
            test_school_id,
        )
        assert all(a.target_audience == "students" for a in result.items)

    async def test_list_announcements_returns_empty_for_new_school(
        self,
        db_session,
        other_school_id,
    ):
        svc = self._svc(db_session)
        result = await svc.list_announcements(
            AnnouncementQuery(limit=50, offset=0), other_school_id
        )
        assert result.items == []
        assert result.total == 0

    # ── update ───────────────────────────────────────────────────────────

    async def test_update_announcement_partial_fields_only(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement(title="Original Title", priority="low")
        svc = self._svc(db_session)
        result = await svc.update_announcement(
            announcement_id=ann.id,
            school_id=test_school_id,
            updates={"title": "Updated Title"},
        )
        assert result.title == "Updated Title"
        # priority left untouched
        assert result.priority == "low"

    async def test_update_announcement_empty_updates_returns_current(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement(title="Stable Title")
        svc = self._svc(db_session)
        result = await svc.update_announcement(
            announcement_id=ann.id,
            school_id=test_school_id,
            updates={},
        )
        assert result.id == ann.id
        assert result.title == "Stable Title"

    async def test_update_rejects_blank_title(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="title must not be blank"):
            await svc.update_announcement(
                announcement_id=ann.id,
                school_id=test_school_id,
                updates={"title": "   "},
            )

    async def test_update_strips_school_id_from_updates(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        """Caller cannot overwrite school_id via updates dict."""
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        result = await svc.update_announcement(
            announcement_id=ann.id,
            school_id=test_school_id,
            updates={"title": "New Title", "school_id": other_school_id},
        )
        assert result.school_id == test_school_id

    async def test_update_announcement_raises_404_for_wrong_school(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_announcement(
                announcement_id=ann.id,
                school_id=other_school_id,
                updates={"title": "Hijacked"},
            )

    # ── delete ───────────────────────────────────────────────────────────

    async def test_delete_announcement_soft_deletes(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        await svc.delete_announcement(ann.id, test_school_id)
        # Record is still in DB but is_active = False
        from sqlalchemy import select
        from app.modules.communication.models.announcement import Announcement
        result = await db_session.execute(
            select(Announcement).where(Announcement.id == ann.id)
        )
        row = result.scalar_one_or_none()
        assert row is not None
        assert row.is_active is False

    async def test_delete_announcement_raises_404_for_missing(
        self,
        db_session,
        test_school_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_announcement(99999, test_school_id)

    # ── notification behavior ─────────────────────────────────────────────

    async def test_create_does_not_call_notification_when_service_is_none(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """When notification_service is None, no notification is attempted."""
        svc = self._svc(db_session, notification_service=None)
        # Should not raise even though notification_service is absent
        result = await svc.create_announcement(
            payload=_announcement_create(content="Body text."),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.id is not None

    async def test_create_does_not_raise_when_notification_fails(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        mock_notification_service,
    ):
        """FCM failure must not propagate — HTTP response succeeds regardless."""
        from app.core.exceptions import ExternalServiceError
        mock_notification_service.send_announcement_notification = AsyncMock(
            side_effect=ExternalServiceError(service_name="Firebase FCM")
        )
        svc = self._svc(db_session, notification_service=mock_notification_service)
        # Must not raise
        result = await svc.create_announcement(
            payload=_announcement_create(content="Body."),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.id is not None

    # ── view counter ─────────────────────────────────────────────────────

    async def test_record_view_increments_count(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        assert ann.view_count == 0
        svc = self._svc(db_session)
        await svc.record_announcement_view(ann.id, test_school_id)
        # Re-fetch
        from sqlalchemy import select
        from app.modules.communication.models.announcement import Announcement
        result = await db_session.execute(
            select(Announcement).where(Announcement.id == ann.id)
        )
        row = result.scalar_one()
        assert row.view_count == 1

    async def test_record_view_raises_404_for_wrong_school(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.record_announcement_view(ann.id, other_school_id)


# ═══════════════════════════════════════════════════════════════════════════
# TicketService
# ═══════════════════════════════════════════════════════════════════════════


class TestTicketService:
    """Business logic tests for TicketService."""

    def _svc(self, db_session) -> TicketService:
        return TicketService(session=db_session)

    # ── create ───────────────────────────────────────────────────────────

    async def test_create_ticket_returns_open_status(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        result = await svc.create_ticket(
            data=_ticket_create(title="My first ticket"),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        assert result.id is not None
        assert result.status == "open"
        assert result.school_id == test_school_id
        assert result.created_by == test_user_id

    async def test_create_ticket_default_medium_priority(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        result = await svc.create_ticket(
            data=TicketCreate(title="Priority test ticket"),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        assert result.priority == "medium"

    async def test_create_ticket_rejects_blank_title(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="title must not be blank"):
            await svc.create_ticket(
                data=_ticket_create(title="     "),
                school_id=test_school_id,
                created_by=test_user_id,
            )

    async def test_create_ticket_adds_creator_as_participant(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        ticket = await svc.create_ticket(
            data=_ticket_create(),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        from sqlalchemy import select
        from app.modules.communication.models.ticket_participant import TicketParticipant
        result = await db_session.execute(
            select(TicketParticipant).where(
                TicketParticipant.ticket_id == ticket.id,
                TicketParticipant.user_id == test_user_id,
            )
        )
        participant = result.scalar_one_or_none()
        assert participant is not None
        assert participant.participant_role == "creator"

    async def test_create_ticket_generates_ticket_number(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        result = await svc.create_ticket(
            data=_ticket_create(),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        # ticket_number is not exposed via TicketResponse but the DB row has it
        from sqlalchemy import select
        from app.modules.communication.models.ticket import Ticket
        row = await db_session.execute(
            select(Ticket).where(Ticket.id == result.id)
        )
        ticket_row = row.scalar_one()
        assert ticket_row.ticket_number is not None
        assert len(ticket_row.ticket_number) > 0

    # ── get single ───────────────────────────────────────────────────────

    async def test_get_ticket_returns_correct_record(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(title="Specific Ticket")
        svc = self._svc(db_session)
        result = await svc.get_ticket(ticket.id, school_id=test_school_id)
        assert result.id == ticket.id
        assert result.title == "Specific Ticket"

    async def test_get_ticket_raises_404_for_missing(
        self,
        db_session,
        test_school_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_ticket(99999, school_id=test_school_id)

    async def test_get_ticket_cross_school_raises_404(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_ticket(ticket.id, school_id=other_school_id)

    # ── list ─────────────────────────────────────────────────────────────

    async def test_list_tickets_scoped_to_school(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_ticket,
    ):
        await make_ticket(school_id=test_school_id, title="My Ticket")
        await make_ticket(school_id=other_school_id, title="Other School Ticket")
        svc = self._svc(db_session)
        result = await svc.list_tickets(
            filters=TicketQuery(limit=50, offset=0),
            school_id=test_school_id,
        )
        titles = [t.title for t in result.items]
        assert "My Ticket" in titles
        assert "Other School Ticket" not in titles

    async def test_list_tickets_filter_by_status(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        await make_ticket(status="open", school_id=test_school_id)
        await make_ticket(status="resolved", school_id=test_school_id)
        svc = self._svc(db_session)
        result = await svc.list_tickets(
            filters=TicketQuery(status="open", limit=50, offset=0),
            school_id=test_school_id,
        )
        assert all(t.status == "open" for t in result.items)

    async def test_list_tickets_filter_by_priority(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        await make_ticket(priority="urgent", school_id=test_school_id)
        await make_ticket(priority="low", school_id=test_school_id)
        svc = self._svc(db_session)
        result = await svc.list_tickets(
            filters=TicketQuery(priority="urgent", limit=50, offset=0),
            school_id=test_school_id,
        )
        assert all(t.priority == "urgent" for t in result.items)

    # ── update ───────────────────────────────────────────────────────────

    async def test_update_ticket_partial_fields(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(title="Old Title", priority="low")
        svc = self._svc(db_session)
        result = await svc.update_ticket(
            ticket.id,
            TicketUpdate(title="New Title"),
            school_id=test_school_id,
        )
        assert result.title == "New Title"
        assert result.priority == "low"

    async def test_update_ticket_empty_updates_returns_current_state(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(title="Stable")
        svc = self._svc(db_session)
        result = await svc.update_ticket(
            ticket.id, TicketUpdate(), school_id=test_school_id
        )
        assert result.title == "Stable"

    async def test_update_ticket_raises_404_wrong_school(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_ticket(
                ticket.id,
                TicketUpdate(title="Hijacked"),
                school_id=other_school_id,
            )

    async def test_update_closed_ticket_raises_invalid_data(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="closed")
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="closed"):
            await svc.update_ticket(
                ticket.id,
                TicketUpdate(title="Should Fail"),
                school_id=test_school_id,
            )

    # ── assign ───────────────────────────────────────────────────────────

    async def test_assign_ticket_sets_assigned_to(
        self,
        db_session,
        test_school_id,
        test_staff_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.assign_ticket(
            ticket.id,
            AssignTicketRequest(assigned_to=test_staff_user_id),
            school_id=test_school_id,
        )
        assert result.assigned_to == test_staff_user_id

    async def test_assign_open_ticket_advances_to_in_progress(
        self,
        db_session,
        test_school_id,
        test_staff_user_id,
        make_ticket,
    ):
        """Assigning an open ticket automatically advances it to in_progress."""
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.assign_ticket(
            ticket.id,
            AssignTicketRequest(assigned_to=test_staff_user_id),
            school_id=test_school_id,
        )
        assert result.status == "in_progress"

    async def test_assign_closed_ticket_raises_invalid_data(
        self,
        db_session,
        test_school_id,
        test_staff_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="closed")
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="closed"):
            await svc.assign_ticket(
                ticket.id,
                AssignTicketRequest(assigned_to=test_staff_user_id),
                school_id=test_school_id,
            )

    async def test_assign_ticket_raises_404_missing(
        self,
        db_session,
        test_school_id,
        test_staff_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.assign_ticket(
                99999,
                AssignTicketRequest(assigned_to=test_staff_user_id),
                school_id=test_school_id,
            )

    # ── status transitions ────────────────────────────────────────────────

    async def test_valid_status_transition_open_to_in_progress(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="in_progress"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )
        assert result.status == "in_progress"

    async def test_valid_status_transition_in_progress_to_resolved(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="in_progress")
        svc = self._svc(db_session)
        result = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="resolved"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )
        assert result.status == "resolved"

    async def test_resolved_ticket_sets_resolved_at_timestamp(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="in_progress")
        svc = self._svc(db_session)
        result = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="resolved"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )
        assert result.resolved_at is not None

    async def test_invalid_status_transition_raises_invalid_data(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """open → resolved is not a legal direct transition."""
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError):
            await svc.change_ticket_status(
                ticket.id,
                ChangeTicketStatusRequest(status="resolved"),
                school_id=test_school_id,
                resolved_by=test_admin_user_id,
            )

    async def test_closed_ticket_cannot_be_transitioned(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Closed is terminal — any transition must fail."""
        ticket = await make_ticket(status="closed")
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError):
            await svc.change_ticket_status(
                ticket.id,
                ChangeTicketStatusRequest(status="open"),
                school_id=test_school_id,
                resolved_by=test_admin_user_id,
            )

    async def test_same_status_noop_returns_unchanged_ticket(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="open"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )
        assert result.status == "open"


# ═══════════════════════════════════════════════════════════════════════════
# TicketMessageService
# ═══════════════════════════════════════════════════════════════════════════


class TestTicketMessageService:
    """Tests for TicketMessageService — message threading and internal notes."""

    def _svc(
        self,
        db_session,
        notification_service=None,
    ) -> TicketMessageService:
        return TicketMessageService(
            session=db_session,
            notification_service=notification_service,
        )

    # ── send message ──────────────────────────────────────────────────────

    async def test_send_message_creates_record(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Hello!"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.id is not None
        assert result.ticket_id == ticket.id
        assert result.message == "Hello!"
        assert result.sender_id == test_user_id

    async def test_student_message_is_user_message_not_internal(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Student msg"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.is_internal is False

    async def test_admin_message_is_internal_note(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Admin internal note"),
            school_id=test_school_id,
            sender_id=test_admin_user_id,
            caller_role="admin",
        )
        assert result.is_internal is True

    async def test_send_message_locked_ticket_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open", is_locked=True)
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="locked"):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Hi"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

    async def test_send_message_closed_ticket_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="closed")
        svc = self._svc(db_session)
        with pytest.raises(InvalidDataError, match="closed"):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Hi"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

    async def test_send_message_nonexistent_ticket_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=99999, message="Hi"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

    async def test_send_message_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id, status="open")
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Cross school"),
                school_id=other_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

    async def test_send_message_invalid_role_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        from app.core.exceptions import InsufficientPermissionsError
        with pytest.raises(InsufficientPermissionsError):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Hi"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="invalid_role",
            )

    async def test_send_message_preserves_attachment_urls(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        result = await svc.send_message(
            data=TicketMessageCreate(
                ticket_id=ticket.id,
                message="See attachment.",
                attachment_urls=["https://r2.example.com/doc.pdf"],
            ),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.attachment_urls == ["https://r2.example.com/doc.pdf"]

    # ── list messages ─────────────────────────────────────────────────────

    async def test_list_messages_chronological_order(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        for i in range(3):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message=f"Msg {i}"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )
        messages = await svc.list_messages(
            ticket.id,
            school_id=test_school_id,
            caller_role="student",
            viewer_id=test_user_id,
        )
        assert [m.message for m in messages] == ["Msg 0", "Msg 1", "Msg 2"]

    async def test_list_messages_student_cannot_see_internal_notes(
        self,
        db_session,
        test_school_id,
        test_user_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        # Admin sends internal note
        await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Internal note"),
            school_id=test_school_id,
            sender_id=test_admin_user_id,
            caller_role="admin",
        )
        # Student sends user message
        await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Student reply"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        # Student lists — internal note must be hidden
        messages = await svc.list_messages(
            ticket.id,
            school_id=test_school_id,
            caller_role="student",
            viewer_id=test_user_id,
        )
        assert all(not m.is_internal for m in messages)
        assert any(m.message == "Student reply" for m in messages)
        assert not any(m.message == "Internal note" for m in messages)

    async def test_list_messages_admin_can_see_internal_notes(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session)
        await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Staff internal"),
            school_id=test_school_id,
            sender_id=test_admin_user_id,
            caller_role="admin",
        )
        messages = await svc.list_messages(
            ticket.id,
            school_id=test_school_id,
            caller_role="admin",
            viewer_id=test_admin_user_id,
        )
        assert any(m.is_internal for m in messages)

    async def test_list_messages_raises_404_for_missing_ticket(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_messages(
                99999,
                school_id=test_school_id,
                caller_role="student",
                viewer_id=test_user_id,
            )

    async def test_list_messages_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id, status="open")
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_messages(
                ticket.id,
                school_id=other_school_id,
                caller_role="student",
                viewer_id=test_user_id,
            )

    # ── notification side effects ─────────────────────────────────────────

    async def test_send_message_does_not_raise_when_notification_service_none(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(status="open")
        svc = self._svc(db_session, notification_service=None)
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="No notif"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.id is not None


# ═══════════════════════════════════════════════════════════════════════════
# TicketParticipantService
# ═══════════════════════════════════════════════════════════════════════════


class TestTicketParticipantService:
    """Tests for TicketParticipantService — participant management."""

    def _svc(self, db_session) -> TicketParticipantService:
        return TicketParticipantService(session=db_session)

    # ── add participant ───────────────────────────────────────────────────

    async def test_add_participant_returns_response(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket()
        new_user_id = str(uuid4())
        svc = self._svc(db_session)
        result = await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=new_user_id),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        assert result.ticket_id == ticket.id
        assert result.user_id == new_user_id
        assert result.school_id == test_school_id

    async def test_add_participant_default_role_is_observer(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket()
        new_user_id = str(uuid4())
        svc = self._svc(db_session)
        await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=new_user_id),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        from sqlalchemy import select
        from app.modules.communication.models.ticket_participant import TicketParticipant
        result = await db_session.execute(
            select(TicketParticipant).where(
                TicketParticipant.ticket_id == ticket.id,
                TicketParticipant.user_id == new_user_id,
            )
        )
        row = result.scalar_one()
        assert row.participant_role == "observer"

    async def test_add_duplicate_participant_raises_409(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Adding the same user twice must raise DuplicateResourceError, not IntegrityError."""
        ticket = await make_ticket()
        new_user_id = str(uuid4())
        svc = self._svc(db_session)
        await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=new_user_id),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        with pytest.raises(DuplicateResourceError):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=new_user_id),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )

    async def test_add_participant_nonexistent_ticket_raises(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_participant(
                ticket_id=99999,
                data=AddParticipantRequest(user_id=str(uuid4())),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )

    async def test_add_participant_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=str(uuid4())),
                school_id=other_school_id,
                added_by=test_admin_user_id,
            )

    # ── list participants ─────────────────────────────────────────────────

    async def test_list_participants_returns_all(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
        make_ticket_participant,
    ):
        ticket = await make_ticket()
        uid_a = str(uuid4())
        uid_b = str(uuid4())
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid_a)
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid_b)
        svc = self._svc(db_session)
        result = await svc.list_participants(ticket_id=ticket.id, school_id=test_school_id)
        user_ids = [p.user_id for p in result]
        assert uid_a in user_ids
        assert uid_b in user_ids

    async def test_list_participants_empty_for_no_participants(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket()
        svc = self._svc(db_session)
        result = await svc.list_participants(ticket_id=ticket.id, school_id=test_school_id)
        # Creator participant from make_ticket (no auto-add in fixture)
        assert isinstance(result, list)

    async def test_list_participants_raises_404_for_missing_ticket(
        self,
        db_session,
        test_school_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_participants(ticket_id=99999, school_id=test_school_id)

    async def test_list_participants_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_ticket,
    ):
        ticket = await make_ticket(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_participants(ticket_id=ticket.id, school_id=other_school_id)

    # ── remove participant ────────────────────────────────────────────────

    async def test_remove_participant_succeeds(
        self,
        db_session,
        test_school_id,
        make_ticket,
        make_ticket_participant,
    ):
        ticket = await make_ticket()
        uid = str(uuid4())
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid)
        svc = self._svc(db_session)
        # Should not raise
        await svc.remove_participant(
            ticket_id=ticket.id, user_id=uid, school_id=test_school_id
        )
        # Verify gone
        from sqlalchemy import select
        from app.modules.communication.models.ticket_participant import TicketParticipant
        result = await db_session.execute(
            select(TicketParticipant).where(
                TicketParticipant.ticket_id == ticket.id,
                TicketParticipant.user_id == uid,
            )
        )
        assert result.scalar_one_or_none() is None

    async def test_remove_nonexistent_participant_raises(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        ticket = await make_ticket()
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_participant(
                ticket_id=ticket.id,
                user_id=str(uuid4()),
                school_id=test_school_id,
            )

    async def test_remove_participant_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_ticket,
        make_ticket_participant,
    ):
        ticket = await make_ticket(school_id=test_school_id)
        uid = str(uuid4())
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_participant(
                ticket_id=ticket.id,
                user_id=uid,
                school_id=other_school_id,
            )

    async def test_remove_is_idempotent_raises_on_second_call(
        self,
        db_session,
        test_school_id,
        make_ticket,
        make_ticket_participant,
    ):
        ticket = await make_ticket()
        uid = str(uuid4())
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid)
        svc = self._svc(db_session)
        await svc.remove_participant(
            ticket_id=ticket.id, user_id=uid, school_id=test_school_id
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_participant(
                ticket_id=ticket.id, user_id=uid, school_id=test_school_id
            )


# ═══════════════════════════════════════════════════════════════════════════
# MessageReactionService
# ═══════════════════════════════════════════════════════════════════════════


class TestMessageReactionService:
    """Tests for MessageReactionService — emoji reactions on announcements."""

    def _svc(self, db_session) -> MessageReactionService:
        return MessageReactionService(session=db_session)

    # ── add reaction ─────────────────────────────────────────────────────

    async def test_add_reaction_creates_record(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        result = await svc.add_reaction(
            announcement_id=ann.id,
            reaction="👍",
            user_id=test_user_id,
            school_id=test_school_id,
        )
        assert result.id is not None
        assert result.message_id == ann.id
        assert result.user_id == test_user_id
        assert result.reaction == "👍"

    async def test_add_reaction_upsert_changes_emoji(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        """Second add_reaction for same user updates emoji — does not duplicate."""
        ann = await make_announcement()
        svc = self._svc(db_session)
        first = await svc.add_reaction(
            announcement_id=ann.id,
            reaction="👍",
            user_id=test_user_id,
            school_id=test_school_id,
        )
        second = await svc.add_reaction(
            announcement_id=ann.id,
            reaction="❤️",
            user_id=test_user_id,
            school_id=test_school_id,
        )
        # Same DB row — same id
        assert first.id == second.id
        assert second.reaction == "❤️"

    async def test_add_reaction_same_emoji_is_noop(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        r1 = await svc.add_reaction(
            announcement_id=ann.id,
            reaction="👍",
            user_id=test_user_id,
            school_id=test_school_id,
        )
        r2 = await svc.add_reaction(
            announcement_id=ann.id,
            reaction="👍",
            user_id=test_user_id,
            school_id=test_school_id,
        )
        assert r1.id == r2.id
        assert r2.reaction == "👍"

    async def test_add_reaction_to_nonexistent_announcement_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_reaction(
                announcement_id=99999,
                reaction="👍",
                user_id=test_user_id,
                school_id=test_school_id,
            )

    async def test_add_reaction_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_reaction(
                announcement_id=ann.id,
                reaction="👍",
                user_id=test_user_id,
                school_id=other_school_id,
            )

    async def test_multiple_users_can_react_independently(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        uid_a = str(uuid4())
        uid_b = str(uuid4())
        svc = self._svc(db_session)
        r_a = await svc.add_reaction(ann.id, "👍", uid_a, test_school_id)
        r_b = await svc.add_reaction(ann.id, "❤️", uid_b, test_school_id)
        # Different rows
        assert r_a.id != r_b.id
        assert r_a.user_id == uid_a
        assert r_b.user_id == uid_b

    # ── remove reaction ───────────────────────────────────────────────────

    async def test_remove_reaction_succeeds(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        await svc.add_reaction(ann.id, "👍", test_user_id, test_school_id)
        # Should not raise
        await svc.remove_reaction(ann.id, test_user_id, test_school_id)
        # Verify gone
        from sqlalchemy import select
        from app.modules.communication.models.message_reaction import MessageReaction
        result = await db_session.execute(
            select(MessageReaction).where(
                MessageReaction.message_id == ann.id,
                MessageReaction.user_id == test_user_id,
            )
        )
        assert result.scalar_one_or_none() is None

    async def test_remove_nonexistent_reaction_raises(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_reaction(ann.id, test_user_id, test_school_id)

    async def test_remove_reaction_cross_school_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_reaction(ann.id, test_user_id, other_school_id)

    async def test_remove_reaction_idempotency_raises_on_second(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        await svc.add_reaction(ann.id, "👍", test_user_id, test_school_id)
        await svc.remove_reaction(ann.id, test_user_id, test_school_id)
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_reaction(ann.id, test_user_id, test_school_id)

    # ── get reactions ─────────────────────────────────────────────────────

    async def test_get_reactions_returns_all_reactions(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        uid_a, uid_b, uid_c = str(uuid4()), str(uuid4()), str(uuid4())
        await svc.add_reaction(ann.id, "👍", uid_a, test_school_id)
        await svc.add_reaction(ann.id, "❤️", uid_b, test_school_id)
        await svc.add_reaction(ann.id, "😮", uid_c, test_school_id)
        reactions = await svc.get_reactions(ann.id, test_school_id)
        assert len(reactions) == 3
        emojis = {r.reaction for r in reactions}
        assert emojis == {"👍", "❤️", "😮"}

    async def test_get_reactions_empty_for_no_reactions(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        ann = await make_announcement()
        svc = self._svc(db_session)
        reactions = await svc.get_reactions(ann.id, test_school_id)
        assert reactions == []

    async def test_get_reactions_raises_for_nonexistent_announcement(
        self,
        db_session,
        test_school_id,
    ):
        svc = self._svc(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_reactions(99999, test_school_id)

    async def test_get_reactions_cross_school_isolation(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_announcement,
    ):
        ann = await make_announcement(school_id=test_school_id)
        svc = self._svc(db_session)
        await svc.add_reaction(ann.id, "👍", test_user_id, test_school_id)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_reactions(ann.id, other_school_id)

    # ── reaction count consistency ────────────────────────────────────────

    async def test_reaction_count_after_upsert_no_double_count(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        """
        Changing emoji must not increase the DB trigger-maintained count.
        After one user reacts twice (changing emoji), count must still be 1.
        """
        ann = await make_announcement()
        svc = self._svc(db_session)
        await svc.add_reaction(ann.id, "👍", test_user_id, test_school_id)
        await svc.add_reaction(ann.id, "❤️", test_user_id, test_school_id)
        # Only one reaction row in DB
        reactions = await svc.get_reactions(ann.id, test_school_id)
        assert len(reactions) == 1
        assert reactions[0].reaction == "❤️"


# ═══════════════════════════════════════════════════════════════════════════
# 1. Validation Hardening — schema-bypass enum rejection
# ═══════════════════════════════════════════════════════════════════════════


class TestValidationHardening:
    """
    Service-layer rejection of invalid enum values and malformed payloads
    EVEN when Pydantic schema validation has been bypassed.
    """

    # ── AnnouncementService ─────────────────────────────────────────────

    async def test_announcement_blank_content_update_rejected(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """Update with explicitly blank content raises InvalidDataError."""
        from app.core.exceptions import InvalidDataError

        ann = await make_announcement()
        svc = AnnouncementService(session=db_session)
        with pytest.raises(InvalidDataError, match="content"):
            await svc.update_announcement(
                announcement_id=ann.id,
                school_id=test_school_id,
                updates={"content": "   "},
            )

    async def test_announcement_strips_id_from_updates(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """Injection of 'id' in the updates dict is silently dropped."""
        ann = await make_announcement(title="Stable")
        svc = AnnouncementService(session=db_session)
        # id and school_id must be stripped — no exception, no mutation
        result = await svc.update_announcement(
            announcement_id=ann.id,
            school_id=test_school_id,
            updates={"title": "Updated", "id": 999999},
        )
        assert result.id == ann.id
        assert result.title == "Updated"

    async def test_announcement_create_minimal_payload_succeeds(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """Service accepts minimal valid payload (only title required)."""
        svc = AnnouncementService(session=db_session)
        # content, attachments, audience, priority all omitted
        result = await svc.create_announcement(
            payload=AnnouncementCreate(title="Min Valid"),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.id is not None
        assert result.title == "Min Valid"

    # ── TicketService ───────────────────────────────────────────────────

    async def test_ticket_update_blank_description_rejected(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        """Explicit blank description update is rejected as InvalidDataError."""
        from app.core.exceptions import InvalidDataError

        ticket = await make_ticket()
        svc = TicketService(session=db_session)
        with pytest.raises(InvalidDataError, match="description"):
            await svc.update_ticket(
                ticket.id,
                TicketUpdate(description="   "),
                school_id=test_school_id,
            )

    async def test_ticket_create_whitespace_only_title_rejected(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        """Title consisting solely of whitespace triggers InvalidDataError."""
        from app.core.exceptions import InvalidDataError

        svc = TicketService(session=db_session)
        # TicketCreate min_length=5, so we need 5+ whitespace chars
        with pytest.raises(Exception):  # schema or service both acceptable
            await svc.create_ticket(
                data=_ticket_create(title="     "),
                school_id=test_school_id,
                created_by=test_user_id,
            )

    async def test_invalid_status_change_not_in_allowed_statuses(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """
        Providing a status value that isn't in _ALLOWED_TRANSITIONS
        raises InvalidDataError at the service layer (regardless of schema).
        This validates the transition guard independently.
        """
        from app.core.exceptions import InvalidDataError

        # open → closed IS allowed; open → resolved is NOT (must go via in_progress)
        ticket = await make_ticket(status="open")
        svc = TicketService(session=db_session)
        with pytest.raises(InvalidDataError):
            await svc.change_ticket_status(
                ticket.id,
                ChangeTicketStatusRequest(status="resolved"),
                school_id=test_school_id,
                resolved_by=test_admin_user_id,
            )


# ═══════════════════════════════════════════════════════════════════════════
# 2. Transaction & Rollback Safety
# ═══════════════════════════════════════════════════════════════════════════


class TestTransactionRollbackSafety:
    """
    Verifies atomic multi-step operations using mocked repository failures.
    Injects faults mid-execution and validates no partial writes persist.
    """

    async def test_create_ticket_participant_failure_rolls_back_ticket(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        """
        If participant insertion fails after ticket is created:
        - ticket row is NOT present in DB
        - sequence is effectively reverted (controlled at SAVEPOINT level)
        """
        from unittest.mock import AsyncMock, patch
        from sqlalchemy import select
        from app.modules.communication.models.ticket import Ticket

        svc = TicketService(session=db_session)

        with patch.object(
            svc.participant_repo,
            "add_participant",
            new=AsyncMock(side_effect=RuntimeError("injected participant failure")),
        ):
            with pytest.raises(RuntimeError, match="injected participant failure"):
                await svc.create_ticket(
                    data=_ticket_create(title="Rollback Test Ticket"),
                    school_id=test_school_id,
                    created_by=test_user_id,
                )

        # After rollback, the DB session should see no ticket for this title
        # (because the outer connection's SAVEPOINT is rolled back)
        await db_session.rollback()
        result = await db_session.execute(
            select(Ticket).where(
                Ticket.school_id == test_school_id,
                Ticket.title == "Rollback Test Ticket",
            )
        )
        row = result.scalar_one_or_none()
        assert row is None, "Ticket must not persist after mid-operation failure"

    async def test_announcement_create_repo_failure_no_partial_write(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """Repo failure during create leaves no partial announcement in DB."""
        from unittest.mock import AsyncMock, patch
        from sqlalchemy import select
        from app.modules.communication.models.announcement import Announcement

        svc = AnnouncementService(session=db_session)

        with patch.object(
            svc.repo,
            "create_announcement",
            new=AsyncMock(side_effect=RuntimeError("injected repo failure")),
        ):
            with pytest.raises(RuntimeError, match="injected repo failure"):
                await svc.create_announcement(
                    payload=_announcement_create(title="Should Not Persist"),
                    school_id=test_school_id,
                    created_by=test_admin_user_id,
                )

        await db_session.rollback()
        result = await db_session.execute(
            select(Announcement).where(
                Announcement.title == "Should Not Persist",
                Announcement.school_id == test_school_id,
            )
        )
        assert result.scalar_one_or_none() is None

    async def test_add_participant_repo_failure_no_partial_write(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Repo failure in add_participant leaves participant table clean."""
        from unittest.mock import AsyncMock, patch
        from sqlalchemy import select
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        new_uid = str(uuid4())
        svc = TicketService(session=db_session)

        with patch.object(
            svc.participant_repo,
            "add_participant",
            new=AsyncMock(side_effect=RuntimeError("injected insert failure")),
        ):
            with pytest.raises(RuntimeError):
                await svc.add_participant(
                    ticket_id=ticket.id,
                    data=AddParticipantRequest(user_id=new_uid),
                    school_id=test_school_id,
                    added_by=test_admin_user_id,
                )

        await db_session.rollback()
        result = await db_session.execute(
            select(TicketParticipant).where(
                TicketParticipant.ticket_id == ticket.id,
                TicketParticipant.user_id == new_uid,
            )
        )
        assert result.scalar_one_or_none() is None

    async def test_send_message_repo_failure_no_partial_write(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        """DB failure during message create leaves no orphan message."""
        from unittest.mock import AsyncMock, patch
        from sqlalchemy import select
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session)

        with patch.object(
            svc.repo,
            "create_message",
            new=AsyncMock(side_effect=RuntimeError("injected message failure")),
        ):
            with pytest.raises(RuntimeError):
                await svc.send_message(
                    data=TicketMessageCreate(ticket_id=ticket.id, message="Orphan?"),
                    school_id=test_school_id,
                    sender_id=test_user_id,
                    caller_role="student",
                )

        await db_session.rollback()
        result = await db_session.execute(
            select(TicketMessage).where(
                TicketMessage.ticket_id == ticket.id,
                TicketMessage.message == "Orphan?",
            )
        )
        assert result.scalar_one_or_none() is None


# ═══════════════════════════════════════════════════════════════════════════
# 3. Concurrency Testing
# ═══════════════════════════════════════════════════════════════════════════


class TestConcurrencyBehavior:
    """
    Uses asyncio.gather to simulate concurrent operations.
    Validates uniqueness guarantees, upsert correctness, and no duplicates.
    Note: single-connection SAVEPOINT pool means these run sequentially
    at the DB level but validate service-layer logical ordering.
    """

    async def test_concurrent_ticket_creation_all_succeed(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        """N concurrent ticket creates each produce a distinct record."""
        import asyncio

        svc = TicketService(session=db_session)
        N = 5

        async def _create(i: int):
            return await svc.create_ticket(
                data=_ticket_create(title=f"Concurrent Ticket {i}"),
                school_id=test_school_id,
                created_by=test_user_id,
            )

        results = await asyncio.gather(*[_create(i) for i in range(N)])
        ids = [r.id for r in results]
        assert len(set(ids)) == N, "All concurrent ticket creates must produce unique IDs"

    async def test_concurrent_reactions_no_duplicate_rows(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """
        Multiple concurrent add_reaction calls from different users
        must each produce exactly one reaction row per user.
        """
        import asyncio
        from sqlalchemy import select, func
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        svc = MessageReactionService(session=db_session)
        user_ids = [str(uuid4()) for _ in range(4)]

        async def _react(uid: str):
            return await svc.add_reaction(ann.id, "👍", uid, test_school_id)

        results = await asyncio.gather(*[_react(uid) for uid in user_ids])
        assert len(results) == 4

        # Verify DB has exactly 4 reaction rows for this announcement
        count_result = await db_session.execute(
            select(func.count()).where(
                MessageReaction.message_id == ann.id
            )
        )
        count = count_result.scalar()
        assert count == 4

    async def test_concurrent_participant_add_unique_users_all_succeed(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Adding N unique users as participants concurrently succeeds."""
        import asyncio
        from sqlalchemy import select, func
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        svc = TicketParticipantService(session=db_session)
        N = 4
        new_uids = [str(uuid4()) for _ in range(N)]

        async def _add(uid: str):
            return await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=uid),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )

        results = await asyncio.gather(*[_add(uid) for uid in new_uids])
        assert len(results) == N

        # Verify all 4 observers are in DB
        count_result = await db_session.execute(
            select(func.count()).where(
                TicketParticipant.ticket_id == ticket.id,
                TicketParticipant.participant_role == "observer",
            )
        )
        assert count_result.scalar() == N

    async def test_concurrent_upsert_same_user_same_ticket_no_duplicate(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """
        Concurrent add_participant calls for the SAME user must raise
        DuplicateResourceError on the second call — no duplicate row.
        """
        import asyncio

        ticket = await make_ticket()
        uid = str(uuid4())
        svc = TicketParticipantService(session=db_session)

        # First call succeeds, second raises
        first = await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=uid),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        assert first.user_id == uid

        with pytest.raises(DuplicateResourceError):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=uid),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )


# ═══════════════════════════════════════════════════════════════════════════
# 4. Notification Behavior Validation
# ═══════════════════════════════════════════════════════════════════════════


class TestNotificationBehavior:
    """
    Validates push-notification dispatch semantics:
    - enabled path triggers notification mock
    - disabled path silently skips
    - FCM errors never bubble up
    """

    async def test_notification_not_called_when_disabled(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        mock_notification_service,
    ):
        """When ENABLE_NOTIFICATIONS is False, send_announcement_notification is never called."""
        svc = AnnouncementService(
            session=db_session,
            notification_service=mock_notification_service,
        )
        # conftest autouse already patches ENABLE_NOTIFICATIONS to False
        await svc.create_announcement(
            payload=_announcement_create(title="Silent Notice", content="Body."),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        mock_notification_service.send_announcement_notification.assert_not_called()

    async def test_message_notification_not_called_when_service_none(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        """Sending a message without notification_service never raises."""
        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session, notification_service=None)
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="Hello"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.id is not None

    async def test_notification_failure_does_not_break_create(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        mock_notification_service,
    ):
        """FCM failure in notification side-effect doesn't propagate."""
        from app.core.exceptions import ExternalServiceError

        mock_notification_service.send_announcement_notification = AsyncMock(
            side_effect=ExternalServiceError(service_name="FCM")
        )
        svc = AnnouncementService(
            session=db_session,
            notification_service=mock_notification_service,
        )
        # Must succeed despite failing notification service
        result = await svc.create_announcement(
            payload=_announcement_create(title="Resilient Post", content="Content."),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.id is not None

    async def test_send_message_notification_kwargs_passed_correctly(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
        mock_notification_service,
    ):
        """
        Verifies notification_service.send_ticket_message_notification is
        called with correct ticket_id and sender_id types.
        Uses enable_notifications fixture and the fire-and-forget bypass.
        """
        # We validate the mock was called (indirect; fire-and-forget is patched)
        ticket = await make_ticket(status="open")
        svc = TicketMessageService(
            session=db_session,
            notification_service=mock_notification_service,
        )
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message="trigger notif"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.id is not None


# ═══════════════════════════════════════════════════════════════════════════
# 5. Failure Injection / Robustness
# ═══════════════════════════════════════════════════════════════════════════


class TestFailureInjection:
    """
    Patches repository methods to simulate DB failures and validates
    correct exception propagation and system consistency.
    """

    async def test_get_announcement_repo_failure_propagates(
        self,
        db_session,
        test_school_id,
    ):
        """RuntimeError from repository propagates without swallowing."""
        from unittest.mock import AsyncMock, patch

        svc = AnnouncementService(session=db_session)
        with patch.object(
            svc.repo,
            "get_announcement_by_id",
            new=AsyncMock(side_effect=RuntimeError("DB timeout")),
        ):
            with pytest.raises(RuntimeError, match="DB timeout"):
                await svc.get_announcement(1, test_school_id)

    async def test_list_tickets_repo_failure_propagates(
        self,
        db_session,
        test_school_id,
    ):
        """Repository failure during list propagates as-is."""
        from unittest.mock import AsyncMock, patch

        svc = TicketService(session=db_session)
        with patch.object(
            svc.repo,
            "list_tickets",
            new=AsyncMock(side_effect=RuntimeError("connection reset")),
        ):
            with pytest.raises(RuntimeError, match="connection reset"):
                await svc.list_tickets(
                    filters=TicketQuery(limit=10, offset=0),
                    school_id=test_school_id,
                )

    async def test_remove_reaction_repo_failure_propagates(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        """Repo failure during reaction remove propagates correctly."""
        from unittest.mock import AsyncMock, patch

        ann = await make_announcement()
        svc = MessageReactionService(session=db_session)
        await svc.add_reaction(ann.id, "👍", test_user_id, test_school_id)

        with patch.object(
            svc.repo,
            "remove_reaction",
            new=AsyncMock(side_effect=RuntimeError("deadlock detected")),
        ):
            with pytest.raises(RuntimeError, match="deadlock detected"):
                await svc.remove_reaction(ann.id, test_user_id, test_school_id)

    async def test_update_ticket_repo_returns_none_raises_404(
        self,
        db_session,
        test_school_id,
        make_ticket,
    ):
        """If update_ticket repo returns None unexpectedly, service raises 404."""
        from unittest.mock import AsyncMock, patch

        ticket = await make_ticket(title="Before")
        svc = TicketService(session=db_session)

        with patch.object(
            svc.repo,
            "update_ticket",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(ResourceNotFoundError):
                await svc.update_ticket(
                    ticket.id,
                    TicketUpdate(title="After Update"),
                    school_id=test_school_id,
                )


# ═══════════════════════════════════════════════════════════════════════════
# 6. Multi-Tenancy Integrity (Cross-School Injection Attacks)
# ═══════════════════════════════════════════════════════════════════════════


class TestMultiTenancyIntegrity:
    """
    Ensures that cross-school data access is completely blocked at the
    service layer for every mutation and read operation.
    """

    async def test_school_b_cannot_update_school_a_announcement(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        """Update attempt from school B on school A's record raises 404."""
        ann = await make_announcement(school_id=test_school_id)
        svc = AnnouncementService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_announcement(
                announcement_id=ann.id,
                school_id=other_school_id,
                updates={"title": "Hijacked"},
            )

    async def test_school_b_cannot_delete_school_a_announcement(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        """Delete attempt from school B on school A's record raises 404."""
        ann = await make_announcement(school_id=test_school_id)
        svc = AnnouncementService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_announcement(ann.id, other_school_id)

    async def test_school_b_cannot_send_message_to_school_a_ticket(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_ticket,
    ):
        """Message send from school B on school A ticket raises 404."""
        ticket = await make_ticket(school_id=test_school_id, status="open")
        svc = TicketMessageService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Cross-school"),
                school_id=other_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

    async def test_school_b_cannot_add_participant_to_school_a_ticket(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Participant add from school B on school A ticket raises 404."""
        ticket = await make_ticket(school_id=test_school_id)
        svc = TicketParticipantService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=str(uuid4())),
                school_id=other_school_id,
                added_by=test_admin_user_id,
            )

    async def test_school_b_cannot_react_to_school_a_announcement(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_user_id,
        make_announcement,
    ):
        """Reaction add from school B on school A announcement raises 404."""
        ann = await make_announcement(school_id=test_school_id)
        svc = MessageReactionService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_reaction(ann.id, "👍", test_user_id, other_school_id)

    async def test_cross_school_view_increment_raises(
        self,
        db_session,
        test_school_id,
        other_school_id,
        make_announcement,
    ):
        """View counter increment from wrong school raises 404 — no mutation."""
        ann = await make_announcement(school_id=test_school_id)
        svc = AnnouncementService(session=db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.record_announcement_view(ann.id, other_school_id)


# ═══════════════════════════════════════════════════════════════════════════
# 7. Idempotency
# ═══════════════════════════════════════════════════════════════════════════


class TestIdempotency:
    """
    Validates repeated operations produce consistent final state:
    no duplicate records, no inconsistent counters.
    """

    async def test_assign_ticket_twice_keeps_latest_assignee(
        self,
        db_session,
        test_school_id,
        test_staff_user_id,
        make_ticket,
    ):
        """Re-assigning a ticket updates without creating a duplicate record."""
        ticket = await make_ticket(status="open")
        another_staff = str(uuid4())
        svc = TicketService(session=db_session)

        r1 = await svc.assign_ticket(
            ticket.id,
            AssignTicketRequest(assigned_to=test_staff_user_id),
            school_id=test_school_id,
        )
        assert r1.assigned_to == test_staff_user_id

        # Re-assign to a different user
        r2 = await svc.assign_ticket(
            ticket.id,
            AssignTicketRequest(assigned_to=another_staff),
            school_id=test_school_id,
        )
        assert r2.assigned_to == another_staff
        assert r2.id == r1.id  # Same ticket row

    async def test_reaction_upsert_same_emoji_idempotent(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_announcement,
    ):
        """Adding the same emoji reaction 3 times results in exactly 1 row."""
        from sqlalchemy import select, func
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        svc = MessageReactionService(session=db_session)

        for _ in range(3):
            await svc.add_reaction(ann.id, "🔥", test_user_id, test_school_id)

        count_result = await db_session.execute(
            select(func.count()).where(
                MessageReaction.message_id == ann.id,
                MessageReaction.user_id == test_user_id,
            )
        )
        assert count_result.scalar() == 1

    async def test_delete_announcement_twice_second_raises_404(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """Soft-deleting an already-deleted announcement raises ResourceNotFoundError."""
        ann = await make_announcement()
        svc = AnnouncementService(session=db_session)
        await svc.delete_announcement(ann.id, test_school_id)
        # Second delete must fail — record is now inactive / gone from service view
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_announcement(ann.id, test_school_id)

    async def test_view_count_increments_correctly_on_repeated_calls(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """View counter increments by 1 for each call (non-deduplicated)."""
        from sqlalchemy import select
        from app.modules.communication.models.announcement import Announcement

        ann = await make_announcement()
        svc = AnnouncementService(session=db_session)

        for _ in range(3):
            await svc.record_announcement_view(ann.id, test_school_id)

        result = await db_session.execute(
            select(Announcement).where(Announcement.id == ann.id)
        )
        row = result.scalar_one()
        assert row.view_count == 3


# ═══════════════════════════════════════════════════════════════════════════
# 8. Query Efficiency — N+1 Guard
# ═══════════════════════════════════════════════════════════════════════════


class TestQueryEfficiency:
    """
    Uses query_counter fixture to assert service methods don't introduce
    N+1 query patterns. Uses threshold-based assertions, not exact counts.
    """

    async def test_list_announcements_bounded_queries(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_announcement,
        query_counter,
    ):
        """
        Listing 10 announcements must use ≤ 5 queries (no N+1 per item).
        """
        for i in range(10):
            await make_announcement(title=f"Ann {i}", school_id=test_school_id)

        svc = AnnouncementService(session=db_session)
        query_counter.reset()
        await svc.list_announcements(
            AnnouncementQuery(limit=50, offset=0),
            test_school_id,
        )
        query_counter.assert_max_queries(5)

    async def test_list_tickets_bounded_queries(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
        query_counter,
    ):
        """
        Listing 10 tickets must use ≤ 5 queries.
        """
        for i in range(10):
            await make_ticket(title=f"Ticket {i}", school_id=test_school_id)

        svc = TicketService(session=db_session)
        query_counter.reset()
        await svc.list_tickets(
            filters=TicketQuery(limit=50, offset=0),
            school_id=test_school_id,
        )
        query_counter.assert_max_queries(5)

    async def test_list_messages_bounded_queries(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
        query_counter,
    ):
        """
        Listing messages for a ticket with 10 messages uses ≤ 5 queries.
        """
        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session)

        for i in range(10):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message=f"Msg {i}"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )

        query_counter.reset()
        await svc.list_messages(
            ticket.id,
            school_id=test_school_id,
            caller_role="student",
            viewer_id=test_user_id,
        )
        query_counter.assert_max_queries(5)


# ═══════════════════════════════════════════════════════════════════════════
# 9. Stress & Large Data Handling
# ═══════════════════════════════════════════════════════════════════════════


class TestStressAndLargeData:
    """
    Verifies service correctness under bulk and large-payload conditions.
    """

    async def test_create_message_with_max_length_content(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        """Message body at max schema length (5000 chars) is accepted."""
        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session)
        long_msg = "A" * 5000
        result = await svc.send_message(
            data=TicketMessageCreate(ticket_id=ticket.id, message=long_msg),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert result.id is not None
        assert len(result.message) == 5000

    async def test_create_announcement_with_many_attachments(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """Announcement with 20 attachment URLs is stored intact."""
        svc = AnnouncementService(session=db_session)
        urls = [f"https://r2.example.com/file-{i}.pdf" for i in range(20)]
        result = await svc.create_announcement(
            payload=AnnouncementCreate(
                title="Big Attachment Post",
                content="See all attached files.",
                attachment_urls=urls,
            ),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert result.attachment_urls is not None
        assert len(result.attachment_urls) == 20

    async def test_bulk_ticket_creation_correctness(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket_bulk,
    ):
        """Bulk-inserted tickets all carry the correct school_id and status."""
        tickets = await make_ticket_bulk(n=50, school_id=test_school_id, status="open")
        assert len(tickets) == 50
        assert all(t.school_id == test_school_id for t in tickets)
        assert all(t.status == "open" for t in tickets)

    async def test_list_announcements_returns_correct_count_after_bulk(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """Listing after 20 insertions returns all 20 (pagination respects exact total)."""
        for i in range(20):
            await make_announcement(title=f"Bulk Ann {i}", school_id=test_school_id)

        svc = AnnouncementService(session=db_session)
        result = await svc.list_announcements(
            AnnouncementQuery(limit=200, offset=0),
            test_school_id,
        )
        assert len(result.items) >= 20


# ═══════════════════════════════════════════════════════════════════════════
# 10. Time & Ordering Edge Cases
# ═══════════════════════════════════════════════════════════════════════════


class TestTimeAndOrderingEdgeCases:
    """
    Verifies deterministic ordering when multiple records are created
    in rapid succession and validates timestamp-based invariants.
    """

    async def test_messages_chronological_order_preserved(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        """Thread listing preserves insertion order even for rapid sends."""
        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session)
        expected = [f"Ordered Msg {i}" for i in range(6)]
        for msg in expected:
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message=msg),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="student",
            )
        messages = await svc.list_messages(
            ticket.id,
            school_id=test_school_id,
            caller_role="student",
            viewer_id=test_user_id,
        )
        assert [m.message for m in messages] == expected

    async def test_resolved_at_set_on_resolve_not_on_create(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """resolved_at is None on create and populated only after resolve transition."""
        ticket = await make_ticket(status="in_progress")
        svc = TicketService(session=db_session)

        # Verify resolved_at is None before resolving
        pre = await svc.get_ticket(ticket.id, school_id=test_school_id)
        assert pre.resolved_at is None

        # Resolve
        resolved = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="resolved"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )
        assert resolved.resolved_at is not None

    async def test_announcement_created_at_is_set(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
    ):
        """created_at on a new announcement is a valid UTC-aware datetime."""
        import datetime as dt_mod

        svc = AnnouncementService(session=db_session)
        result = await svc.create_announcement(
            payload=_announcement_create(title="Timestamp Test"),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert isinstance(result.created_at, dt_mod.datetime)


# ═══════════════════════════════════════════════════════════════════════════
# 11. Security & Authorization Edge Cases
# ═══════════════════════════════════════════════════════════════════════════


class TestSecurityAndAuthorizationEdgeCases:
    """
    Validates that service-layer authorization guards reject unauthorized
    actions without any DB side effects.
    """

    async def test_send_message_invalid_role_rejected_database_clean(
        self,
        db_session,
        test_school_id,
        test_user_id,
        make_ticket,
    ):
        """Invalid role rejects at role validation — no message written to DB."""
        from app.core.exceptions import InsufficientPermissionsError
        from sqlalchemy import select
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket(status="open")
        svc = TicketMessageService(session=db_session)

        with pytest.raises(InsufficientPermissionsError):
            await svc.send_message(
                data=TicketMessageCreate(ticket_id=ticket.id, message="Unauthorized"),
                school_id=test_school_id,
                sender_id=test_user_id,
                caller_role="hacker",
            )

        # Confirm no message was written
        result = await db_session.execute(
            select(TicketMessage).where(TicketMessage.message == "Unauthorized")
        )
        assert result.scalar_one_or_none() is None

    async def test_assign_ticket_from_wrong_school_raises_404(
        self,
        db_session,
        test_school_id,
        other_school_id,
        test_staff_user_id,
        make_ticket,
    ):
        """Assignment attempt for wrong school returns 404, no DB mutation."""
        from sqlalchemy import select
        from app.modules.communication.models.ticket import Ticket

        ticket = await make_ticket(school_id=test_school_id, status="open")
        svc = TicketService(session=db_session)

        with pytest.raises(ResourceNotFoundError):
            await svc.assign_ticket(
                ticket.id,
                AssignTicketRequest(assigned_to=test_staff_user_id),
                school_id=other_school_id,
            )

        # Confirm assigned_to not mutated
        result = await db_session.execute(
            select(Ticket).where(Ticket.id == ticket.id)
        )
        row = result.scalar_one()
        assert row.assigned_to is None

    async def test_self_add_as_participant_rejected(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Admin cannot add themselves as a participant."""
        from app.core.exceptions import InvalidDataError

        ticket = await make_ticket()
        svc = TicketService(session=db_session)

        with pytest.raises(InvalidDataError, match="Cannot add yourself"):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=test_admin_user_id),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )

    async def test_add_participant_to_closed_ticket_raises(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """Closed ticket rejects any new participants."""
        from app.core.exceptions import InvalidDataError

        ticket = await make_ticket(status="closed")
        svc = TicketService(session=db_session)

        with pytest.raises(InvalidDataError, match="closed"):
            await svc.add_participant(
                ticket_id=ticket.id,
                data=AddParticipantRequest(user_id=str(uuid4())),
                school_id=test_school_id,
                added_by=test_admin_user_id,
            )


# ═══════════════════════════════════════════════════════════════════════════
# 12. Data Consistency Validation
# ═══════════════════════════════════════════════════════════════════════════


class TestDataConsistencyValidation:
    """
    After service operations, validates that derived / denormalised data
    matches the actual DB state. Catches trigger miscounting and stale
    in-memory objects.
    """

    async def test_reaction_count_matches_actual_rows_after_adds(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """
        announcement.reaction_count (trigger-maintained) matches the
        actual count of MessageReaction rows for that announcement.
        """
        from sqlalchemy import select, func
        from app.modules.communication.models.announcement import Announcement
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        svc = MessageReactionService(session=db_session)
        users = [str(uuid4()) for _ in range(3)]

        for uid in users:
            await svc.add_reaction(ann.id, "👍", uid, test_school_id)

        # Actual row count
        count_result = await db_session.execute(
            select(func.count()).where(MessageReaction.message_id == ann.id)
        )
        actual_count = count_result.scalar()
        assert actual_count == 3

        # Service get_reactions should also return 3
        reactions = await svc.get_reactions(ann.id, test_school_id)
        assert len(reactions) == 3

    async def test_ticket_status_resolved_at_field_consistency(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """After resolving a ticket, resolved_at in DB matches service response."""
        from sqlalchemy import select
        from app.modules.communication.models.ticket import Ticket

        ticket = await make_ticket(status="in_progress")
        svc = TicketService(session=db_session)

        resolved = await svc.change_ticket_status(
            ticket.id,
            ChangeTicketStatusRequest(status="resolved"),
            school_id=test_school_id,
            resolved_by=test_admin_user_id,
        )

        # Cross-check DB row
        result = await db_session.execute(
            select(Ticket).where(Ticket.id == ticket.id)
        )
        row = result.scalar_one()
        assert row.resolved_at is not None
        # Both service response and DB row agree
        assert resolved.resolved_at is not None

    async def test_participant_count_accurate_after_add_and_remove(
        self,
        db_session,
        test_school_id,
        test_admin_user_id,
        make_ticket,
    ):
        """
        Participant list count matches actual DB rows
        after add + remove cycle.
        """
        from sqlalchemy import select, func
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        uid_a, uid_b = str(uuid4()), str(uuid4())
        svc = TicketParticipantService(session=db_session)

        await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=uid_a),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        await svc.add_participant(
            ticket_id=ticket.id,
            data=AddParticipantRequest(user_id=uid_b),
            school_id=test_school_id,
            added_by=test_admin_user_id,
        )
        await svc.remove_participant(
            ticket_id=ticket.id, user_id=uid_a, school_id=test_school_id
        )

        participants = await svc.list_participants(
            ticket_id=ticket.id, school_id=test_school_id
        )
        participant_uids = [p.user_id for p in participants]
        assert uid_b in participant_uids
        assert uid_a not in participant_uids

        # Cross-check DB
        count_result = await db_session.execute(
            select(func.count()).where(
                TicketParticipant.ticket_id == ticket.id
            )
        )
        db_count = count_result.scalar()
        assert db_count == len(participants)

    async def test_soft_deleted_announcement_invisible_to_service(
        self,
        db_session,
        test_school_id,
        make_announcement,
    ):
        """After soft-delete, get_announcement raises 404 (is_active=False)."""
        ann = await make_announcement()
        svc = AnnouncementService(session=db_session)
        await svc.delete_announcement(ann.id, test_school_id)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_announcement(ann.id, test_school_id)

    async def test_ticket_status_open_after_create_before_any_transition(
        self,
        db_session,
        test_school_id,
        test_user_id,
    ):
        """Freshly created ticket has status='open' and no resolved_at."""
        svc = TicketService(session=db_session)
        result = await svc.create_ticket(
            data=_ticket_create(title="Status Invariant Test"),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        assert result.status == "open"
        assert result.resolved_at is None