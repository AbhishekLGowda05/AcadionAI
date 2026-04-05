"""
Student Management Module — REST API Endpoints

Production-grade router exposing the student lifecycle service layer.
Designed around Indian school principal workflows — every endpoint maps
to a real school operations action, not a generic CRUD verb.

Router structure (7 logical sub-domains):
    1. Student Lifecycle     POST/GET/PATCH /students
    2. Class Lifecycle       /students/{id}/class-history
    3. Guardian Lifecycle    /students/{id}/guardians
    4. Document Lifecycle    /students/{id}/documents
    5. Measurement Lifecycle /students/{id}/measurements
    6. Reporting             /students/reports/...
    7. Bulk Operations       /students/bulk/...

Security invariants:
    - ``school_id`` is NEVER accepted from request body/query — always JWT.
    - Every endpoint injects ``get_current_user`` for tenant isolation.
    - Services own transactions; the API layer only orchestrates.

Convention:
    - All list endpoints are paginated via ``get_pagination_params``.
    - Domain exceptions are caught and mapped to HTTP status codes.
    - No raw ORM objects are ever returned — only Pydantic response models.
"""

from __future__ import annotations

import datetime as dt  # noqa: TCH003  — needed at runtime by FastAPI Query()
from typing import Annotated, Any
from uuid import UUID  # noqa: TCH003  — needed at runtime by FastAPI Query()

from fastapi import APIRouter, Body, Depends, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import (
    get_current_user,
    get_db,
    get_pagination_params,
    require_module,
    require_role,
)
from app.modules.student_management.schemas import (
    # Enums
    AcademicStatus,
    DocumentType,
    # Student schemas
    PaginatedResponse,
    StudentCreate,
    StudentListItem,
    StudentResponse,
    StudentStatusUpdate,
    StudentUpdate,
    # Class history schemas
    ClassHistoryCreate,
    ClassHistoryResponse,
    # Guardian schemas
    StudentContactCreate,
    StudentContactResponse,
    StudentContactSetPrimary,
    StudentContactUpdate,
    # Document schemas
    StudentDocumentCreate,
    StudentDocumentListItem,
    StudentDocumentResponse,
    StudentDocumentVerify,
    # Measurement schemas
    StudentMeasurementResponse,
    StudentMeasurementUpsert,
    # Achievement schemas
    AchievementCreate,
    AchievementResponse,
    AchievementVerifyResponse,
    JsonObjectResponse,
    ParentLinkedStudentItem,
)
from app.modules.student_management.services import (
    StudentBulkService,
    StudentClassService,
    StudentDocumentService,
    StudentGuardianService,
    StudentMeasurementService,
    StudentReportingService,
    StudentService,
)


