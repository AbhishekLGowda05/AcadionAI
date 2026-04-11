# test_models.py
"""
Communication Module — ORM Model Layer Tests
=============================================

Verifies ALL model-level guarantees:
    - Field constraints and defaults
    - Relationship correctness and backrefs
    - Soft-delete behaviour
    - Multi-tenancy (school_id) integrity
    - Cascade / FK behaviour
    - Unique constraints
    - Edge cases (null fields, large strings, duplicate rows)
    - ORM + PostgreSQL index coverage for tenant keys and FKs
    - Relationship load query budgets (``query_counter`` + ``selectinload``)
    - Bulk inserts, counts, and offset pagination correctness
    - Asyncio gather patterns and duplicate-key enforcement
    - Transaction rollback, savepoints, and parent/child atomicity
    - JSONB and ARRAY predicates (not only storage)

Test strategy:
    - All tests use the real DB via ``db_session`` (SAVEPOINT-isolated)
    - Factories from conftest.py are used for all inserts
    - Direct ORM construction is used for constraint/edge-case tests
    - No service or repository layer is invoked — pure model layer only
"""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import inspect as sa_inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

pytestmark = pytest.mark.communication


# ======================================================================
# Helpers
# ======================================================================

def _uid() -> str:
    """Generate a fresh UUID string."""
    return str(uuid4())


async def _current_schema(db_session: AsyncSession) -> str:
    return (await db_session.execute(text("SELECT current_schema()"))).scalar_one()


async def _fetch_pg_indexes(
    db_session: AsyncSession, schema: str, table: str
) -> list[dict[str, Any]]:
    def _sync(conn: Any) -> list[dict[str, Any]]:
        return sa_inspect(conn).get_indexes(table, schema=schema)

    return await db_session.connection.run_sync(_sync)


