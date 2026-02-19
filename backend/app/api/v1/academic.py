"""
Academic API — v1 Endpoints

Covers CRUD for the foundational academic structure:

- ``/streams``          — Academic stream management
- ``/subjects``         — School-wide subject management
- ``/stream-subjects``  — Stream ↔ Subject mappings
- ``/classes``          — Class (grade + section) management
- ``/class-subjects``   — Class ↔ Subject mappings
- ``/class-periods``    — Timetable period slot management

All endpoints require authentication.  ``school_id`` is extracted from
the verified JWT — never from query params or request body.

Role requirements:
- **Read** (GET): ``admin``, ``teacher``
- **Write** (POST/PUT/DELETE): ``admin``
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.modules.academic.schemas import (
    ClassCreate,
    ClassPeriodCreate,
    ClassPeriodResponse,
    ClassPeriodUpdate,
    ClassResponse,
    ClassSubjectCreate,
    ClassSubjectResponse,
    ClassSubjectUpdate,
    ClassUpdate,
    StreamCreate,
    StreamResponse,
    StreamSubjectCreate,
    StreamSubjectResponse,
    StreamUpdate,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
)
from app.modules.academic.services import (
    ClassPeriodService,
    ClassService,
    ClassSubjectService,
    StreamService,
    StreamSubjectService,
    SubjectService,
)

router = APIRouter()

# Reusable role dependencies
_admin = Depends(require_role(["admin"]))
_admin_teacher = Depends(require_role(["admin", "teacher"]))


# ======================================================================
# Streams
# ======================================================================


@router.get(
    "/streams",
    response_model=list[StreamResponse],
    summary="List streams",
    tags=["Streams"],
)
async def list_streams(
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = StreamService(db)
    return await service.list_streams(
        school_id=user["school_id"],
        limit=limit,
        offset=offset,
        is_active=is_active,
    )


@router.get(
    "/streams/{stream_id}",
    response_model=StreamResponse,
    summary="Get stream by ID",
    tags=["Streams"],
)
async def get_stream(
    stream_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = StreamService(db)
    return await service.get_stream(stream_id, user["school_id"])


@router.post(
    "/streams",
    response_model=StreamResponse,
    status_code=201,
    summary="Create a stream",
    tags=["Streams"],
)
async def create_stream(
    body: StreamCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = StreamService(db)
    return await service.create_stream(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.put(
    "/streams/{stream_id}",
    response_model=StreamResponse,
    summary="Update a stream",
    tags=["Streams"],
)
async def update_stream(
    stream_id: int,
    body: StreamUpdate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = StreamService(db)
    return await service.update_stream(
        stream_id=stream_id,
        school_id=user["school_id"],
        updates=body.model_dump(exclude_unset=True),
    )


@router.delete(
    "/streams/{stream_id}",
    status_code=204,
    response_model=None,
    summary="Delete a stream",
    tags=["Streams"],
)
async def delete_stream(
    stream_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = StreamService(db)
    await service.delete_stream(stream_id, user["school_id"])


# ======================================================================
# Subjects
# ======================================================================


@router.get(
    "/subjects",
    response_model=list[SubjectResponse],
    summary="List subjects",
    tags=["Subjects"],
)
async def list_subjects(
    is_active: bool | None = Query(default=None),
    is_compulsory: bool | None = Query(default=None),
    category: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = SubjectService(db)
    return await service.list_subjects(
        school_id=user["school_id"],
        limit=limit,
        offset=offset,
        is_active=is_active,
        is_compulsory=is_compulsory,
        category=category,
    )


@router.get(
    "/subjects/{subject_id}",
    response_model=SubjectResponse,
    summary="Get subject by ID",
    tags=["Subjects"],
)
async def get_subject(
    subject_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = SubjectService(db)
    return await service.get_subject(subject_id, user["school_id"])


@router.post(
    "/subjects",
    response_model=SubjectResponse,
    status_code=201,
    summary="Create a subject",
    tags=["Subjects"],
)
async def create_subject(
    body: SubjectCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = SubjectService(db)
    return await service.create_subject(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.put(
    "/subjects/{subject_id}",
    response_model=SubjectResponse,
    summary="Update a subject",
    tags=["Subjects"],
)
async def update_subject(
    subject_id: int,
    body: SubjectUpdate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = SubjectService(db)
    return await service.update_subject(
        subject_id=subject_id,
        school_id=user["school_id"],
        updates=body.model_dump(exclude_unset=True),
    )


@router.delete(
    "/subjects/{subject_id}",
    status_code=204,
    response_model=None,
    summary="Delete a subject",
    tags=["Subjects"],
)
async def delete_subject(
    subject_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = SubjectService(db)
    await service.delete_subject(subject_id, user["school_id"])


# ======================================================================
# Stream-Subjects
# ======================================================================


@router.get(
    "/streams/{stream_id}/subjects",
    response_model=list[StreamSubjectResponse],
    summary="List subjects for a stream",
    tags=["Stream Subjects"],
)
async def list_stream_subjects(
    stream_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = StreamSubjectService(db)
    return await service.list_by_stream(stream_id, user["school_id"])


@router.post(
    "/stream-subjects",
    response_model=StreamSubjectResponse,
    status_code=201,
    summary="Link a subject to a stream",
    tags=["Stream Subjects"],
)
async def create_stream_subject(
    body: StreamSubjectCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = StreamSubjectService(db)
    return await service.create_mapping(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.delete(
    "/streams/{stream_id}/subjects/{subject_id}",
    status_code=204,
    response_model=None,
    summary="Unlink a subject from a stream",
    tags=["Stream Subjects"],
)
async def delete_stream_subject(
    stream_id: int,
    subject_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = StreamSubjectService(db)
    await service.delete_mapping(stream_id, subject_id, user["school_id"])


# ======================================================================
# Classes
# ======================================================================


@router.get(
    "/classes",
    response_model=list[ClassResponse],
    summary="List classes",
    tags=["Classes"],
)
async def list_classes(
    academic_year_id: int | None = Query(default=None),
    grade_level: int | None = Query(default=None, ge=0, le=12),
    stream_id: int | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = ClassService(db)
    return await service.list_classes(
        school_id=user["school_id"],
        limit=limit,
        offset=offset,
        academic_year_id=academic_year_id,
        grade_level=grade_level,
        stream_id=stream_id,
        is_active=is_active,
    )


@router.get(
    "/classes/{class_id}",
    response_model=ClassResponse,
    summary="Get class by ID",
    tags=["Classes"],
)
async def get_class(
    class_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassService(db)
    return await service.get_class(class_id, user["school_id"])


@router.post(
    "/classes",
    response_model=ClassResponse,
    status_code=201,
    summary="Create a class",
    tags=["Classes"],
)
async def create_class(
    body: ClassCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassService(db)
    return await service.create_class(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.put(
    "/classes/{class_id}",
    response_model=ClassResponse,
    summary="Update a class",
    tags=["Classes"],
)
async def update_class(
    class_id: int,
    body: ClassUpdate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassService(db)
    return await service.update_class(
        class_id=class_id,
        school_id=user["school_id"],
        updates=body.model_dump(exclude_unset=True),
    )


@router.delete(
    "/classes/{class_id}",
    status_code=204,
    response_model=None,
    summary="Delete a class",
    tags=["Classes"],
)
async def delete_class(
    class_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = ClassService(db)
    await service.delete_class(class_id, user["school_id"])


# ======================================================================
# Class-Subjects
# ======================================================================


@router.get(
    "/classes/{class_id}/subjects",
    response_model=list[ClassSubjectResponse],
    summary="List subjects for a class",
    tags=["Class Subjects"],
)
async def list_class_subjects(
    class_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = ClassSubjectService(db)
    return await service.list_by_class(class_id, user["school_id"])


@router.post(
    "/class-subjects",
    response_model=ClassSubjectResponse,
    status_code=201,
    summary="Assign a subject to a class",
    tags=["Class Subjects"],
)
async def create_class_subject(
    body: ClassSubjectCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassSubjectService(db)
    return await service.create_class_subject(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.put(
    "/class-subjects/{class_subject_id}",
    response_model=ClassSubjectResponse,
    summary="Update a class-subject mapping",
    tags=["Class Subjects"],
)
async def update_class_subject(
    class_subject_id: int,
    body: ClassSubjectUpdate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassSubjectService(db)
    return await service.update_class_subject(
        class_subject_id=class_subject_id,
        school_id=user["school_id"],
        updates=body.model_dump(exclude_unset=True),
    )


@router.delete(
    "/class-subjects/{class_subject_id}",
    status_code=204,
    response_model=None,
    summary="Remove a subject from a class",
    tags=["Class Subjects"],
)
async def delete_class_subject(
    class_subject_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = ClassSubjectService(db)
    await service.delete_class_subject(class_subject_id, user["school_id"])


# ======================================================================
# Class Periods
# ======================================================================


@router.get(
    "/class-periods",
    response_model=list[ClassPeriodResponse],
    summary="List period slots",
    tags=["Class Periods"],
)
async def list_class_periods(
    academic_year_id: int | None = Query(default=None),
    period_type: str | None = Query(default=None, alias="type", max_length=20),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> list:
    service = ClassPeriodService(db)
    return await service.list_periods(
        school_id=user["school_id"],
        academic_year_id=academic_year_id,
        period_type=period_type,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/class-periods/{period_id}",
    response_model=ClassPeriodResponse,
    summary="Get period by ID",
    tags=["Class Periods"],
)
async def get_class_period(
    period_id: int,
    user: dict[str, Any] = _admin_teacher,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassPeriodService(db)
    return await service.get_period(period_id, user["school_id"])


@router.post(
    "/class-periods",
    response_model=ClassPeriodResponse,
    status_code=201,
    summary="Create a period slot",
    tags=["Class Periods"],
)
async def create_class_period(
    body: ClassPeriodCreate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassPeriodService(db)
    return await service.create_period(
        school_id=user["school_id"],
        data=body.model_dump(),
    )


@router.put(
    "/class-periods/{period_id}",
    response_model=ClassPeriodResponse,
    summary="Update a period slot",
    tags=["Class Periods"],
)
async def update_class_period(
    period_id: int,
    body: ClassPeriodUpdate,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = ClassPeriodService(db)
    return await service.update_period(
        period_id=period_id,
        school_id=user["school_id"],
        updates=body.model_dump(exclude_unset=True),
    )


@router.delete(
    "/class-periods/{period_id}",
    status_code=204,
    response_model=None,
    summary="Delete a period slot",
    tags=["Class Periods"],
)
async def delete_class_period(
    period_id: int,
    user: dict[str, Any] = _admin,
    db: AsyncSession = Depends(get_db),
) -> None:
    service = ClassPeriodService(db)
    await service.delete_period(period_id, user["school_id"])