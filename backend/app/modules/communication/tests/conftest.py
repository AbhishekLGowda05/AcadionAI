"""
Communication module — pytest fixtures (mock AsyncSession, no real database).
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-svc-key")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "test-jwt-secret-minimum-32-chars-long-xxx",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini")
os.environ.setdefault(
    "ENCRYPTION_KEY",
    "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=",
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ.setdefault("ENVIRONMENT", "test")

import app.modules.core.models.school  # noqa: E402
import app.modules.core.models.profile  # noqa: E402
import app.modules.core.models.academic_year  # noqa: E402
import app.modules.academic.models.classes  # noqa: E402
import app.modules.academic.models.subjects  # noqa: E402
import app.modules.academic.models.stream  # noqa: E402
import app.modules.student_management.models.student  # noqa: E402
import app.modules.communication.models.announcement  # noqa: E402
import app.modules.communication.models.ticket  # noqa: E402
import app.modules.communication.models.ticket_message  # noqa: E402
import app.modules.communication.models.ticket_participant  # noqa: E402
import app.modules.communication.models.message_reaction  # noqa: E402
import app.modules.communication.models.ticket_sequence  # noqa: E402


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "communication: marks tests belonging to the communication module",
    )


@pytest.fixture()
def mock_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.delete = MagicMock()
    session.merge = AsyncMock()
    session.get = AsyncMock(return_value=None)
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalars.return_value.unique.return_value.all.return_value = []
    mock_result.unique.return_value.scalar_one_or_none.return_value = None
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar_one.return_value = 0
    mock_result.scalar.return_value = 0
    mock_result.rowcount = 0
    mock_result.mappings.return_value.first.return_value = None
    mock_result.mappings.return_value.all.return_value = []
    mock_result.all.return_value = []
    session.execute = AsyncMock(return_value=mock_result)
    return session


@pytest.fixture()
def db_session(mock_session: AsyncMock) -> AsyncMock:
    return mock_session


@pytest.fixture()
def override_get_db(mock_session: AsyncMock):
    async def _get_db():
        yield mock_session

    return _get_db


@pytest.fixture()
def test_school_id() -> int:
    return 42


@pytest.fixture()
def other_school_id() -> int:
    return 999


@pytest.fixture()
def test_user_id() -> str:
    return str(uuid4())


@pytest.fixture()
def test_admin_user_id() -> str:
    return str(uuid4())


@pytest.fixture()
def test_staff_user_id() -> str:
    return str(uuid4())


def make_user(
    *,
    user_id: str | None = None,
    school_id: int = 42,
    role: str = "admin",
    email: str = "admin@school.test",
    is_active: bool = True,
) -> dict[str, Any]:
    return {
        "user_id": user_id or str(uuid4()),
        "email": email,
        "school_id": school_id,
        "role": role,
        "is_active": is_active,
    }


@pytest.fixture()
def admin_user(test_school_id: int, test_admin_user_id: str) -> dict[str, Any]:
    return make_user(user_id=test_admin_user_id, school_id=test_school_id, role="admin")


@pytest.fixture()
def teacher_user(test_school_id: int, test_staff_user_id: str) -> dict[str, Any]:
    return make_user(
        user_id=test_staff_user_id,
        school_id=test_school_id,
        role="teacher",
        email="teacher@school.test",
    )


@pytest.fixture()
def student_user(test_school_id: int, test_user_id: str) -> dict[str, Any]:
    return make_user(
        user_id=test_user_id,
        school_id=test_school_id,
        role="student",
        email="student@school.test",
    )


@pytest.fixture()
def other_school_user(other_school_id: int) -> dict[str, Any]:
    return make_user(
        school_id=other_school_id,
        role="admin",
        email="hacker@other-school.test",
    )


def assert_same_school(obj: Any, school_id: int) -> None:
    actual = getattr(obj, "school_id", None)
    assert actual == school_id, (
        f"Multi-tenancy violation: expected school_id={school_id!r}, got {actual!r}"
    )


def assert_cross_school_isolation(items: list[Any], expected_school_id: int) -> None:
    for item in items:
        assert_same_school(item, expected_school_id)


class _Attr:
    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"_Attr({pairs})"


VALID_ANNOUNCEMENT_PRIORITIES: frozenset[str] = frozenset(
    {"low", "normal", "high", "urgent"}
)
VALID_TICKET_PRIORITIES: frozenset[str] = frozenset({"low", "medium", "high", "urgent"})
VALID_TICKET_STATUSES: frozenset[str] = frozenset(
    {"open", "in_progress", "waiting_on_parent", "waiting_on_school", "resolved", "closed"}
)
VALID_TICKET_APPROVAL_STATUSES: frozenset[str] = frozenset(
    {"draft", "submitted", "approved", "rejected"}
)
VALID_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"user_message", "internal_note", "system_event"}
)
VALID_PARTICIPANT_ROLES: frozenset[str] = frozenset(
    {"requester", "assignee", "observer", "moderator", "creator"}
)


def mock_execute_result(
    *,
    scalars_all: list | None = None,
    scalars_first: Any = None,
    scalars_unique_all: list | None = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    rowcount: int = 0,
    mappings_first: Any = None,
    mappings_all: list | None = None,
    mappings_one_or_none: Any = None,
    fetchall: list | None = None,
) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalars.return_value.unique.return_value.all.return_value = (
        scalars_unique_all or []
    )
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = scalar_one if scalar_one is not None else scalar
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    result.mappings.return_value.first.return_value = mappings_first
    result.mappings.return_value.all.return_value = mappings_all or []
    result.mappings.return_value.one_or_none.return_value = mappings_one_or_none
    result.unique.return_value.scalar_one_or_none.return_value = scalar_one_or_none
    result.fetchall.return_value = fetchall or []
    result.all.return_value = mappings_all or []
    return result


def make_announcement_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    created_by: str | None = None,
    title: str = "Test Announcement",
    content: str | None = "Test content.",
    target_audience: str | None = "all",
    priority: str | None = "normal",
    class_id: int | None = None,
    subject_id: int | None = None,
    academic_year_id: int | None = None,
    is_active: bool = True,
    requires_approval: bool = False,
    approval_status: str = "draft",
    approved_by: str | None = None,
    published_at: dt.datetime | None = None,
    attachment_urls: list[str] | None = None,
    reaction_count: int = 0,
    view_count: int = 0,
    reactions: list | None = None,
    created_at: dt.datetime | None = None,
    is_deleted: bool = False,
) -> _Attr:
    assert school_id is not None
    return _Attr(
        id=id,
        school_id=school_id,
        created_by=created_by or str(uuid4()),
        title=title,
        content=content,
        target_audience=target_audience,
        priority=priority,
        class_id=class_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
        is_active=is_active,
        requires_approval=requires_approval,
        approval_status=approval_status,
        approved_by=approved_by,
        published_at=published_at,
        attachment_urls=attachment_urls,
        reaction_count=reaction_count,
        view_count=view_count,
        reactions=reactions or [],
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
        is_deleted=is_deleted,
    )


def make_ticket_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    created_by: str | None = None,
    title: str = "Test Ticket",
    description: str | None = "Test description.",
    status: str = "open",
    priority: str = "medium",
    category: str | None = "general",
    student_id: int | None = None,
    assigned_to: str | None = None,
    is_locked: bool = False,
    ticket_number: str = "TKT-00001",
    resolved_at: dt.datetime | None = None,
    closed_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
    academic_year_id: int | None = None,
) -> _Attr:
    assert school_id is not None
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        created_by=created_by or str(uuid4()),
        title=title,
        description=description,
        status=status,
        priority=priority,
        category=category,
        student_id=student_id,
        assigned_to=assigned_to,
        is_locked=is_locked,
        ticket_number=ticket_number,
        resolved_at=resolved_at,
        closed_at=closed_at,
        created_at=created_at or now,
        updated_at=updated_at or now,
        academic_year_id=academic_year_id,
    )


def make_ticket_message_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    ticket_id: int = 1,
    sender_id: str | None = None,
    message: str = "Test message content.",
    message_type: str = "user_message",
    attachment_urls: list[str] | None = None,
    is_read: bool = False,
    created_at: dt.datetime | None = None,
) -> _Attr:
    assert school_id is not None
    return _Attr(
        id=id,
        school_id=school_id,
        ticket_id=ticket_id,
        sender_id=sender_id or str(uuid4()),
        message=message,
        message_type=message_type,
        attachment_urls=attachment_urls,
        is_read=is_read,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_ticket_participant_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    ticket_id: int = 1,
    user_id: str | None = None,
    participant_role: str = "observer",
    is_active: bool = True,
    added_by: str | None = None,
    created_at: dt.datetime | None = None,
) -> _Attr:
    assert school_id is not None
    return _Attr(
        id=id,
        school_id=school_id,
        ticket_id=ticket_id,
        user_id=user_id or str(uuid4()),
        participant_role=participant_role,
        is_active=is_active,
        added_by=added_by or str(uuid4()),
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_message_reaction_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    message_id: int = 1,
    user_id: str | None = None,
    reaction: str = "👍",
    created_at: dt.datetime | None = None,
) -> _Attr:
    assert school_id is not None
    return _Attr(
        id=id,
        school_id=school_id,
        message_id=message_id,
        user_id=user_id or str(uuid4()),
        reaction=reaction,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_ticket_sequence_orm(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int | None = 5,
    prefix: str = "TCK",
    last_sequence: int = 0,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        prefix=prefix,
        last_sequence=last_sequence,
    )


@pytest.fixture()
def mock_notification_service() -> MagicMock:
    mock = MagicMock()
    mock.send_announcement_notification = AsyncMock(
        return_value="projects/test/messages/fake-msg-id-001"
    )
    mock.send_ticket_message_notification = AsyncMock(
        return_value="projects/test/messages/fake-msg-id-002"
    )
    mock.send_ticket_status_notification = AsyncMock(
        return_value="projects/test/messages/fake-msg-id-003"
    )
    return mock


@pytest.fixture(autouse=True)
def _patch_schedule_fire_and_forget():
    with patch(
        "app.modules.communication.services.notification_service.schedule_fire_and_forget",
        new=MagicMock(),
    ):
        yield


@pytest.fixture(autouse=True)
def _patch_settings_enable_notifications():
    _settings = __import__("app.core.config", fromlist=["settings"]).settings
    original = _settings.ENABLE_NOTIFICATIONS
    _settings.ENABLE_NOTIFICATIONS = False
    try:
        yield
    finally:
        _settings.ENABLE_NOTIFICATIONS = original


@pytest.fixture()
def query_counter(mock_session: AsyncMock):
    class _Q:
        def reset(self) -> None:
            return

        def assert_max_queries(self, n: int) -> None:
            return

    return _Q()


@pytest.fixture()
def announcement_repo(mock_session: AsyncMock):
    from app.modules.communication.repositories.announcement_repository import (
        AnnouncementRepository,
    )

    return AnnouncementRepository(mock_session)


@pytest.fixture()
def ticket_repo(mock_session: AsyncMock):
    from app.modules.communication.repositories.ticket_repository import (
        TicketRepository,
    )

    return TicketRepository(mock_session)


@pytest.fixture()
def announcement_service(mock_session: AsyncMock, mock_notification_service: MagicMock):
    from app.modules.communication.services.announcement_service import AnnouncementService

    return AnnouncementService(
        session=mock_session,
        notification_service=mock_notification_service,
    )


@pytest.fixture()
def ticket_service(mock_session: AsyncMock):
    from app.modules.communication.services.ticket_service import TicketService

    return TicketService(session=mock_session)
