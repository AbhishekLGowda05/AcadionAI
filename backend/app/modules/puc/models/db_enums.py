"""PostgreSQL enum types for PUC tables (create_type=False — DB is source of truth)."""

from __future__ import annotations

from sqlalchemy import Enum as SAEnum

PUC_PART_TYPE_DB = SAEnum(
    "part_i",
    "part_ii",
    name="puc_part_type",
    create_type=False,
)

PUC_SUBJECT_ROLE_DB = SAEnum(
    "language_1",
    "language_2",
    "optional_1",
    "optional_2",
    "optional_3",
    "optional_4",
    name="puc_subject_role",
    create_type=False,
)

PUC_OFFERING_TYPE_DB = SAEnum(
    "theory",
    "practical",
    "lab_batch",
    name="puc_offering_type",
    create_type=False,
)

PUC_SESSION_TYPE_DB = SAEnum(
    "theory",
    "practical",
    "tutorial",
    name="puc_session_type",
    create_type=False,
)

PUC_ATTENDANCE_STATUS_DB = SAEnum(
    "present",
    "absent",
    "late",
    "excused",
    name="puc_attendance_status",
    create_type=False,
)

PUC_EXAMINER_TYPE_DB = SAEnum(
    "internal",
    "external",
    name="puc_examiner_type",
    create_type=False,
)

PUC_CALENDAR_EVENT_TYPE_DB = SAEnum(
    "holiday",
    "partial",
    "special",
    name="puc_calendar_event_type",
    create_type=False,
)