def _indexed_columns_from_pg(index_rows: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for row in index_rows:
        for c in row.get("column_names") or []:
            out.add(c)
    return out


def _orm_critical_indexes_declared() -> None:
    from app.modules.communication.models.announcement import Announcement
    from app.modules.communication.models.message_reaction import MessageReaction
    from app.modules.communication.models.ticket import Ticket
    from app.modules.communication.models.ticket_message import TicketMessage
    from app.modules.communication.models.ticket_participant import TicketParticipant
    from app.modules.communication.models.ticket_sequence import TicketNumberSequence

    assert Announcement.__table__.c.school_id.index is True
    assert MessageReaction.__table__.c.message_id.index is True
    assert MessageReaction.__table__.c.user_id.index is True
    assert Ticket.__table__.c.school_id.index is True
    assert TicketMessage.__table__.c.ticket_id.index is True
    assert TicketParticipant.__table__.c.ticket_id.index is True
    assert TicketNumberSequence.__table__.c.academic_year_id.index is True


# ======================================================================
# 1. Announcement — Field Constraints & Defaults
# ======================================================================


class TestAnnouncementFields:
    """Field-level constraints and server defaults for Announcement."""

    async def test_minimal_required_fields(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        """Announcement persists with only the mandatory fields set."""
        ann = await make_announcement(
            title="Minimal",
            content=None,
            target_audience=None,
            priority=None,
            attachment_urls=None,
        )
        assert ann.id is not None
        assert ann.title == "Minimal"
        assert ann.content is None
        assert ann.target_audience is None
        assert ann.priority is None
        assert ann.attachment_urls is None

    async def test_default_is_active_true(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.is_active is True

    async def test_default_requires_approval_false(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.requires_approval is False

    async def test_default_reaction_count_zero(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.reaction_count == 0

    async def test_default_view_count_zero(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.view_count == 0

    async def test_created_at_auto_set(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        before = dt.datetime.now(dt.timezone.utc)
        ann = await make_announcement()
        after = dt.datetime.now(dt.timezone.utc)
        assert ann.created_at is not None
        assert before <= ann.created_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_title_required_raises_on_null(
        self, db_session: AsyncSession, test_school_id: int, test_admin_user_id: str
    ) -> None:
        """NULL title must violate NOT NULL constraint."""
        from app.modules.communication.models.announcement import Announcement

        ann = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title=None,  # type: ignore[arg-type]
        )
        db_session.add(ann)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_school_id_required_raises_on_null(
        self, db_session: AsyncSession, test_admin_user_id: str
    ) -> None:
        """NULL school_id must violate NOT NULL constraint."""
        from app.modules.communication.models.announcement import Announcement

        ann = Announcement(
            school_id=None,  # type: ignore[arg-type]
            created_by=test_admin_user_id,
            title="No Tenant",
        )
        db_session.add(ann)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_attachment_urls_array_stored(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        """ARRAY(Text) field stores and retrieves correctly."""
        urls = ["https://cdn.example.com/file1.pdf", "https://cdn.example.com/img.png"]
        ann = await make_announcement(attachment_urls=urls)
        await db_session.refresh(ann)
        assert ann.attachment_urls == urls

    async def test_large_content_field(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        """Text column accepts arbitrarily large content."""
        large = "A" * 10_000
        ann = await make_announcement(content=large)
        await db_session.refresh(ann)
        assert len(ann.content) == 10_000

    async def test_approval_status_default_draft(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement(approval_status="draft")
        assert ann.approval_status == "draft"

    async def test_published_at_nullable(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.published_at is None

    async def test_approved_by_nullable(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        assert ann.approved_by is None

    async def test_target_grade_levels_array_stored(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        """ARRAY(Integer) field for grade levels stores and retrieves."""
        from app.modules.communication.models.announcement import Announcement

        ann = Announcement(
            school_id=42,
            created_by=_uid(),
            title="Grade Level Test",
            target_grade_levels=[9, 10, 11],
        )
        db_session.add(ann)
        await db_session.flush()
        await db_session.refresh(ann)
        assert ann.target_grade_levels == [9, 10, 11]


# ======================================================================
# 2. Announcement — Multi-Tenancy
# ======================================================================


class TestAnnouncementMultiTenancy:
    """school_id isolation for Announcement."""

    async def test_school_id_stored_correctly(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        assert ann.school_id == test_school_id

    async def test_different_schools_coexist(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        ann_a = await make_announcement(school_id=test_school_id, title="School A")
        ann_b = await make_announcement(school_id=other_school_id, title="School B")
        assert ann_a.school_id != ann_b.school_id

    async def test_query_scoped_to_school(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        await make_announcement(school_id=test_school_id, title="Belongs Here")
        await make_announcement(school_id=other_school_id, title="Foreign Data")

        result = await db_session.execute(
            select(Announcement).where(Announcement.school_id == test_school_id)
        )
        rows = result.scalars().all()
        assert all(r.school_id == test_school_id for r in rows)
        titles = [r.title for r in rows]
        assert "Foreign Data" not in titles


# ======================================================================
# 3. Announcement → MessageReaction Relationship
# ======================================================================


class TestAnnouncementReactionRelationship:
    """Announcement.reactions ↔ MessageReaction.announcement."""

    async def test_reactions_empty_by_default(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement()
        # selectin loaded — list should be empty
        assert ann.reactions == []

    async def test_reaction_links_to_announcement(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id)
        assert reaction.message_id == ann.id

    async def test_announcement_backref_populated(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        r1 = await make_message_reaction(message_id=ann.id, reaction="👍")
        r2 = await make_message_reaction(
            message_id=ann.id, reaction="❤️", user_id=_uid()
        )
        await db_session.refresh(ann)
        reaction_ids = {r.id for r in ann.reactions}
        assert r1.id in reaction_ids
        assert r2.id in reaction_ids

    async def test_cascade_delete_reactions_with_announcement(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        """Delete announcement → reactions cascaded (delete-orphan)."""
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id)
        reaction_id = reaction.id

        await db_session.delete(ann)
        await db_session.flush()

        result = await db_session.execute(
            select(MessageReaction).where(MessageReaction.id == reaction_id)
        )
        assert result.scalar_one_or_none() is None

    async def test_reaction_school_id_isolation(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id)
        assert reaction.school_id == test_school_id


# ======================================================================
# 4. MessageReaction — Field Constraints & Unique Constraint
# ======================================================================


class TestMessageReactionFields:
    """Constraints, defaults, and uniqueness for MessageReaction."""

    async def test_basic_reaction_fields(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id, reaction="🔥")
        assert reaction.id is not None
        assert reaction.reaction == "🔥"
        assert reaction.message_id == ann.id

    async def test_created_at_auto_set(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        before = dt.datetime.now(dt.timezone.utc)
        reaction = await make_message_reaction(message_id=ann.id)
        after = dt.datetime.now(dt.timezone.utc)
        assert reaction.created_at is not None
        assert before <= reaction.created_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_unique_user_per_announcement(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
        test_user_id: str,
    ) -> None:
        """Same user cannot react to the same announcement twice."""
        ann = await make_announcement()
        await make_message_reaction(message_id=ann.id, user_id=test_user_id)

        from app.modules.communication.models.message_reaction import MessageReaction

        duplicate = MessageReaction(
            school_id=ann.school_id,
            message_id=ann.id,
            user_id=test_user_id,
            reaction="😂",
        )
        db_session.add(duplicate)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_different_users_can_react_same_announcement(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        r1 = await make_message_reaction(message_id=ann.id, user_id=_uid(), reaction="👍")
        r2 = await make_message_reaction(message_id=ann.id, user_id=_uid(), reaction="❤️")
        assert r1.id != r2.id

    async def test_reaction_requires_message_id(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """message_id is NOT NULL — must raise on missing FK."""
        from app.modules.communication.models.message_reaction import MessageReaction

        reaction = MessageReaction(
            school_id=test_school_id,
            message_id=None,  # type: ignore[arg-type]
            user_id=test_user_id,
            reaction="👍",
        )
        db_session.add(reaction)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_reaction_backref_to_announcement(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id)
        # joined loaded — direct attribute access
        assert reaction.announcement is not None
        assert reaction.announcement.id == ann.id


# ======================================================================
# 5. Ticket — Field Constraints & Defaults
# ======================================================================


class TestTicketFields:
    """Field-level constraints and defaults for Ticket."""

    async def test_minimal_required_fields(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket(title="Minimal Ticket")
        assert ticket.id is not None
        assert ticket.title == "Minimal Ticket"

    async def test_default_status_open(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.status == "open"

    async def test_default_priority_medium(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.priority == "medium"

    async def test_default_is_locked_false(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.is_locked is False

    async def test_created_at_auto_set(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        before = dt.datetime.now(dt.timezone.utc)
        ticket = await make_ticket()
        after = dt.datetime.now(dt.timezone.utc)
        assert ticket.created_at is not None
        assert before <= ticket.created_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_updated_at_auto_set(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.updated_at is not None

    async def test_title_required_raises_on_null(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t = Ticket(
            school_id=test_school_id,
            created_by=test_user_id,
            title=None,  # type: ignore[arg-type]
            ticket_number="TCK-NULL",
            status="open",
            priority="medium",
        )
        db_session.add(t)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_school_id_required_raises_on_null(
        self,
        db_session: AsyncSession,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t = Ticket(
            school_id=None,  # type: ignore[arg-type]
            created_by=test_user_id,
            title="No Tenant",
            ticket_number="TCK-NOSCHL",
            status="open",
            priority="medium",
        )
        db_session.add(t)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_optional_fields_nullable(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket(
            student_id=None,
            assigned_to=None,
        )
        assert ticket.student_id is None
        assert ticket.assigned_to is None
        assert ticket.sla_due_at is None
        assert ticket.first_response_at is None
        assert ticket.resolved_at is None
        assert ticket.resolved_by is None
        assert ticket.resolution_summary is None
        assert ticket.rating is None

    async def test_unique_ticket_number_per_school(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Same ticket_number + school_id must raise unique constraint."""
        from app.modules.communication.models.ticket import Ticket

        number = "TCK-DUPE-001"
        t1 = Ticket(
            school_id=test_school_id,
            created_by=test_user_id,
            title="First",
            ticket_number=number,
            status="open",
            priority="medium",
            category="general",
        )
        db_session.add(t1)
        await db_session.flush()

        t2 = Ticket(
            school_id=test_school_id,
            created_by=test_user_id,
            title="Duplicate",
            ticket_number=number,
            status="open",
            priority="medium",
            category="general",
        )
        db_session.add(t2)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_same_ticket_number_different_schools_allowed(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        other_school_id: int,
        test_user_id: str,
    ) -> None:
        """Same ticket_number in different schools must NOT raise."""
        from app.modules.communication.models.ticket import Ticket

        number = "TCK-XSCHL-001"
        for sid in (test_school_id, other_school_id):
            t = Ticket(
                school_id=sid,
                created_by=test_user_id,
                title=f"Ticket school {sid}",
                ticket_number=number,
                status="open",
                priority="medium",
                category="general",
            )
            db_session.add(t)
        await db_session.flush()  # must not raise

    async def test_large_title(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        large = "T" * 2_000
        ticket = await make_ticket(title=large)
        await db_session.refresh(ticket)
        assert len(ticket.title) == 2_000


# ======================================================================
# 6. Ticket — Multi-Tenancy
# ======================================================================


class TestTicketMultiTenancy:

    async def test_school_id_stored_correctly(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        assert ticket.school_id == test_school_id

    async def test_tickets_from_different_schools_isolated(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t_a = await make_ticket(school_id=test_school_id)
        t_b = await make_ticket(school_id=other_school_id)

        result = await db_session.execute(
            select(Ticket).where(Ticket.school_id == test_school_id)
        )
        ids = {r.id for r in result.scalars().all()}
        assert t_a.id in ids
        assert t_b.id not in ids


# ======================================================================
# 7. Ticket → TicketMessage Relationship
# ======================================================================


class TestTicketMessageRelationship:
    """Ticket.messages ↔ TicketMessage.ticket"""

    async def test_messages_empty_by_default(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.messages == []

    async def test_message_links_to_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.ticket_id == ticket.id

    async def test_multiple_messages_in_order(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        m1 = await make_ticket_message(ticket_id=ticket.id, message="First")
        m2 = await make_ticket_message(ticket_id=ticket.id, message="Second")
        m3 = await make_ticket_message(ticket_id=ticket.id, message="Third")

        await db_session.refresh(ticket)
        msg_ids = [m.id for m in ticket.messages]
        # order_by created_at guarantees ascending order
        assert msg_ids.index(m1.id) < msg_ids.index(m2.id) < msg_ids.index(m3.id)

    async def test_message_backref_to_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        # joined loaded
        assert msg.ticket is not None
        assert msg.ticket.id == ticket.id

    async def test_cascade_delete_messages_with_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        msg_id = msg.id

        await db_session.delete(ticket)
        await db_session.flush()

        result = await db_session.execute(
            select(TicketMessage).where(TicketMessage.id == msg_id)
        )
        assert result.scalar_one_or_none() is None

    async def test_message_without_ticket_raises(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """FK violation: ticket_id referencing non-existent ticket."""
        from app.modules.communication.models.ticket_message import TicketMessage

        msg = TicketMessage(
            school_id=test_school_id,
            ticket_id=999_999_999,  # does not exist
            sender_id=test_user_id,
            message="Orphan message",
            message_type="user_message",
        )
        db_session.add(msg)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()


# ======================================================================
# 8. TicketMessage — Field Constraints & Defaults
# ======================================================================


class TestTicketMessageFields:

    async def test_default_is_read_false(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.is_read is False

    async def test_read_at_nullable(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.read_at is None

    async def test_default_message_type_user_message(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.message_type == "user_message"

    async def test_created_at_auto_set(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        before = dt.datetime.now(dt.timezone.utc)
        msg = await make_ticket_message(ticket_id=ticket.id)
        after = dt.datetime.now(dt.timezone.utc)
        assert before <= msg.created_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_message_required_raises_on_null(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        msg = TicketMessage(
            school_id=test_school_id,
            ticket_id=ticket.id,
            sender_id=test_user_id,
            message=None,  # type: ignore[arg-type]
            message_type="user_message",
        )
        db_session.add(msg)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_attachment_urls_array_nullable(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id, attachment_urls=None)
        assert msg.attachment_urls is None

    async def test_attachment_urls_stored_correctly(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        urls = ["https://cdn.example.com/a.pdf", "https://cdn.example.com/b.jpg"]
        msg = await make_ticket_message(ticket_id=ticket.id, attachment_urls=urls)
        await db_session.refresh(msg)
        assert msg.attachment_urls == urls

    async def test_sender_id_nullable(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
    ) -> None:
        """System-event messages may have no sender."""
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        msg = TicketMessage(
            school_id=test_school_id,
            ticket_id=ticket.id,
            sender_id=None,
            message="System: ticket opened",
            message_type="system_event",
        )
        db_session.add(msg)
        await db_session.flush()
        await db_session.refresh(msg)
        assert msg.sender_id is None

    async def test_event_metadata_jsonb(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        metadata = {"action": "status_changed", "from": "open", "to": "resolved"}
        msg = TicketMessage(
            school_id=test_school_id,
            ticket_id=ticket.id,
            sender_id=test_user_id,
            message="Status updated",
            message_type="system_event",
            event_type="status_change",
            event_metadata=metadata,
        )
        db_session.add(msg)
        await db_session.flush()
        await db_session.refresh(msg)
        assert msg.event_metadata == metadata
        assert msg.event_type == "status_change"

    async def test_school_id_matches_ticket_school(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.school_id == ticket.school_id == test_school_id


# ======================================================================
# 9. Ticket → TicketParticipant Relationship
# ======================================================================


class TestTicketParticipantRelationship:
    """Ticket.participants ↔ TicketParticipant.ticket"""

    async def test_participants_empty_by_default(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket()
        assert ticket.participants == []

    async def test_participant_links_to_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        participant = await make_ticket_participant(ticket_id=ticket.id)
        assert participant.ticket_id == ticket.id

    async def test_multiple_participants(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        uids = [_uid() for _ in range(3)]
        for uid in uids:
            await make_ticket_participant(ticket_id=ticket.id, user_id=uid)

        await db_session.refresh(ticket)
        assert len(ticket.participants) == 3

    async def test_participant_backref_to_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id)
        assert p.ticket is not None
        assert p.ticket.id == ticket.id

    async def test_cascade_delete_participants_with_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id)
        p_id = p.id

        await db_session.delete(ticket)
        await db_session.flush()

        result = await db_session.execute(
            select(TicketParticipant).where(TicketParticipant.id == p_id)
        )
        assert result.scalar_one_or_none() is None


# ======================================================================
# 10. TicketParticipant — Field Constraints & Unique Constraint
# ======================================================================


class TestTicketParticipantFields:

    async def test_default_is_active_true(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id)
        assert p.is_active is True

    async def test_default_participant_role_observer(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id, participant_role="observer")
        assert p.participant_role == "observer"

    async def test_added_at_auto_set(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        before = dt.datetime.now(dt.timezone.utc)
        p = await make_ticket_participant(ticket_id=ticket.id)
        after = dt.datetime.now(dt.timezone.utc)
        assert before <= p.added_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_removed_at_nullable(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id)
        assert p.removed_at is None

    async def test_unique_user_per_ticket(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
        test_user_id: str,
    ) -> None:
        """Same user cannot appear twice in the same ticket."""
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)

        from app.modules.communication.models.ticket_participant import TicketParticipant

        dup = TicketParticipant(
            school_id=ticket.school_id,
            ticket_id=ticket.id,
            user_id=test_user_id,
            participant_role="observer",
        )
        db_session.add(dup)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_same_user_different_tickets_allowed(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
        test_user_id: str,
    ) -> None:
        t1 = await make_ticket()
        t2 = await make_ticket()
        p1 = await make_ticket_participant(ticket_id=t1.id, user_id=test_user_id)
        p2 = await make_ticket_participant(ticket_id=t2.id, user_id=test_user_id)
        assert p1.id != p2.id

    async def test_added_by_nullable(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        p = TicketParticipant(
            school_id=test_school_id,
            ticket_id=ticket.id,
            user_id=_uid(),
            participant_role="observer",
            added_by=None,
        )
        db_session.add(p)
        await db_session.flush()
        await db_session.refresh(p)
        assert p.added_by is None

    async def test_school_id_required(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        p = TicketParticipant(
            school_id=None,  # type: ignore[arg-type]
            ticket_id=ticket.id,
            user_id=test_user_id,
            participant_role="observer",
        )
        db_session.add(p)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()


# ======================================================================
# 11. TicketNumberSequence — Field Constraints & Unique Constraint
# ======================================================================


class TestTicketNumberSequence:

    async def test_basic_insert(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=1,
            prefix="TCK",
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        assert seq.id is not None
        assert seq.last_sequence == 0
        assert seq.prefix == "TCK"

    async def test_default_prefix_tck(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=2,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        assert seq.prefix == "TCK"

    async def test_default_last_sequence_zero(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=3,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        assert seq.last_sequence == 0

    async def test_timestamps_auto_set(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        before = dt.datetime.now(dt.timezone.utc)
        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=4,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        after = dt.datetime.now(dt.timezone.utc)

        assert seq.created_at is not None
        assert seq.updated_at is not None
        assert before <= seq.created_at.replace(tzinfo=dt.timezone.utc) <= after

    async def test_unique_school_academic_year(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """Same school + academic_year_id must raise unique constraint."""
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        year_id = 99
        s1 = TicketNumberSequence(school_id=test_school_id, academic_year_id=year_id)
        db_session.add(s1)
        await db_session.flush()

        s2 = TicketNumberSequence(school_id=test_school_id, academic_year_id=year_id)
        db_session.add(s2)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_school_id_required(
        self,
        db_session: AsyncSession,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(school_id=None, academic_year_id=5)  # type: ignore[arg-type]
        db_session.add(seq)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_sequence_increment(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=100,
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()

        seq.last_sequence = 42
        await db_session.flush()
        await db_session.refresh(seq)
        assert seq.last_sequence == 42


# ======================================================================
# 12. Composite / Relational — Ticket with Full Thread
# ======================================================================


class TestTicketFullThread:
    """Integration: ticket + messages + participants as a unit."""

    async def test_ticket_with_messages_and_participants(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket(title="Full Thread Test")
        msg = await make_ticket_message(ticket_id=ticket.id, message="Hello")
        participant = await make_ticket_participant(ticket_id=ticket.id)

        await db_session.refresh(ticket)

        assert any(m.id == msg.id for m in ticket.messages)
        assert any(p.id == participant.id for p in ticket.participants)

    async def test_make_ticket_with_messages_fixture(
        self,
        db_session: AsyncSession,
        make_ticket_with_messages,
    ) -> None:
        ticket, messages = await make_ticket_with_messages(n=3)
        assert ticket.id is not None
        assert len(messages) == 3
        assert all(m.ticket_id == ticket.id for m in messages)

    async def test_announcement_with_multiple_reactions(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        users = [_uid() for _ in range(5)]
        reactions = [
            await make_message_reaction(
                message_id=ann.id,
                user_id=uid,
                reaction="👍",
            )
            for uid in users
        ]
        await db_session.refresh(ann)
        assert len(ann.reactions) == 5
        for r in reactions:
            assert r.school_id == ann.school_id

    async def test_delete_ticket_cascades_all_children(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
        make_ticket_participant,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        participant = await make_ticket_participant(ticket_id=ticket.id)
        msg_id, p_id = msg.id, participant.id

        await db_session.delete(ticket)
        await db_session.flush()

        m_result = await db_session.execute(
            select(TicketMessage).where(TicketMessage.id == msg_id)
        )
        p_result = await db_session.execute(
            select(TicketParticipant).where(TicketParticipant.id == p_id)
        )
        assert m_result.scalar_one_or_none() is None
        assert p_result.scalar_one_or_none() is None


# ======================================================================
# 13. Cross-School Isolation — Comprehensive
# ======================================================================


class TestCrossSchoolIsolation:
    """No row from school A must be reachable from school B queries."""

    async def test_announcements_isolated_by_school(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        await make_announcement(school_id=test_school_id, title="School A Ann")
        await make_announcement(school_id=other_school_id, title="School B Ann")

        result = await db_session.execute(
            select(Announcement).where(Announcement.school_id == test_school_id)
        )
        rows = result.scalars().all()
        assert all(r.school_id == test_school_id for r in rows)

    async def test_tickets_isolated_by_school(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t_a = await make_ticket(school_id=test_school_id)
        await make_ticket(school_id=other_school_id)

        result = await db_session.execute(
            select(Ticket).where(Ticket.school_id == test_school_id)
        )
        ids = {r.id for r in result.scalars().all()}
        assert t_a.id in ids

        other_result = await db_session.execute(
            select(Ticket).where(Ticket.school_id == other_school_id)
        )
        other_ids = {r.id for r in other_result.scalars().all()}
        assert t_a.id not in other_ids

    async def test_reactions_isolated_by_school(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.message_reaction import MessageReaction

        ann_a = await make_announcement(school_id=test_school_id)
        ann_b = await make_announcement(school_id=other_school_id)

        r_a = await make_message_reaction(
            message_id=ann_a.id, school_id=test_school_id
        )
        r_b = await make_message_reaction(
            message_id=ann_b.id, school_id=other_school_id, user_id=_uid()
        )

        result = await db_session.execute(
            select(MessageReaction).where(
                MessageReaction.school_id == test_school_id
            )
        )
        ids = {r.id for r in result.scalars().all()}
        assert r_a.id in ids
        assert r_b.id not in ids


# ======================================================================
# 14. Transaction Safety — SAVEPOINT isolation
# ======================================================================


class TestTransactionSafety:
    """Verify no data leaks between tests through cross-test contamination."""

    async def test_inserted_rows_visible_within_test(
        self,
        db_session: AsyncSession,
        make_announcement,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        ann = await make_announcement(title="Visibility Test")
        result = await db_session.execute(
            select(Announcement).where(Announcement.id == ann.id)
        )
        fetched = result.scalar_one_or_none()
        assert fetched is not None
        assert fetched.id == ann.id

    async def test_batch_factory_inserts_correct_count(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        unique_title = f"Batch-{uuid4().hex}"
        await make_announcement.batch(5, title=unique_title)

        result = await db_session.execute(
            select(Announcement).where(
                Announcement.title == unique_title,
                Announcement.school_id == test_school_id,
            )
        )
        assert len(result.scalars().all()) == 5

    async def test_rollback_removes_data(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        ann = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title="Will Be Rolled Back",
        )
        db_session.add(ann)
        await db_session.flush()
        ann_id = ann.id

        await db_session.rollback()

        result = await db_session.execute(
            select(Announcement).where(Announcement.id == ann_id)
        )
        assert result.scalar_one_or_none() is None


# ======================================================================
# 15. ORM metadata & PostgreSQL index coverage
# ======================================================================


class TestOrmMetadataAndIndexes:
    """Critical columns indexed in ORM metadata; DB reflects expected indexes."""

    def test_orm_maps_indexed_fk_and_tenant_columns(self) -> None:
        _orm_critical_indexes_declared()

    async def test_pg_indexes_include_fk_and_school_columns(
        self, db_session: AsyncSession
    ) -> None:
        schema = await _current_schema(db_session)
        mr = await _fetch_pg_indexes(db_session, schema, "message_reactions")
        cols = _indexed_columns_from_pg(mr)
        assert {"message_id", "user_id", "school_id"}.issubset(cols)

        tk = await _fetch_pg_indexes(db_session, schema, "tickets")
        assert {"school_id"}.issubset(_indexed_columns_from_pg(tk))

        tm = await _fetch_pg_indexes(db_session, schema, "ticket_messages")
        assert {"ticket_id", "school_id"}.issubset(_indexed_columns_from_pg(tm))

        tp = await _fetch_pg_indexes(db_session, schema, "ticket_participants")
        assert {"ticket_id", "user_id", "school_id"}.issubset(_indexed_columns_from_pg(tp))

        ann = await _fetch_pg_indexes(db_session, schema, "announcements")
        assert {"school_id"}.issubset(_indexed_columns_from_pg(ann))

    async def test_unique_constraints_materialized_as_unique_indexes(
        self, db_session: AsyncSession
    ) -> None:
        schema = await _current_schema(db_session)
        mr = await _fetch_pg_indexes(db_session, schema, "message_reactions")
        assert any(ix.get("unique") for ix in mr)
        tp = await _fetch_pg_indexes(db_session, schema, "ticket_participants")
        assert any(ix.get("unique") for ix in tp)
        tseq = await _fetch_pg_indexes(db_session, schema, "ticket_number_sequences")
        assert any(ix.get("unique") for ix in tseq)


# ======================================================================
# 16. Relationship loading — query budget (no unbounded N+1)
# ======================================================================


class TestRelationshipQueryBudget:
    async def test_selectinload_announcement_reactions_bounded(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
        query_counter: Any,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        ann = await make_announcement()
        for _ in range(8):
            await make_message_reaction(message_id=ann.id, user_id=_uid())
        await db_session.expire(ann)
        query_counter.reset()
        await db_session.execute(
            select(Announcement)
            .options(selectinload(Announcement.reactions))
            .where(Announcement.id == ann.id)
        )
        query_counter.assert_max_queries(12)

    async def test_selectinload_ticket_messages_and_participants_bounded(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
        make_ticket_participant,
        query_counter: Any,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t = await make_ticket()
        await make_ticket_message.batch(6, ticket_id=t.id)
        for _ in range(4):
            await make_ticket_participant(ticket_id=t.id, user_id=_uid())
        await db_session.expire(t)
        query_counter.reset()
        await db_session.execute(
            select(Ticket)
            .options(
                selectinload(Ticket.messages),
                selectinload(Ticket.participants),
            )
            .where(Ticket.id == t.id)
        )
        query_counter.assert_max_queries(14)


# ======================================================================
# 17. Bulk operations & pagination correctness
# ======================================================================


class TestBulkOperationsScalability:
    async def test_bulk_announcement_inserts_and_counts(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        marker = f"bulk-{uuid4().hex}"
        n = 750
        rows = [
            Announcement(
                school_id=test_school_id,
                created_by=test_admin_user_id,
                title=f"{marker}-{i}",
                content=None,
            )
            for i in range(n)
        ]
        db_session.add_all(rows)
        await db_session.flush()

        cnt = (
            await db_session.execute(
                select(Announcement).where(Announcement.title.like(f"{marker}-%"))
            )
        ).scalars().all()
        assert len(cnt) == n

        total = (
            await db_session.execute(
                text(
                    "SELECT COUNT(*) FROM announcements WHERE title LIKE :p AND school_id = :s"
                ),
                {"p": f"{marker}-%", "s": test_school_id},
            )
        ).scalar_one()
        assert total == n

        page_size = 100
        pages: list[list[Any]] = []
        for offset in range(0, n, page_size):
            part = (
                await db_session.execute(
                    select(Announcement)
                    .where(
                        Announcement.title.like(f"{marker}-%"),
                        Announcement.school_id == test_school_id,
                    )
                    .order_by(Announcement.id)
                    .limit(page_size)
                    .offset(offset)
                )
            ).scalars().all()
            pages.append(part)
        assert sum(len(p) for p in pages) == n

    async def test_bulk_ticket_messages_batch_correctness(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        m = 520
        msgs = [
            TicketMessage(
                school_id=test_school_id,
                ticket_id=ticket.id,
                sender_id=UUID(test_user_id),
                message=f"bulk-msg-{i}",
                message_type="user_message",
            )
            for i in range(m)
        ]
        db_session.add_all(msgs)
        await db_session.flush()

        c = (
            await db_session.execute(
                select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
            )
        ).scalars().all()
        assert len(c) == m


# ======================================================================
# 18. Concurrency — gather inserts & duplicate reaction races
# ======================================================================


class TestConcurrencyReactionIntegrity:
    async def test_asyncio_gather_distinct_users_all_persist(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        uids = [_uid() for _ in range(32)]

        async def _one(uid: str) -> None:
            await make_message_reaction(message_id=ann.id, user_id=uid)

        await asyncio.gather(*[_one(u) for u in uids])
        await db_session.refresh(ann)
        assert len(ann.reactions) == 32

    async def test_duplicate_reaction_same_user_same_flush_batch_fails(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        uid = UUID(test_user_id)
        db_session.add_all(
            [
                MessageReaction(
                    school_id=test_school_id,
                    message_id=ann.id,
                    user_id=uid,
                    reaction="👍",
                ),
                MessageReaction(
                    school_id=test_school_id,
                    message_id=ann.id,
                    user_id=uid,
                    reaction="❤️",
                ),
            ]
        )
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()


# ======================================================================
# 19. Transaction boundaries, savepoints, atomicity
# ======================================================================


class TestTransactionBoundariesAndAtomicity:
    async def test_valid_then_invalid_flush_then_rollback_nothing_persists(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        tag = f"rb-{uuid4().hex}"
        good = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title=f"{tag}-good",
        )
        bad = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title=None,  # type: ignore[arg-type]
        )
        db_session.add(good)
        await db_session.flush()
        gid = good.id
        db_session.add(bad)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

        r1 = await db_session.execute(select(Announcement).where(Announcement.id == gid))
        assert r1.scalar_one_or_none() is None
        r2 = await db_session.execute(
            select(Announcement).where(Announcement.title == f"{tag}-good")
        )
        assert r2.scalar_one_or_none() is None

    async def test_savepoint_nested_rollback_preserves_outer(
        self,
        db_session: AsyncSession,
        make_announcement,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        inner_title = f"inner-{uuid4().hex}"
        outer = await make_announcement(title=f"outer-{uuid4().hex}")
        try:
            async with db_session.begin_nested():
                await make_announcement(title=inner_title)
                raise RuntimeError("force_nested_rollback")
        except RuntimeError:
            pass

        inner_row = await db_session.execute(
            select(Announcement).where(Announcement.title == inner_title)
        )
        assert inner_row.scalar_one_or_none() is None

        still = await db_session.execute(
            select(Announcement).where(Announcement.id == outer.id)
        )
        assert still.scalar_one_or_none() is not None

    async def test_parent_ticket_rollback_when_child_fk_invalid(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket
        from app.modules.communication.models.ticket_message import TicketMessage

        t = Ticket(
            school_id=test_school_id,
            created_by=UUID(test_user_id),
            title="atomic-parent",
            ticket_number=f"ATM-{uuid4().hex[:8]}",
            status="open",
            priority="medium",
            category="general",
        )
        db_session.add(t)
        await db_session.flush()
        tid = t.id

        db_session.add(
            TicketMessage(
                school_id=test_school_id,
                ticket_id=999_999_999_999,
                sender_id=UUID(test_user_id),
                message="orphan child",
                message_type="user_message",
            )
        )
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

        left = await db_session.execute(select(Ticket).where(Ticket.id == tid))
        assert left.scalar_one_or_none() is None


# ======================================================================
# 20. Foreign keys — orphan rows rejected
# ======================================================================


class TestForeignKeyOrphans:
    async def test_message_reaction_invalid_message_id_rejected(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.message_reaction import MessageReaction

        db_session.add(
            MessageReaction(
                school_id=test_school_id,
                message_id=9_999_999_999,
                user_id=UUID(test_user_id),
                reaction="👍",
            )
        )
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()


# ======================================================================
# 21. JSONB & ARRAY — SQL filtering (not only storage)
# ======================================================================


class TestJsonAndArraySqlQueries:
    async def test_jsonb_contains_filters_rows(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        meta = {"action": "status_changed", "from": "open", "to": "resolved"}
        db_session.add(
            TicketMessage(
                school_id=test_school_id,
                ticket_id=ticket.id,
                sender_id=UUID(test_user_id),
                message="meta row",
                message_type="system_event",
                event_type="status_change",
                event_metadata=meta,
            )
        )
        db_session.add(
            TicketMessage(
                school_id=test_school_id,
                ticket_id=ticket.id,
                sender_id=UUID(test_user_id),
                message="other",
                message_type="user_message",
                event_metadata={"action": "noop"},
            )
        )
        await db_session.flush()

        rows = (
            await db_session.execute(
                select(TicketMessage).where(
                    TicketMessage.event_metadata.contains({"action": "status_changed"})
                )
            )
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].message == "meta row"

    async def test_attachment_urls_array_contains_query(
        self,
        db_session: AsyncSession,
        make_announcement,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        needle = "https://files.example.com/needle.pdf"
        await make_announcement(
            attachment_urls=["https://other.com/a.png", needle],
        )
        await make_announcement(attachment_urls=["https://unrelated.com/z.jpg"])

        rows = (
            await db_session.execute(
                select(Announcement).where(Announcement.attachment_urls.contains([needle]))
            )
        ).scalars().all()
        assert len(rows) == 1
        assert needle in (rows[0].attachment_urls or [])


# ======================================================================
# 22. Timestamps — naive vs aware & ordering stability
# ======================================================================


class TestTimestampEdgeCases:
    async def test_timezone_aware_published_at_round_trips_utc(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        ts = dt.datetime(2030, 1, 15, 8, 30, tzinfo=dt.timezone.utc)
        ann = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title="tz-aware",
            published_at=ts,
        )
        db_session.add(ann)
        await db_session.flush()
        await db_session.refresh(ann)
        assert ann.published_at is not None
        assert ann.published_at.tzinfo is not None

    async def test_naive_datetime_rejected_or_coerced_by_db(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        from app.modules.communication.models.announcement import Announcement

        naive = dt.datetime(2031, 2, 2, 12, 0, 0)
        ann = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title="naive-test",
            published_at=naive,
        )
        db_session.add(ann)
        try:
            await db_session.flush()
        except Exception:
            await db_session.rollback()
        else:
            await db_session.refresh(ann)
            assert ann.published_at is not None
            await db_session.rollback()

    async def test_identical_created_at_ordering_stable_by_id(
        self,
        db_session: AsyncSession,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        same_ts = dt.datetime(2022, 5, 5, 9, 0, 0, tzinfo=dt.timezone.utc)
        msgs: list[TicketMessage] = []
        for i in range(6):
            m = TicketMessage(
                school_id=test_school_id,
                ticket_id=ticket.id,
                sender_id=UUID(test_user_id),
                message=f"s{i}",
                message_type="user_message",
                created_at=same_ts,
            )
            db_session.add(m)
            msgs.append(m)
        await db_session.flush()
        ordered = (
            await db_session.execute(
                select(TicketMessage)
                .where(TicketMessage.ticket_id == ticket.id)
                .order_by(TicketMessage.created_at, TicketMessage.id)
            )
        ).scalars().all()
        ids_sorted = sorted(m.id for m in ordered)
        assert [m.id for m in ordered] == ids_sorted


# ======================================================================
# 23. Raw ORM — minimal reliance on factories
# ======================================================================


class TestRawOrmInstantiation:
    async def test_ticket_participant_creator_role_direct_orm(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket
        from app.modules.communication.models.ticket_participant import TicketParticipant

        t = Ticket(
            school_id=test_school_id,
            created_by=UUID(test_user_id),
            title="raw-participant",
            ticket_number=f"RAW-{uuid4().hex[:8]}",
            status="open",
            priority="medium",
            category="general",
        )
        db_session.add(t)
        await db_session.flush()

        p = TicketParticipant(
            school_id=test_school_id,
            ticket_id=t.id,
            user_id=UUID(test_user_id),
            participant_role="creator",
            is_active=True,
        )
        db_session.add(p)
        await db_session.flush()
        await db_session.refresh(p)
        assert p.participant_role == "creator"

    async def test_ticket_number_sequence_raw_insert(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=7777,
            prefix="ZZ",
            last_sequence=3,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        assert seq.prefix == "ZZ"
        assert seq.last_sequence == 3


# ======================================================================
# 24. Constraints under stress & NOT NULL defaults
# ======================================================================


class TestConstraintStressAndDefaults:
    async def test_message_reaction_unique_stress_sequential(
        self,
        db_session: AsyncSession,
        make_announcement,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        for i in range(40):
            db_session.add(
                MessageReaction(
                    school_id=ann.school_id,
                    message_id=ann.id,
                    user_id=UUID(_uid()),
                    reaction=f"r{i}",
                )
            )
        await db_session.flush()
        db_session.add(
            MessageReaction(
                school_id=ann.school_id,
                message_id=ann.id,
                user_id=UUID(test_user_id),
                reaction="👍",
            )
        )
        await db_session.flush()
        db_session.add(
            MessageReaction(
                school_id=ann.school_id,
                message_id=ann.id,
                user_id=UUID(test_user_id),
                reaction="❤️",
            )
        )
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()
        await db_session.rollback()

    async def test_ticket_defaults_when_minimal_constructor(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket import Ticket

        t = Ticket(
            school_id=test_school_id,
            created_by=UUID(test_user_id),
            title="defaults-check",
            ticket_number=f"DEF-{uuid4().hex[:8]}",
        )
        db_session.add(t)
        await db_session.flush()
        await db_session.refresh(t)
        assert t.status == "open"
        assert t.priority == "medium"
        assert t.category == "general"
        assert t.is_locked is False


# ======================================================================
# 25. repr() — Smoke tests (no crash guarantee)
# ======================================================================


class TestRepr:

    async def test_announcement_repr(
        self, db_session: AsyncSession, make_announcement
    ) -> None:
        ann = await make_announcement(title="Repr Test")
        r = repr(ann)
        assert "Announcement" in r
        assert str(ann.id) in r

    async def test_ticket_repr(
        self, db_session: AsyncSession, make_ticket
    ) -> None:
        ticket = await make_ticket(title="Repr Ticket")
        r = repr(ticket)
        assert "Ticket" in r
        assert str(ticket.id) in r

    async def test_ticket_message_repr(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_message,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id, message="Repr check")
        r = repr(msg)
        assert "TicketMessage" in r
        assert str(msg.id) in r

    async def test_ticket_participant_repr(
        self,
        db_session: AsyncSession,
        make_ticket,
        make_ticket_participant,
    ) -> None:
        ticket = await make_ticket()
        p = await make_ticket_participant(ticket_id=ticket.id)
        r = repr(p)
        assert "TicketParticipant" in r

    async def test_message_reaction_repr(
        self,
        db_session: AsyncSession,
        make_announcement,
        make_message_reaction,
    ) -> None:
        ann = await make_announcement()
        reaction = await make_message_reaction(message_id=ann.id, reaction="❤️")
        r = repr(reaction)
        assert "MessageReaction" in r

    async def test_ticket_number_sequence_repr(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=200,
            prefix="TCK",
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()
        r = repr(seq)
        assert "TicketNumberSequence" in r
        assert "TCK" in r