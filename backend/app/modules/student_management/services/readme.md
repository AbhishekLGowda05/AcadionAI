# Student Management — Service Layer

> **Module path:** `app/modules/student_management/services/`
> **Last updated:** 23 February 2026

---

## Overview

The service layer is the business-logic boundary for the Student Management module in Acadion AI. It sits between the API router and the repository layer, owning all transaction management, business-rule enforcement, audit logging, and cross-repository orchestration. No endpoint or repository bypasses this layer for any operation.

All services are `async`, tenant-safe (every query is scoped to `school_id` from the JWT), and follow the same transactional contract:

```
try:
    # … repo flushes …
    await session.commit()
except (SpecificError):
    await session.rollback()
    raise
except Exception:
    await session.rollback()
    raise
```

---

## Architecture Rules

| Rule | Detail |
|------|--------|
| **Transaction ownership** | Services call `commit()` / `rollback()`. Repositories only `flush()`. |
| **Tenant isolation** | `school_id` is always extracted from `current_user["school_id"]` (JWT-verified). It is never accepted from a client payload. |
| **Audit trail** | Every create, update, status change, and deletion writes a record via `AuditRepository.log_action()` before the commit. |
| **`__slots__`** | All service classes declare `__slots__` to prevent accidental attribute creation. |
| **Pydantic v2** | `model_dump(exclude_none=True)` for creates/updates; `model_validate(orm_instance)` for responses. |
| **Python 3.10 compat** | Uses `dt.timezone.utc` throughout (not `dt.UTC`, which requires 3.11+). |

---

## File Inventory

```
services/
├── __init__.py              — Public exports (7 service classes)
├── student_service.py       — Core enrollment, profile, search, status
├── class_service.py         — Class assignment, section transfer, graduation
├── guardian_service.py      — Guardian CRUD, custody compliance, portal access
├── document_service.py      — Document lifecycle and verification
├── measurement_service.py   — Uniform sizing (upsert + reports)
├── reporting_service.py     — Read-only analytics and KPI reports
└── bulk_service.py          — Bulk enrollment, promotion, deactivation
```

---

## Service Reference

### 1. `StudentService` — `student_service.py`

Core student lifecycle: the entry point for everything a student record touches directly.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `enroll_student` | `(data: StudentCreate, current_user) → StudentResponse` | Full enrollment flow. Checks for duplicate `user_id`, validates or auto-generates admission number, creates record, writes audit log. |
| `get_student` | `(student_id, current_user) → StudentResponse` | Fetches student with eager-loaded contacts, documents, and a joined profile row. |
| `get_student_dashboard` | `(student_id, current_user) → dict` | One-screen summary: profile, active contacts, documents, measurements, current class, recent history. |
| `search_students` | `(filters, current_user) → PaginatedResponse[StudentListItem]` | Multi-filter search across name, admission number, class, academic status. Returns paginated response. |
| `update_student` | `(student_id, data: StudentUpdate, current_user) → StudentResponse` | Partial update with admission-number uniqueness guard and full audit diff. |
| `change_academic_status` | `(student_id, data: StudentStatusUpdate, current_user) → StudentResponse` | State-machine transitions enforced by `_VALID_STATUS_TRANSITIONS`. Terminal statuses (`transferred_out`, `alumni`, `deceased`) close class history and set `is_active = False`. |
| `deactivate_student` | `(student_id, current_user, reason) → StudentResponse` | Sets `is_active = False`. Blocks if student is in a terminal academic status. |
| `reactivate_student` | `(student_id, current_user) → StudentResponse` | Reverses deactivation. Blocked if academic status is terminal. |
| `correct_admission_metadata` | `(student_id, data, current_user) → StudentResponse` | Admin-only metadata correction (admission number, enrollment date, roll number). Appends correction notes to field with timestamp and actor. Full audit trail. |

#### Key business rules

- **Duplicate user_id** guard on enrollment — same `user_id` cannot be enrolled twice in the same school.
- **Admission number auto-generation** — format `{YEAR}-{SEQUENCE:04d}` (e.g. `2025-0042`). Collision-safe: increments until a unique value is found.
- **Status state machine** — only valid transitions are allowed. Terminal statuses (`transferred_out`, `alumni`, `deceased`) cannot be reversed.
- **Terminal deactivation side-effects** — when a student enters a terminal status, `is_active` is set to `False` and all current class history entries are closed.

#### Status transition map

```
active  ──→  inactive
active  ──→  transferred_out  (terminal)
active  ──→  alumni           (terminal)
active  ──→  deceased         (terminal)
inactive ──→ active
```

---

### 2. `StudentClassService` — `class_service.py`

