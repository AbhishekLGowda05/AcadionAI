"""
Communication Models — Re-export Surface

Convenience package that re-exports communication ORM models so callers can do::

    from app.modules.communication.models import (
        Announcement,
        MessageReaction,
        Ticket,
        TicketMessage,
        TicketParticipant,
        TicketNumberSequence,
    )

Import order is deliberate to avoid circular dependency:
- Announcement and MessageReaction share a FK (message_reactions.message_id → announcements.id)
  but imports are guarded by TYPE_CHECKING in each file — no circular risk.
- Ticket → TicketMessage → Ticket back_populates: both use TYPE_CHECKING guards.
- TicketParticipant → Ticket back_populates: same pattern.
"""

from app.modules.communication.models.announcement import Announcement
from app.modules.communication.models.message_reaction import MessageReaction
from app.modules.communication.models.ticket import Ticket
from app.modules.communication.models.ticket_message import TicketMessage
from app.modules.communication.models.ticket_participant import TicketParticipant
from app.modules.communication.models.ticket_sequence import TicketNumberSequence

__all__ = [
    # announcement.py
    "Announcement",
    # message_reaction.py
    "MessageReaction",
    # ticket.py
    "Ticket",
    # ticket_message.py
    "TicketMessage",
    # ticket_participant.py
    "TicketParticipant",
    # ticket_sequence.py
    "TicketNumberSequence",
]
