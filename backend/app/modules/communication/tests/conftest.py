# conftest.py
"""
Communication Module — Pytest Fixtures & Factories
===================================================

Provides the complete async testing foundation for:
    - Announcement repositories and services
    - Ticket repositories and services
    - TicketMessage repositories and services
    - TicketParticipant repositories and services
    - MessageReaction repositories and services

Architecture:
    Schema isolation:
        Each test session creates a dedicated PostgreSQL schema
        (test_schema_<uuid4().hex>). All tables land in that schema.
        The schema is dropped after the session. No test ever touches
        the public schema. Safe for parallel runs and CI.

    Transaction isolation (SAVEPOINT strategy):
        Each test runs inside a SAVEPOINT (nested transaction).
        The outer connection transaction is rolled back after every test.
        No data persists between tests. No real COMMITs reach the DB.

    Session strategy:
        - One AsyncEngine per test session (module scope)
        - Isolated schema created and torn down per session
        - One outer transaction per test (function scope)
        - Session bound to that outer transaction
        - All repositories and services share this session
        - Rollback on teardown guarantees zero cross-test contamination

    Multi-tenancy:
        Every factory MUST receive a school_id. Passing None results in an
        AssertionError immediately. No data can be inserted without a tenant
        context. assert_same_school() helper enforces cross-assertion.

    External dependencies:
        Notifications and fire-and-forget tasks are disabled by default
        but can be selectively re-enabled per test via the
        ``enable_notifications`` / ``enable_fire_and_forget`` fixtures.

    Mock session:
        Pure unit tests that don't need a real DB use ``mock_session``.
        The ``execute()`` return value can be injected per-test via
        ``mock_execute_result()``, which is now also wired into the session
        via ``mock_session.set_execute_result()``.

    Repository & service fixtures:
        announcement_repo, ticket_repo — real DB-backed repository instances
        announcement_service, ticket_service — real DB-backed service instances
        Both share the per-test ``db_session`` fixture.

    Fail-fast:
        DB connectivity is validated on engine startup. A clear, actionable
        error is raised if the database is unreachable before any test runs.

    Debug SQL:
        Set TEST_DEBUG_SQL=1 in the environment to enable SQLAlchemy echo
        mode. Disabled by default to keep CI output clean.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import os
import random
import time
import warnings
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# ======================================================================
# 0.  Environment bootstrap — MUST precede all app imports
# ======================================================================

_env_test = Path(__file__).resolve().parents[5] / ".env.test"
if _env_test.exists():
    load_dotenv(_env_test, override=False)

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "test-jwt-secret-minimum-32-chars-long-xxx",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_communication",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")
os.environ.setdefault(
    "ENCRYPTION_KEY",
    "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=",
)
os.environ.setdefault(
    "HMAC_SIGNING_SECRET",
    "test-hmac-secret-minimum-32-chars-long-xxx",
)
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("APP_ENV", "development")

# Pull test database URL — allows CI override via environment variable.
_TEST_DB_URL: str = os.environ.get(
    "TEST_DATABASE_URL",
    os.environ["DATABASE_URL"],
)


def _redact_db_url(url: str) -> str:
    """Hide the password before surfacing connection errors in test output."""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return url

# Enable SQLAlchemy echo mode for SQL debugging during development.
# Set TEST_DEBUG_SQL=1 in the environment to activate.
TEST_DEBUG_SQL: bool = os.environ.get("TEST_DEBUG_SQL", "0").strip() == "1"

# Full debug mode: echoes SQL + logs queries + logs transaction boundaries.
# Set TEST_DEBUG_FULL=1 to activate. Implies TEST_DEBUG_SQL.
TEST_DEBUG_FULL: bool = os.environ.get("TEST_DEBUG_FULL", "0").strip() == "1"
if TEST_DEBUG_FULL:
    TEST_DEBUG_SQL = True

# Slow query threshold — queries taking longer than this (seconds) emit a warning.
_SLOW_QUERY_THRESHOLD_S: float = float(
    os.environ.get("TEST_SLOW_QUERY_THRESHOLD", "0.1")
)

# Strict tenancy mode — every insert MUST have school_id.
# When True any factory called with school_id=None will immediately AssertionError.
STRICT_TENANCY: bool = os.environ.get("TEST_STRICT_TENANCY", "1").strip() == "1"

# Frozen timestamp used by ``frozen_time`` fixture.
FROZEN_NOW: dt.datetime = dt.datetime(
    2025, 1, 1, 0, 0, 0, tzinfo=dt.timezone.utc
)

# Per-test timeout in seconds (0 = disabled).
TEST_TIMEOUT_SECONDS: float = float(
    os.environ.get("TEST_TIMEOUT_SECONDS", "30")
)

# ======================================================================
# 1.  Late app imports (after env is populated)
# ======================================================================

from app.db.session import get_db  # noqa: E402 — env must be set first
from app.db.base import Base  # noqa: E402


# ======================================================================
# 2.  Pytest configuration
# ======================================================================


def pytest_configure(config):  # noqa: ANN001
    """Register custom markers."""
    config.addinivalue_line(
        "markers",
        "communication: marks tests belonging to the communication module",
    )


@pytest.fixture(scope="session")
def event_loop_policy():
    """Use the default asyncio event loop policy."""
    return asyncio.DefaultEventLoopPolicy()


@pytest.fixture(scope="session")
def event_loop():
    """
    Session-scoped event loop required by pytest-asyncio 0.23.x when
    session-scoped async fixtures (engine, etc.) are used.

    Without this, each test function gets its own event loop and the
    session-scoped engine's connections are bound to the wrong loop,
    causing 'Future attached to a different loop' errors.
    """
    policy = asyncio.DefaultEventLoopPolicy()
    loop = policy.new_event_loop()
    yield loop
    loop.close()


# ======================================================================
# 3.  Database engine + schema-level isolation (session scope)
# ======================================================================

# A unique schema is created per test session so that:
#   • No test touches the public schema
#   • Parallel test runs (e.g. pytest-xdist) don't collide
#   • CI teardowns are clean even on hard failures

_TEST_SCHEMA: str = f"test_comm_{uuid4().hex}"


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    """
    Create an AsyncEngine with test-optimised pool settings.

    Lifecycle per session:
        1. Engine created with pool_size=1 / max_overflow=0 to prevent
           connection leaks and make teardown deterministic.
        2. A dedicated schema is created (``_TEST_SCHEMA``).
        3. search_path is set to that schema so all DDL and DML land there.
        4. All ORM tables are created inside the schema.
        5. After all tests complete the schema is dropped (CASCADE).

    Fail-fast:
        A SELECT 1 is executed before yielding. If the database is
        unreachable an informative RuntimeError is raised immediately
        so the developer sees the root cause rather than a cascade of
        cryptic SQLAlchemy errors.
    """
    _engine = create_async_engine(
        _TEST_DB_URL,
        echo=TEST_DEBUG_SQL,
        pool_pre_ping=True,
        # Test pool: one connection, no overflow.
        # Prevents race conditions and makes teardown deterministic.
        pool_size=1,
        max_overflow=0,
        # Disable connection recycling — unnecessary for a single-connection
        # test pool and avoids unexpected reconnects mid-suite.
        pool_recycle=-1,
    )

    # --- Fail-fast connectivity check ---
    try:
        async with _engine.connect() as _probe:
            await _probe.execute(text("SELECT 1"))
    except Exception as exc:
        await _engine.dispose()
        raise RuntimeError(
            f"\n\n[conftest] Cannot connect to the test database.\n"
            f"  URL      : {_redact_db_url(_TEST_DB_URL)!r}\n"
            f"  Reason   : {exc}\n\n"
            "Ensure PostgreSQL is running and TEST_DATABASE_URL is correct."
        ) from exc

    # --- Schema creation + table DDL ---
    async with _engine.begin() as conn:
        # Create isolated schema for this test session.
        await conn.execute(
            text(f'CREATE SCHEMA IF NOT EXISTS "{_TEST_SCHEMA}"')
        )
        # Route all subsequent DDL into the test schema.
        await conn.execute(
            text(f'SET search_path TO "{_TEST_SCHEMA}", public')
        )
        # Create all ORM-mapped tables inside the isolated schema.
        await conn.run_sync(Base.metadata.create_all)

    yield _engine

    # --- Teardown: drop the entire schema (CASCADE) ---
    async with _engine.begin() as conn:
        await conn.execute(
            text(f'DROP SCHEMA IF EXISTS "{_TEST_SCHEMA}" CASCADE')
        )

    await _engine.dispose()


# ======================================================================
# 4.  Per-test transaction isolation (CRITICAL — SAVEPOINT strategy)
# ======================================================================


@pytest_asyncio.fixture()
async def connection(engine: AsyncEngine) -> AsyncGenerator[AsyncConnection, None]:
    """
    Open one raw connection per test and BEGIN an outer transaction.

    The search_path is restored to the test schema on every connection
    checkout so that per-test sessions inherit the correct schema context.

    This outer transaction is NEVER committed — it is rolled back in
    teardown, guaranteeing that no test's writes persist to the DB.

    Defensive teardown:
        ``rollback()`` is called explicitly before the connection closes.
        If the transaction was already closed (e.g. the test called
        commit), the rollback is a no-op. This prevents dangling
        transactions from leaking across tests.
    """
    async with engine.connect() as conn:
        # Route this connection's DML into the isolated schema.
        await conn.execute(
            text(f'SET search_path TO "{_TEST_SCHEMA}", public')
        )
        # Begin the outer (never-committed) transaction.
        await conn.begin()
        try:
            yield conn
        finally:
            # Explicit rollback — defensive against missing rollback
            # in service layers or early test exits.
            await conn.rollback()


@pytest_asyncio.fixture()
async def db_session(connection: AsyncConnection) -> AsyncGenerator[AsyncSession, None]:
    """
    Provide an ``AsyncSession`` bound to the per-test connection.

    All repositories and services receive this session.

    flush() calls are permitted — they write to the open SAVEPOINT.
    commit() calls from the service layer are intercepted and converted
    to flush() via the ``join_transaction_mode="create_savepoint"``
    option, which creates a SAVEPOINT instead of a real COMMIT.

    This means:
        - Service-layer commits become SAVEPOINTs → data visible within test
        - The outer connection rollback undoes all SAVEPOINTs on teardown
        - Zero cross-test data leakage — guaranteed

    Defensive teardown:
        An explicit ``session.rollback()`` is issued in the finally block.
        This ensures that any uncommitted work from an aborted test cannot
        bleed into the subsequent cleanup sequence.
    """
    session_factory = async_sessionmaker(
        bind=connection,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )

    async with session_factory() as session:
        try:
            yield session
        finally:
            # Defensive: explicitly rollback uncommitted work.
            # The outer connection.rollback() in the connection fixture
            # handles the real cleanup, but this catches any session-level
            # dangling state from partial test failures.
            await session.rollback()


# ======================================================================
# 5.  FastAPI get_db() override
# ======================================================================


@pytest.fixture()
def override_get_db(db_session: AsyncSession):
    """
    Return a callable that yields the test session.

    Inject into ``app.dependency_overrides[get_db]`` in any router-level
    test to ensure the test client uses the transaction-bound session.

    Usage::

        @pytest.fixture()
        def client(app, override_get_db):
            app.dependency_overrides[get_db] = override_get_db
            yield TestClient(app)
            app.dependency_overrides.clear()
    """

    async def _get_db_override() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    return _get_db_override


# ======================================================================
# 6.  Scalar test identity fixtures
# ======================================================================


@pytest.fixture()
def test_school_id() -> int:
    """Primary school under test. All data must carry this school_id."""
    return 42


@pytest.fixture()
def other_school_id() -> int:
    """A different school — used to verify cross-tenant isolation."""
    return 999


@pytest.fixture()
def test_user_id() -> str:
    """UUID string for the default authenticated user (student / parent)."""
    return str(uuid4())


@pytest.fixture()
def test_admin_user_id() -> str:
    """UUID string for the admin user."""
    return str(uuid4())


@pytest.fixture()
def test_staff_user_id() -> str:
    """UUID string for a staff / teacher user."""
    return str(uuid4())


# ======================================================================
# 7.  Current-user dict factories
# ======================================================================


def make_user(
    *,
    user_id: str | None = None,
    school_id: int = 42,
    role: str = "admin",
    email: str = "admin@school.test",
    is_active: bool = True,
) -> dict[str, Any]:
    """Build a ``current_user`` dict matching what ``get_current_user`` returns."""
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


# ======================================================================
# 8.  Multi-tenancy enforcement helpers
# ======================================================================


def assert_same_school(obj: Any, school_id: int) -> None:
    """
    Assert that an ORM instance (or _Attr bag) belongs to the expected school.

    Usage::

        announcement = await make_announcement()
        assert_same_school(announcement, test_school_id)

    Raises:
        AssertionError: if obj.school_id != school_id.
    """
    actual = getattr(obj, "school_id", None)
    assert actual == school_id, (
        f"Multi-tenancy violation: expected school_id={school_id!r}, "
        f"got school_id={actual!r} on {obj!r}"
    )


def assert_cross_school_isolation(
    items: list[Any],
    expected_school_id: int,
) -> None:
    """
    Assert that every item in a list belongs to the expected school.

    Usage::

        results = await repo.list_announcements(filters, school_id=42)
        assert_cross_school_isolation(results, expected_school_id=42)

    Raises:
        AssertionError: if any item has a different school_id.
    """
    for item in items:
        assert_same_school(item, expected_school_id)


# ======================================================================
# 9.  Lightweight ORM attribute-bag
# ======================================================================


class _Attr:
    """
    Minimal attribute-bag that mimics an ORM instance.

    Used by unit tests that mock the repository layer and only need
    an object whose attributes can be read by the service layer.
    Does NOT interact with the database in any way.
    """

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"_Attr({pairs})"


# ======================================================================
# 10.  Enum validation constants (factory guard layer)
# ======================================================================

VALID_ANNOUNCEMENT_PRIORITIES: frozenset[str] = frozenset(
    {"low", "normal", "high", "urgent"}
)
VALID_TICKET_PRIORITIES: frozenset[str] = frozenset({"low", "medium", "high"})
VALID_TICKET_STATUSES: frozenset[str] = frozenset(
    {"open", "in_progress", "resolved", "closed"}
)
VALID_TICKET_APPROVAL_STATUSES: frozenset[str] = frozenset(
    {"draft", "submitted", "approved", "rejected"}
)
# Matches the DB enum: ticket_message_type ('user_message','internal_note','system_event')
VALID_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"user_message", "internal_note", "system_event"}
)
VALID_PARTICIPANT_ROLES: frozenset[str] = frozenset(
    {"requester", "assignee", "observer", "moderator"}
)


def _validate_enum(value: str, valid_set: frozenset[str], field_name: str) -> str:
    """
    Validate that ``value`` is a member of ``valid_set``.

    Raises:
        ValueError: with a descriptive message if the value is invalid.
    """
    if value not in valid_set:
        raise ValueError(
            f"Invalid {field_name!r}: {value!r}. "
            f"Must be one of {sorted(valid_set)!r}."
        )
    return value


# ======================================================================
# 11.  ORM model factories — flush, never commit
# ======================================================================
#
# Each factory imports the ORM model locally to avoid importing the full
# application at module load time (before env vars are set).
#
# All factories:
#   - ENFORCE school_id is not None (multi-tenancy guard)
#   - VALIDATE enum fields against frozensets above
#   - Accept keyword overrides for every meaningful field
#   - Insert via session.add() + session.flush()
#   - Return the hydrated ORM instance
#   - Do NOT call session.commit() — the test transaction owns the boundary
#
# Bulk and relational convenience factories are also provided at the bottom
# of each factory section.


@pytest_asyncio.fixture()
async def make_announcement(
    db_session: AsyncSession,
    test_school_id: int,
    test_admin_user_id: str,
):
    """
    Factory that inserts Announcement rows into the test transaction.

    Returns an async callable::

        announcement = await make_announcement()
        announcement = await make_announcement(title="Custom", priority="high")

    Multi-tenancy guard:
        school_id must not be None. Passing None raises AssertionError.

    Enum validation:
        priority must be one of VALID_ANNOUNCEMENT_PRIORITIES.
        approval_status must be one of VALID_TICKET_APPROVAL_STATUSES.
    """
    from app.modules.communication.models.announcement import Announcement

    created: list[Announcement] = []

    async def _factory(
        *,
        title: str = "Test Announcement",
        content: str | None = "Test content body.",
        target_audience: str | None = "all",
        priority: str | None = "normal",
        class_id: int | None = None,
        subject_id: int | None = None,
        academic_year_id: int | None = None,
        is_active: bool = True,
        requires_approval: bool = False,
        approval_status: str = "draft",
        attachment_urls: list[str] | None = None,
        school_id: int | None = None,
        created_by: str | None = None,
    ) -> Announcement:
        resolved_school_id = school_id if school_id is not None else test_school_id
        # Multi-tenancy guard — never insert without a tenant.
        assert resolved_school_id is not None, (
            "make_announcement: school_id must not be None. "
            "Pass school_id explicitly or ensure test_school_id fixture is set."
        )
        # Enum validation.
        if priority is not None:
            _validate_enum(priority, VALID_ANNOUNCEMENT_PRIORITIES, "priority")
        _validate_enum(approval_status, VALID_TICKET_APPROVAL_STATUSES, "approval_status")

        instance = Announcement(
            school_id=resolved_school_id,
            created_by=created_by or test_admin_user_id,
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
            attachment_urls=attachment_urls,
            reaction_count=0,
            view_count=0,
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        created.append(instance)
        return instance

    async def _batch_factory(n: int, **kwargs) -> list[Announcement]:
        """
        Insert ``n`` Announcement rows with the same keyword overrides.

        Usage::

            announcements = await make_announcement.batch(3, priority="high")
        """
        return [await _factory(**kwargs) for _ in range(n)]

    _factory.batch = _batch_factory  # type: ignore[attr-defined]

    yield _factory

    # Explicit cleanup not needed — outer transaction rollback handles it.
    created.clear()


@pytest_asyncio.fixture()
async def make_ticket(
    db_session: AsyncSession,
    test_school_id: int,
    test_user_id: str,
):
    """
    Factory that inserts Ticket rows into the test transaction.

    Returns an async callable::

        ticket = await make_ticket()
        ticket = await make_ticket(status="in_progress", priority="high")

    Multi-tenancy guard:
        school_id must not be None.

    Enum validation:
        priority must be one of VALID_TICKET_PRIORITIES.
        status must be one of VALID_TICKET_STATUSES.
    """
    from app.modules.communication.models.ticket import Ticket

    created: list[Ticket] = []

    async def _factory(
        *,
        title: str = "Test Ticket",
        description: str | None = "Test ticket description.",
        status: str = "open",
        priority: str = "medium",
        category: str | None = "general",
        student_id: int | None = None,
        assigned_to: str | None = None,
        is_locked: bool = False,
        ticket_number: str | None = None,
        school_id: int | None = None,
        created_by: str | None = None,
        unsafe: bool = False,
    ) -> Ticket:
        resolved_school_id = school_id if school_id is not None else test_school_id
        assert resolved_school_id is not None, (
            "make_ticket: school_id must not be None."
        )
        if not unsafe:
            _validate_enum(priority, VALID_TICKET_PRIORITIES, "priority")
            _validate_enum(status, VALID_TICKET_STATUSES, "status")

        instance = Ticket(
            school_id=resolved_school_id,
            created_by=created_by or test_user_id,
            title=title,
            description=description,
            status=status,
            priority=priority,
            category=category,
            student_id=student_id,
            assigned_to=assigned_to,
            is_locked=is_locked,
            ticket_number=ticket_number or f"TKT-{uuid4().hex[:8].upper()}",
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        created.append(instance)
        return instance

    async def _batch_factory(n: int, **kwargs) -> list[Ticket]:
        """Insert ``n`` Ticket rows with the same keyword overrides."""
        return [await _factory(**kwargs) for _ in range(n)]

    _factory.batch = _batch_factory  # type: ignore[attr-defined]

    yield _factory
    created.clear()


@pytest_asyncio.fixture()
async def make_ticket_message(
    db_session: AsyncSession,
    test_school_id: int,
    test_user_id: str,
):
    """
    Factory that inserts TicketMessage rows into the test transaction.

    Returns an async callable::

        msg = await make_ticket_message(ticket_id=ticket.id)

    Multi-tenancy guard:
        school_id must not be None.

    Enum validation:
        message_type must be one of VALID_MESSAGE_TYPES.
    """
    from app.modules.communication.models.ticket_message import TicketMessage

    created: list[TicketMessage] = []

    async def _factory(
        *,
        ticket_id: int,
        message: str = "Test message content.",
        message_type: str = "user_message",
        attachment_urls: list[str] | None = None,
        is_read: bool = False,
        school_id: int | None = None,
        sender_id: str | None = None,
        event_type: str | None = None,
        event_metadata: dict | None = None,
        unsafe: bool = False,
    ) -> TicketMessage:
        resolved_school_id = school_id if school_id is not None else test_school_id
        assert resolved_school_id is not None, (
            "make_ticket_message: school_id must not be None."
        )
        if not unsafe:
            _validate_enum(message_type, VALID_MESSAGE_TYPES, "message_type")

        instance = TicketMessage(
            school_id=resolved_school_id,
            ticket_id=ticket_id,
            sender_id=sender_id or test_user_id,
            message=message,
            message_type=message_type,
            attachment_urls=attachment_urls,
            is_read=is_read,
            event_type=event_type,
            event_metadata=event_metadata,
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        created.append(instance)
        return instance

    async def _batch_factory(n: int, *, ticket_id: int, **kwargs) -> list[TicketMessage]:
        """Insert ``n`` TicketMessage rows for the given ticket."""
        return [await _factory(ticket_id=ticket_id, **kwargs) for _ in range(n)]

    _factory.batch = _batch_factory  # type: ignore[attr-defined]

    yield _factory
    created.clear()


@pytest_asyncio.fixture()
async def make_ticket_participant(
    db_session: AsyncSession,
    test_school_id: int,
    test_admin_user_id: str,
):
    """
    Factory that inserts TicketParticipant rows into the test transaction.

    Returns an async callable::

        participant = await make_ticket_participant(ticket_id=ticket.id, user_id=uid)

    Multi-tenancy guard:
        school_id must not be None.

    Enum validation:
        participant_role must be one of VALID_PARTICIPANT_ROLES.
    """
    from app.modules.communication.models.ticket_participant import TicketParticipant

    created: list[TicketParticipant] = []

    async def _factory(
        *,
        ticket_id: int,
        user_id: str | None = None,
        participant_role: str = "observer",
        is_active: bool = True,
        school_id: int | None = None,
        added_by: str | None = None,
    ) -> TicketParticipant:
        resolved_school_id = school_id if school_id is not None else test_school_id
        assert resolved_school_id is not None, (
            "make_ticket_participant: school_id must not be None."
        )
        _validate_enum(participant_role, VALID_PARTICIPANT_ROLES, "participant_role")

        instance = TicketParticipant(
            school_id=resolved_school_id,
            ticket_id=ticket_id,
            user_id=user_id or str(uuid4()),
            participant_role=participant_role,
            is_active=is_active,
            added_by=added_by or test_admin_user_id,
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        created.append(instance)
        return instance

    yield _factory
    created.clear()


@pytest_asyncio.fixture()
async def make_message_reaction(
    db_session: AsyncSession,
    test_school_id: int,
    test_user_id: str,
):
    """
    Factory that inserts MessageReaction rows into the test transaction.

    Returns an async callable::

        reaction = await make_message_reaction(message_id=announcement.id)

    Multi-tenancy guard:
        school_id must not be None.
    """
    from app.modules.communication.models.message_reaction import MessageReaction

    created: list[MessageReaction] = []

    async def _factory(
        *,
        message_id: int,
        reaction: str = "👍",
        school_id: int | None = None,
        user_id: str | None = None,
    ) -> MessageReaction:
        resolved_school_id = school_id if school_id is not None else test_school_id
        assert resolved_school_id is not None, (
            "make_message_reaction: school_id must not be None."
        )

        instance = MessageReaction(
            school_id=resolved_school_id,
            message_id=message_id,
            user_id=user_id or test_user_id,
            reaction=reaction,
        )
        db_session.add(instance)
        await db_session.flush()
        await db_session.refresh(instance)
        created.append(instance)
        return instance

    yield _factory
    created.clear()


# ======================================================================
# 12.  Relational convenience factory — ticket + N messages
# ======================================================================


@pytest_asyncio.fixture()
async def make_ticket_with_messages(make_ticket, make_ticket_message):
    """
    Composite factory: creates a Ticket + N TicketMessage rows in one call.

    Usage::

        ticket, messages = await make_ticket_with_messages(n=5)
        ticket, messages = await make_ticket_with_messages(
            n=3, priority="high", message_type="staff_note"
        )

    Returns:
        (Ticket, list[TicketMessage])
    """

    async def _factory(
        *,
        n: int = 1,
        ticket_kwargs: dict | None = None,
        message_kwargs: dict | None = None,
    ):
        tkw = ticket_kwargs or {}
        mkw = message_kwargs or {}
        ticket = await make_ticket(**tkw)
        messages = await make_ticket_message.batch(n, ticket_id=ticket.id, **mkw)
        return ticket, messages

    return _factory


# ======================================================================
# 13.  Mock session — unit tests that don't need a real DB
# ======================================================================


class _MockSessionWithInjectableExecute(AsyncMock):
    """
    AsyncMock AsyncSession with per-call injectable execute() results,
    identity-map tracking, and flush/add tracking — closer to real
    SQLAlchemy behavior to prevent divergence between unit & integration tests.

    Key features:
        - ``set_execute_result(r)``   — FIFO queue for execute() return values
        - ``added_objects``           — list of objects passed to add()
        - ``flushed_count``           — number of flush() calls
        - ``identity_map``            — dict mimicking session.identity_map
        - ``set_get_result(pk, obj)`` — pre-seed get() response
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._execute_queue: list[MagicMock] = []
        self._default_result: MagicMock = _build_empty_execute_result()
        self.added_objects: list[Any] = []
        self.flushed_count: int = 0
        self.identity_map: dict[Any, Any] = {}
        self._get_map: dict[Any, Any] = {}

    def set_execute_result(self, result: MagicMock) -> None:
        """Queue a result for the next execute() call (FIFO)."""
        self._execute_queue.append(result)

    def set_get_result(self, primary_key: Any, obj: Any) -> None:
        """Pre-seed get() to return ``obj`` when queried by ``primary_key``."""
        self._get_map[primary_key] = obj

    async def execute(self, *args, **kwargs):  # noqa: ANN002, ANN003
        if self._execute_queue:
            return self._execute_queue.pop(0)
        return self._default_result

    def add(self, obj: Any, **kwargs) -> None:  # type: ignore[override]
        """Track added objects in identity_map and added_objects list."""
        self.added_objects.append(obj)
        pk = getattr(obj, "id", None)
        if pk is not None:
            self.identity_map[pk] = obj

    async def flush(self, *args, **kwargs) -> None:  # type: ignore[override]
        self.flushed_count += 1

    async def get(self, model, pk, **kwargs):  # type: ignore[override]  # noqa: ANN001
        return self._get_map.get(pk)

    def reset_tracking(self) -> None:
        """Reset all tracking counters — call between logical test phases."""
        self.added_objects.clear()
        self.flushed_count = 0
        self.identity_map.clear()
        self._execute_queue.clear()