Class assignment and promotion, with append-only history tracking.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `assign_to_class` | `(student_id, data: ClassHistoryCreate, current_user) → ClassHistoryResponse` | Atomic assignment: deactivates previous history, inserts new `ClassHistory` with `is_current = True`, updates `student.current_class_id`. |
| `transfer_section` | `(student_id, new_class_id, academic_year_id, current_user) → ClassHistoryResponse` | Wrapper around `assign_to_class` with `reason = "section_transfer"`. |
| `graduate_student` | `(student_id, current_user, notes) → StudentResponse` | Sets academic status to `alumni`, deactivates the record, closes class history. Writes graduation audit. |
| `get_class_history` | `(student_id, current_user) → list[ClassHistoryResponse]` | Full chronological history for a student (newest first). Bounded — max ~15 records per student. |
| `get_current_class` | `(student_id, current_user) → ClassHistoryResponse \| None` | Returns only the `is_current = True` record. |
| `_promote_student_internal` | `(student_id, ...) → None` | Internal helper with **no commit**. Used by `StudentBulkService` to promote students within a parent transaction. |

#### Key business rules

- **No-op guard** — assigning a student to their current class raises `InvalidDataError`.
- **Append-only history** — `ClassHistory` records are never updated; only `is_current` is toggled via a bulk UPDATE before the new INSERT.
- **`_promote_student_internal` is commit-free** — this is intentional. The bulk service owns the outer transaction and calls this for each student before issuing a single commit.

---

### 3. `StudentGuardianService` — `guardian_service.py`

Guardian/contact management with full custody compliance enforcement.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `add_guardian` | `(student_id, data: StudentContactCreate, current_user) → StudentContactResponse` | Creates a new guardian contact. Enforces custody rules. If `is_primary_contact = True`, atomically unsets all other primaries first. |
| `set_primary_guardian` | `(student_id, contact_id, current_user, notes) → StudentContactResponse` | Atomic primary swap: unsets all, then sets the target. Captures the previous primary ID in the audit log. |
| `update_guardian` | `(student_id, contact_id, data: StudentContactUpdate, current_user) → StudentContactResponse` | Partial update. Enforces custody rules on updated values. Protects against deactivating the sole active guardian. |
| `remove_guardian` | `(student_id, contact_id, current_user) → None` | Soft-delete (sets `is_active = False`). Raises `InvalidDataError` if this is the last active guardian. |
| `list_guardians` | `(student_id, current_user, include_inactive) → list[StudentContactResponse]` | Lists all contacts for a student. Primary contact appears first. |
| `link_portal_access` | `(student_id, contact_id, profile_user_id, current_user) → StudentContactResponse` | Links a Supabase auth UUID to a contact record, enabling parent portal login. Audited. |
| `unlink_portal_access` | `(student_id, contact_id, current_user) → StudentContactResponse` | Sets `profile_user_id = None`. Revokes parent portal access. Audited. |
| `get_students_for_parent` | `(parent_profile_id, current_user) → list[dict]` | Returns all students linked to a parent's portal account. Used on parent login. |
| `get_emergency_contacts` | `(student_id, current_user) → list[StudentContactResponse]` | Returns only contacts where `is_emergency_contact = True`. |
| `validate_pickup_authorization` | `(student_id, contact_id, current_user) → dict` | Returns a structured verdict: `authorized`, `reason`, `has_custody`, `can_pickup`. |

#### Key business rules

- **Custody compliance** — `has_custody = False` and `can_pickup = True` is always rejected, on both create and update.
- **Sole-guardian protection** — the last active contact for a student cannot be deactivated or removed.
- **Single-primary enforcement** — only one contact may be `is_primary_contact = True` at any time per student. The swap is atomic.
- **Tenant isolation without `school_id`** — `student_contacts` has no direct `school_id` column. Every query joins through `students.school_id` for tenant safety.

---

### 4. `StudentDocumentService` — `document_service.py`

Document metadata lifecycle from registration through verification.

> **Upload model:** The client uploads the file directly to R2/S3 and obtains a storage key, then calls this service to register metadata. The service never handles file bytes.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `register_document` | `(student_id, data: StudentDocumentCreate, current_user) → StudentDocumentResponse` | Registers document metadata. Deduplicates on `storage_path`. Sets `uploaded_by` from JWT, `is_verified = False`, `uploaded_at` to now. |
| `verify_document` | `(student_id, document_id, data: StudentDocumentVerify, current_user) → StudentDocumentResponse` | Stamps `is_verified = True`, `verified_by` from JWT, `verified_at` to now. Raises `InvalidDataError` if document is already verified (re-verification is blocked). |
| `list_documents` | `(student_id, current_user, document_type) → list[StudentDocumentResponse]` | Lists all documents for a student. Optional `document_type` filter. Newest first. |
| `get_document` | `(student_id, document_id, current_user) → StudentDocumentResponse` | Fetches a single document with full ownership verification (student + school). |
| `list_pending_verification` | `(current_user, student_id, offset, limit) → list[StudentDocumentListItem]` | School-wide unverified documents dashboard. Optional student filter. Paginated. |
| `check_compliance` | `(student_id, current_user, required_types) → dict` | Checks which required document types are present. Returns `is_compliant`, `missing_types`, `uploaded_types`, counts. Default required: `aadhaar`, `birth_certificate`, `photo`. |

