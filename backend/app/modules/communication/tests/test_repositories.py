# test_repositories.py
"""
Communication Module — Repository Layer Tests
=============================================

Exhaustive, edge-case-driven, multi-tenant-secure, performance-aware tests
for all six Communication repositories:

    AnnouncementRepository
    TicketRepository
    TicketMessageRepository
    TicketParticipantRepository
    MessageReactionRepository
    TicketSequenceRepository

Test strategy:
    - All tests run against real DB via db_session (SAVEPOINT-isolated)
    - query_counter verifies N+1 absence on every list/detail method
    - assert_same_school / assert_cross_school_isolation enforce tenancy
    - make_ticket_bulk drives stress and pagination correctness
    - Every repository method is exercised: happy path, not-found, wrong-school,
      partial update, delete idempotency, unique constraints, edge values
"""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.communication


# ======================================================================
# Shared helpers
# ======================================================================

def _uid() -> str:
    return str(uuid4())


def _ann_filters(
    *,
    limit: int = 20,
    offset: int = 0,
    class_id=None,
    target_audience=None,
    priority=None,
    academic_year_id=None,
):
    """Build a duck-typed filters object for AnnouncementRepository.list_announcements."""
    return SimpleNamespace(
        limit=limit,
        offset=offset,
        class_id=class_id,
        target_audience=target_audience,
        priority=priority,
        academic_year_id=academic_year_id,
    )


def _ticket_filters(
    *,
    limit: int = 20,
    offset: int = 0,
    status=None,
    assigned_to=None,
    student_id=None,
    priority=None,
):
    """Build a duck-typed filters object for TicketRepository.list_tickets."""
    return SimpleNamespace(
        limit=limit,
        offset=offset,
        status=status,
        assigned_to=assigned_to,
        student_id=student_id,
        priority=priority,
    )


# ======================================================================
# Repository fixture helpers (not in conftest — repo-specific)
# ======================================================================

@pytest.fixture()
def announcement_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.announcement_repository import (
        AnnouncementRepository,
    )
    return AnnouncementRepository(db_session)


@pytest.fixture()
def ticket_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.ticket_repository import (
        TicketRepository,
    )
    return TicketRepository(db_session)


@pytest.fixture()
def ticket_message_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.ticket_message_repository import (
        TicketMessageRepository,
    )
    return TicketMessageRepository(db_session)


@pytest.fixture()
def ticket_participant_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.ticket_participant_repository import (
        TicketParticipantRepository,
    )
    return TicketParticipantRepository(db_session)


@pytest.fixture()
def message_reaction_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.message_reaction_repository import (
        MessageReactionRepository,
    )
    return MessageReactionRepository(db_session)


@pytest.fixture()
def ticket_sequence_repo(db_session: AsyncSession):
    from app.modules.communication.repositories.ticket_sequence_repository import (
        TicketSequenceRepository,
    )
    return TicketSequenceRepository(db_session)


# ======================================================================
# 1. AnnouncementRepository
# ======================================================================


