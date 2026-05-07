"""
Central Model Registry

Ensures ALL SQLAlchemy models are imported and registered with Base.
This must be imported at application startup (see app/main.py).

Import order matters:
  1. Core/shared models first (School, Profile) — referenced as FK targets
     by almost every other module.
  2. Academic models — FK targets for Communication announcements.
  3. Module models — import in dependency order to avoid mapper conflicts.
"""

# ── Core ──────────────────────────────────────────────────────────────
from app.modules.core.models.school import School

# ── Academic ──────────────────────────────────────────────────────────
from app.modules.academic.models.stream import Stream

# ── HR ────────────────────────────────────────────────────────────────
# Real Teacher model (owns the "teachers" table)
from app.modules.hr.models.teacher import Teacher

# ── Student ───────────────────────────────────────────────────────────
# FK target for tickets.student_id — must load before Communication tickets
from app.modules.student_management.models.student import Student

# ── Communication ─────────────────────────────────────────────────────
from app.modules.communication.models.announcement import Announcement
from app.modules.communication.models.message_reaction import MessageReaction
from app.modules.communication.models.ticket import Ticket
from app.modules.communication.models.ticket_message import TicketMessage
from app.modules.communication.models.ticket_participant import TicketParticipant
from app.modules.communication.models.ticket_sequence import TicketNumberSequence

# PUC MODULE MODELS
import app.modules.puc.models.combination
import app.modules.puc.models.combination_subject
import app.modules.puc.models.student_subject
import app.modules.puc.models.subject_offering
import app.modules.puc.models.offering_student
import app.modules.puc.models.instructional_session
import app.modules.puc.models.subject_attendance
import app.modules.puc.models.ia_config
import app.modules.puc.models.internal_assessment
import app.modules.puc.models.practical_record
import app.modules.puc.models.board_exam_attempt
import app.modules.puc.models.eligibility_snapshot
import app.modules.puc.models.schedule


__all__ = [
    # core
    "School",
    # academic
    "Stream",
    # hr
    "Teacher",
    # student
    "Student",
    # communication
    "Announcement",
    "MessageReaction",
    "Ticket",
    "TicketMessage",
    "TicketParticipant",
    "TicketNumberSequence",
]
