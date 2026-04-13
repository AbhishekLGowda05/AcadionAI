"""
Communication services — unit tests (mocked repositories / session).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.communication.schemas.announcement import (
    AnnouncementCreate,
    AnnouncementQuery,
)
from app.modules.communication.schemas.ticket import TicketCreate, TicketQuery
from app.modules.communication.schemas.ticket_message import TicketMessageCreate
from app.modules.communication.schemas.ticket_participant import AddParticipantRequest
from app.modules.communication.services.announcement_service import AnnouncementService
from app.modules.communication.services.message_reaction_service import (
    MessageReactionService,
)
from app.modules.communication.services.ticket_message_service import TicketMessageService
from app.modules.communication.services.ticket_participant_service import (
    TicketParticipantService,
)
from app.modules.communication.services.ticket_service import TicketService
from app.modules.communication.tests.conftest import (
    make_announcement_orm,
    make_message_reaction_orm,
    make_ticket_message_orm,
    make_ticket_orm,
    make_ticket_participant_orm,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio, pytest.mark.communication]


def _ann_create(
    title: str = "Test Announcement",
    content: str = "Body.",
    target_audience: str = "all",
    priority: str = "normal",
) -> AnnouncementCreate:
    return AnnouncementCreate(
        title=title,
        content=content,
        target_audience=target_audience,
        priority=priority,
    )


def _ticket_create(title: str = "Hello Ticket") -> TicketCreate:
    return TicketCreate(
        title=title,
        description="Desc",
        priority="medium",
        category="general",
    )


class TestAnnouncementService:
    async def test_create_returns_response(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
        test_admin_user_id: str,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        orm = make_announcement_orm(id=10, title="Holiday")
        svc.repo.create_announcement = AsyncMock(return_value=orm)
        out = await svc.create_announcement(
            payload=_ann_create(title="Holiday", content="Off"),
            school_id=test_school_id,
            created_by=test_admin_user_id,
        )
        assert out.title == "Holiday"
        assert out.id == 10
        mock_session.commit.assert_awaited()

    async def test_create_rejects_blank_title(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
        test_admin_user_id: str,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        payload = AnnouncementCreate.model_construct(
            title="   ",
            content="Body.",
            target_audience="all",
            priority="normal",
        )
        with pytest.raises(InvalidDataError, match="title must not be blank"):
            await svc.create_announcement(
                payload=payload,
                school_id=test_school_id,
                created_by=test_admin_user_id,
            )

    async def test_get_announcement(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        orm = make_announcement_orm(id=3, title="X")
        svc.repo.get_announcement_by_id = AsyncMock(return_value=orm)
        out = await svc.get_announcement(3, test_school_id)
        assert out.id == 3

    async def test_get_announcement_404(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        svc.repo.get_announcement_by_id = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_announcement(999, test_school_id)

    async def test_list_announcements(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        svc.repo.list_announcements = AsyncMock(
            return_value=[make_announcement_orm(id=1)],
        )
        page = await svc.list_announcements(
            AnnouncementQuery(limit=20, offset=0),
            test_school_id,
        )
        assert len(page.items) == 1

    async def test_update_announcement(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        svc.repo.get_announcement_by_id = AsyncMock(
            return_value=make_announcement_orm(id=1),
        )
        svc.repo.update_announcement = AsyncMock(
            return_value=make_announcement_orm(id=1, title="New"),
        )
        out = await svc.update_announcement(1, test_school_id, {"title": "New"})
        assert out.title == "New"

    async def test_delete_announcement(
        self,
        mock_session: AsyncMock,
        mock_notification_service: MagicMock,
        test_school_id: int,
    ):
        svc = AnnouncementService(
            session=mock_session,
            notification_service=mock_notification_service,
        )
        svc.repo.get_announcement_by_id = AsyncMock(
            return_value=make_announcement_orm(id=1, is_deleted=False),
        )
        svc.repo.update_announcement = AsyncMock(return_value=make_announcement_orm(id=1))
        await svc.delete_announcement(1, test_school_id)
        mock_session.commit.assert_awaited()


class TestTicketService:
    async def test_create_ticket(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = TicketService(session=mock_session)
        svc.repo.creator_can_act_in_school = AsyncMock(return_value=True)
        svc.sequence_repo.next_ticket_number = AsyncMock(return_value="TCK-0001")
        svc.repo.create_ticket = AsyncMock(
            return_value=make_ticket_orm(id=7, ticket_number="TCK-0001"),
        )
        svc.participant_repo.add_participant = AsyncMock(
            return_value=make_ticket_participant_orm(),
        )
        out = await svc.create_ticket(
            _ticket_create(),
            school_id=test_school_id,
            created_by=test_user_id,
        )
        assert out.id == 7
        mock_session.commit.assert_awaited()

    async def test_create_rejects_blank_title(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = TicketService(session=mock_session)
        payload = TicketCreate.model_construct(
            title="     ",
            description="x",
            category="general",
        )
        with pytest.raises(InvalidDataError, match="title must not be blank"):
            await svc.create_ticket(
                payload,
                school_id=test_school_id,
                created_by=test_user_id,
            )

    async def test_create_maps_ticket_number_unique_to_duplicate(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        orig = MagicMock()
        orig.sqlstate = "23505"
        orig.constraint_name = "uq_tickets_number_per_school"
        exc = IntegrityError("stmt", {}, orig)

        svc = TicketService(session=mock_session)
        svc.repo.creator_can_act_in_school = AsyncMock(return_value=True)
        svc.sequence_repo.next_ticket_number = AsyncMock(return_value="TCK-0001")
        svc.repo.create_ticket = AsyncMock(side_effect=exc)

        with pytest.raises(DuplicateResourceError):
            await svc.create_ticket(
                _ticket_create(),
                school_id=test_school_id,
                created_by=test_user_id,
            )
        mock_session.rollback.assert_awaited()

    async def test_create_maps_foreign_key_integrity_to_invalid_data(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        orig = MagicMock()
        orig.sqlstate = "23503"
        orig.constraint_name = None
        exc = IntegrityError("stmt", {}, orig)

        svc = TicketService(session=mock_session)
        svc.repo.creator_can_act_in_school = AsyncMock(return_value=True)
        svc.sequence_repo.next_ticket_number = AsyncMock(return_value="TCK-0001")
        svc.repo.create_ticket = AsyncMock(side_effect=exc)

        with pytest.raises(InvalidDataError, match="Database rejected a foreign key"):
            await svc.create_ticket(
                _ticket_create(),
                school_id=test_school_id,
                created_by=test_user_id,
            )
        mock_session.rollback.assert_awaited()

    async def test_get_ticket(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
    ):
        svc = TicketService(session=mock_session)
        svc.repo.get_ticket_by_id = AsyncMock(return_value=make_ticket_orm(id=4))
        out = await svc.get_ticket(4, school_id=test_school_id)
        assert out.id == 4

    async def test_list_tickets(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
    ):
        svc = TicketService(session=mock_session)
        svc.repo.list_tickets = AsyncMock(return_value=[make_ticket_orm(id=1)])
        out = await svc.list_tickets(
            TicketQuery(limit=10, offset=0),
            school_id=test_school_id,
        )
        assert len(out.items) == 1


class TestTicketMessageService:
    async def test_send_message(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = TicketMessageService(session=mock_session, notification_service=None)
        svc.ticket_repo.get_ticket_by_id = AsyncMock(
            return_value=make_ticket_orm(id=1, status="open"),
        )
        svc.repo.create_message = AsyncMock(
            return_value=make_ticket_message_orm(id=9, message_type="user_message"),
        )
        out = await svc.send_message(
            TicketMessageCreate(ticket_id=1, message="Hi"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="student",
        )
        assert out.id == 9
        assert out.is_internal is False

    async def test_send_internal_note_role(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = TicketMessageService(session=mock_session, notification_service=None)
        svc.ticket_repo.get_ticket_by_id = AsyncMock(
            return_value=make_ticket_orm(id=1, status="open"),
        )
        svc.repo.create_message = AsyncMock(
            return_value=make_ticket_message_orm(
                id=2, message_type="internal_note",
            ),
        )
        out = await svc.send_message(
            TicketMessageCreate(ticket_id=1, message="Staff"),
            school_id=test_school_id,
            sender_id=test_user_id,
            caller_role="admin",
        )
        assert out.is_internal is True


class TestTicketParticipantService:
    async def test_add_participant(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = TicketParticipantService(session=mock_session)
        svc.ticket_repo.get_ticket_by_id = AsyncMock(
            return_value=make_ticket_orm(id=1),
        )
        svc.repo.get_participant = AsyncMock(return_value=None)
        svc.repo.add_participant = AsyncMock(
            return_value=make_ticket_participant_orm(id=1),
        )
        out = await svc.add_participant(
            ticket_id=1,
            data=AddParticipantRequest(user_id=str(uuid4())),
            school_id=test_school_id,
            added_by=test_user_id,
        )
        assert out.id == 1


class TestMessageReactionService:
    async def test_add_reaction(
        self,
        mock_session: AsyncMock,
        test_school_id: int,
        test_user_id: str,
    ):
        svc = MessageReactionService(session=mock_session)
        svc.announcement_repo.get_announcement_by_id = AsyncMock(
            return_value=make_announcement_orm(id=5),
        )
        svc.repo.add_or_update_reaction = AsyncMock(
            return_value=make_message_reaction_orm(id=1, reaction="❤️"),
        )
        out = await svc.add_reaction(
            5,
            "❤️",
            test_user_id,
            test_school_id,
        )
        assert out.reaction == "❤️"
