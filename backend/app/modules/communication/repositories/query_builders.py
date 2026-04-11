"""
Communication Module — Query Builders
======================================

Reusable filter functions that operate on SQLAlchemy Select objects.

Design rules:
    - Accept a Select statement, apply filters, return the modified statement
    - Never execute queries — execution belongs to the repository layer
    - Never import repositories, schemas, or services
    - Apply each filter conditionally — None means the filter is not active
    - Composable: each function can be chained with the others

Usage pattern (in a repository):
    stmt = select(Announcement).where(Announcement.school_id == school_id)
    stmt = apply_announcement_filters(stmt, filters)
    stmt = apply_ordering(stmt, Announcement)
    stmt = apply_pagination(stmt, filters.limit, filters.offset)
    result = await self.session.execute(stmt)
"""

from __future__ import annotations

from sqlalchemy.sql import Select

from app.modules.communication.models.announcement import Announcement
from app.modules.communication.models.ticket import Ticket


# ══════════════════════════════════════════════════════════════════════════════
# Announcement filters
# ══════════════════════════════════════════════════════════════════════════════

def apply_announcement_filters(stmt: Select, filters) -> Select:
    """
    Apply announcement-specific filters to a Select statement.

    Filters applied conditionally (skipped when value is None):
        class_id         — narrow to a specific class
        target_audience  — 'all' | 'students' | 'parents' | 'teachers' | 'staff'
        priority         — 'low' | 'normal' | 'high' | 'urgent'
        academic_year_id — scope to an academic year

    Args:
        stmt:    A SQLAlchemy Select object, already scoped by school_id.
        filters: Any object with the above attributes (query schema instance
                 or a plain namespace). Attributes missing or set to None
                 are silently skipped.

    Returns:
        The modified Select statement with applicable WHERE clauses appended.
    """
    if getattr(filters, "class_id", None) is not None:
        stmt = stmt.where(Announcement.class_id == filters.class_id)

    if getattr(filters, "target_audience", None) is not None:
        stmt = stmt.where(
            Announcement.target_audience == filters.target_audience
        )

    if getattr(filters, "priority", None) is not None:
        stmt = stmt.where(Announcement.priority == filters.priority)

    if getattr(filters, "academic_year_id", None) is not None:
        stmt = stmt.where(
            Announcement.academic_year_id == filters.academic_year_id
        )

    return stmt


# ══════════════════════════════════════════════════════════════════════════════
# Ticket filters
# ══════════════════════════════════════════════════════════════════════════════

def apply_ticket_filters(stmt: Select, filters) -> Select:
    """
    Apply ticket-specific filters to a Select statement.

    Filters applied conditionally (skipped when value is None):
        status       — 'open' | 'in_progress' | 'resolved' | 'closed'
        assigned_to  — UUID string of the assigned staff member
        student_id   — integer ID of the student the ticket concerns
        priority     — 'low' | 'normal' | 'high' | 'urgent'

    Args:
        stmt:    A SQLAlchemy Select object, already scoped by school_id.
        filters: Any object with the above attributes. Attributes missing
                 or set to None are silently skipped.

    Returns:
        The modified Select statement with applicable WHERE clauses appended.
    """
    if getattr(filters, "status", None) is not None:
        stmt = stmt.where(Ticket.status == filters.status)

    if getattr(filters, "assigned_to", None) is not None:
        stmt = stmt.where(Ticket.assigned_to == filters.assigned_to)

    if getattr(filters, "student_id", None) is not None:
        stmt = stmt.where(Ticket.student_id == filters.student_id)

    if getattr(filters, "priority", None) is not None:
        stmt = stmt.where(Ticket.priority == filters.priority)

    return stmt