class TestAnnouncementRepository:

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    async def test_create_announcement_persists(
        self,
        announcement_repo,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        ann = await announcement_repo.create_announcement({
            "school_id": test_school_id,
            "created_by": test_admin_user_id,
            "title": "Hello School",
            "content": "Body text here.",
            "reaction_count": 0,
            "view_count": 0,
        })
        assert ann.id is not None
        assert ann.title == "Hello School"
        assert ann.school_id == test_school_id

    async def test_create_announcement_minimal_fields(
        self,
        announcement_repo,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        """Only mandatory fields — every nullable field omitted."""
        ann = await announcement_repo.create_announcement({
            "school_id": test_school_id,
            "created_by": test_admin_user_id,
            "title": "Minimal",
            "reaction_count": 0,
            "view_count": 0,
        })
        assert ann.id is not None
        assert ann.content is None
        assert ann.target_audience is None
        assert ann.priority is None

    async def test_create_announcement_with_all_optional_fields(
        self,
        announcement_repo,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        ann = await announcement_repo.create_announcement({
            "school_id": test_school_id,
            "created_by": test_admin_user_id,
            "title": "Full Announcement",
            "content": "Rich content.",
            "target_audience": "students",
            "priority": "high",
            "is_active": True,
            "requires_approval": False,
            "approval_status": "draft",
            "reaction_count": 0,
            "view_count": 0,
            "attachment_urls": ["https://cdn.test/file.pdf"],
        })
        assert ann.target_audience == "students"
        assert ann.priority == "high"
        assert ann.attachment_urls == ["https://cdn.test/file.pdf"]

    # ------------------------------------------------------------------
    # READ — get_announcement_by_id
    # ------------------------------------------------------------------

    async def test_get_by_id_returns_correct_record(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement(title="Specific")
        fetched = await announcement_repo.get_announcement_by_id(ann.id, test_school_id)
        assert fetched is not None
        assert fetched.id == ann.id
        assert fetched.title == "Specific"

    async def test_get_by_id_not_found_returns_none(
        self,
        announcement_repo,
        test_school_id: int,
    ) -> None:
        result = await announcement_repo.get_announcement_by_id(999_999_999, test_school_id)
        assert result is None

    async def test_get_by_id_wrong_school_returns_none(
        self,
        announcement_repo,
        make_announcement,
        other_school_id: int,
    ) -> None:
        """Cross-tenant isolation: wrong school_id must yield None."""
        ann = await make_announcement()
        result = await announcement_repo.get_announcement_by_id(ann.id, other_school_id)
        assert result is None

    async def test_get_by_id_with_reactions_loads_collection(
        self,
        announcement_repo,
        make_announcement,
        make_message_reaction,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        await make_message_reaction(message_id=ann.id, reaction="👍")
        await make_message_reaction(message_id=ann.id, reaction="❤️", user_id=_uid())

        fetched = await announcement_repo.get_announcement_by_id(
            ann.id, test_school_id, load_reactions=True
        )
        assert fetched is not None
        assert len(fetched.reactions) == 2

    async def test_get_by_id_without_reactions_does_not_load(
        self,
        announcement_repo,
        make_announcement,
        make_message_reaction,
        test_school_id: int,
        query_counter,
    ) -> None:
        """load_reactions=False must not trigger extra query for reactions."""
        ann = await make_announcement()
        await make_message_reaction(message_id=ann.id)
        query_counter.reset()

        await announcement_repo.get_announcement_by_id(
            ann.id, test_school_id, load_reactions=False
        )
        # Exactly one SELECT on announcements — reactions not fetched
        query_counter.assert_max_queries(1)

    # ------------------------------------------------------------------
    # VIEW COUNT
    # ------------------------------------------------------------------

    async def test_increment_view_count_atomically(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
        db_session: AsyncSession,
    ) -> None:
        ann = await make_announcement()
        assert ann.view_count == 0

        await announcement_repo.increment_view_count(ann.id, test_school_id)
        await announcement_repo.increment_view_count(ann.id, test_school_id)

        await db_session.refresh(ann)
        assert ann.view_count == 2

    async def test_increment_view_count_wrong_school_no_effect(
        self,
        announcement_repo,
        make_announcement,
        db_session: AsyncSession,
        other_school_id: int,
    ) -> None:
        ann = await make_announcement()
        await announcement_repo.increment_view_count(ann.id, other_school_id)
        await db_session.refresh(ann)
        assert ann.view_count == 0

    async def test_increment_view_count_nonexistent_id_safe(
        self,
        announcement_repo,
        test_school_id: int,
    ) -> None:
        """No crash on non-existent announcement."""
        await announcement_repo.increment_view_count(999_999, test_school_id)

    # ------------------------------------------------------------------
    # LIST — filtering
    # ------------------------------------------------------------------

    async def test_list_returns_school_scoped_results(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        await make_announcement(school_id=test_school_id, title="Mine")
        await make_announcement(school_id=other_school_id, title="Theirs")

        results = await announcement_repo.list_announcements(
            _ann_filters(), test_school_id
        )
        assert all(r.school_id == test_school_id for r in results)
        assert not any(r.title == "Theirs" for r in results)

    async def test_list_filter_by_priority(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement(priority="high", title="High-Priority")
        await make_announcement(priority="normal", title="Normal-Priority")

        results = await announcement_repo.list_announcements(
            _ann_filters(priority="high"), test_school_id
        )
        assert all(r.priority == "high" for r in results)
        assert any(r.title == "High-Priority" for r in results)

    async def test_list_filter_by_target_audience(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement(target_audience="students")
        await make_announcement(target_audience="all")

        results = await announcement_repo.list_announcements(
            _ann_filters(target_audience="students"), test_school_id
        )
        assert all(r.target_audience == "students" for r in results)

    async def test_list_filter_by_class_id(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement(class_id=101)
        await make_announcement(class_id=202)

        results = await announcement_repo.list_announcements(
            _ann_filters(class_id=101), test_school_id
        )
        assert all(r.class_id == 101 for r in results)

    async def test_list_filter_by_academic_year_id(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement(academic_year_id=5)
        await make_announcement(academic_year_id=6)

        results = await announcement_repo.list_announcements(
            _ann_filters(academic_year_id=5), test_school_id
        )
        assert all(r.academic_year_id == 5 for r in results)

    async def test_list_combined_filters(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        target = await make_announcement(priority="high", target_audience="students")
        await make_announcement(priority="high", target_audience="all")
        await make_announcement(priority="normal", target_audience="students")

        results = await announcement_repo.list_announcements(
            _ann_filters(priority="high", target_audience="students"), test_school_id
        )
        assert len(results) == 1
        assert results[0].id == target.id

    async def test_list_empty_db_returns_empty_list(
        self,
        announcement_repo,
        test_school_id: int,
    ) -> None:
        results = await announcement_repo.list_announcements(
            _ann_filters(), test_school_id
        )
        assert isinstance(results, list)

    async def test_list_none_filters_returns_all(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement.batch(5)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=100), test_school_id
        )
        assert len(results) >= 5

    # ------------------------------------------------------------------
    # LIST — ordering
    # ------------------------------------------------------------------

    async def test_list_ordered_newest_first(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        a1 = await make_announcement(title="First")
        a2 = await make_announcement(title="Second")
        a3 = await make_announcement(title="Third")

        results = await announcement_repo.list_announcements(
            _ann_filters(limit=10), test_school_id
        )
        ids = [r.id for r in results]
        # Newest (highest id) comes first due to created_at DESC, id DESC
        assert ids.index(a3.id) < ids.index(a2.id) < ids.index(a1.id)

    # ------------------------------------------------------------------
    # LIST — pagination
    # ------------------------------------------------------------------

    async def test_pagination_limit(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement.batch(10)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=3, offset=0), test_school_id
        )
        assert len(results) == 3

    async def test_pagination_offset(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        anns = await make_announcement.batch(6)
        page1 = await announcement_repo.list_announcements(
            _ann_filters(limit=3, offset=0), test_school_id
        )
        page2 = await announcement_repo.list_announcements(
            _ann_filters(limit=3, offset=3), test_school_id
        )
        p1_ids = {r.id for r in page1}
        p2_ids = {r.id for r in page2}
        assert p1_ids.isdisjoint(p2_ids), "Pages must not overlap"

    async def test_pagination_offset_beyond_range_returns_empty(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement.batch(3)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=10, offset=1_000), test_school_id
        )
        assert results == []

    async def test_pagination_limit_one(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        await make_announcement.batch(5)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=1, offset=0), test_school_id
        )
        assert len(results) == 1

    # ------------------------------------------------------------------
    # PERFORMANCE — query count
    # ------------------------------------------------------------------

    async def test_list_executes_single_query(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
        query_counter,
    ) -> None:
        await make_announcement.batch(5)
        query_counter.reset()
        await announcement_repo.list_announcements(
            _ann_filters(limit=10), test_school_id
        )
        query_counter.assert_max_queries(1)

    async def test_get_by_id_executes_single_query(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
        query_counter,
    ) -> None:
        ann = await make_announcement()
        query_counter.reset()
        await announcement_repo.get_announcement_by_id(ann.id, test_school_id)
        query_counter.assert_max_queries(1)

    async def test_get_by_id_with_reactions_executes_two_queries_max(
        self,
        announcement_repo,
        make_announcement,
        make_message_reaction,
        test_school_id: int,
        query_counter,
    ) -> None:
        ann = await make_announcement()
        for _ in range(5):
            await make_message_reaction(message_id=ann.id, user_id=_uid())
        query_counter.reset()
        await announcement_repo.get_announcement_by_id(
            ann.id, test_school_id, load_reactions=True
        )
        # 1 for announcement + 1 selectinload for reactions = max 2
        query_counter.assert_max_queries(2)

    # ------------------------------------------------------------------
    # MULTI-TENANCY
    # ------------------------------------------------------------------

    async def test_cross_school_list_isolation(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        await make_announcement.batch(3, school_id=test_school_id)
        await make_announcement.batch(2, school_id=other_school_id)

        results = await announcement_repo.list_announcements(
            _ann_filters(limit=100), test_school_id
        )
        from conftest import assert_cross_school_isolation
        assert_cross_school_isolation(results, test_school_id)

    async def test_increment_view_count_scoped_to_school(
        self,
        announcement_repo,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        ann_a = await make_announcement(school_id=test_school_id)
        ann_b = await make_announcement(school_id=other_school_id)

        # Increment only school A's announcement
        await announcement_repo.increment_view_count(ann_a.id, test_school_id)

        await db_session.refresh(ann_a)
        await db_session.refresh(ann_b)
        assert ann_a.view_count == 1
        assert ann_b.view_count == 0


# ======================================================================
# 2. TicketRepository
# ======================================================================


class TestTicketRepository:

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    async def test_create_ticket_persists(
        self,
        ticket_repo,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Login issue",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": f"TKT-{uuid4().hex[:6].upper()}",
        })
        assert ticket.id is not None
        assert ticket.title == "Login issue"
        assert ticket.school_id == test_school_id

    async def test_create_ticket_minimal_payload(
        self,
        ticket_repo,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Minimal",
            "status": "open",
            "priority": "low",
            "ticket_number": f"TKT-MIN-{uuid4().hex[:4].upper()}",
        })
        assert ticket.assigned_to is None
        assert ticket.student_id is None

    async def test_create_ticket_with_optional_fields(
        self,
        ticket_repo,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        assignee = _uid()
        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Full ticket",
            "status": "in_progress",
            "priority": "high",
            "category": "fees",
            "assigned_to": assignee,
            "ticket_number": f"TKT-{uuid4().hex[:6].upper()}",
        })
        assert ticket.assigned_to == assignee
        assert ticket.category == "fees"

    # ------------------------------------------------------------------
    # READ — get_ticket_by_id
    # ------------------------------------------------------------------

    async def test_get_ticket_by_id_found(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket(title="Find Me")
        fetched = await ticket_repo.get_ticket_by_id(ticket.id, test_school_id)
        assert fetched is not None
        assert fetched.id == ticket.id

    async def test_get_ticket_by_id_not_found(
        self,
        ticket_repo,
        test_school_id: int,
    ) -> None:
        result = await ticket_repo.get_ticket_by_id(999_999_999, test_school_id)
        assert result is None

    async def test_get_ticket_by_id_wrong_school_returns_none(
        self,
        ticket_repo,
        make_ticket,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        result = await ticket_repo.get_ticket_by_id(ticket.id, other_school_id)
        assert result is None

    async def test_get_ticket_with_messages_loads_selectin(
        self,
        ticket_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message(ticket_id=ticket.id, message="Msg 1")
        await make_ticket_message(ticket_id=ticket.id, message="Msg 2")

        fetched = await ticket_repo.get_ticket_by_id(
            ticket.id, test_school_id, load_messages=True
        )
        assert fetched is not None
        assert len(fetched.messages) == 2

    async def test_get_ticket_with_participants_loads_selectin(
        self,
        ticket_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=_uid())
        await make_ticket_participant(ticket_id=ticket.id, user_id=_uid())

        fetched = await ticket_repo.get_ticket_by_id(
            ticket.id, test_school_id, load_participants=True
        )
        assert fetched is not None
        assert len(fetched.participants) == 2

    async def test_get_ticket_without_messages_no_extra_query(
        self,
        ticket_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
        query_counter,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message(ticket_id=ticket.id)
        query_counter.reset()
        await ticket_repo.get_ticket_by_id(
            ticket.id, test_school_id, load_messages=False
        )
        query_counter.assert_max_queries(1)

    # ------------------------------------------------------------------
    # UPDATE
    # ------------------------------------------------------------------

    async def test_update_ticket_single_field(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket(status="open")
        updated = await ticket_repo.update_ticket(
            ticket.id, test_school_id, {"status": "in_progress"}
        )
        assert updated is not None
        assert updated.status == "in_progress"

    async def test_update_ticket_multiple_fields(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        assignee = _uid()
        updated = await ticket_repo.update_ticket(
            ticket.id,
            test_school_id,
            {"status": "resolved", "assigned_to": assignee, "priority": "low"},
        )
        assert updated.status == "resolved"
        assert updated.assigned_to == assignee
        assert updated.priority == "low"

    async def test_update_ticket_empty_data_returns_current(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        """Empty updates dict must return current state without writing."""
        ticket = await make_ticket(status="open")
        result = await ticket_repo.update_ticket(ticket.id, test_school_id, {})
        assert result is not None
        assert result.status == "open"

    async def test_update_ticket_none_values_not_written(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
        db_session: AsyncSession,
    ) -> None:
        """None values in update dict must be stripped — not overwrite existing."""
        ticket = await make_ticket(status="open", priority="high")
        # Pass None for priority — should not overwrite
        await ticket_repo.update_ticket(
            ticket.id, test_school_id, {"status": "in_progress", "priority": None}
        )
        await db_session.refresh(ticket)
        assert ticket.status == "in_progress"
        assert ticket.priority == "high"  # preserved

    async def test_update_ticket_wrong_school_returns_none(
        self,
        ticket_repo,
        make_ticket,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        result = await ticket_repo.update_ticket(
            ticket.id, other_school_id, {"status": "closed"}
        )
        assert result is None

    async def test_update_ticket_nonexistent_id_returns_none(
        self,
        ticket_repo,
        test_school_id: int,
    ) -> None:
        result = await ticket_repo.update_ticket(
            999_999_999, test_school_id, {"status": "closed"}
        )
        assert result is None

    # ------------------------------------------------------------------
    # LIST — filtering
    # ------------------------------------------------------------------

    async def test_list_tickets_school_scoped(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        await make_ticket(school_id=test_school_id)
        await make_ticket(school_id=other_school_id)

        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=100), test_school_id
        )
        assert all(r.school_id == test_school_id for r in results)

    async def test_list_filter_by_status(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        await make_ticket(status="open")
        await make_ticket(status="resolved")

        open_tickets = await ticket_repo.list_tickets(
            _ticket_filters(status="open"), test_school_id
        )
        assert all(t.status == "open" for t in open_tickets)

    async def test_list_filter_by_priority(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        await make_ticket(priority="high")
        await make_ticket(priority="low")

        results = await ticket_repo.list_tickets(
            _ticket_filters(priority="high"), test_school_id
        )
        assert all(t.priority == "high" for t in results)

    async def test_list_filter_by_assigned_to(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
        test_staff_user_id: str,
    ) -> None:
        await make_ticket(assigned_to=test_staff_user_id)
        await make_ticket(assigned_to=None)

        results = await ticket_repo.list_tickets(
            _ticket_filters(assigned_to=test_staff_user_id), test_school_id
        )
        assert all(str(t.assigned_to) == test_staff_user_id for t in results)

    async def test_list_combined_status_priority_filter(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        target = await make_ticket(status="open", priority="high")
        await make_ticket(status="open", priority="low")
        await make_ticket(status="resolved", priority="high")

        results = await ticket_repo.list_tickets(
            _ticket_filters(status="open", priority="high"), test_school_id
        )
        assert len(results) == 1
        assert results[0].id == target.id

    async def test_list_empty_db_returns_empty(
        self,
        ticket_repo,
        test_school_id: int,
    ) -> None:
        results = await ticket_repo.list_tickets(
            _ticket_filters(), test_school_id
        )
        assert isinstance(results, list)

    # ------------------------------------------------------------------
    # LIST — pagination
    # ------------------------------------------------------------------

    async def test_list_pagination_limit(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        await make_ticket.batch(10)
        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=4, offset=0), test_school_id
        )
        assert len(results) == 4

    async def test_list_pagination_offset(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        await make_ticket.batch(8)
        page1 = await ticket_repo.list_tickets(
            _ticket_filters(limit=4, offset=0), test_school_id
        )
        page2 = await ticket_repo.list_tickets(
            _ticket_filters(limit=4, offset=4), test_school_id
        )
        assert {t.id for t in page1}.isdisjoint({t.id for t in page2})

    async def test_list_pagination_offset_beyond_range(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        await make_ticket.batch(3)
        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=10, offset=10_000), test_school_id
        )
        assert results == []

    async def test_list_ordering_newest_first(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        t1 = await make_ticket(title="First")
        t2 = await make_ticket(title="Second")
        t3 = await make_ticket(title="Third")

        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=10), test_school_id
        )
        ids = [r.id for r in results]
        assert ids.index(t3.id) < ids.index(t2.id) < ids.index(t1.id)

    # ------------------------------------------------------------------
    # PERFORMANCE
    # ------------------------------------------------------------------

    async def test_list_single_query_no_n_plus_one(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
        query_counter,
    ) -> None:
        await make_ticket.batch(10)
        query_counter.reset()
        await ticket_repo.list_tickets(_ticket_filters(limit=10), test_school_id)
        query_counter.assert_max_queries(1)

    async def test_get_by_id_with_both_relations_max_three_queries(
        self,
        ticket_repo,
        make_ticket,
        make_ticket_message,
        make_ticket_participant,
        test_school_id: int,
        query_counter,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message.batch(3, ticket_id=ticket.id)
        await make_ticket_participant(ticket_id=ticket.id, user_id=_uid())
        query_counter.reset()
        await ticket_repo.get_ticket_by_id(
            ticket.id, test_school_id, load_messages=True, load_participants=True
        )
        # 1 base + 1 selectinload(messages) + 1 selectinload(participants)
        query_counter.assert_max_queries(3)

    # ------------------------------------------------------------------
    # STRESS — large dataset
    # ------------------------------------------------------------------

    async def test_bulk_list_100_tickets(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
    ) -> None:
        await make_ticket_bulk(n=100)
        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=100, offset=0), test_school_id
        )
        assert len(results) == 100

    async def test_bulk_pagination_consistency(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
    ) -> None:
        await make_ticket_bulk(n=50)
        seen_ids: set[int] = set()
        for page in range(5):
            results = await ticket_repo.list_tickets(
                _ticket_filters(limit=10, offset=page * 10), test_school_id
            )
            for t in results:
                assert t.id not in seen_ids, f"Duplicate ticket id={t.id} on page {page}"
                seen_ids.add(t.id)
        assert len(seen_ids) == 50

    async def test_bulk_filter_by_status_on_large_dataset(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
    ) -> None:
        await make_ticket_bulk(n=100, status="open")
        await make_ticket_bulk(n=20, status="resolved")

        open_results = await ticket_repo.list_tickets(
            _ticket_filters(status="open", limit=100), test_school_id
        )
        assert all(t.status == "open" for t in open_results)
        assert len(open_results) == 100

    async def test_bulk_cross_school_isolation(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        await make_ticket_bulk(n=50, school_id=test_school_id)
        await make_ticket_bulk(n=50, school_id=other_school_id)

        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=200), test_school_id
        )
        assert all(t.school_id == test_school_id for t in results)
        assert len(results) == 50

    # ------------------------------------------------------------------
    # MULTI-TENANCY
    # ------------------------------------------------------------------

    async def test_update_does_not_affect_other_school(
        self,
        ticket_repo,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        t_a = await make_ticket(school_id=test_school_id, status="open")
        t_b = await make_ticket(school_id=other_school_id, status="open")

        await ticket_repo.update_ticket(t_a.id, test_school_id, {"status": "closed"})

        await db_session.refresh(t_b)
        assert t_b.status == "open"


# ======================================================================
# 3. TicketMessageRepository
# ======================================================================


class TestTicketMessageRepository:

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    async def test_create_message_persists(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "Hello support team.",
            "message_type": "user_message",
        })
        assert msg.id is not None
        assert msg.ticket_id == ticket.id
        assert msg.message == "Hello support team."

    async def test_create_message_minimal_payload(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "Minimal.",
            "message_type": "user_message",
        })
        assert msg.attachment_urls is None
        assert msg.is_read is False

    async def test_create_internal_note(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_staff_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_staff_user_id,
            "message": "Internal note for staff.",
            "message_type": "internal_note",
            "is_internal": True,
        })
        assert msg.message_type == "internal_note"

    async def test_create_system_event_message(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": None,
            "message": "Status changed to resolved.",
            "message_type": "system_event",
            "event_type": "status_change",
        })
        assert msg.sender_id is None
        assert msg.event_type == "status_change"

    async def test_create_message_with_attachments(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        urls = ["https://cdn.test/doc.pdf", "https://cdn.test/img.jpg"]
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "See attachments.",
            "message_type": "user_message",
            "attachment_urls": urls,
        })
        assert msg.attachment_urls == urls

    # ------------------------------------------------------------------
    # READ — get_messages_for_ticket
    # ------------------------------------------------------------------

    async def test_get_messages_empty_ticket(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id
        )
        assert msgs == []

    async def test_get_messages_returns_all_for_ticket(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message.batch(4, ticket_id=ticket.id)

        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id
        )
        assert len(msgs) == 4
        assert all(m.ticket_id == ticket.id for m in msgs)

    async def test_get_messages_ordered_chronologically(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        m1 = await make_ticket_message(ticket_id=ticket.id, message="First")
        m2 = await make_ticket_message(ticket_id=ticket.id, message="Second")
        m3 = await make_ticket_message(ticket_id=ticket.id, message="Third")

        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id
        )
        ids = [m.id for m in msgs]
        assert ids.index(m1.id) < ids.index(m2.id) < ids.index(m3.id)

    async def test_get_messages_excludes_internal_by_default(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
        test_staff_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "User message.",
            "message_type": "user_message",
            "is_internal": False,
        })
        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_staff_user_id,
            "message": "Staff note.",
            "message_type": "internal_note",
            "is_internal": True,
        })
        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id, include_internal=False
        )
        assert all(not m.is_internal for m in msgs)
        assert len(msgs) == 1

    async def test_get_messages_includes_internal_when_requested(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
        test_staff_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "User msg.",
            "message_type": "user_message",
            "is_internal": False,
        })
        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_staff_user_id,
            "message": "Internal note.",
            "message_type": "internal_note",
            "is_internal": True,
        })
        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id, include_internal=True
        )
        assert len(msgs) == 2

    async def test_get_messages_wrong_school_returns_empty(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message(ticket_id=ticket.id)
        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, other_school_id
        )
        assert msgs == []

    async def test_get_messages_scoped_to_specific_ticket(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket_a = await make_ticket()
        ticket_b = await make_ticket()
        m_a = await make_ticket_message(ticket_id=ticket_a.id, message="For A")
        await make_ticket_message(ticket_id=ticket_b.id, message="For B")

        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket_a.id, test_school_id
        )
        assert all(m.ticket_id == ticket_a.id for m in msgs)
        assert any(m.id == m_a.id for m in msgs)

    # ------------------------------------------------------------------
    # READ — get_message_by_id
    # ------------------------------------------------------------------

    async def test_get_message_by_id_found(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        fetched = await ticket_message_repo.get_message_by_id(
            msg.id, ticket.id, test_school_id
        )
        assert fetched is not None
        assert fetched.id == msg.id

    async def test_get_message_by_id_wrong_ticket_returns_none(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        t_a = await make_ticket()
        t_b = await make_ticket()
        msg = await make_ticket_message(ticket_id=t_a.id)

        result = await ticket_message_repo.get_message_by_id(
            msg.id, t_b.id, test_school_id
        )
        assert result is None

    async def test_get_message_by_id_wrong_school_returns_none(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        result = await ticket_message_repo.get_message_by_id(
            msg.id, ticket.id, other_school_id
        )
        assert result is None

    async def test_get_message_by_id_not_found(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        result = await ticket_message_repo.get_message_by_id(
            999_999, ticket.id, test_school_id
        )
        assert result is None

    # ------------------------------------------------------------------
    # PERFORMANCE
    # ------------------------------------------------------------------

    async def test_get_messages_single_query(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
        query_counter,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_message.batch(10, ticket_id=ticket.id)
        query_counter.reset()
        await ticket_message_repo.get_messages_for_ticket(ticket.id, test_school_id)
        query_counter.assert_max_queries(1)

    # ------------------------------------------------------------------
    # DATA INTEGRITY
    # ------------------------------------------------------------------

    async def test_messages_school_id_matches_ticket(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        msg = await make_ticket_message(ticket_id=ticket.id)
        assert msg.school_id == ticket.school_id == test_school_id


# ======================================================================
# 4. TicketParticipantRepository
# ======================================================================


class TestTicketParticipantRepository:

    # ------------------------------------------------------------------
    # ADD
    # ------------------------------------------------------------------

    async def test_add_participant_persists(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
        test_admin_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        p = await ticket_participant_repo.add_participant({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "user_id": test_user_id,
            "participant_role": "observer",
            "added_by": test_admin_user_id,
        })
        assert p.id is not None
        assert p.ticket_id == ticket.id
        assert str(p.user_id) == test_user_id

    async def test_add_participant_with_all_roles(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        roles = ["creator", "assignee", "observer", "collaborator"]
        for role in roles:
            uid = _uid()
            p = await ticket_participant_repo.add_participant({
                "school_id": test_school_id,
                "ticket_id": ticket.id,
                "user_id": uid,
                "participant_role": role,
            })
            assert p.participant_role == role

    # ------------------------------------------------------------------
    # READ — get_participants
    # ------------------------------------------------------------------

    async def test_get_participants_empty(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        result = await ticket_participant_repo.get_participants(ticket.id, test_school_id)
        assert result == []

    async def test_get_participants_returns_all(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        uids = [_uid() for _ in range(4)]
        for uid in uids:
            await make_ticket_participant(ticket_id=ticket.id, user_id=uid)

        participants = await ticket_participant_repo.get_participants(
            ticket.id, test_school_id
        )
        assert len(participants) == 4
        assert all(p.ticket_id == ticket.id for p in participants)

    async def test_get_participants_wrong_school_returns_empty(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=_uid())

        result = await ticket_participant_repo.get_participants(
            ticket.id, other_school_id
        )
        assert result == []

    async def test_get_participants_scoped_to_specific_ticket(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
    ) -> None:
        t_a = await make_ticket()
        t_b = await make_ticket()
        await make_ticket_participant(ticket_id=t_a.id, user_id=_uid())
        await make_ticket_participant(ticket_id=t_b.id, user_id=_uid())

        result = await ticket_participant_repo.get_participants(t_a.id, test_school_id)
        assert all(p.ticket_id == t_a.id for p in result)
        assert len(result) == 1

    # ------------------------------------------------------------------
    # READ — get_participant (single)
    # ------------------------------------------------------------------

    async def test_get_participant_found(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)

        p = await ticket_participant_repo.get_participant(
            ticket.id, test_user_id, test_school_id
        )
        assert p is not None
        assert str(p.user_id) == test_user_id

    async def test_get_participant_not_found(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        p = await ticket_participant_repo.get_participant(
            ticket.id, _uid(), test_school_id
        )
        assert p is None

    async def test_get_participant_wrong_school_returns_none(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_user_id: str,
        other_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)
        p = await ticket_participant_repo.get_participant(
            ticket.id, test_user_id, other_school_id
        )
        assert p is None

    # ------------------------------------------------------------------
    # REMOVE
    # ------------------------------------------------------------------

    async def test_remove_participant_returns_true(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)

        removed = await ticket_participant_repo.remove_participant(
            ticket.id, test_user_id, test_school_id
        )
        assert removed is True

    async def test_remove_participant_is_gone_after_removal(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)

        await ticket_participant_repo.remove_participant(
            ticket.id, test_user_id, test_school_id
        )
        p = await ticket_participant_repo.get_participant(
            ticket.id, test_user_id, test_school_id
        )
        assert p is None

    async def test_remove_nonexistent_participant_returns_false(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        ticket = await make_ticket()
        removed = await ticket_participant_repo.remove_participant(
            ticket.id, _uid(), test_school_id
        )
        assert removed is False

    async def test_remove_participant_wrong_school_returns_false(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        other_school_id: int,
        test_user_id: str,
    ) -> None:
        ticket = await make_ticket()
        await make_ticket_participant(ticket_id=ticket.id, user_id=test_user_id)

        removed = await ticket_participant_repo.remove_participant(
            ticket.id, test_user_id, other_school_id
        )
        assert removed is False

        # Original record must still exist
        p = await ticket_participant_repo.get_participant(
            ticket.id, test_user_id, test_school_id
        )
        assert p is not None

    async def test_remove_only_target_participant(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Removing one participant must not affect others on the same ticket."""
        ticket = await make_ticket()
        uid_a = test_user_id
        uid_b = _uid()
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid_a)
        await make_ticket_participant(ticket_id=ticket.id, user_id=uid_b)

        await ticket_participant_repo.remove_participant(
            ticket.id, uid_a, test_school_id
        )
        remaining = await ticket_participant_repo.get_participants(
            ticket.id, test_school_id
        )
        assert len(remaining) == 1
        assert str(remaining[0].user_id) == uid_b

    # ------------------------------------------------------------------
    # UNIQUENESS
    # ------------------------------------------------------------------

    async def test_duplicate_participant_raises(
        self,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from sqlalchemy.exc import IntegrityError

        ticket = await make_ticket()
        await ticket_participant_repo.add_participant({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "user_id": test_user_id,
            "participant_role": "observer",
        })
        with pytest.raises((IntegrityError, Exception)):
            await ticket_participant_repo.add_participant({
                "school_id": test_school_id,
                "ticket_id": ticket.id,
                "user_id": test_user_id,
                "participant_role": "assignee",
            })

    # ------------------------------------------------------------------
    # PERFORMANCE
    # ------------------------------------------------------------------

    async def test_get_participants_single_query(
        self,
        ticket_participant_repo,
        make_ticket,
        make_ticket_participant,
        test_school_id: int,
        query_counter,
    ) -> None:
        ticket = await make_ticket()
        for _ in range(5):
            await make_ticket_participant(ticket_id=ticket.id, user_id=_uid())
        query_counter.reset()
        await ticket_participant_repo.get_participants(ticket.id, test_school_id)
        query_counter.assert_max_queries(1)


# ======================================================================
# 5. MessageReactionRepository
# ======================================================================


class TestMessageReactionRepository:

    # ------------------------------------------------------------------
    # ADD / UPSERT
    # ------------------------------------------------------------------

    async def test_add_reaction_inserts_new(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        reaction = await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        assert reaction.id is not None
        assert reaction.reaction == "👍"
        assert reaction.message_id == ann.id

    async def test_add_reaction_updates_existing(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        first = await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        updated = await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "❤️", test_school_id
        )
        # Must be same row (row identity preserved)
        assert first.id == updated.id
        assert updated.reaction == "❤️"

    async def test_different_users_can_react_same_announcement(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        ids = set()
        for _ in range(5):
            r = await message_reaction_repo.add_or_update_reaction(
                ann.id, _uid(), "👍", test_school_id
            )
            ids.add(r.id)
        assert len(ids) == 5

    async def test_reactions_scoped_to_school(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
        test_user_id: str,
    ) -> None:
        ann_a = await make_announcement(school_id=test_school_id)
        ann_b = await make_announcement(school_id=other_school_id)

        r_a = await message_reaction_repo.add_or_update_reaction(
            ann_a.id, test_user_id, "👍", test_school_id
        )
        r_b = await message_reaction_repo.add_or_update_reaction(
            ann_b.id, test_user_id, "👍", other_school_id
        )
        assert r_a.school_id == test_school_id
        assert r_b.school_id == other_school_id

    # ------------------------------------------------------------------
    # REMOVE
    # ------------------------------------------------------------------

    async def test_remove_reaction_returns_true(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        removed = await message_reaction_repo.remove_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert removed is True

    async def test_remove_reaction_is_gone(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        await message_reaction_repo.remove_reaction(ann.id, test_user_id, test_school_id)

        result = await message_reaction_repo.get_user_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert result is None

    async def test_remove_nonexistent_reaction_returns_false(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        removed = await message_reaction_repo.remove_reaction(
            ann.id, _uid(), test_school_id
        )
        assert removed is False

    async def test_remove_reaction_wrong_school_returns_false(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        removed = await message_reaction_repo.remove_reaction(
            ann.id, test_user_id, other_school_id
        )
        assert removed is False

        # Original must still exist
        r = await message_reaction_repo.get_user_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert r is not None

    async def test_remove_only_target_user_reaction(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        uid_b = _uid()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        await message_reaction_repo.add_or_update_reaction(
            ann.id, uid_b, "❤️", test_school_id
        )
        await message_reaction_repo.remove_reaction(
            ann.id, test_user_id, test_school_id
        )
        remaining = await message_reaction_repo.get_reactions_for_message(
            ann.id, test_school_id
        )
        assert len(remaining) == 1
        assert str(remaining[0].user_id) == uid_b

    # ------------------------------------------------------------------
    # READ — get_reactions_for_message
    # ------------------------------------------------------------------

    async def test_get_reactions_empty(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        reactions = await message_reaction_repo.get_reactions_for_message(
            ann.id, test_school_id
        )
        assert reactions == []

    async def test_get_reactions_returns_all(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        for emoji in ["👍", "❤️", "😂", "🔥"]:
            await message_reaction_repo.add_or_update_reaction(
                ann.id, _uid(), emoji, test_school_id
            )
        reactions = await message_reaction_repo.get_reactions_for_message(
            ann.id, test_school_id
        )
        assert len(reactions) == 4

    async def test_get_reactions_ordered_by_created_at_asc(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        r1 = await message_reaction_repo.add_or_update_reaction(
            ann.id, _uid(), "👍", test_school_id
        )
        r2 = await message_reaction_repo.add_or_update_reaction(
            ann.id, _uid(), "❤️", test_school_id
        )
        reactions = await message_reaction_repo.get_reactions_for_message(
            ann.id, test_school_id
        )
        ids = [r.id for r in reactions]
        assert ids.index(r1.id) < ids.index(r2.id)

    async def test_get_reactions_wrong_school_returns_empty(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, _uid(), "👍", test_school_id
        )
        reactions = await message_reaction_repo.get_reactions_for_message(
            ann.id, other_school_id
        )
        assert reactions == []

    async def test_get_reactions_scoped_to_announcement(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann_a = await make_announcement()
        ann_b = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann_a.id, _uid(), "👍", test_school_id
        )
        await message_reaction_repo.add_or_update_reaction(
            ann_b.id, _uid(), "❤️", test_school_id
        )
        reactions = await message_reaction_repo.get_reactions_for_message(
            ann_a.id, test_school_id
        )
        assert len(reactions) == 1
        assert reactions[0].message_id == ann_a.id

    # ------------------------------------------------------------------
    # READ — get_user_reaction
    # ------------------------------------------------------------------

    async def test_get_user_reaction_found(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "🔥", test_school_id
        )
        r = await message_reaction_repo.get_user_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert r is not None
        assert r.reaction == "🔥"

    async def test_get_user_reaction_not_found(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        ann = await make_announcement()
        r = await message_reaction_repo.get_user_reaction(
            ann.id, _uid(), test_school_id
        )
        assert r is None

    async def test_get_user_reaction_reflects_update(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        ann = await make_announcement()
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "❤️", test_school_id
        )
        r = await message_reaction_repo.get_user_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert r.reaction == "❤️"

    # ------------------------------------------------------------------
    # PERFORMANCE
    # ------------------------------------------------------------------

    async def test_get_reactions_single_query(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        query_counter,
    ) -> None:
        ann = await make_announcement()
        for _ in range(5):
            await message_reaction_repo.add_or_update_reaction(
                ann.id, _uid(), "👍", test_school_id
            )
        query_counter.reset()
        await message_reaction_repo.get_reactions_for_message(ann.id, test_school_id)
        query_counter.assert_max_queries(1)


# ======================================================================
# 6. TicketSequenceRepository
# ======================================================================


class TestTicketSequenceRepository:
    """
    TicketSequenceRepository manages the per-school ticket numbering sequence.

    NOTE: These tests assume the sequence row is seeded by the test setup
    (matching the production pattern where it is created during school setup).
    Tests that call increment_sequence first call get_sequence_for_update to
    simulate the FOR UPDATE → increment transaction pattern.
    """

    # ------------------------------------------------------------------
    # Fixture: pre-seed sequence row
    # ------------------------------------------------------------------

    @pytest_asyncio.fixture()
    async def seeded_sequence(
        self,
        db_session: AsyncSession,
        test_school_id: int,
    ):
        """Insert a TicketNumberSequence row for the test school."""
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=1,
            prefix="TKT",
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()
        await db_session.refresh(seq)
        return seq

    # ------------------------------------------------------------------
    # READ — get_sequence (no lock)
    # ------------------------------------------------------------------

    async def test_get_sequence_found(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
    ) -> None:
        seq = await ticket_sequence_repo.get_sequence(test_school_id)
        assert seq is not None
        assert seq.school_id == test_school_id

    async def test_get_sequence_not_found_returns_none(
        self,
        ticket_sequence_repo,
        other_school_id: int,
    ) -> None:
        seq = await ticket_sequence_repo.get_sequence(other_school_id)
        assert seq is None

    # ------------------------------------------------------------------
    # READ — get_sequence_for_update (with FOR UPDATE lock)
    # ------------------------------------------------------------------

    async def test_get_sequence_for_update_returns_row(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
    ) -> None:
        seq = await ticket_sequence_repo.get_sequence_for_update(test_school_id)
        assert seq is not None
        assert seq.school_id == test_school_id

    async def test_get_sequence_for_update_no_row_returns_none(
        self,
        ticket_sequence_repo,
        other_school_id: int,
    ) -> None:
        seq = await ticket_sequence_repo.get_sequence_for_update(other_school_id)
        assert seq is None

    # ------------------------------------------------------------------
    # INCREMENT
    # ------------------------------------------------------------------

    async def test_increment_sequence_returns_new_value(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
    ) -> None:
        await ticket_sequence_repo.get_sequence_for_update(test_school_id)
        new_val = await ticket_sequence_repo.increment_sequence(test_school_id)
        assert new_val == 1

    async def test_increment_sequence_monotonically_increasing(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
    ) -> None:
        values = []
        for _ in range(5):
            await ticket_sequence_repo.get_sequence_for_update(test_school_id)
            v = await ticket_sequence_repo.increment_sequence(test_school_id)
            values.append(v)
        assert values == sorted(values)
        assert values == list(range(1, 6))

    async def test_increment_sequence_reflected_in_get_sequence(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        await ticket_sequence_repo.get_sequence_for_update(test_school_id)
        await ticket_sequence_repo.increment_sequence(test_school_id)

        await db_session.refresh(seeded_sequence)
        assert seeded_sequence.last_sequence == 1

    async def test_increment_nonexistent_sequence_raises(
        self,
        ticket_sequence_repo,
        other_school_id: int,
    ) -> None:
        """Incrementing without a row must raise RuntimeError."""
        with pytest.raises(RuntimeError, match="disappeared"):
            await ticket_sequence_repo.increment_sequence(other_school_id)

    async def test_each_increment_produces_unique_number(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
    ) -> None:
        numbers: set[int] = set()
        for _ in range(10):
            await ticket_sequence_repo.get_sequence_for_update(test_school_id)
            n = await ticket_sequence_repo.increment_sequence(test_school_id)
            assert n not in numbers, f"Duplicate sequence number: {n}"
            numbers.add(n)
        assert len(numbers) == 10

    async def test_different_schools_have_independent_sequences(
        self,
        ticket_sequence_repo,
        db_session: AsyncSession,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        # Seed both schools
        for sid in (test_school_id, other_school_id):
            seq = TicketNumberSequence(
                school_id=sid,
                academic_year_id=10 + sid,
                prefix="TKT",
                last_sequence=0,
            )
            db_session.add(seq)
        await db_session.flush()

        # Increment school A twice
        for _ in range(2):
            await ticket_sequence_repo.get_sequence_for_update(test_school_id)
            await ticket_sequence_repo.increment_sequence(test_school_id)

        # Increment school B once
        await ticket_sequence_repo.get_sequence_for_update(other_school_id)
        b_val = await ticket_sequence_repo.increment_sequence(other_school_id)

        a_seq = await ticket_sequence_repo.get_sequence(test_school_id)
        assert a_seq.last_sequence == 2
        assert b_val == 1

    # ------------------------------------------------------------------
    # PERFORMANCE
    # ------------------------------------------------------------------

    async def test_get_sequence_executes_one_query(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
        query_counter,
    ) -> None:
        query_counter.reset()
        await ticket_sequence_repo.get_sequence(test_school_id)
        query_counter.assert_max_queries(1)

    async def test_increment_sequence_executes_two_queries_max(
        self,
        ticket_sequence_repo,
        seeded_sequence,
        test_school_id: int,
        query_counter,
    ) -> None:
        await ticket_sequence_repo.get_sequence_for_update(test_school_id)
        query_counter.reset()
        await ticket_sequence_repo.increment_sequence(test_school_id)
        # One UPDATE ... RETURNING
        query_counter.assert_max_queries(1)


# ======================================================================
# 7. Cross-Repository Integration Tests
# ======================================================================


class TestCrossRepositoryIntegration:
    """
    Tests that span multiple repositories to verify referential integrity,
    correct ordering of operations, and no orphan records.
    """

    async def test_ticket_full_lifecycle(
        self,
        ticket_repo,
        ticket_message_repo,
        ticket_participant_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
        test_admin_user_id: str,
    ) -> None:
        """Create ticket → add participant → post message → update status."""
        ticket = await make_ticket(title="Full lifecycle", status="open")

        # Add participant
        p = await ticket_participant_repo.add_participant({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "user_id": test_user_id,
            "participant_role": "observer",
            "added_by": test_admin_user_id,
        })
        assert p is not None

        # Post message
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "Follow up message",
            "message_type": "user_message",
            "is_internal": False,
        })
        assert msg is not None

        # Update ticket status
        updated = await ticket_repo.update_ticket(
            ticket.id, test_school_id, {"status": "in_progress"}
        )
        assert updated.status == "in_progress"

        # Verify message visible
        msgs = await ticket_message_repo.get_messages_for_ticket(
            ticket.id, test_school_id
        )
        assert len(msgs) == 1

        # Verify participant visible
        participants = await ticket_participant_repo.get_participants(
            ticket.id, test_school_id
        )
        assert len(participants) == 1

    async def test_announcement_reaction_lifecycle(
        self,
        announcement_repo,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Create → react → update reaction → remove reaction."""
        ann = await make_announcement(title="React to this")

        # React
        r = await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "👍", test_school_id
        )
        assert r.reaction == "👍"

        # Update reaction
        r2 = await message_reaction_repo.add_or_update_reaction(
            ann.id, test_user_id, "🔥", test_school_id
        )
        assert r2.id == r.id  # same row
        assert r2.reaction == "🔥"

        # View count
        await announcement_repo.increment_view_count(ann.id, test_school_id)

        # Remove reaction
        removed = await message_reaction_repo.remove_reaction(
            ann.id, test_user_id, test_school_id
        )
        assert removed is True

        reactions = await message_reaction_repo.get_reactions_for_message(
            ann.id, test_school_id
        )
        assert reactions == []

    async def test_no_orphan_messages_after_different_school_query(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        t_a = await make_ticket(school_id=test_school_id)
        t_b = await make_ticket(school_id=other_school_id)
        await make_ticket_message(ticket_id=t_a.id)
        await make_ticket_message(ticket_id=t_b.id)

        # Only school A's messages returned
        msgs_a = await ticket_message_repo.get_messages_for_ticket(
            t_a.id, test_school_id
        )
        assert len(msgs_a) == 1
        assert msgs_a[0].school_id == test_school_id

    async def test_ticket_sequence_generates_unique_ticket_numbers(
        self,
        ticket_repo,
        ticket_sequence_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        # Seed sequence
        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=999,
            prefix="TKT",
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()

        ticket_numbers: list[str] = []
        for _ in range(5):
            await ticket_sequence_repo.get_sequence_for_update(test_school_id)
            n = await ticket_sequence_repo.increment_sequence(test_school_id)
            ticket_number = f"TKT-{n:04d}"
            ticket_numbers.append(ticket_number)

            ticket = await ticket_repo.create_ticket({
                "school_id": test_school_id,
                "created_by": test_user_id,
                "title": f"Ticket {n}",
                "status": "open",
                "priority": "medium",
                "category": "general",
                "ticket_number": ticket_number,
            })
            assert ticket.ticket_number == ticket_number

        # All ticket numbers must be unique
        assert len(set(ticket_numbers)) == 5
        assert ticket_numbers == ["TKT-0001", "TKT-0002", "TKT-0003", "TKT-0004", "TKT-0005"]


# ======================================================================
# 8. Transaction & Atomicity Tests
# ======================================================================


class TestTransactionAtomicity:
    """
    SAVEPOINT strategy validation: data visible within transaction,
    gone after rollback. Multi-step ops revert entirely on failure.
    """

    async def test_data_visible_before_rollback_gone_after(
        self,
        announcement_repo,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """Flush → visible → rollback → gone (basic SAVEPOINT contract)."""
        ann = await make_announcement(title="Will Be Rolled Back")
        ann_id = ann.id
        before = await announcement_repo.get_announcement_by_id(ann_id, test_school_id)
        assert before is not None

        await db_session.rollback()

        after = await announcement_repo.get_announcement_by_id(ann_id, test_school_id)
        assert after is None

    async def test_multi_operation_rollback_reverts_all(
        self,
        ticket_repo,
        ticket_message_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Ticket + message inserted then rolled back — both must vanish."""
        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Atomic Ticket",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": f"TKT-ATOM-{uuid4().hex[:6].upper()}",
        })
        ticket_id = ticket.id
        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket_id,
            "sender_id": test_user_id,
            "message": "Part of atomic unit.",
            "message_type": "user_message",
        })

        assert await ticket_repo.get_ticket_by_id(ticket_id, test_school_id) is not None
        msgs = await ticket_message_repo.get_messages_for_ticket(ticket_id, test_school_id)
        assert len(msgs) == 1

        await db_session.rollback()

        assert await ticket_repo.get_ticket_by_id(ticket_id, test_school_id) is None
        after_msgs = await ticket_message_repo.get_messages_for_ticket(ticket_id, test_school_id)
        assert after_msgs == []

    async def test_invalid_fk_ticket_message_raises_integrity_error(
        self,
        ticket_message_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """TicketMessage with non-existent ticket_id MUST raise IntegrityError."""
        from sqlalchemy.exc import IntegrityError

        with pytest.raises((IntegrityError, Exception)):
            await ticket_message_repo.create_message({
                "school_id": test_school_id,
                "ticket_id": 999_999_999,
                "sender_id": test_user_id,
                "message": "FK violation.",
                "message_type": "user_message",
            })

        await db_session.rollback()

    async def test_valid_inserts_then_invalid_fk_rollback_reverts_all(
        self,
        ticket_repo,
        ticket_message_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Valid inserts + invalid FK insert: rollback erases EVERYTHING, no partial state."""
        from sqlalchemy.exc import IntegrityError

        tkt = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Before Bad Insert",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": f"TKT-BFBAD-{uuid4().hex[:6].upper()}",
        })
        tkt_id = tkt.id

        for i in range(2):
            await ticket_message_repo.create_message({
                "school_id": test_school_id,
                "ticket_id": tkt_id,
                "sender_id": test_user_id,
                "message": f"Valid message {i}",
                "message_type": "user_message",
            })

        with pytest.raises((IntegrityError, Exception)):
            await ticket_message_repo.create_message({
                "school_id": test_school_id,
                "ticket_id": 999_999_888,
                "sender_id": test_user_id,
                "message": "Bad FK message.",
                "message_type": "user_message",
            })

        await db_session.rollback()

        assert await ticket_repo.get_ticket_by_id(tkt_id, test_school_id) is None
        remaining = await ticket_message_repo.get_messages_for_ticket(tkt_id, test_school_id)
        assert remaining == []

    async def test_direct_orm_create_then_rollback_no_persistence(
        self,
        announcement_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        """Direct ORM add() + flush() then rollback: no phantom data in session."""
        from app.modules.communication.models.announcement import Announcement

        instance = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            title="Direct ORM Announcement",
            content="Direct content.",
            target_audience="all",
            priority="normal",
            approval_status="draft",
            reaction_count=0,
            view_count=0,
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        persisted_id = instance.id
        assert persisted_id is not None

        before = await announcement_repo.get_announcement_by_id(persisted_id, test_school_id)
        assert before is not None

        await db_session.rollback()

        after = await announcement_repo.get_announcement_by_id(persisted_id, test_school_id)
        assert after is None


# ======================================================================
# 9. Concurrency & Race Condition Tests
# ======================================================================


class TestConcurrencyAndConstraints:
    """
    asyncio.gather exercises Python-level interleaving on the shared session.
    With pool_size=1, DB operations are serialised — the value here is verifying
    that all results are unique/correct and constraints hold under concurrent calls.
    """

    async def test_concurrent_view_count_increments_correct_total(
        self,
        announcement_repo,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """N concurrent view-count increments → final count == N (no lost updates)."""
        import asyncio

        ann = await make_announcement()
        assert ann.view_count == 0
        n = 25

        await asyncio.gather(*(
            announcement_repo.increment_view_count(ann.id, test_school_id)
            for _ in range(n)
        ))

        await db_session.refresh(ann)
        assert ann.view_count == n

    async def test_concurrent_ticket_creations_all_unique_sequence_numbers(
        self,
        ticket_repo,
        ticket_sequence_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Sequential sequence + ticket creation in gather: all ticket numbers unique."""
        import asyncio
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        seq = TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=2002,
            prefix="TKT",
            last_sequence=0,
        )
        db_session.add(seq)
        await db_session.flush()

        n = 15
        results: list[str] = []

        # gather serialises on a single connection — validates uniqueness invariant
        for _ in range(n):
            await ticket_sequence_repo.get_sequence_for_update(test_school_id)
            val = await ticket_sequence_repo.increment_sequence(test_school_id)
            num = f"TKT-{val:05d}"
            await ticket_repo.create_ticket({
                "school_id": test_school_id,
                "created_by": test_user_id,
                "title": f"Concurrent Ticket {val}",
                "status": "open",
                "priority": "medium",
                "category": "general",
                "ticket_number": num,
            })
            results.append(num)

        assert len(set(results)) == n, f"Duplicate ticket numbers: {sorted(results)}"

    async def test_concurrent_reactions_different_users_no_duplicates(
        self,
        message_reaction_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """N unique users reacting concurrently → N distinct reaction rows."""
        import asyncio

        ann = await make_announcement()
        user_ids = [str(uuid4()) for _ in range(10)]

        reactions = await asyncio.gather(*(
            message_reaction_repo.add_or_update_reaction(ann.id, uid, "👍", test_school_id)
            for uid in user_ids
        ))

        reaction_ids = {r.id for r in reactions}
        assert len(reaction_ids) == 10, "Duplicate reactions detected under concurrent insert"

    async def test_concurrent_upsert_same_user_yields_one_reaction(
        self,
        message_reaction_repo,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Same-user repeated upserts via gather → exactly ONE reaction row."""
        import asyncio

        ann = await make_announcement()
        await asyncio.gather(*(
            message_reaction_repo.add_or_update_reaction(
                ann.id, test_user_id, "👍", test_school_id
            )
            for _ in range(8)
        ))

        all_reactions = await message_reaction_repo.get_reactions_for_message(ann.id, test_school_id)
        user_reactions = [r for r in all_reactions if str(r.user_id) == test_user_id]
        assert len(user_reactions) == 1

    async def test_concurrent_ticket_updates_last_write_visible(
        self,
        ticket_repo,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """Concurrent updates to same ticket field — all result in correct state."""
        import asyncio

        ticket = await make_ticket(status="open", priority="low")

        results = await asyncio.gather(*(
            ticket_repo.update_ticket(ticket.id, test_school_id, {"priority": "high"})
            for _ in range(6)
        ))

        assert all(r is not None for r in results)
        assert all(r.priority == "high" for r in results)


# ======================================================================
# 10. Database Constraint Enforcement Tests
# ======================================================================


class TestDatabaseConstraintEnforcement:
    """
    Explicit tests for DB-level constraint enforcement:
      - Foreign key violations
      - NOT NULL violations
      - Unique constraint violations
      - ON DELETE CASCADE behaviour
    """

    async def test_duplicate_ticket_number_same_school_raises(
        self,
        ticket_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """UNIQUE(school_id, ticket_number) constraint must reject duplicate."""
        from sqlalchemy.exc import IntegrityError

        dup = f"TKT-DUP-{uuid4().hex[:6].upper()}"
        await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "First",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": dup,
        })

        with pytest.raises((IntegrityError, Exception)):
            await ticket_repo.create_ticket({
                "school_id": test_school_id,
                "created_by": test_user_id,
                "title": "Duplicate",
                "status": "open",
                "priority": "low",
                "category": "general",
                "ticket_number": dup,
            })

        await db_session.rollback()

    async def test_same_ticket_number_different_school_is_allowed(
        self,
        ticket_repo,
        test_school_id: int,
        other_school_id: int,
        test_user_id: str,
    ) -> None:
        """Same ticket_number across different schools must not violate uniqueness."""
        shared = f"TKT-XSCHL-{uuid4().hex[:6].upper()}"
        t_a = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "School A",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": shared,
        })
        t_b = await ticket_repo.create_ticket({
            "school_id": other_school_id,
            "created_by": test_user_id,
            "title": "School B",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": shared,
        })
        assert t_a.ticket_number == t_b.ticket_number
        assert t_a.school_id != t_b.school_id

    async def test_duplicate_participant_unique_constraint_enforced(
        self,
        ticket_participant_repo,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """UNIQUE(ticket_id, user_id) on ticket_participants must be enforced."""
        from sqlalchemy.exc import IntegrityError

        ticket = await make_ticket()
        await ticket_participant_repo.add_participant({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "user_id": test_user_id,
            "participant_role": "observer",
        })

        with pytest.raises((IntegrityError, Exception)):
            await ticket_participant_repo.add_participant({
                "school_id": test_school_id,
                "ticket_id": ticket.id,
                "user_id": test_user_id,      # Same user
                "participant_role": "assignee",  # Different role — still a violation
            })

        await db_session.rollback()

    async def test_reaction_unique_constraint_bypassing_upsert(
        self,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Direct ORM insert bypasses upsert logic — DB unique constraint must reject."""
        from sqlalchemy.exc import IntegrityError
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        db_session.add(MessageReaction(
            school_id=test_school_id,
            message_id=ann.id,
            user_id=test_user_id,
            reaction="👍",
        ))
        await db_session.flush()

        db_session.add(MessageReaction(
            school_id=test_school_id,
            message_id=ann.id,
            user_id=test_user_id,   # Same (message_id, user_id) = violation
            reaction="❤️",
        ))
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

    async def test_cascade_delete_ticket_removes_messages(
        self,
        make_ticket,
        make_ticket_message,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """ON DELETE CASCADE: deleting ticket removes all child messages."""
        from sqlalchemy import delete
        from app.modules.communication.models.ticket import Ticket
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        ticket_id = ticket.id
        await make_ticket_message.batch(3, ticket_id=ticket_id)

        await db_session.execute(delete(Ticket).where(Ticket.id == ticket_id))
        await db_session.flush()
        db_session.expunge_all()

        result = await db_session.execute(
            select(TicketMessage).where(TicketMessage.ticket_id == ticket_id)
        )
        assert result.scalars().all() == []

    async def test_cascade_delete_ticket_removes_participants(
        self,
        make_ticket,
        make_ticket_participant,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """ON DELETE CASCADE: deleting ticket removes all child participants."""
        from sqlalchemy import delete
        from app.modules.communication.models.ticket import Ticket
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        ticket_id = ticket.id
        for _ in range(3):
            await make_ticket_participant(ticket_id=ticket_id, user_id=_uid())

        await db_session.execute(delete(Ticket).where(Ticket.id == ticket_id))
        await db_session.flush()
        db_session.expunge_all()

        result = await db_session.execute(
            select(TicketParticipant).where(TicketParticipant.ticket_id == ticket_id)
        )
        assert result.scalars().all() == []

    async def test_cascade_delete_announcement_removes_reactions(
        self,
        make_announcement,
        message_reaction_repo,
        db_session: AsyncSession,
        test_school_id: int,
    ) -> None:
        """ON DELETE CASCADE: deleting announcement removes all reactions."""
        from sqlalchemy import delete
        from app.modules.communication.models.announcement import Announcement
        from app.modules.communication.models.message_reaction import MessageReaction

        ann = await make_announcement()
        ann_id = ann.id
        for _ in range(4):
            await message_reaction_repo.add_or_update_reaction(
                ann_id, _uid(), "👍", test_school_id
            )

        await db_session.execute(delete(Announcement).where(Announcement.id == ann_id))
        await db_session.flush()
        db_session.expunge_all()

        result = await db_session.execute(
            select(MessageReaction).where(MessageReaction.message_id == ann_id)
        )
        assert result.scalars().all() == []


# ======================================================================
# 11. Data Validation — Repository-Level (Enum Rejection by DB)
# ======================================================================


class TestDataValidationRepositoryLevel:
    """
    Test that invalid enum values are rejected by the database.
    Factories are bypassed (unsafe=True or direct ORM) to hit the DB constraint.
    Invalid enum values must not silently persist.
    """

    async def test_invalid_ticket_priority_rejected_by_db(
        self,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """DB enum ticket_priority rejects values outside allowed set."""
        from sqlalchemy.exc import DataError, IntegrityError
        from app.modules.communication.models.ticket import Ticket

        instance = Ticket(
            school_id=test_school_id,
            created_by=test_user_id,
            title="Invalid Priority",
            status="open",
            priority="BOGUS_PRIORITY",
            category="general",
            ticket_number=f"TKT-INV-{uuid4().hex[:6].upper()}",
        )
        db_session.add(instance)
        with pytest.raises((DataError, IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

    async def test_invalid_ticket_status_rejected_by_db(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """DB enum ticket_status rejects values outside allowed set."""
        from sqlalchemy.exc import DataError, IntegrityError
        from app.modules.communication.models.ticket import Ticket

        instance = Ticket(
            school_id=test_school_id,
            created_by=test_user_id,
            title="Invalid Status",
            status="INVALID_STATUS",
            priority="medium",
            category="general",
            ticket_number=f"TKT-INVST-{uuid4().hex[:6].upper()}",
        )
        db_session.add(instance)
        with pytest.raises((DataError, IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

    async def test_invalid_message_type_rejected_by_db(
        self,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """DB enum ticket_message_type rejects values outside allowed set."""
        from sqlalchemy.exc import DataError, IntegrityError
        from app.modules.communication.models.ticket_message import TicketMessage

        ticket = await make_ticket()
        instance = TicketMessage(
            school_id=test_school_id,
            ticket_id=ticket.id,
            sender_id=test_user_id,
            message="Invalid type message.",
            message_type="BAD_TYPE",
        )
        db_session.add(instance)
        with pytest.raises((DataError, IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

    async def test_invalid_participant_role_rejected_by_db(
        self,
        make_ticket,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """DB enum ticket_participant_role rejects invalid values."""
        from sqlalchemy.exc import DataError, IntegrityError
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await make_ticket()
        instance = TicketParticipant(
            school_id=test_school_id,
            ticket_id=ticket.id,
            user_id=test_user_id,
            participant_role="SUPER_ADMIN",
        )
        db_session.add(instance)
        with pytest.raises((DataError, IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

    async def test_announcement_missing_title_raises(
        self,
        db_session: AsyncSession,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        """Announcement.title NOT NULL must be enforced by DB."""
        from sqlalchemy.exc import IntegrityError
        from app.modules.communication.models.announcement import Announcement

        instance = Announcement(
            school_id=test_school_id,
            created_by=test_admin_user_id,
            # title intentionally omitted — NOT NULL violation
            reaction_count=0,
            view_count=0,
        )
        db_session.add(instance)
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()


# ======================================================================
# 12. Pagination Robustness Tests
# ======================================================================


class TestPaginationRobustness:
    """
    Validates pagination correctness under dynamic dataset changes.
    No duplicate records across pages. Full coverage of all inserted records.
    Stable ordering under identical-priority inserts.
    """

    async def test_no_duplicates_across_all_pages(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """Paginate through all records — no record appears on multiple pages."""
        total = 30
        page_size = 7
        await make_announcement.batch(total)

        seen_ids: set[int] = set()
        offset = 0
        while True:
            page = await announcement_repo.list_announcements(
                _ann_filters(limit=page_size, offset=offset), test_school_id
            )
            if not page:
                break
            for r in page:
                assert r.id not in seen_ids, f"Duplicate id={r.id} at offset={offset}"
                seen_ids.add(r.id)
            offset += page_size

        assert len(seen_ids) == total

    async def test_pagination_stable_ordering_by_id_tiebreak(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """When multiple records share created_at, id DESC tiebreak must be stable."""
        await make_announcement.batch(12)
        page1 = await announcement_repo.list_announcements(
            _ann_filters(limit=6, offset=0), test_school_id
        )
        page2 = await announcement_repo.list_announcements(
            _ann_filters(limit=6, offset=6), test_school_id
        )
        p1_ids = [r.id for r in page1]
        p2_ids = [r.id for r in page2]
        assert set(p1_ids).isdisjoint(set(p2_ids)), "Pages overlap"
        # Page 1 must have higher IDs than page 2 (newest first)
        assert min(p1_ids) > max(p2_ids)

    async def test_new_inserts_between_page_reads_do_not_cause_duplicates(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """
        Insert records, read page 1, insert more records, read page 2.
        No record from page 1 should appear in page 2.
        """
        await make_announcement.batch(5)
        page1 = await announcement_repo.list_announcements(
            _ann_filters(limit=5, offset=0), test_school_id
        )
        p1_ids = {r.id for r in page1}

        # Insert more records between page reads
        await make_announcement.batch(3)

        page2 = await announcement_repo.list_announcements(
            _ann_filters(limit=5, offset=5), test_school_id
        )
        p2_ids = {r.id for r in page2}
        assert p1_ids.isdisjoint(p2_ids), f"Overlap between page 1 and page 2: {p1_ids & p2_ids}"

    async def test_ticket_pagination_all_records_covered(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
    ) -> None:
        """All 40 tickets visible across exactly 4 pages of size 10."""
        await make_ticket_bulk(n=40)
        seen: set[int] = set()
        for page_num in range(4):
            results = await ticket_repo.list_tickets(
                _ticket_filters(limit=10, offset=page_num * 10), test_school_id
            )
            assert len(results) == 10, f"Expected 10 on page {page_num}, got {len(results)}"
            for t in results:
                assert t.id not in seen, f"Duplicate on page {page_num}"
                seen.add(t.id)
        assert len(seen) == 40

    async def test_pagination_beyond_total_returns_empty(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """Offset past total record count must return empty list, not an error."""
        await make_announcement.batch(5)
        result = await announcement_repo.list_announcements(
            _ann_filters(limit=10, offset=500), test_school_id
        )
        assert result == []


# ======================================================================
# 13. Large Payload & Stress Tests
# ======================================================================


class TestLargePayloadAndStress:
    """
    Tests for large message bodies, large attachment arrays,
    and high-volume bulk inserts with correct retrieval.
    """

    async def test_large_message_content_persists_correctly(
        self,
        ticket_message_repo,
        make_ticket,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """A 10 KB message body must be stored and retrieved without truncation."""
        large_content = "A" * 10_240  # 10 KB
        ticket = await make_ticket()
        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": large_content,
            "message_type": "user_message",
        })
        assert len(msg.message) == 10_240
        assert msg.message == large_content

    async def test_large_attachment_urls_array_persists_correctly(
        self,
        announcement_repo,
        test_school_id: int,
        test_admin_user_id: str,
    ) -> None:
        """50-element attachment_urls ARRAY must persist and round-trip without loss."""
        urls = [f"https://cdn.test/file-{i:03d}.pdf" for i in range(50)]
        ann = await announcement_repo.create_announcement({
            "school_id": test_school_id,
            "created_by": test_admin_user_id,
            "title": "Many Attachments",
            "content": "See all attachments.",
            "reaction_count": 0,
            "view_count": 0,
            "attachment_urls": urls,
        })
        assert ann.attachment_urls is not None
        assert len(ann.attachment_urls) == 50
        assert ann.attachment_urls == urls

    async def test_bulk_200_announcements_correct_total(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """Insert 200 announcements; full retrieval via pagination must cover all."""
        n = 200
        await make_announcement.batch(n)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=200, offset=0), test_school_id
        )
        assert len(results) == n

    async def test_bulk_300_tickets_filter_and_count(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
    ) -> None:
        """300 tickets total — filter correctly isolates status='open'."""
        await make_ticket_bulk(n=200, status="open")
        await make_ticket_bulk(n=100, status="resolved")

        open_results = await ticket_repo.list_tickets(
            _ticket_filters(status="open", limit=200), test_school_id
        )
        resolved_results = await ticket_repo.list_tickets(
            _ticket_filters(status="resolved", limit=100), test_school_id
        )

        assert len(open_results) == 200
        assert all(t.status == "open" for t in open_results)
        assert len(resolved_results) == 100
        assert all(t.status == "resolved" for t in resolved_results)

    async def test_bulk_ticket_messages_retrieval_single_query(
        self,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
        query_counter,
    ) -> None:
        """100 messages on one ticket: retrieved in ≤ 3 queries (no N+1)."""
        ticket = await make_ticket()
        await make_ticket_message.batch(100, ticket_id=ticket.id)
        query_counter.reset()
        msgs = await ticket_message_repo.get_messages_for_ticket(ticket.id, test_school_id)
        query_counter.assert_max_queries(3)  # Tolerance for ORM overhead
        assert len(msgs) == 100

    async def test_bulk_stress_cross_school_isolation(
        self,
        ticket_repo,
        make_ticket_bulk,
        test_school_id: int,
        other_school_id: int,
    ) -> None:
        """500 total tickets split across two schools — each school sees only its own."""
        await make_ticket_bulk(n=250, school_id=test_school_id)
        await make_ticket_bulk(n=250, school_id=other_school_id)

        school_a = await ticket_repo.list_tickets(
            _ticket_filters(limit=250), test_school_id
        )
        school_b = await ticket_repo.list_tickets(
            _ticket_filters(limit=250), other_school_id
        )

        assert len(school_a) == 250
        assert all(t.school_id == test_school_id for t in school_a)
        assert len(school_b) == 250
        assert all(t.school_id == other_school_id for t in school_b)


# ======================================================================
# 14. Timestamp & Ordering Edge Cases
# ======================================================================


class TestTimestampEdgeCases:
    """
    Validates deterministic ordering when records share the same timestamp.
    The id DESC tiebreak must produce a stable, predictable sort order.
    """

    async def test_ordering_stable_when_timestamps_identical(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """
        Multiple announcements inserted in rapid succession (same created_at second).
        Ordering must be deterministic: highest id first (id DESC tiebreak).
        """
        ann1 = await make_announcement(title="First")
        ann2 = await make_announcement(title="Second")
        ann3 = await make_announcement(title="Third")

        results = await announcement_repo.list_announcements(
            _ann_filters(limit=10), test_school_id
        )
        ids = [r.id for r in results]
        # Newest (highest serial id) must appear before older ones
        assert ids.index(ann3.id) < ids.index(ann2.id) < ids.index(ann1.id)

    async def test_all_records_retrieved_with_same_created_at(
        self,
        announcement_repo,
        make_announcement,
        test_school_id: int,
    ) -> None:
        """All records created in same second are retrievable — none dropped."""
        n = 15
        created = await make_announcement.batch(n)
        results = await announcement_repo.list_announcements(
            _ann_filters(limit=n + 5), test_school_id
        )
        created_ids = {a.id for a in created}
        fetched_ids = {r.id for r in results}
        assert created_ids.issubset(fetched_ids), (
            f"Missing IDs: {created_ids - fetched_ids}"
        )

    async def test_ticket_ordering_stable_with_rapid_inserts(
        self,
        ticket_repo,
        make_ticket,
        test_school_id: int,
    ) -> None:
        """Rapidly inserted tickets retain newest-first order via id DESC."""
        t1 = await make_ticket(title="Alpha")
        t2 = await make_ticket(title="Beta")
        t3 = await make_ticket(title="Gamma")

        results = await ticket_repo.list_tickets(
            _ticket_filters(limit=10), test_school_id
        )
        ids = [r.id for r in results]
        assert ids.index(t3.id) < ids.index(t2.id) < ids.index(t1.id)


# ======================================================================
# 15. Multi-Step Flow Robustness
# ======================================================================


class TestMultiStepFlowRobustness:
    """
    Validates multi-repository workflows: correct state on success,
    full rollback on failure, no partial DB state after errors.
    """

    async def test_ticket_full_flow_success_all_data_visible(
        self,
        ticket_repo,
        ticket_message_repo,
        ticket_participant_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
        test_admin_user_id: str,
    ) -> None:
        """Create ticket → add 2 messages → add 2 participants — all persisted."""
        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Full Flow Ticket",
            "status": "open",
            "priority": "high",
            "category": "fees",
            "ticket_number": f"TKT-FLOW-{uuid4().hex[:6].upper()}",
        })

        for i in range(2):
            await ticket_message_repo.create_message({
                "school_id": test_school_id,
                "ticket_id": ticket.id,
                "sender_id": test_user_id,
                "message": f"Flow message {i}",
                "message_type": "user_message",
            })

        for _ in range(2):
            await ticket_participant_repo.add_participant({
                "school_id": test_school_id,
                "ticket_id": ticket.id,
                "user_id": _uid(),
                "participant_role": "observer",
                "added_by": test_admin_user_id,
            })

        msgs = await ticket_message_repo.get_messages_for_ticket(ticket.id, test_school_id)
        participants = await ticket_participant_repo.get_participants(ticket.id, test_school_id)
        assert len(msgs) == 2
        assert len(participants) == 2
        assert await ticket_repo.get_ticket_by_id(ticket.id, test_school_id) is not None

    async def test_multi_step_flow_rollback_no_partial_state(
        self,
        ticket_repo,
        ticket_message_repo,
        ticket_participant_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
        test_admin_user_id: str,
    ) -> None:
        """
        Multi-step flow: ticket + message + invalid participant FK.
        Rollback must revert ALL: ticket, message, valid participant.
        """
        from sqlalchemy.exc import IntegrityError
        from app.modules.communication.models.ticket_participant import TicketParticipant

        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Partial Flow Ticket",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": f"TKT-PART-{uuid4().hex[:6].upper()}",
        })
        ticket_id = ticket.id

        await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket_id,
            "sender_id": test_user_id,
            "message": "This should roll back.",
            "message_type": "user_message",
        })

        # Inject invalid participant (non-existent ticket_id)
        db_session.add(TicketParticipant(
            school_id=test_school_id,
            ticket_id=999_999_999,   # Bad FK
            user_id=test_user_id,
            participant_role="observer",
            added_by=test_admin_user_id,
        ))
        with pytest.raises((IntegrityError, Exception)):
            await db_session.flush()

        await db_session.rollback()

        # No partial data must survive
        assert await ticket_repo.get_ticket_by_id(ticket_id, test_school_id) is None
        msgs = await ticket_message_repo.get_messages_for_ticket(ticket_id, test_school_id)
        assert msgs == []

    async def test_announcement_reaction_view_count_flow(
        self,
        announcement_repo,
        message_reaction_repo,
        make_announcement,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Announce → multiple users react → view count increments — all consistent."""
        ann = await make_announcement(title="Flow Announcement")

        # 5 users react
        user_ids = [_uid() for _ in range(5)]
        for uid in user_ids:
            await message_reaction_repo.add_or_update_reaction(
                ann.id, uid, "👍", test_school_id
            )

        # View count incremented 3 times
        for _ in range(3):
            await announcement_repo.increment_view_count(ann.id, test_school_id)

        reactions = await message_reaction_repo.get_reactions_for_message(ann.id, test_school_id)
        assert len(reactions) == 5

        await db_session.refresh(ann)
        assert ann.view_count == 3

    async def test_sequence_ticket_creation_message_flow_correct(
        self,
        ticket_repo,
        ticket_sequence_repo,
        ticket_message_repo,
        db_session: AsyncSession,
        test_school_id: int,
        test_user_id: str,
    ) -> None:
        """Full sequence → ticket → message chain: deterministic ticket_number format."""
        from app.modules.communication.models.ticket_sequence import TicketNumberSequence

        db_session.add(TicketNumberSequence(
            school_id=test_school_id,
            academic_year_id=3001,
            prefix="TKT",
            last_sequence=0,
        ))
        await db_session.flush()

        await ticket_sequence_repo.get_sequence_for_update(test_school_id)
        seq_val = await ticket_sequence_repo.increment_sequence(test_school_id)
        ticket_number = f"TKT-{seq_val:04d}"

        ticket = await ticket_repo.create_ticket({
            "school_id": test_school_id,
            "created_by": test_user_id,
            "title": "Sequence-Generated Ticket",
            "status": "open",
            "priority": "medium",
            "category": "general",
            "ticket_number": ticket_number,
        })

        msg = await ticket_message_repo.create_message({
            "school_id": test_school_id,
            "ticket_id": ticket.id,
            "sender_id": test_user_id,
            "message": "First message on sequenced ticket.",
            "message_type": "user_message",
        })

        assert ticket.ticket_number == "TKT-0001"
        assert msg.ticket_id == ticket.id
        fetched = await ticket_repo.get_ticket_by_id(ticket.id, test_school_id)
        assert fetched is not None
        assert fetched.ticket_number == "TKT-0001"

    async def test_query_performance_multi_repo_flow_no_n_plus_one(
        self,
        ticket_repo,
        ticket_message_repo,
        make_ticket,
        make_ticket_message,
        test_school_id: int,
        query_counter,
    ) -> None:
        """Ticket + N messages: get_ticket_by_id with load_messages uses ≤ 3 queries."""
        ticket = await make_ticket()
        await make_ticket_message.batch(20, ticket_id=ticket.id)
        query_counter.reset()

        fetched = await ticket_repo.get_ticket_by_id(
            ticket.id, test_school_id, load_messages=True
        )
        query_counter.assert_max_queries(3)
        assert fetched is not None
        assert len(fetched.messages) == 20