#### Default required document types

```python
_REQUIRED_DOCUMENT_TYPES = frozenset({
    "aadhaar",
    "birth_certificate",
    "photo",
})
```

These can be overridden per-call via `required_types` parameter.

#### Key business rules

- **Re-verification is blocked** — once verified, a document cannot be re-verified. A new upload is required.
- **Storage-path deduplication** — the same R2 key cannot be registered twice within a school.
- **`uploaded_by` is always from JWT** — never from the client payload.

---

### 5. `StudentMeasurementService` — `measurement_service.py`

Uniform sizing management. One record per student (upsert semantics).

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `upsert_measurements` | `(student_id, data: StudentMeasurementUpsert, current_user) → StudentMeasurementResponse` | Creates or updates sizing. Only non-`None` fields are applied on update. Defaults `measured_date` to today on first create. Full audit diff (old vs new). |
| `get_measurements` | `(student_id, current_user) → StudentMeasurementResponse \| None` | Returns current measurements or `None` if not yet recorded. |
| `get_size_distribution` | `(current_user, class_id) → dict` | Aggregates size counts across the school (or one class) for uniform procurement. Returns counts per size for shirt, trouser/skirt, and shoe. Includes `measured_count` and `unmeasured_count`. |

#### Upsert contract

- **No record exists** → INSERT with provided fields + today's date.
- **Record exists** → UPDATE only fields that are not `None` in the payload.

---

### 6. `StudentReportingService` — `reporting_service.py`

Read-only analytical queries. No writes, no commits.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `class_strength_report` | `(current_user) → dict` | Per-class active student counts. Powers principal's dashboard and timetable planning. |
| `gender_ratio_report` | `(current_user, class_id) → dict` | Gender distribution school-wide or per class. Counts and percentages. Gender data joined from `profiles`. |
| `document_compliance_report` | `(current_user, class_id, required_types) → dict` | Identifies non-compliant students with a list of their missing document types. Returns `compliance_percentage`. |
| `medical_alert_report` | `(current_user, class_id) → dict` | Lists students with any of: `blood_group`, `allergies`, `medical_conditions`, `special_needs`. Critical for safety planning. |
| `academic_status_distribution` | `(current_user) → dict` | Counts and percentages for all 5 academic statuses: `active`, `inactive`, `transferred_out`, `alumni`, `deceased`. |
| `admission_trends` | `(current_user, year) → dict` | Monthly admission counts by `enrollment_date`. Optional year filter. Returns `total_admissions` and `monthly_counts` list. |
| `dashboard_kpis` | `(current_user) → dict` | Aggregated KPIs for the principal's home screen: `total_active`, `class_count`, `avg_class_strength`, `pending_documents`. |

#### Report response shapes

**`class_strength_report`**
```json
{
  "school_id": 1,
  "total_active": 512,
  "classes": [
    { "class_id": 5, "student_count": 42 },
    { "class_id": 6, "student_count": 38 }
  ]
}
```

**`document_compliance_report`**
```json
{
  "school_id": 1,
  "total_students": 512,
  "compliant_count": 480,
  "non_compliant_count": 32,
  "compliance_percentage": 93.75,
  "required_types": ["aadhaar", "birth_certificate", "photo"],
  "non_compliant_students": [
    {
      "student_id": 101,
      "admission_number": "2025-0042",
      "missing_types": ["aadhaar"]
    }
  ]
}
```

**`admission_trends`**
```json
{
  "school_id": 1,
  "year": 2025,
  "total_admissions": 120,
  "monthly_counts": [
    { "month": "2025-06", "count": 80 },
    { "month": "2025-07", "count": 40 }
  ]
}
```

---

### 7. `StudentBulkService` — `bulk_service.py`

Batch operations. Every bulk method is fully transactional — the entire batch succeeds or rolls back together.

#### Methods

| Method | Signature summary | Description |
|--------|-------------------|-------------|
| `bulk_enroll` | `(students_data: list[dict], current_user) → dict` | Enrolls multiple students in one transaction. Validates for intra-batch and existing-student `user_id` duplicates. Auto-generates missing admission numbers. Returns `enrolled_count`, `student_ids`, `errors`. |
| `preview_promotion` | `(from_class_id, to_class_id, academic_year_id, current_user) → dict` | Dry-run. Returns the list of students who would be promoted without making any changes. |
| `execute_promotion` | `(from_class_id, to_class_id, academic_year_id, current_user, student_ids) → dict` | Promotes students: deactivates old history, inserts new `ClassHistory`, updates `current_class_id`. Optional `student_ids` subset; defaults to all active students in the source class. |
| `bulk_deactivate` | `(student_ids: list[int], reason, current_user) → dict` | Deactivates students and closes their class history. Skips already-inactive students. Returns `deactivated_count` and `skipped_ids`. |
| `detect_duplicates` | `(current_user) → dict` | Scans all students (active + inactive) for duplicate `admission_number`. Returns a list of collision groups. Read-only. |

