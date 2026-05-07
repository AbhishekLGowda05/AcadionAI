from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

PucAttendanceStatus = Literal["present", "absent", "late", "excused"]
PucSessionType = Literal["theory", "practical", "tutorial"]
PucPartType = Literal["part_i", "part_ii"]
PucSubjectRole = Literal[
    "language_1", "language_2",
    "optional_1", "optional_2", "optional_3", "optional_4",
]
PucOfferingType = Literal["theory", "practical", "lab_batch"]
PucExaminerType = Literal["internal", "external"]
PucYear = Literal[1, 2]
AttemptNumber = Literal[1, 2, 3]

_MARKS_QUANT = Decimal("0.01")


def quantize_marks_decimal(v: Decimal | None) -> Decimal | None:
    if v is None:
        return None
    return v.quantize(_MARKS_QUANT, rounding=ROUND_HALF_UP)


__all__ = [
    "AttemptNumber",
    "PucAttendanceStatus",
    "PucExaminerType",
    "PucOfferingType",
    "PucPartType",
    "PucSessionType",
    "PucSubjectRole",
    "PucYear",
    "quantize_marks_decimal",
]
