"""
Academic module authorization helpers (role + assignment checks).

Callers pass explicit actor context from JWT-derived claims — never from request body.
"""

from __future__ import annotations

from app.core.exceptions import InsufficientPermissionsError

_PRIVILEGED = frozenset(
    {
        "admin",
        "school_admin",
        "super_admin",
        "principal",
        "staff",
    },
)
_TEACHER_ROLES = frozenset({"teacher", "faculty", "class_teacher"})


def is_privileged_academic_role(role: str | None) -> bool:
    if not role:
        return False
    return role.strip().lower() in _PRIVILEGED


def is_teacher_role(role: str | None) -> bool:
    if not role:
        return False
    r = role.strip().lower()
    return r in _TEACHER_ROLES or r in _PRIVILEGED


def assert_student_self_or_staff(
    *,
    role: str | None,
    target_student_id: int,
    acting_student_id: int | None,
) -> None:
    if is_privileged_academic_role(role) or is_teacher_role(role):
        return
    if acting_student_id is not None and acting_student_id == target_student_id:
        return
    raise InsufficientPermissionsError(
        "You may only access your own student records.",
    )


def assert_teacher_assignment(
    *,
    role: str | None,
    teacher_id: int | None,
    class_id: int,
    subject_id: int,
    teacher_class_subject_pairs: set[tuple[int, int]],
) -> None:
    if is_privileged_academic_role(role):
        return
    if not is_teacher_role(role):
        raise InsufficientPermissionsError(
            "Only teaching staff may perform this action.",
        )
    if teacher_id is None:
        raise InsufficientPermissionsError(
            "Teacher profile is required for this action.",
        )
    if (class_id, subject_id) not in teacher_class_subject_pairs:
        raise InsufficientPermissionsError(
            "You are not assigned to teach this subject in this class.",
        )
