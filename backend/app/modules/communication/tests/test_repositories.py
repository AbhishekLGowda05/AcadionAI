"""
Communication repositories — unit tests with mocked AsyncSession.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import app.modules.academic.models.classes  # noqa: F401
import pytest

from app.modules.communication.tests.conftest import (
    make_announcement_orm,
    make_message_reaction_orm,
    make_ticket_message_orm,
    make_ticket_orm,
    make_ticket_participant_orm,
    make_ticket_sequence_orm,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio, pytest.mark.communication]


def _ann_filters(**kw):
    return SimpleNamespace(
        limit=kw.get("limit", 20),
        offset=kw.get("offset", 0),
        class_id=kw.get("class_id"),
        target_audience=kw.get("target_audience"),
        priority=kw.get("priority"),
        academic_year_id=kw.get("academic_year_id"),
    )


def _ticket_filters(**kw):
    return SimpleNamespace(
        limit=kw.get("limit", 20),
        offset=kw.get("offset", 0),
        status=kw.get("status"),
        assigned_to=kw.get("assigned_to"),
        student_id=kw.get("student_id"),
        priority=kw.get("priority"),
    )


class TestAnnouncementRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.announcement_repository import (
            AnnouncementRepository,
        )

        self.session = mock_session
        self.repo = AnnouncementRepository(mock_session)

    async def test_create_flushes_and_refreshes(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.create_announcement(
            {
                "school_id": 1,
                "created_by": str(uuid4()),
                "title": "Hi",
                "reaction_count": 0,
                "view_count": 0,
            }
        )
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited_once()
        self.session.refresh.assert_awaited_once()

    async def test_create_does_not_commit(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.create_announcement(
            {
                "school_id": 1,
                "created_by": str(uuid4()),
                "title": "Hi",
                "reaction_count": 0,
                "view_count": 0,
            }
        )
        self.session.commit.assert_not_awaited()

    async def test_increment_view_count_executes(self):
        self.session.execute = AsyncMock(return_value=mock_execute_result(rowcount=1))
        self.session.flush = AsyncMock()
        await self.repo.increment_view_count(announcement_id=3, school_id=1)
        self.session.execute.assert_awaited_once()
        self.session.flush.assert_awaited_once()

    async def test_get_by_id_found(self):
        row = make_announcement_orm(id=9)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_announcement_by_id(9, 1, load_reactions=False)
        assert out is row

    async def test_get_by_id_with_reactions_uses_unique_scalar(self):
        row = make_announcement_orm(id=9)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_announcement_by_id(9, 1, load_reactions=True)
        assert out is row

    async def test_list_announcements(self):
        rows = [make_announcement_orm(id=1), make_announcement_orm(id=2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=rows),
        )
        out = await self.repo.list_announcements(_ann_filters(limit=10, offset=0), 1)
        assert len(out) == 2


class TestTicketRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.ticket_repository import (
            TicketRepository,
        )

        self.session = mock_session
        self.repo = TicketRepository(mock_session)

    async def test_create_flushes(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.create_ticket(
            {
                "school_id": 1,
                "created_by": str(uuid4()),
                "title": "Hello Ticket",
                "ticket_number": "TCK-0001",
                "status": "open",
            }
        )
        self.session.flush.assert_awaited_once()

    async def test_update_returns_row(self):
        row = make_ticket_orm(id=3)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        self.session.flush = AsyncMock()
        out = await self.repo.update_ticket(3, 1, {"title": "New"})
        assert out is row

    async def test_get_ticket_found(self):
        row = make_ticket_orm(id=5)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_ticket_by_id(5, 1)
        assert out is row

    async def test_list_tickets(self):
        rows = [make_ticket_orm(id=1)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=rows),
        )
        out = await self.repo.list_tickets(_ticket_filters(limit=5, offset=0), 1)
        assert len(out) == 1


class TestTicketMessageRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.ticket_message_repository import (
            TicketMessageRepository,
        )

        self.session = mock_session
        self.repo = TicketMessageRepository(mock_session)

    async def test_create_message(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.create_message(
            {
                "school_id": 1,
                "ticket_id": 1,
                "sender_id": str(uuid4()),
                "message": "m",
                "message_type": "user_message",
            }
        )
        self.session.add.assert_called_once()

    async def test_get_messages_for_ticket(self):
        rows = [make_ticket_message_orm(id=1)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=rows),
        )
        out = await self.repo.get_messages_for_ticket(1, 1, include_internal=False)
        assert len(out) == 1

    async def test_get_message_by_id(self):
        row = make_ticket_message_orm(id=2)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_message_by_id(2, 1, 1)
        assert out is row


class TestTicketParticipantRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.ticket_participant_repository import (
            TicketParticipantRepository,
        )

        self.session = mock_session
        self.repo = TicketParticipantRepository(mock_session)

    async def test_add_participant(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.add_participant(
            {
                "school_id": 1,
                "ticket_id": 1,
                "user_id": str(uuid4()),
                "participant_role": "observer",
                "is_active": True,
            }
        )
        self.session.add.assert_called_once()

    async def test_remove_participant(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(rowcount=1),
        )
        self.session.flush = AsyncMock()
        ok = await self.repo.remove_participant(1, str(uuid4()), 1)
        assert ok is True

    async def test_get_participants(self):
        rows = [make_ticket_participant_orm(id=1)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=rows),
        )
        out = await self.repo.get_participants(1, 1)
        assert len(out) == 1

    async def test_get_participant(self):
        row = make_ticket_participant_orm(id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_participant(1, str(uuid4()), 1)
        assert out is row


class TestMessageReactionRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.message_reaction_repository import (
            MessageReactionRepository,
        )

        self.session = mock_session
        self.repo = MessageReactionRepository(mock_session)

    async def test_add_or_update_insert_path(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()
        await self.repo.add_or_update_reaction(1, str(uuid4()), "👍", 1)
        self.session.add.assert_called_once()

    async def test_add_or_update_existing(self):
        existing = make_message_reaction_orm(id=1, reaction="👎")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=existing),
        )
        self.session.flush = AsyncMock()
        out = await self.repo.add_or_update_reaction(1, str(uuid4()), "👍", 1)
        assert out.reaction == "👍"

    async def test_remove_reaction(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(rowcount=1),
        )
        self.session.flush = AsyncMock()
        ok = await self.repo.remove_reaction(1, str(uuid4()), 1)
        assert ok is True

    async def test_get_reactions_for_message(self):
        rows = [make_message_reaction_orm(id=1)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=rows),
        )
        out = await self.repo.get_reactions_for_message(1, 1)
        assert len(out) == 1

    async def test_get_user_reaction(self):
        row = make_message_reaction_orm(id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=row),
        )
        out = await self.repo.get_user_reaction(1, str(uuid4()), 1)
        assert out is row


class TestTicketSequenceRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session: AsyncMock):
        from app.modules.communication.repositories.ticket_sequence_repository import (
            TicketSequenceRepository,
        )

        self.session = mock_session
        self.repo = TicketSequenceRepository(mock_session)

    async def test_next_ticket_number(self):
        seq = make_ticket_sequence_orm(id=1, last_sequence=3)
        self.session.execute = AsyncMock(
            side_effect=[
                mock_execute_result(scalar_one_or_none=seq),
                mock_execute_result(scalar_one_or_none=4),
            ]
        )
        self.session.flush = AsyncMock()
        num = await self.repo.next_ticket_number(1, academic_year_id=5)
        assert "TCK" in num or num.startswith("TCK")

    async def test_get_sequence(self):
        seq = make_ticket_sequence_orm()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=seq),
        )
        out = await self.repo.get_sequence(1, academic_year_id=5)
        assert out is seq