#### Promotion workflow

```
preview_promotion()          ← admin reviews the student list
       ↓
execute_promotion()          ← admin confirms
  for each student:
    1. deactivate_all_for_student()   (history)
    2. INSERT new ClassHistory        (is_current = True)
    3. UPDATE student.current_class_id
  bulk_update_class()                 (belt-and-suspenders)
  audit_repo.log_action(BULK_PROMOTE)
  session.commit()
```

---

## Audit Logging

Every mutating operation writes a structured audit record via `AuditRepository.log_action()`:

```python
await self.audit_repo.log_action({
    "school_id": school_id,
    "user_id": str(actor_id),       # from JWT
    "action": "CREATE",             # or UPDATE, DEACTIVATE, VERIFY_DOCUMENT, etc.
    "table_name": "students",
    "record_id": str(record.id),
    "old_data": { ... },            # None on create
    "new_data": { ... },
    "created_at": dt.datetime.now(dt.timezone.utc),
})
```

The `audit_repo` only flushes; the service's `session.commit()` persists it atomically with the main change.

### Audited actions

| Action constant | Triggered by |
|-----------------|-------------|
| `CREATE` | `enroll_student`, `add_guardian`, `register_document`, `upsert_measurements` (first), `bulk_enroll` |
| `UPDATE` | `update_student`, `update_guardian`, `upsert_measurements` (subsequent) |
| `DEACTIVATE` | `deactivate_student`, `remove_guardian`, `bulk_deactivate` |
| `ACTIVATE` | `reactivate_student` |
| `STATUS_CHANGE` | `change_academic_status` |
| `ASSIGN_CLASS` | `assign_to_class` |
| `GRADUATE` | `graduate_student` |
| `SET_PRIMARY_GUARDIAN` | `set_primary_guardian` |
| `VERIFY_DOCUMENT` | `verify_document` |
| `LINK_PORTAL_ACCESS` | `link_portal_access` |
| `UNLINK_PORTAL_ACCESS` | `unlink_portal_access` |
| `METADATA_CORRECTION` | `correct_admission_metadata` |
| `BULK_ENROLL` | `bulk_enroll` (per record) |
| `BULK_PROMOTE` | `execute_promotion` (batch record) |
| `BULK_DEACTIVATE` | `bulk_deactivate` (per record) |

---

## Error Handling

All services raise typed exceptions from `app.core.exceptions`:

| Exception | HTTP | When raised |
|-----------|------|-------------|
| `StudentNotFoundError` | 404 | Student not found in school |
| `ResourceNotFoundError` | 404 | Contact, document, history not found |
| `DuplicateResourceError` | 409 | Duplicate `user_id`, `admission_number`, `storage_path` |
| `InvalidDataError` | 422 | Custody violation, sole-guardian removal, invalid status transition, re-verification |
| `AuthorizationError` | 403 | (raised by dependency layer, not services) |

---

## Dependency Graph

```
StudentBulkService
    └── uses StudentClassService._promote_student_internal()
            (no commit — called inside BulkService's transaction)

StudentReportingService
    └── read-only — no cross-service dependencies

StudentService
StudentClassService
StudentGuardianService
StudentDocumentService
StudentMeasurementService
    └── each instantiates their required repos directly
```

---

## Quick-start Usage

```python
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.student_management.services import (
    StudentService,
    StudentClassService,
    StudentGuardianService,
    StudentDocumentService,
    StudentMeasurementService,
    StudentReportingService,
    StudentBulkService,
)

# current_user is produced by get_current_user() FastAPI dependency
async def example(session: AsyncSession, current_user: dict):

    # Enroll a student
    svc = StudentService(session)
    student = await svc.enroll_student(data, current_user)

    # Assign to class
    class_svc = StudentClassService(session)
    history = await class_svc.assign_to_class(student.student_id, class_data, current_user)

    # Add a guardian
    guardian_svc = StudentGuardianService(session)
    contact = await guardian_svc.add_guardian(student.student_id, contact_data, current_user)

    # Run a compliance report
    report_svc = StudentReportingService(session)
    compliance = await report_svc.document_compliance_report(current_user)
```

---

## Statistics

| Metric | Count |
|--------|-------|
| Service classes | 7 |
| Public methods | 45 |
| Internal helpers | 4 |
| Audited action types | 15 |
| Lines of service code | ~3,200 |
