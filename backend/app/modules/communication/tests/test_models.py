"""
Communication ORM — table metadata checks (no database).
"""

from __future__ import annotations

import app.modules.academic.models.classes  # noqa: F401
import pytest
from sqlalchemy.schema import UniqueConstraint

from app.modules.communication.models.announcement import Announcement
from app.modules.communication.models.message_reaction import MessageReaction
from app.modules.communication.models.ticket import Ticket
from app.modules.communication.models.ticket_message import TicketMessage
from app.modules.communication.models.ticket_participant import TicketParticipant
from app.modules.communication.models.ticket_sequence import TicketNumberSequence

pytestmark = [pytest.mark.unit, pytest.mark.communication]


def test_announcement_table_name() -> None:
    assert Announcement.__tablename__ == "announcements"


def test_ticket_table_name() -> None:
    assert Ticket.__tablename__ == "tickets"


def test_ticket_message_table_name() -> None:
    assert TicketMessage.__tablename__ == "ticket_messages"


def test_ticket_participant_table_name() -> None:
    assert TicketParticipant.__tablename__ == "ticket_participants"


def test_message_reaction_table_name() -> None:
    assert MessageReaction.__tablename__ == "message_reactions"


def test_ticket_sequence_table_name() -> None:
    assert TicketNumberSequence.__tablename__ == "ticket_number_sequences"


def test_announcement_school_id_indexed() -> None:
    assert Announcement.__table__.c.school_id.index is True


def test_ticket_school_id_indexed() -> None:
    assert Ticket.__table__.c.school_id.index is True


def test_ticket_message_ticket_id_indexed() -> None:
    assert TicketMessage.__table__.c.ticket_id.index is True


def test_message_reaction_message_id_indexed() -> None:
    assert MessageReaction.__table__.c.message_id.index is True


def test_message_reaction_user_id_indexed() -> None:
    assert MessageReaction.__table__.c.user_id.index is True


def test_ticket_participant_ticket_id_indexed() -> None:
    assert TicketParticipant.__table__.c.ticket_id.index is True


def test_ticket_number_sequence_academic_year_indexed() -> None:
    assert TicketNumberSequence.__table__.c.academic_year_id.index is True


def test_ticket_unique_number_per_school_constraint() -> None:
    assert any(isinstance(c, UniqueConstraint) for c in Ticket.__table__.constraints)