class JwtUserClaims(BaseModel):
    """Validated JWT-derived identity (not exposed in API responses)."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    email: str = ""
    school_id: str | int | None = None
    role: str
    is_active: bool = True
    exp: int | None = None


async def get_validated_current_user(
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return JwtUserClaims.model_validate(user).model_dump()


# ── Type aliases for dependency injection ────────────────────────────────────
CurrentUser = Annotated[dict[str, Any], Depends(get_validated_current_user)]
DbSession = Annotated[AsyncSession, Depends(get_db)]
Pagination = Annotated[dict[str, int], Depends(get_pagination_params)]

# ── Path parameter types ────────────────────────────────────────────────────
StudentId = Annotated[int, Path(description="Student primary key", ge=1)]
ContactId = Annotated[int, Path(description="Guardian contact primary key", ge=1)]
DocumentId = Annotated[int, Path(description="Document primary key", ge=1)]
AchievementId = Annotated[int, Path(description="Achievement primary key", ge=1)]

BulkEnrollBody = Annotated[
    list[StudentCreate],
    Body(
        ...,
        min_length=1,
        max_length=500,
        description="JSON array of student enrollment payloads (same fields as POST /students).",
    ),
]

# ── Router ──────────────────────────────────────────────────────────────────
router = APIRouter(
    prefix="/students",
    tags=["Student Management"],
    dependencies=[Depends(require_module("student_management"))],
)

_bulk_staff_roles = Depends(
    require_role(["admin", "teacher", "staff", "super_admin"]),
)

bulk_router = APIRouter(
    prefix="/bulk",
    dependencies=[_bulk_staff_roles],
)


# ═══════════════════════════════════════════════════════════════════════════
# 1. STUDENT LIFECYCLE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "",
    response_model=StudentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enroll a new student",
    description=(
        "Register a new student in the school. Links to an existing "
        "Supabase auth account via `user_id`. Admission number is auto-"
        "generated if not provided. `school_id` is derived from the JWT."
    ),
)
async def enroll_student(
    data: StudentCreate,
    db: DbSession,
    user: CurrentUser,
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.enroll_student(data, user)


@router.get(
    "",
    response_model=PaginatedResponse[StudentListItem],
    summary="Search & list students",
    description=(
        "Paginated student search with filters for class, academic status, "
        "and free-text search across name and admission number."
    ),
)
async def search_students(
    db: DbSession,
    user: CurrentUser,
    pagination: Pagination,
    search: str | None = Query(
        default=None,
        max_length=100,
        description="Search term — matches name or admission number (case-insensitive)",
    ),
    class_id: int | None = Query(
        default=None,
        description="Filter by class (FK → classes.class_id)",
    ),
    academic_status: AcademicStatus | None = Query(
        default=None,
        description="Filter by academic status",
    ),
    is_active: bool = Query(
        default=True,
        description="Filter by active flag (default: only active students)",
    ),
) -> PaginatedResponse[StudentListItem]:
    svc = StudentService(db)
    return await svc.search_students(
        user,
        search=search,
        class_id=class_id,
        academic_status=academic_status.value if academic_status else None,
        is_active=is_active,
        limit=pagination["limit"],
        offset=pagination["offset"],
    )


@router.get(
    "/{student_id}",
    response_model=StudentResponse,
    summary="Get student profile",
    description=(
        "Full student profile with contacts, documents, and linked "
        "profile data from the profiles table."
    ),
)
async def get_student(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.get_student(student_id, user)


@router.get(
    "/{student_id}/dashboard",
    response_model=JsonObjectResponse,
    summary="Student dashboard summary",
    description=(
        "One-screen aggregated view of a student: profile, class, "
        "guardians, documents, measurements, and cross-module placeholders."
    ),
)
async def get_student_dashboard(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentService(db)
    result = await svc.get_student_dashboard(student_id, user)
    return JsonObjectResponse.model_validate(result)


@router.patch(
    "/{student_id}",
    response_model=StudentResponse,
    summary="Update student metadata",
    description=(
        "Partial update of student enrollment details, medical info, "
        "or admin notes. Does NOT handle status changes — use the "
        "dedicated status endpoint."
    ),
)
async def update_student(
    student_id: StudentId,
    data: StudentUpdate,
    db: DbSession,
    user: CurrentUser,
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.update_student(student_id, data, user)


@router.patch(
    "/{student_id}/status",
    response_model=StudentResponse,
    summary="Change academic status",
    description=(
        "Transition the student's academic status with state-machine "
        "validation. Valid transitions: active → inactive/transferred_out/"
        "alumni/deceased; inactive → active (reinstatement). Terminal "
        "states (transferred_out, alumni, deceased) cannot be reversed."
    ),
)
async def change_academic_status(
    student_id: StudentId,
    data: StudentStatusUpdate,
    db: DbSession,
    user: CurrentUser,
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.change_academic_status(student_id, data, user)


@router.post(
    "/{student_id}/deactivate",
    response_model=StudentResponse,
    summary="Deactivate student",
    description=(
        "Set the student's `is_active` flag to False without changing "
        "academic status. Use the status endpoint for status transitions."
    ),
)
async def deactivate_student(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    reason: str | None = Query(
        default=None,
        max_length=1000,
        description="Business reason for deactivation",
    ),
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.deactivate_student(student_id, user, reason=reason)


@router.post(
    "/{student_id}/reactivate",
    response_model=StudentResponse,
    summary="Reactivate student",
    description=(
        "Re-enable a previously deactivated student record. Cannot "
        "reactivate terminal statuses (transferred_out, alumni, deceased)."
    ),
)
async def reactivate_student(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    reason: str | None = Query(
        default=None,
        max_length=1000,
        description="Reason for reactivation",
    ),
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.reactivate_student(student_id, user, reason=reason)


@router.patch(
    "/{student_id}/correct-admission",
    response_model=StudentResponse,
    summary="Correct admission metadata",
    description=(
        "Fix data-entry errors in admission number, enrollment date, or "
        "admission class. Every correction is audit-logged with old and "
        "new values."
    ),
)
async def correct_admission_metadata(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    admission_number: str | None = Query(
        default=None,
        max_length=50,
        description="Corrected admission number",
    ),
    enrollment_date: dt.date | None = Query(
        default=None,
        description="Corrected enrollment date (YYYY-MM-DD)",
    ),
    admission_class: int | None = Query(
        default=None,
        ge=0,
        le=12,
        description="Corrected admission class (0 = pre-primary, 1–12)",
    ),
    notes: str | None = Query(
        default=None,
        max_length=1000,
        description="Reason for the correction",
    ),
) -> StudentResponse:
    svc = StudentService(db)
    return await svc.correct_admission_metadata(
        student_id,
        user,
        admission_number=admission_number,
        enrollment_date=enrollment_date,
        admission_class=admission_class,
        notes=notes,
    )


# ═══════════════════════════════════════════════════════════════════════════
# 2. CLASS LIFECYCLE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{student_id}/class-history",
    response_model=ClassHistoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign student to class",
    description=(
        "Assign the student to a class with full history tracking. "
        "Deactivates all previous class records and creates a new "
        "current assignment."
    ),
)
async def assign_to_class(
    student_id: StudentId,
    data: ClassHistoryCreate,
    db: DbSession,
    user: CurrentUser,
) -> ClassHistoryResponse:
    svc = StudentClassService(db)
    return await svc.assign_to_class(student_id, data, user)


@router.post(
    "/{student_id}/transfer-section",
    response_model=ClassHistoryResponse,
    summary="Transfer student to another section",
    description=(
        "Move a student to a different section within the same grade. "
        "Creates a new class history record with reason 'section_transfer'."
    ),
)
async def transfer_section(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    new_class_id: int = Query(
        ...,
        description="Destination class/section (FK → classes.class_id)",
    ),
    academic_year_id: int = Query(
        ...,
        description="Current academic year (FK → academic_years.id)",
    ),
    reason: str = Query(
        default="section_transfer",
        max_length=200,
        description="Reason for section transfer",
    ),
    notes: str | None = Query(
        default=None,
        max_length=1000,
        description="Admin notes about the transfer",
    ),
) -> ClassHistoryResponse:
    svc = StudentClassService(db)
    return await svc.transfer_section(
        student_id,
        new_class_id,
        academic_year_id,
        user,
        reason=reason,
        notes=notes,
    )


@router.post(
    "/{student_id}/graduate",
    response_model=StudentResponse,
    summary="Graduate student to alumni",
    description=(
        "Mark the student as graduated. Sets academic_status='alumni', "
        "deactivates the student, and closes all class history records. "
        "Only active students can be graduated."
    ),
)
async def graduate_student(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    notes: str | None = Query(
        default=None,
        max_length=1000,
        description="Graduation notes",
    ),
) -> StudentResponse:
    svc = StudentClassService(db)
    return await svc.graduate_student(student_id, user, notes=notes)


@router.get(
    "/{student_id}/class-history",
    response_model=list[ClassHistoryResponse],
    summary="Get class history",
    description=(
        "Full class assignment history for a student in reverse "
        "chronological order. No pagination — class history is bounded."
    ),
)
async def get_class_history(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> list[ClassHistoryResponse]:
    svc = StudentClassService(db)
    return await svc.get_class_history(student_id, user)


@router.get(
    "/{student_id}/current-class",
    response_model=ClassHistoryResponse | None,
    summary="Get current class assignment",
    description=(
        "Get the student's current class assignment (is_current=True). "
        "Returns null if no active assignment exists."
    ),
)
async def get_current_class(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> ClassHistoryResponse | None:
    svc = StudentClassService(db)
    return await svc.get_current_class(student_id, user)


# ═══════════════════════════════════════════════════════════════════════════
# 3. GUARDIAN LIFECYCLE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{student_id}/guardians",
    response_model=StudentContactResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a guardian/parent",
    description=(
        "Add a new guardian or parent contact for the student. Enforces "
        "custody compliance: non-custodial contacts cannot be marked for "
        "pickup authorization."
    ),
)
async def add_guardian(
    student_id: StudentId,
    data: StudentContactCreate,
    db: DbSession,
    user: CurrentUser,
) -> StudentContactResponse:
    svc = StudentGuardianService(db)
    return await svc.add_guardian(student_id, data, user)


@router.get(
    "/{student_id}/guardians",
    response_model=list[StudentContactResponse],
    summary="List guardians for a student",
    description=(
        "List all parent/guardian contacts for a student. "
        "Primary contact is listed first."
    ),
)
async def list_guardians(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    include_inactive: bool = Query(
        default=False,
        description="Include deactivated/removed guardians",
    ),
) -> list[StudentContactResponse]:
    svc = StudentGuardianService(db)
    return await svc.list_guardians(
        student_id, user, include_inactive=include_inactive,
    )


@router.patch(
    "/{student_id}/guardians/{contact_id}",
    response_model=StudentContactResponse,
    summary="Update guardian details",
    description=(
        "Partial update of a guardian contact. Enforces custody compliance "
        "and sole-guardian protection (cannot deactivate the last active "
        "guardian)."
    ),
)
async def update_guardian(
    student_id: StudentId,
    contact_id: ContactId,
    data: StudentContactUpdate,
    db: DbSession,
    user: CurrentUser,
) -> StudentContactResponse:
    svc = StudentGuardianService(db)
    return await svc.update_guardian(student_id, contact_id, data, user)


@router.delete(
    "/{student_id}/guardians/{contact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
    summary="Remove a guardian",
    description=(
        "Soft-delete a guardian contact. Cannot remove the sole active "
        "guardian — every student must have at least one."
    ),
)
async def remove_guardian(
    student_id: StudentId,
    contact_id: ContactId,
    db: DbSession,
    user: CurrentUser,
) -> None:
    svc = StudentGuardianService(db)
    await svc.remove_guardian(student_id, contact_id, user)


@router.post(
    "/{student_id}/guardians/{contact_id}/set-primary",
    response_model=StudentContactResponse,
    summary="Set primary guardian",
    description=(
        "Designate a guardian as the primary contact. Atomically unsets "
        "primary on all other contacts and sets it on this one."
    ),
)
async def set_primary_guardian(
    student_id: StudentId,
    contact_id: ContactId,
    db: DbSession,
    user: CurrentUser,
    data: StudentContactSetPrimary | None = None,
) -> StudentContactResponse:
    notes = data.notes if data else None
    svc = StudentGuardianService(db)
    return await svc.set_primary_guardian(
        student_id, contact_id, user, notes=notes,
    )


@router.post(
    "/{student_id}/guardians/{contact_id}/link-portal",
    response_model=StudentContactResponse,
    summary="Link guardian to parent portal",
    description=(
        "Link a guardian contact to a Supabase auth account so the "
        "parent can log in and view their child's data."
    ),
)
async def link_portal_access(
    student_id: StudentId,
    contact_id: ContactId,
    db: DbSession,
    user: CurrentUser,
    profile_user_id: UUID = Query(
        ...,
        description="Parent's Supabase auth UUID (profiles.user_id)",
    ),
) -> StudentContactResponse:
    svc = StudentGuardianService(db)
    return await svc.link_portal_access(
        student_id, contact_id, profile_user_id, user,
    )


@router.post(
    "/{student_id}/guardians/{contact_id}/unlink-portal",
    response_model=StudentContactResponse,
    summary="Unlink guardian from parent portal",
    description="Remove portal login access from a guardian contact.",
)
async def unlink_portal_access(
    student_id: StudentId,
    contact_id: ContactId,
    db: DbSession,
    user: CurrentUser,
) -> StudentContactResponse:
    svc = StudentGuardianService(db)
    return await svc.unlink_portal_access(student_id, contact_id, user)


@router.get(
    "/{student_id}/guardians/emergency",
    response_model=list[StudentContactResponse],
    summary="Get emergency contacts",
    description=(
        "Retrieve all contacts flagged as emergency contacts for a "
        "student. Used by the school safety/emergency system."
    ),
)
async def get_emergency_contacts(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> list[StudentContactResponse]:
    svc = StudentGuardianService(db)
    return await svc.get_emergency_contacts(student_id, user)


@router.get(
    "/{student_id}/guardians/{contact_id}/pickup-authorization",
    response_model=JsonObjectResponse,
    summary="Validate pickup authorization",
    description=(
        "Check whether a specific guardian is authorized to pick up "
        "the student. Enforces custody compliance: non-custodial "
        "contacts are never authorized."
    ),
)
async def validate_pickup_authorization(
    student_id: StudentId,
    contact_id: ContactId,
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentGuardianService(db)
    result = await svc.validate_pickup_authorization(
        student_id, contact_id, user,
    )
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/parent/{parent_profile_id}/children",
    response_model=list[ParentLinkedStudentItem],
    summary="Get students for a parent",
    description=(
        "Retrieve all students linked to a parent's portal account. "
        "Used when a parent logs in to see their children."
    ),
)
async def get_students_for_parent(
    parent_profile_id: UUID,
    db: DbSession,
    user: CurrentUser,
) -> list[ParentLinkedStudentItem]:
    svc = StudentGuardianService(db)
    rows = await svc.get_students_for_parent(parent_profile_id, user)
    return [ParentLinkedStudentItem.model_validate(r) for r in rows]


# ═══════════════════════════════════════════════════════════════════════════
# 4. DOCUMENT LIFECYCLE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{student_id}/documents",
    response_model=StudentDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register document metadata",
    description=(
        "Register document metadata after the file has been uploaded to "
        "object storage (R2/S3). The client uploads first, then registers "
        "the storage key here. `uploaded_by` is set from the JWT."
    ),
)
async def register_document(
    student_id: StudentId,
    data: StudentDocumentCreate,
    db: DbSession,
    user: CurrentUser,
) -> StudentDocumentResponse:
    svc = StudentDocumentService(db)
    return await svc.register_document(student_id, data, user)


@router.get(
    "/{student_id}/documents",
    response_model=list[StudentDocumentResponse],
    summary="List documents for a student",
    description=(
        "List all documents uploaded for a student, optionally filtered "
        "by document type. Returns newest first."
    ),
)
async def list_documents(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    document_type: DocumentType | None = Query(
        default=None,
        description="Filter by document type (e.g. aadhaar, birth_certificate)",
    ),
) -> list[StudentDocumentResponse]:
    svc = StudentDocumentService(db)
    return await svc.list_documents(
        student_id, user,
        document_type=document_type.value if document_type else None,
    )


@router.get(
    "/{student_id}/documents/compliance",
    response_model=JsonObjectResponse,
    summary="Check document compliance",
    description=(
        "Check which required documents (Aadhaar, birth certificate, "
        "photo) a student has uploaded and which are still missing."
    ),
)
async def check_document_compliance(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentDocumentService(db)
    result = await svc.check_compliance(student_id, user)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/{student_id}/documents/{document_id}",
    response_model=StudentDocumentResponse,
    summary="Get a specific document",
    description="Fetch a single document with full metadata and verification status.",
)
async def get_document(
    student_id: StudentId,
    document_id: DocumentId,
    db: DbSession,
    user: CurrentUser,
) -> StudentDocumentResponse:
    svc = StudentDocumentService(db)
    return await svc.get_document(student_id, document_id, user)


@router.patch(
    "/{student_id}/documents/{document_id}/verify",
    response_model=StudentDocumentResponse,
    summary="Verify a document",
    description=(
        "Mark a document as verified by the principal/admin. Sets "
        "`is_verified=True`, `verified_by` from JWT, and `verified_at` "
        "to current timestamp. Cannot un-verify."
    ),
)
async def verify_document(
    student_id: StudentId,
    document_id: DocumentId,
    db: DbSession,
    user: CurrentUser,
    data: StudentDocumentVerify | None = None,
) -> StudentDocumentResponse:
    verify_data = data or StudentDocumentVerify()
    svc = StudentDocumentService(db)
    return await svc.verify_document(student_id, document_id, verify_data, user)


# ═══════════════════════════════════════════════════════════════════════════
# 5. MEASUREMENT LIFECYCLE (Uniform Sizing)
# ═══════════════════════════════════════════════════════════════════════════


@router.put(
    "/{student_id}/measurements",
    response_model=StudentMeasurementResponse,
    summary="Upsert student measurements",
    description=(
        "Create or update uniform measurements (shirt, trouser/skirt, "
        "shoe size) for a student. Upsert semantics — one record per "
        "student. Only provided fields are updated."
    ),
)
async def upsert_measurements(
    student_id: StudentId,
    data: StudentMeasurementUpsert,
    db: DbSession,
    user: CurrentUser,
) -> StudentMeasurementResponse:
    svc = StudentMeasurementService(db)
    return await svc.upsert_measurements(student_id, data, user)


@router.get(
    "/{student_id}/measurements",
    response_model=StudentMeasurementResponse | None,
    summary="Get student measurements",
    description=(
        "Retrieve the current uniform measurements for a student. "
        "Returns null if measurements have not been recorded yet."
    ),
)
async def get_measurements(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
) -> StudentMeasurementResponse | None:
    svc = StudentMeasurementService(db)
    return await svc.get_measurements(student_id, user)


# ═══════════════════════════════════════════════════════════════════════════
# 6. REPORTING
#    /students/reports/... — read-only analytical endpoints
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/reports/class-strength",
    response_model=JsonObjectResponse,
    summary="Class strength report",
    description=(
        "Per-class active student counts across the school. Used by the "
        "principal's dashboard and timetable planning."
    ),
)
async def class_strength_report(
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.class_strength_report(user)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/gender-ratio",
    response_model=JsonObjectResponse,
    summary="Gender ratio report",
    description=(
        "Gender distribution across the school or within a specific "
        "class. Useful for compliance and planning."
    ),
)
async def gender_ratio_report(
    db: DbSession,
    user: CurrentUser,
    class_id: int | None = Query(
        default=None,
        description="Optional class filter",
    ),
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.gender_ratio_report(user, class_id=class_id)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/document-compliance",
    response_model=JsonObjectResponse,
    summary="Document compliance report",
    description=(
        "Identify students missing required documents (Aadhaar, birth "
        "certificate, photo) across the school or a specific class."
    ),
)
async def document_compliance_report(
    db: DbSession,
    user: CurrentUser,
    class_id: int | None = Query(
        default=None,
        description="Optional class filter",
    ),
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.document_compliance_report(user, class_id=class_id)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/medical-alerts",
    response_model=JsonObjectResponse,
    summary="Medical alerts report",
    description=(
        "Students with medical conditions, allergies, or special needs. "
        "Critical for school safety: sports day, canteen, field trips, "
        "emergency preparedness."
    ),
)
async def medical_alert_report(
    db: DbSession,
    user: CurrentUser,
    class_id: int | None = Query(
        default=None,
        description="Optional class filter",
    ),
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.medical_alert_report(user, class_id=class_id)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/academic-status-distribution",
    response_model=JsonObjectResponse,
    summary="Academic status distribution",
    description=(
        "Distribution of academic statuses (active, inactive, "
        "transferred, alumni, deceased) across the school."
    ),
)
async def academic_status_distribution(
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.academic_status_distribution(user)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/admission-trends",
    response_model=JsonObjectResponse,
    summary="Admission trends",
    description=(
        "Monthly admission counts for trend analysis. Defaults to "
        "all-time data unless a specific year is provided."
    ),
)
async def admission_trends(
    db: DbSession,
    user: CurrentUser,
    year: int | None = Query(
        default=None,
        description="Filter by year (e.g. 2025, 2026)",
    ),
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.admission_trends(user, year=year)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/dashboard-kpis",
    response_model=JsonObjectResponse,
    summary="School dashboard KPIs",
    description=(
        "Aggregated KPIs for the principal's dashboard: total active "
        "students, class count, average class strength, pending documents."
    ),
)
async def dashboard_kpis(
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentReportingService(db)
    result = await svc.dashboard_kpis(user)
    return JsonObjectResponse.model_validate(result)


@router.get(
    "/reports/pending-verification",
    response_model=list[StudentDocumentListItem],
    summary="Pending document verification dashboard",
    description=(
        "List all unverified documents across the school. Powers the "
        "admin document-verification dashboard. Optionally filter to "
        "a single student."
    ),
)
async def pending_verification_dashboard(
    db: DbSession,
    user: CurrentUser,
    pagination: Pagination,
    student_id: int | None = Query(
        default=None,
        description="Optional student filter",
    ),
) -> list[StudentDocumentListItem]:
    svc = StudentDocumentService(db)
    return await svc.list_pending_verification(
        user,
        student_id=student_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )


@router.get(
    "/reports/size-distribution",
    response_model=JsonObjectResponse,
    summary="Uniform size distribution",
    description=(
        "Aggregate uniform size distribution across students for "
        "procurement planning. Optionally filter by class."
    ),
)
async def size_distribution_report(
    db: DbSession,
    user: CurrentUser,
    class_id: int | None = Query(
        default=None,
        description="Optional class filter",
    ),
) -> JsonObjectResponse:
    svc = StudentMeasurementService(db)
    result = await svc.get_size_distribution(user, class_id=class_id)
    return JsonObjectResponse.model_validate(result)


# ═══════════════════════════════════════════════════════════════════════════
# 7. BULK OPERATIONS
#    /students/bulk/... — batch workflows
# ═══════════════════════════════════════════════════════════════════════════


@bulk_router.post(
    "/enroll",
    response_model=JsonObjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk enroll students",
    description=(
        "Enroll multiple students in a single transaction (Excel import "
        "pipeline). Admission numbers are auto-generated if absent. "
        "Fully transactional — all-or-nothing."
    ),
)
async def bulk_enroll(
    students_data: BulkEnrollBody,
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentBulkService(db)
    rows = [row.model_dump(mode="json") for row in students_data]
    result = await svc.bulk_enroll(rows, user)
    return JsonObjectResponse.model_validate(result)


@bulk_router.post(
    "/promotion/preview",
    response_model=JsonObjectResponse,
    summary="Preview class promotion",
    description=(
        "Dry-run preview of a bulk promotion. Returns the list of "
        "students who would be affected without making changes."
    ),
)
async def preview_promotion(
    db: DbSession,
    user: CurrentUser,
    from_class_id: int = Query(
        ...,
        description="Source class (e.g. Class 9-A)",
    ),
    to_class_id: int = Query(
        ...,
        description="Destination class (e.g. Class 10-A)",
    ),
    academic_year_id: int = Query(
        ...,
        description="Target academic year",
    ),
) -> JsonObjectResponse:
    svc = StudentBulkService(db)
    result = await svc.preview_promotion(
        from_class_id, to_class_id, academic_year_id, user,
    )
    return JsonObjectResponse.model_validate(result)


@bulk_router.post(
    "/promotion/execute",
    response_model=JsonObjectResponse,
    summary="Execute class promotion",
    description=(
        "Promote students from one class to another. Fully transactional: "
        "all students are promoted or none. Optionally provide a subset "
        "of student IDs to promote."
    ),
)
async def execute_promotion(
    db: DbSession,
    user: CurrentUser,
    from_class_id: int = Query(
        ...,
        description="Source class",
    ),
    to_class_id: int = Query(
        ...,
        description="Destination class",
    ),
    academic_year_id: int = Query(
        ...,
        description="Target academic year",
    ),
    student_ids: list[int] | None = Query(
        default=None,
        max_length=500,
        description="Optional subset of student IDs to promote",
    ),
) -> JsonObjectResponse:
    svc = StudentBulkService(db)
    result = await svc.execute_promotion(
        from_class_id,
        to_class_id,
        academic_year_id,
        user,
        student_ids=student_ids,
    )
    return JsonObjectResponse.model_validate(result)


@bulk_router.post(
    "/deactivate",
    response_model=JsonObjectResponse,
    summary="Bulk deactivate students",
    description=(
        "Batch-deactivate students (withdrawal, transfer). Sets "
        "`is_active=False` and closes class history for each student."
    ),
)
async def bulk_deactivate(
    db: DbSession,
    user: CurrentUser,
    student_ids: list[int] = Query(
        ...,
        max_length=500,
        description="List of student IDs to deactivate (max 500)",
    ),
    reason: str = Query(
        ...,
        max_length=1000,
        description="Business reason for batch deactivation",
    ),
) -> JsonObjectResponse:
    svc = StudentBulkService(db)
    result = await svc.bulk_deactivate(student_ids, reason, user)
    return JsonObjectResponse.model_validate(result)


@bulk_router.get(
    "/duplicates",
    response_model=JsonObjectResponse,
    summary="Detect duplicate students",
    description=(
        "Scan for potential duplicate students by admission number. "
        "Read-only diagnostic — does not merge or modify records."
    ),
)
async def detect_duplicates(
    db: DbSession,
    user: CurrentUser,
) -> JsonObjectResponse:
    svc = StudentBulkService(db)
    result = await svc.detect_duplicates(user)
    return JsonObjectResponse.model_validate(result)


router.include_router(bulk_router)


# ═══════════════════════════════════════════════════════════════════════════
# 8. STUDENT ACHIEVEMENTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{student_id}/achievements",
    response_model=list[AchievementResponse],
    summary="List student achievements",
    description=(
        "Return paginated achievements for a student, newest first. "
        "Parents may only view achievements for their linked children."
    ),
)
async def list_achievements(
    student_id: StudentId,
    db: DbSession,
    user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=100, description="Page size"),
    offset: int = Query(default=0, ge=0, description="Offset"),
) -> list[AchievementResponse]:
    svc = StudentService(db)
    rows = await svc.list_student_achievements(
        student_id=student_id,
        school_id=user["school_id"],
        current_user=user,
        limit=limit,
        offset=offset,
    )
    return [AchievementResponse.model_validate(r) for r in rows]


@router.post(
    "/{student_id}/achievements",
    response_model=AchievementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Award an achievement",
    description=(
        "Create a new achievement record for a student. "
        "`school_id` is derived from the JWT."
    ),
)
async def award_achievement(
    student_id: StudentId,
    data: AchievementCreate,
    db: DbSession,
    user: CurrentUser,
) -> AchievementResponse:
    svc = StudentService(db)
    achievement = await svc.award_achievement(
        student_id=student_id,
        school_id=user["school_id"],
        data=data.model_dump(exclude_unset=True),
        awarded_by_user_id=user["user_id"],
    )
    return AchievementResponse.model_validate(achievement)


@router.patch(
    "/{student_id}/achievements/{achievement_id}/verify",
    response_model=AchievementVerifyResponse,
    summary="Verify an achievement",
    description=(
        "Mark an existing achievement as verified. "
        "Idempotent — returns error if already verified."
    ),
)
async def verify_achievement(
    student_id: StudentId,  # noqa: ARG001 — kept for URL consistency
    achievement_id: AchievementId,
    db: DbSession,
    user: CurrentUser,
) -> AchievementVerifyResponse:
    svc = StudentService(db)
    achievement = await svc.verify_achievement(
        achievement_id=achievement_id,
        school_id=user["school_id"],
    )
    return AchievementVerifyResponse.model_validate(achievement)