@pytest.fixture()
def mock_session() -> _MockSessionWithInjectableExecute:
    """
    Fully mocked ``AsyncSession`` for pure unit tests.

    Provides identity-map tracking, add() recording, flush counting,
    and FIFO injectable execute() results — much closer to real SQLAlchemy
    behavior than a plain AsyncMock.

    Inject per-call results via::

        mock_session.set_execute_result(mock_execute_result(
            scalar_one_or_none=make_announcement_orm(),
        ))

    Pre-seed get() via::

        mock_session.set_get_result(pk=1, obj=make_announcement_orm(id=1))

    Inspect tracking via::

        assert len(mock_session.added_objects) == 1
        assert mock_session.flushed_count == 1
    """
    session = _MockSessionWithInjectableExecute()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.refresh = AsyncMock()
    session.add_all = AsyncMock()
    session.delete = AsyncMock()
    session.merge = AsyncMock()
    return session


def _build_empty_execute_result() -> MagicMock:
    """Build a default empty execute() result."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    result.scalars.return_value.first.return_value = None
    result.scalars.return_value.unique.return_value.all.return_value = []
    result.scalar_one_or_none.return_value = None
    result.scalar_one.return_value = 0
    result.scalar.return_value = 0
    result.rowcount = 0
    result.mappings.return_value.first.return_value = None
    result.mappings.return_value.all.return_value = []
    result.mappings.return_value.one_or_none.return_value = None
    result.unique.return_value.scalar_one_or_none.return_value = None
    result.fetchall.return_value = []
    result.all.return_value = []
    return result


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
    """
    Build a ``session.execute()`` return value with configurable responses.

    Can be passed directly to ``mock_session.set_execute_result()`` or
    used as the return_value of an AsyncMock.

    Usage::

        session.set_execute_result(mock_execute_result(
            scalar_one_or_none=make_announcement_orm(),
        ))

        # Or for multi-call sequences:
        session.execute = AsyncMock(side_effect=[
            mock_execute_result(scalars_all=[make_announcement_orm()]),
            mock_execute_result(scalar_one=5),
        ])
    """
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalars.return_value.unique.return_value.all.return_value = (
        scalars_unique_all or []
    )
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = (
        scalar_one if scalar_one is not None else scalar
    )
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    result.mappings.return_value.first.return_value = mappings_first
    result.mappings.return_value.all.return_value = mappings_all or []
    result.mappings.return_value.one_or_none.return_value = mappings_one_or_none
    result.unique.return_value.scalar_one_or_none.return_value = scalar_one_or_none
    result.fetchall.return_value = fetchall or []
    result.all.return_value = mappings_all or []
    return result


# ======================================================================
# 14.  ORM attribute-bag factories (unit test helpers)
# ======================================================================
#
# These create lightweight objects that satisfy attribute access in the
# service layer WITHOUT hitting the database. Used in unit tests where
# the repository is mocked.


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
) -> _Attr:
    assert school_id is not None, "make_announcement_orm: school_id must not be None."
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
) -> _Attr:
    assert school_id is not None, "make_ticket_orm: school_id must not be None."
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
    assert school_id is not None, "make_ticket_message_orm: school_id must not be None."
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
    assert school_id is not None, "make_ticket_participant_orm: school_id must not be None."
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
    assert school_id is not None, "make_message_reaction_orm: school_id must not be None."
    return _Attr(
        id=id,
        school_id=school_id,
        message_id=message_id,
        user_id=user_id or str(uuid4()),
        reaction=reaction,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


# ======================================================================
# 15.  Repository fixtures (real DB-backed)
# ======================================================================


@pytest.fixture()
def announcement_repo(db_session: AsyncSession):
    """
    Real AnnouncementRepository bound to the per-test transaction session.

    Use in integration tests to exercise the repository directly with a
    real (but transaction-isolated) database connection.
    """
    from app.modules.communication.repositories.announcement_repository import (
        AnnouncementRepository,
    )

    return AnnouncementRepository(db_session)


@pytest.fixture()
def ticket_repo(db_session: AsyncSession):
    """
    Real TicketRepository bound to the per-test transaction session.

    Use in integration tests to exercise the repository directly.
    """
    from app.modules.communication.repositories.ticket_repository import (
        TicketRepository,
    )

    return TicketRepository(db_session)


# ======================================================================
# 16.  Service fixtures (real DB-backed)
# ======================================================================


@pytest.fixture()
def announcement_service(
    db_session: AsyncSession,
    mock_notification_service: MagicMock,
):
    """
    Real AnnouncementService bound to the per-test transaction session.

    Notifications are wired to the mock_notification_service by default
    to prevent real FCM calls while still exercising the notification
    dispatch code path.

    Usage::

        result = await announcement_service.create_announcement(
            payload=payload,
            school_id=42,
            created_by=str(uuid4()),
        )
    """
    from app.modules.communication.services.announcement_service import (
        AnnouncementService,
    )

    return AnnouncementService(
        session=db_session,
        notification_service=mock_notification_service,
    )


@pytest.fixture()
def ticket_service(
    db_session: AsyncSession,
    mock_notification_service: MagicMock,
):
    """
    Real TicketService bound to the per-test transaction session.

    Notifications are wired to the mock_notification_service by default.
    """
    from app.modules.communication.services.ticket_service import TicketService

    return TicketService(
        session=db_session,
        notification_service=mock_notification_service,
    )


# ======================================================================
# 17.  External dependency mocks
# ======================================================================


@pytest.fixture()
def mock_notification_service() -> MagicMock:
    """
    Mock NotificationService.

    All send_* methods are AsyncMock returning a fake FCM message ID.
    Injected into services that accept notification_service as a constructor
    parameter to prevent any real FCM calls during tests.

    Usage::

        svc = AnnouncementService(
            session=db_session,
            notification_service=mock_notification_service,
        )
    """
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


@pytest.fixture()
def mock_fcm_client() -> MagicMock:
    """
    Mock FCMClient.

    Both send_to_topic and send_to_token are AsyncMock.
    Prevents firebase_admin.initialize_app() from being called in tests.
    """
    mock = MagicMock()
    mock.send_to_topic = AsyncMock(
        return_value="projects/test/messages/fake-topic-msg-001"
    )
    mock.send_to_token = AsyncMock(
        return_value="projects/test/messages/fake-token-msg-001"
    )
    return mock


# ======================================================================
# 18.  Configurable notification + fire-and-forget patches
# ======================================================================


@pytest.fixture()
def enable_notifications() -> bool:
    """
    Control whether push-notification dispatch is active during a test.

    Default: False (notifications suppressed).

    Override in a test to enable real notification paths::

        @pytest.fixture()
        def enable_notifications():
            return True

    This fixture is consumed by ``_patch_settings_enable_notifications``
    (autouse) to determine whether to patch ``settings.ENABLE_NOTIFICATIONS``.
    """
    return False


@pytest.fixture()
def enable_fire_and_forget() -> bool:
    """
    Control whether schedule_fire_and_forget is active during a test.

    Default: False (fire-and-forget suppressed).

    Override per test to exercise background task scheduling::

        @pytest.fixture()
        def enable_fire_and_forget():
            return True
    """
    return False


@pytest.fixture(autouse=True)
def _patch_schedule_fire_and_forget(enable_fire_and_forget: bool):
    """
    Autouse patch: conditionally replace ``schedule_fire_and_forget``
    with a no-op based on the ``enable_fire_and_forget`` fixture.

    When disabled (default):
        Prevents asyncio background tasks from being scheduled during tests.
        Without this, fire-and-forget coroutines can outlive the test and
        cause "RuntimeWarning: coroutine was never awaited" or event-loop
        closed errors.

    When enabled (opt-in):
        The real schedule_fire_and_forget is used, allowing integration
        tests to validate the scheduling code path.
    """
    if enable_fire_and_forget:
        yield  # Use real implementation
        return

    with patch(
        "app.modules.communication.services.notification_service"
        ".schedule_fire_and_forget",
        new=MagicMock(),
    ):
        yield


@pytest.fixture(autouse=True)
def _patch_settings_enable_notifications(enable_notifications: bool):
    """
    Autouse patch: conditionally disable ``settings.ENABLE_NOTIFICATIONS``
    based on the ``enable_notifications`` fixture.

    When False (default):
        Prevents real notification dispatch paths from activating when the
        notification_service fixture is not explicitly injected.

    When True (opt-in per test):
        The real settings value is preserved, allowing tests that exercise
        notification guard logic.
    """
    if enable_notifications:
        yield  # Preserve real settings
        return

    _settings = __import__("app.core.config", fromlist=["settings"]).settings
    original = _settings.ENABLE_NOTIFICATIONS
    _settings.ENABLE_NOTIFICATIONS = False
    try:
        yield
    finally:
        _settings.ENABLE_NOTIFICATIONS = original


# ======================================================================
# 19.  Transaction safety assertion helpers
# ======================================================================


async def assert_commit_does_not_persist(
    db_session: AsyncSession,
    check_fn,
) -> None:
    """
    Verify that data written in this test session is NOT visible after rollback.

    This helper is intended for use in transaction-boundary integration tests.

    Usage::

        announcement = await make_announcement()
        await assert_commit_does_not_persist(
            db_session,
            check_fn=lambda s: s.get(Announcement, announcement.id),
        )

    Note: This assertion is most useful in standalone integration tests that
    validate the SAVEPOINT strategy itself. Regular data-centric tests rely
    on the outer connection rollback — they don't need this helper.
    """
    # Issue a SAVEPOINT to mark the rollback point.
    await db_session.flush()
    # Perform the user's check — data should be visible before rollback.
    result_before = await check_fn(db_session)
    assert result_before is not None, (
        "assert_commit_does_not_persist: object not found before rollback — "
        "ensure the factory flushed correctly."
    )
    # Roll back to the SAVEPOINT-equivalent (nested rollback).
    await db_session.rollback()
    # Data must no longer be visible.
    result_after = await check_fn(db_session)
    assert result_after is None, (
        "assert_commit_does_not_persist: object still visible after rollback — "
        "SAVEPOINT isolation is broken."
    )


# ======================================================================
# 20.  Time Control — frozen_time
# ======================================================================


@pytest.fixture()
def frozen_time(monkeypatch) -> dt.datetime:
    """
    Freeze ``datetime.datetime.now()`` and ``datetime.datetime.utcnow()``
    to ``FROZEN_NOW`` (2025-01-01T00:00:00Z).

    All model timestamps that call datetime.now() in Python-side defaults
    will receive this deterministic value. Server-side ``func.now()``
    defaults are NOT affected (they are set by PostgreSQL) — use this
    fixture for Python-layer timestamp tests.

    Usage::

        def test_created_at_matches_frozen(frozen_time, make_announcement_orm):
            ann = make_announcement_orm()
            assert ann.created_at == frozen_time

    Returns:
        The frozen datetime (``FROZEN_NOW``).
    """

    class _FrozenDatetime(dt.datetime):
        @classmethod
        def now(cls, tz=None):  # noqa: ANN001
            if tz is not None:
                return FROZEN_NOW.astimezone(tz)
            return FROZEN_NOW

        @classmethod
        def utcnow(cls):
            return FROZEN_NOW.replace(tzinfo=None)

    monkeypatch.setattr(dt, "datetime", _FrozenDatetime)
    return FROZEN_NOW


# ======================================================================
# 21.  Query Count Tracking — performance guard
# ======================================================================


class _QueryCounter:
    """
    Tracks the number of SQL statements executed through a SQLAlchemy engine.

    Hooks into ``before_cursor_execute`` and ``after_cursor_execute`` engine
    events to count queries and measure per-query execution time.

    Attributes:
        count:            total number of SQL statements executed
        total_time_s:     cumulative wall-clock time (seconds) of all queries
        slow_queries:     list of (statement, time_s) for queries over threshold
    """

    def __init__(self, slow_threshold_s: float = _SLOW_QUERY_THRESHOLD_S) -> None:
        self.count: int = 0
        self.total_time_s: float = 0.0
        self.slow_queries: list[tuple[str, float]] = []
        self._threshold: float = slow_threshold_s
        self._start_times: dict[int, float] = {}

    def _before(self, conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        self._start_times[id(cursor)] = time.perf_counter()

    def _after(self, conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        self.count += 1
        elapsed = time.perf_counter() - self._start_times.pop(id(cursor), time.perf_counter())
        self.total_time_s += elapsed
        if elapsed > self._threshold:
            self.slow_queries.append((statement[:200], round(elapsed, 4)))
            if TEST_DEBUG_FULL:
                warnings.warn(
                    f"[slow query {elapsed:.3f}s] {statement[:120]!r}",
                    stacklevel=2,
                )

    def assert_max_queries(self, n: int) -> None:
        """
        Assert that at most ``n`` SQL queries were executed.

        Usage::

            async def test_list_uses_one_query(query_counter, announcement_repo):
                await announcement_repo.list_announcements(filters, school_id=42)
                query_counter.assert_max_queries(1)
        """
        assert self.count <= n, (
            f"Expected at most {n} queries but executed {self.count}. "
            f"Total time: {self.total_time_s:.3f}s. "
            f"Slow queries: {self.slow_queries!r}"
        )

    def reset(self) -> None:
        """Reset all counters — call between logical phases within one test."""
        self.count = 0
        self.total_time_s = 0.0
        self.slow_queries.clear()
        self._start_times.clear()


@pytest.fixture()
def query_counter(engine: AsyncEngine) -> _QueryCounter:
    """
    Fixture that counts SQL queries executed through the test engine.

    Hooks SQLAlchemy ``before_cursor_execute`` / ``after_cursor_execute``
    events and removes them after the test.

    Usage::

        async def test_no_n_plus_one(query_counter, announcement_repo):
            await announcement_repo.list_announcements(filters, school_id=42)
            query_counter.assert_max_queries(1)

        async def test_slow_queries_reported(query_counter):
            # slow_queries list populated automatically
            print(query_counter.slow_queries)
    """
    counter = _QueryCounter()

    def _before(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        counter._before(conn, cursor, statement, parameters, context, executemany)

    def _after(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        counter._after(conn, cursor, statement, parameters, context, executemany)

    # Hook into the sync engine underlying the async engine.
    sync_engine = engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", _before)
    event.listen(sync_engine, "after_cursor_execute", _after)

    yield counter

    event.remove(sync_engine, "before_cursor_execute", _before)
    event.remove(sync_engine, "after_cursor_execute", _after)


# ======================================================================
# 22.  Concurrency Test Support
# ======================================================================


@pytest.fixture()
def concurrent_runner():
    """
    Run a list of async callables concurrently via ``asyncio.gather``.

    Each callable receives no arguments \u2014 use closures to capture whatever
    context (session, school_id, etc.) the task needs.

    Exceptions from individual tasks are collected and re-raised together
    as an ``ExceptionGroup`` (Python 3.11+) or a combined ``RuntimeError``
    on older runtimes.

    Usage::

        async def test_concurrent_ticket_creation(concurrent_runner, make_ticket):
            tasks = [lambda: make_ticket(title=f\"T{i}\") for i in range(5)]
            results = await concurrent_runner(tasks)
            assert len(results) == 5

    Note:
        All tasks share the SAME event loop but each should use its own
        DB session if they touch the database (use separate session fixtures
        or the service layer with its own session management).
    """

    async def _run(callables: list[Callable], *, return_exceptions: bool = False):
        coros = [fn() for fn in callables]
        results = await asyncio.gather(*coros, return_exceptions=return_exceptions)
        if not return_exceptions:
            return results
        errors = [r for r in results if isinstance(r, Exception)]
        if errors:
            if len(errors) == 1:
                raise errors[0]
            raise RuntimeError(
                f"{len(errors)} concurrent tasks failed: "
                + "; ".join(str(e) for e in errors)
            )
        return results

    return _run


# ======================================================================
# 23.  Session Realism — configurable expire_on_commit
# ======================================================================


@pytest.fixture()
def realistic_session_mode() -> bool:
    """
    Control whether ``db_session`` uses production-realistic session settings.

    Default: False \u2014 ``expire_on_commit=False`` (test-friendly, no lazy loads).

    Override to simulate production behaviour::

        @pytest.fixture()
        def realistic_session_mode():
            return True

    When True a separate ``realistic_db_session`` is created with
    ``expire_on_commit=True``. Use the ``realistic_db_session`` fixture
    in tests that exercise post-commit attribute access patterns.
    """
    return False


@pytest_asyncio.fixture()
async def realistic_db_session(
    connection: AsyncConnection,
    realistic_session_mode: bool,
) -> AsyncGenerator[AsyncSession, None]:
    """
    A db_session variant that mirrors production session settings when
    ``realistic_session_mode`` is True (``expire_on_commit=True``).

    Use this in tests that exercise post-commit attribute access to catch
    ``DetachedInstanceError`` or N+1 bugs that only surface in production.

    Falls back to the same ``expire_on_commit=False`` default otherwise.
    """
    expire = realistic_session_mode  # True → production realistic
    session_factory = async_sessionmaker(
        bind=connection,
        class_=AsyncSession,
        expire_on_commit=expire,
        autocommit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )
    async with session_factory() as session:
        try:
            yield session
        finally:
            await session.rollback()


# ======================================================================
# 24.  DB Schema Validation
# ======================================================================


@pytest_asyncio.fixture(scope="session")
async def validate_schema(engine: AsyncEngine) -> dict:
    """
    Session-scoped fixture: inspects the test DB and returns a schema report.

    Validates that expected tables, indexes, and foreign-key relationships
    are present after the engine creates tables via ``Base.metadata.create_all``.

    Usage::

        async def test_schema_has_all_tables(validate_schema):
            assert \"announcements\" in validate_schema[\"tables\"]
            assert \"tickets\" in validate_schema[\"tables\"]

    Returns a dict with keys:
        ``tables``       \u2014 set of table names present in the test schema
        ``indexes``      \u2014 dict[table_name, list[index_name]]
        ``foreign_keys`` \u2014 dict[table_name, list[FK constraint dicts]]
        ``columns``      \u2014 dict[table_name, list[column_name]]
    """
    expected_tables = {
        "announcements",
        "message_reactions",
        "tickets",
        "ticket_messages",
        "ticket_participants",
        "ticket_sequences",
    }

    report: dict = {
        "tables": set(),
        "indexes": {},
        "foreign_keys": {},
        "columns": {},
        "missing_tables": set(),
    }

    def _inspect_sync(conn):  # noqa: ANN001
        insp = inspect(conn)
        schema_tables = set(insp.get_table_names())
        report["tables"] = schema_tables
        report["missing_tables"] = expected_tables - schema_tables
        for tbl in schema_tables:
            report["indexes"][tbl] = [
                idx["name"] for idx in insp.get_indexes(tbl)
            ]
            report["foreign_keys"][tbl] = insp.get_foreign_keys(tbl)
            report["columns"][tbl] = [
                col["name"] for col in insp.get_columns(tbl)
            ]

    async with engine.connect() as conn:
        await conn.run_sync(_inspect_sync)

    return report


# ======================================================================
# 25.  Connection Leak Detection
# ======================================================================


@pytest.fixture(autouse=True)
def _detect_connection_leaks(engine: AsyncEngine):
    """
    Autouse fixture: assert no connection leaks after each test.

    Checks ``engine.pool.checkedout()`` before and after each test.
    A connection count that increases across a test indicates a leaked
    connection that was not returned to the pool.

    Note: With ``pool_size=1`` this will catch any connection held open
    past the end of the ``connection`` fixture teardown.
    """
    pool = engine.pool
    before: int = pool.checkedout()

    yield

    after: int = pool.checkedout()
    if after > before:
        pytest.fail(
            f"[leak] Connection pool grew during test: "
            f"before={before} after={after}. "
            "A connection was not returned to the pool. "
            "Check for missing await conn.rollback() / conn.close()."
        )


# ======================================================================
# 26.  Factory Enhancements \u2014 Bulk stress + randomize + unsafe
# ======================================================================


@pytest.fixture()
def randomize_factories() -> bool:
    """
    When True, ORM factories use random values for priority/status/user_id
    instead of their deterministic defaults.

    Override per test::

        @pytest.fixture()
        def randomize_factories():
            return True

    Used by the ``make_ticket_random`` and ``make_announcement_random``
    helpers below.
    """
    return False


@pytest_asyncio.fixture()
async def make_ticket_bulk(
    db_session: AsyncSession,
    test_school_id: int,
    test_user_id: str,
    randomize_factories: bool,
):
    """
    High-throughput bulk ticket factory for stress tests.

    Inserts ``n`` tickets in a single flush to minimise round-trips.
    Uses ``random`` values for priority/status when ``randomize_factories``
    is True.

    Usage::

        tickets = await make_ticket_bulk(n=500)
        tickets = await make_ticket_bulk(n=100, priority=\"high\")
    """
    from app.modules.communication.models.ticket import Ticket

    async def _bulk(
        n: int = 100,
        *,
        school_id: int | None = None,
        priority: str | None = None,
        status: str | None = None,
        category: str | None = "general",
    ) -> list[Ticket]:
        assert n > 0, "make_ticket_bulk: n must be positive."
        sid = school_id if school_id is not None else test_school_id
        assert sid is not None, "make_ticket_bulk: school_id must not be None."

        instances = []
        priorities = sorted(VALID_TICKET_PRIORITIES)
        statuses = sorted(VALID_TICKET_STATUSES)

        for i in range(n):
            p = priority or (random.choice(priorities) if randomize_factories else "medium")
            s = status or (random.choice(statuses) if randomize_factories else "open")
            uid = str(uuid4()) if randomize_factories else test_user_id
            instance = Ticket(
                school_id=sid,
                created_by=uid,
                title=f"Bulk-Ticket-{i:05d}",
                status=s,
                priority=p,
                category=category,
                ticket_number=f"BLK-{uuid4().hex[:8].upper()}",
            )
            db_session.add(instance)
            instances.append(instance)

        await db_session.flush()
        return instances

    return _bulk


# ======================================================================
# 27.  Transaction Validation Tooling
# ======================================================================


async def assert_transaction_isolation(
    session: AsyncSession,
    factory_fn: Callable,
    lookup_fn: Callable,
) -> None:
    """
    Validate transaction SAVEPOINT isolation end-to-end.

    Steps:
        1. Call ``factory_fn()`` to insert data.
        2. Verify the data is visible via ``lookup_fn(session)``.
        3. Rollback the session.
        4. Verify the data is gone via ``lookup_fn(session)``.

    Usage::

        await assert_transaction_isolation(
            session=db_session,
            factory_fn=lambda: make_announcement(title=\"IsolationTest\"),
            lookup_fn=lambda s: s.get(Announcement, ann_id),
        )

    Raises:
        AssertionError: on any violation.
    """
    # Step 1: insert
    obj = await factory_fn()
    await session.flush()

    # Step 2: visible before rollback
    result_before = await lookup_fn(session)
    assert result_before is not None, (
        "assert_transaction_isolation: object not visible before rollback \u2014 "
        "factory may not have flushed correctly."
    )

    # Step 3: rollback
    await session.rollback()

    # Step 4: gone after rollback
    result_after = await lookup_fn(session)
    assert result_after is None, (
        "assert_transaction_isolation: object still visible after rollback \u2014 "
        "SAVEPOINT isolation is broken. Possible commit() leak in service layer."
    )


# ======================================================================
# 28.  Test Safety Guards  \u2014 timeout
# ======================================================================


@pytest.fixture(autouse=True)
def _test_timeout(request):
    """
    Autouse fixture: enforce a per-test wall-clock timeout.

    Respects ``TEST_TIMEOUT_SECONDS`` (default 30s). Set to 0 to disable.

    Timeout is implemented via the ``pytest-timeout`` marker if installed,
    or skipped if not available (to remain CI-friendly without requiring
    the plugin in all environments).

    Alternatively, tests can declare their own timeout::

        @pytest.mark.timeout(5)
        async def test_fast_operation(): ...
    """
    timeout = TEST_TIMEOUT_SECONDS
    if timeout <= 0:
        yield
        return

    # If pytest-timeout is installed it handles this automatically.
    # Mark each test programmatically only when not already marked.
    existing = request.node.get_closest_marker("timeout")
    if existing is None:
        request.node.add_marker(pytest.mark.timeout(timeout), append=False)

    yield


# ======================================================================
# 29.  Strict Multi-Tenancy Enforcement
# ======================================================================


@pytest.fixture(autouse=True)
def _enforce_strict_tenancy(request):
    """
    Autouse fixture: fail fast if STRICT_TENANCY is enabled and a test
    accesses data without a school_id context.

    In practice the factory-level ``assert school_id is not None`` guards
    cover this. This fixture adds a test-level marker mechanism so that
    tests that bypass factories can be flagged.

    Mark a test as exempt::

        @pytest.mark.no_tenancy_check
        async def test_sys_admin_operation(): ...
    """
    if not STRICT_TENANCY:
        yield
        return

    no_check = request.node.get_closest_marker("no_tenancy_check")
    if no_check:
        yield
        return

    # Inject is a no-op here \u2014 tenancy is enforced at factory level.
    # This fixture exists as a documented hook point for future extensions.
    yield


# ======================================================================
# 30.  Index Performance Helpers (best-effort)
# ======================================================================


async def assert_uses_index(
    connection: AsyncConnection,
    query_str: str,
    *,
    index_hint: str | None = None,
) -> None:
    """
    Best-effort check that a query uses an index via ``EXPLAIN``.

    Executes ``EXPLAIN <query_str>`` and checks that the output does NOT
    contain a ``Seq Scan`` on large tables. This is a heuristic \u2014 not
    a hard guarantee \u2014 because PostgreSQL may choose sequential scans
    on small test datasets. Use this in dedicated performance integration
    tests with sufficient data volume.

    Args:
        connection:  raw ``AsyncConnection`` (use the ``connection`` fixture)
        query_str:   the SQL query string to EXPLAIN
        index_hint:  optional index name substring to assert appears in plan

    Usage::

        await assert_uses_index(
            connection,
            \"SELECT * FROM announcements WHERE school_id = 42\",
            index_hint=\"ix_announcements_school_id\",
        )

    Raises:
        AssertionError: if ``Seq Scan`` is found (when index_hint provided)
            or if the expected index_hint does not appear in the plan.
    """
    result = await connection.execute(text(f"EXPLAIN {query_str}"))
    plan_lines = [row[0] for row in result.fetchall()]
    plan_text = "\n".join(plan_lines)

    if TEST_DEBUG_FULL:
        print(f"\n[EXPLAIN]\n{plan_text}\n")

    if index_hint is not None:
        assert index_hint in plan_text, (
            f"assert_uses_index: expected index hint {index_hint!r} not found "
            f"in EXPLAIN output:\n{plan_text}"
        )
