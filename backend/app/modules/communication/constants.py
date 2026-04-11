"""
Communication Module — Shared Constants
========================================

Single source of truth for all allowed-value sets validated at the schema
layer across the communication module.

CRITICAL — DB ALIGNMENT REQUIREMENT:
    The sets below MUST exactly match the corresponding database enum types
    and CHECK constraints.  They are NOT free to diverge.

    * Ticket fields (status, priority, category) map to PostgreSQL enum types
      (ticket_status, ticket_priority, ticket_category_type).  Adding or
      removing a value REQUIRES a database migration first.

    * Announcement fields (target_audience, priority) are validated by CHECK
      constraints on the text columns.  Changing allowed values also
      REQUIRES a database migration to keep the constraint in sync.

    * ALLOWED_REACTIONS is the sole exception: the DB enforces only a
      char_length(1–10) guard, so new emoji can be added here without a
      migration.  All other constants are migration-gated.

Import pattern in schema files:

    from app.modules.communication.constants import (
        ALLOWED_REACTIONS,
        ALLOWED_AUDIENCES,
        ALLOWED_PRIORITIES,
        ALLOWED_STATUSES,
        ALLOWED_CATEGORIES,
    )

Do NOT duplicate these values in individual schema files.
"""

from __future__ import annotations

# ══════════════════════════════════════════════════════════════════════════════
# Reactions
# ══════════════════════════════════════════════════════════════════════════════

ALLOWED_REACTIONS: frozenset[str] = frozenset({"👍", "❤️", "😮", "😢", "🎉"})
"""
Emoji reactions permitted on announcements and messages.
DB enforces a char_length(1–10) guard; the application layer enforces this set.
"""

# ══════════════════════════════════════════════════════════════════════════════
# Announcement constants
# ══════════════════════════════════════════════════════════════════════════════

ALLOWED_AUDIENCES: frozenset[str] = frozenset(
    {"all", "students", "parents", "teachers", "staff"}
)
"""
Broad audience scopes for announcements.
Aligns with the target_audience column (text, nullable).
"""

ALLOWED_PRIORITIES: frozenset[str] = frozenset({"low", "normal", "high", "urgent"})
"""
Display priority hints for announcements.
Aligns with the priority column (text, nullable) on the announcements table.

Note: tickets use a *separate* priority set (ALLOWED_TICKET_PRIORITIES) that
includes 'medium' instead of 'normal'.
"""

# ══════════════════════════════════════════════════════════════════════════════
# Ticket constants  (maps to DB enums: ticket_status, ticket_priority,
#                    ticket_category_type)
# ══════════════════════════════════════════════════════════════════════════════

ALLOWED_STATUSES: frozenset[str] = frozenset(
    {"open", "in_progress", "waiting_on_parent", "waiting_on_school", "resolved", "closed"}
)
"""
Lifecycle states for tickets.  Mirrors the DB enum ticket_status exactly:
    open → in_progress → waiting_on_parent / waiting_on_school → resolved → closed
The waiting_on_* split makes SLA accountability explicit.
Valid transitions are enforced at the service layer, not here.
"""

ALLOWED_TICKET_PRIORITIES: frozenset[str] = frozenset(
    {"low", "medium", "high", "urgent"}
)
"""
Priority levels for tickets.  Mirrors the DB enum ticket_priority.
'medium' is the DB server_default.
"""

ALLOWED_CATEGORIES: frozenset[str] = frozenset(
    {"academic", "fees", "attendance", "transport", "behaviour", "health", "general"}
)
"""
Category types for tickets.  Mirrors the DB enum ticket_category_type exactly:
    academic | fees | attendance | transport | behaviour | health | general
Note the DB spellings: 'fees' (not 'fee'), 'behaviour' (not 'behavioral').
'health' covers medical/nurse queries and was not present in the old set.
"""

ROLES_CAN_INTERNAL_TICKET_MESSAGE: frozenset[str] = frozenset(
    {"super_admin", "admin", "staff", "accountant", "teacher"}
)
"""
JWT ``role`` values allowed to post internal ticket notes and to see internal
thread content.  Must match service-layer checks; routers must pass ``role``
from verified JWT — never a client boolean.
"""
