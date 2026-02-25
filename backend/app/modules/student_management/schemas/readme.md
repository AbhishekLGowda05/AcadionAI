# Student Management — Schema Layer

Pydantic v2 API contracts for the `student_management` module.
All schemas live in `app/modules/student_management/schemas/`.
API routes and service tests **must** import from `schemas/__init__.py`, not from individual files.

---

## Table of Contents

1. [Overview & Design Principles](#overview--design-principles)
2. [File Map](#file-map)
3. [Enums](#enums)
4. [student.py](#studentpy)
5. [student_contact.py](#student_contactpy)
6. [student_document.py](#student_documentpy)
7. [class_history.py](#class_historypy)
8. [student_measurement.py](#student_measurementpy)
9. [\_\_init\_\_.py — Public Surface](#__init__py--public-surface)
10. [Security Invariants](#security-invariants)
11. [Compatibility Notes](#compatibility-notes)

---

## Overview & Design Principles

Every schema file follows the same structure:

```
Enums  →  Create  →  Update  →  Action schemas  →  Response  →  ListItem
```

**Three hard rules applied throughout:**

| Rule | Implementation |
|---|---|
| System-owned fields are write-blocked | `school_id`, `created_at`, `updated_at`, PKs, and audit fields are absent from every Create/Update schema |
| `school_id` is tenant-injected | Never accepted from the client; always injected from the verified JWT by the service layer |
| Unknown fields are rejected | `ConfigDict(extra="forbid")` on all Create, Update, and action schemas |

---

## File Map

| File | Purpose |
|---|---|
| `student.py` | Core enrollment record schemas |
| `student_contact.py` | Parent/guardian contact schemas |
| `student_document.py` | Document metadata schemas |
| `class_history.py` | Immutable class assignment audit trail schemas |
| `student_measurement.py` | Uniform sizing schemas |
| `__init__.py` | Public API surface + `PaginatedResponse` generic |

---

## Enums

### `AcademicStatus` — `student.py`

Maps byte-for-byte to the `academic_status` PostgreSQL ENUM on the `students` table.

| Member | DB value |
|---|---|
| `AcademicStatus.active` | `"active"` |
| `AcademicStatus.inactive` | `"inactive"` |
| `AcademicStatus.transferred_out` | `"transferred_out"` |
| `AcademicStatus.alumni` | `"alumni"` |
| `AcademicStatus.deceased` | `"deceased"` |

### `RelationshipType` — `student_contact.py`

Maps byte-for-byte to the `relationship_type` CHECK constraint on `student_contacts`. Values are **title-cased** exactly as the database stores them.

| Member | DB value |
|---|---|
| `RelationshipType.father` | `"Father"` |
| `RelationshipType.mother` | `"Mother"` |
| `RelationshipType.guardian` | `"Guardian"` |
| `RelationshipType.grandfather` | `"Grandfather"` |
| `RelationshipType.grandmother` | `"Grandmother"` |
| `RelationshipType.uncle` | `"Uncle"` |
| `RelationshipType.aunt` | `"Aunt"` |
| `RelationshipType.sibling` | `"Sibling"` |
| `RelationshipType.other` | `"Other"` |

### `DocumentType` — `student_document.py`

Maps byte-for-byte to the `document_type` CHECK constraint on `student_documents`. Values are **lowercase with underscores** exactly as the database stores them.

| Member | DB value |
|---|---|
| `DocumentType.aadhaar` | `"aadhaar"` |
| `DocumentType.birth_certificate` | `"birth_certificate"` |
| `DocumentType.transfer_certificate` | `"transfer_certificate"` |
| `DocumentType.marksheet` | `"marksheet"` |
| `DocumentType.photo` | `"photo"` |
| `DocumentType.medical_certificate` | `"medical_certificate"` |
| `DocumentType.income_certificate` | `"income_certificate"` |
| `DocumentType.caste_certificate` | `"caste_certificate"` |
| `DocumentType.residence_proof` | `"residence_proof"` |
| `DocumentType.other` | `"other"` |

---

## `student.py`

### `ProfileSummary`

A lightweight read-only helper schema that bridges personal identity data from the `profiles` table into student responses. It is **never** used as a request body — it only appears nested inside `StudentResponse`.

| Field | Type | Notes |
|---|---|---|
| `user_id` | `UUID` | Supabase auth / profiles UUID |
| `first_name` | `str \| None` | From `profiles` |
| `last_name` | `str \| None` | From `profiles` |
| `email` | `str \| None` | From `profiles` |
| `phone` | `str \| None` | From `profiles` |
| `gender` | `str \| None` | From `profiles` |
| `date_of_birth` | `date \| None` | From `profiles` |
| `avatar_url` | `str \| None` | Profile photo URL from `profiles` |

---

### `StudentCreate`

**`POST /students/`**

`extra="forbid"` · `user_id` required · no `school_id`

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `user_id` | `UUID` | **required** | Links to an existing `profiles`/`auth.users` account |
| `current_class_id` | `int \| None` | — | FK → `classes.class_id` |
| `proctor_teacher_id` | `int \| None` | — | FK → `teachers.teacher_id` |
| `admission_number` | `str \| None` | `max_length=50` | School-scoped; uniqueness enforced by service layer |
| `roll_number` | `str \| None` | `max_length=50` | Within the current class |
| `enrollment_date` | `date \| None` | Cannot be a future date | Validated by `enrollment_date_not_future` |
| `admission_class` | `int \| None` | `ge=0, le=12` | 0 = pre-primary; 1–12 = Class 1–12 |
| `previous_school` | `str \| None` | `max_length=255` | For transfer students |
| `academic_status` | `AcademicStatus \| None` | — | Defaults to `active` if omitted |
| `blood_group` | `str \| None` | `max_length=10` | e.g. `"A+"`, `"O-"` |
| `allergies` | `str \| None` | — | Free-text for medical reference |
| `medical_conditions` | `str \| None` | — | Chronic/notable conditions |
| `special_needs` | `str \| None` | — | Educational or physical needs |
| `notes` | `str \| None` | — | Admin notes |

**Validator:** `enrollment_date_not_future` — rejects any date strictly in the future.

---

### `StudentUpdate`

**`PATCH /students/{id}`**

`extra="forbid"` · all fields optional · `user_id` excluded (immutable after enrollment)

Same field set as `StudentCreate` minus `user_id`. Every field defaults to `None`; the service layer applies only explicitly provided fields.

Also carries the `enrollment_date_not_future` validator.

---

### `StudentStatusUpdate`

**`PATCH /students/{id}/status`**

`extra="forbid"` · isolated endpoint to prevent accidental field updates

| Field | Type | Notes |
|---|---|---|
| `academic_status` | `AcademicStatus` | **required** — the new status value |
| `reason` | `str \| None` | `max_length=500` — optional audit reason |

---

### `StudentListItem`

Compact row for `GET /students/` paginated list. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `student_id` | `int` | PK |
| `user_id` | `UUID` | FK → `profiles.user_id` |
| `admission_number` | `str \| None` | — |
| `roll_number` | `str \| None` | — |
| `current_class_id` | `int \| None` | FK → `classes.class_id` |
| `academic_status` | `AcademicStatus \| None` | — |
| `enrollment_date` | `date \| None` | — |
| `is_active` | `bool \| None` | — |

> **Intentionally excluded:** `allergies`, `medical_conditions`, `special_needs` — sensitive fields that only appear in the full detail view.

---

### `StudentResponse`

Full single-record response for `GET /students/{id}`. `from_attributes=True`.

Contains all `StudentListItem` fields plus:

| Additional Field | Type | Notes |
|---|---|---|
| `school_id` | `int` | Tenant isolation key (read-only) |
| `proctor_teacher_id` | `int \| None` | FK → `teachers.teacher_id` |
| `admission_class` | `int \| None` | Grade at first admission |
| `previous_school` | `str \| None` | Transfer origin |
| `blood_group` | `str \| None` | — |
| `allergies` | `str \| None` | Only in full detail view |
| `medical_conditions` | `str \| None` | Only in full detail view |
| `special_needs` | `str \| None` | Only in full detail view |
| `notes` | `str \| None` | — |
| `created_at` | `datetime \| None` | System-managed, read-only |
| `updated_at` | `datetime \| None` | System-managed, read-only |
| `contacts` | `list[StudentContactResponse]` | Auto-loaded via `selectin` relationship; defaults to `[]` |
| `profile` | `ProfileSummary \| None` | Populated only when the service joins to `profiles` |

---

## `student_contact.py`

### `StudentContactCreate`

**`POST /students/{id}/contacts`**

`extra="forbid"` · `student_id` comes from URL path, never the body

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `name` | `str` | **required**, `min_length=1`, `max_length=255` | Full name of the contact |
| `phone` | `str` | **required**, `min_length=10`, `max_length=20` | Validated against `^\+?[0-9]{10,15}$` |
| `relationship_type` | `RelationshipType` | **required** | Must be a valid `RelationshipType` value |
| `profile_user_id` | `UUID \| None` | — | FK → `profiles.user_id`; the parent's portal login UUID if they have one |
| `email` | `EmailStr \| None` | — | For portal login and notifications |
| `is_primary_contact` | `bool \| None` | default `False` | Service enforces at most one primary per student |
| `is_emergency_contact` | `bool \| None` | default `False` | — |
| `has_custody` | `bool \| None` | default `True` | Legal custody flag |
| `can_pickup` | `bool \| None` | default `True` | Authorised for school pickup |
| `custody_notes` | `str \| None` | `max_length=1000` | Custody arrangement notes |

**Validator:** `phone_must_be_valid` — enforces `^\+?[0-9]{10,15}$` (optional `+`, 10–15 digits).

**Regex constant:** `_PHONE_REGEX = re.compile(r"^\+?[0-9]{10,15}$")` — reused by both Create and Update validators.

---

### `StudentContactUpdate`

**`PATCH /students/{id}/contacts/{cid}`**

`extra="forbid"` · all fields optional · includes `is_active` for soft-delete

Same field set as `StudentContactCreate` plus `is_active: bool | None`. Carries the same `phone_must_be_valid` validator with `None`-guard.

---

### `StudentContactSetPrimary`

**`POST /students/{id}/contacts/{cid}/set-primary`**

`extra="forbid"` · the action is determined entirely by the URL

| Field | Type | Notes |
|---|---|---|
| `notes` | `str \| None` | `max_length=500` — optional reason for the change |

The server atomically clears `is_primary_contact` on all other contacts for the student and sets it to `True` on the target contact.

---

### `StudentContactResponse`

Full single-record response. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | PK |
| `student_id` | `int` | FK → `students.student_id` |
| `profile_user_id` | `UUID \| None` | FK → `profiles.user_id`; parent's portal login UUID |
| `name` | `str` | Full name |
| `phone` | `str` | — |
| `email` | `str \| None` | — |
| `relationship_type` | `RelationshipType` | — |
| `is_primary_contact` | `bool \| None` | — |
| `is_emergency_contact` | `bool \| None` | — |
| `has_custody` | `bool \| None` | — |
| `can_pickup` | `bool \| None` | — |
| `custody_notes` | `str \| None` | — |
| `is_active` | `bool \| None` | — |
| `created_at` | `str \| None` | — |
| `updated_at` | `str \| None` | — |
| `has_portal_access` ⚡ | `bool` | **Computed field** — `True` if `profile_user_id is not None` |

> `has_portal_access` is a `@computed_field` / `@property`. It gives the frontend a clean boolean (does this parent have a portal login?) without exposing the internal UUID FK directly.

---

### `StudentContactListItem`

```python
StudentContactListItem = StudentContactResponse  # type alias
```

A student's contact list is always small (≤ 5 contacts typically) and always needs full context for the contacts tab. The list item is therefore identical to the full response.

---

## `student_document.py`

### `StudentDocumentCreate`

**`POST /students/{id}/documents`**

`extra="forbid"` · client uploads the file to R2 first, then calls this endpoint to register metadata

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `storage_path` | `str` | **required**, `min_length=1`, `max_length=1000` | Object-storage key returned after R2 upload. Convention: `school-{id}/students/{id}/docs/{type}/{filename}` |
| `document_name` | `str` | **required**, `min_length=1`, `max_length=255` | Original filename for display, e.g. `"aadhaar_front.jpg"` |
| `document_type` | `DocumentType` | **required** | Must be a valid `DocumentType` value |
| `file_size_bytes` | `int \| None` | `ge=0` | For storage quota tracking |
| `mime_type` | `str \| None` | `max_length=100` | e.g. `"image/jpeg"`, `"application/pdf"` |
| `notes` | `str \| None` | `max_length=1000` | Optional admin notes |

**System-owned fields never accepted:** `uploaded_by`, `school_id`, `is_verified`, `verified_by`, `verified_at`, `is_encrypted`, `encryption_key_id`, `uploaded_at`, `student_id`.

---

### `StudentDocumentVerify`

**`PATCH /students/{id}/documents/{doc_id}/verify`**

`extra="forbid"` · the verification action is determined by the URL and the caller's JWT

| Field | Type | Notes |
|---|---|---|
| `notes` | `str \| None` | `max_length=1000` — verifier's observation |

The server sets `is_verified = True`, `verified_by` from the JWT, and `verified_at` to the current timestamp.

---

### `StudentDocumentResponse`

Full document metadata response. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | PK |
| `student_id` | `int` | FK → `students.student_id` |
| `school_id` | `int` | Tenant isolation key (read-only) |
| `document_type` | `DocumentType` | — |
| `document_name` | `str` | Original filename for display |
| `storage_path` | `str` | Raw object-storage key |
| `file_size_bytes` | `int \| None` | — |
| `mime_type` | `str \| None` | — |
| `is_verified` | `bool \| None` | Set only by the verify endpoint |
| `verified_by` | `str \| None` | UUID of the verifying staff member |
| `verified_at` | `datetime \| None` | Server-set verification timestamp |
| `is_encrypted` | `bool \| None` | Whether the file is encrypted at rest |
| `uploaded_by` | `str` | UUID of the uploader (from JWT at upload time) |
| `uploaded_at` | `datetime \| None` | Server-set upload timestamp |
| `notes` | `str \| None` | — |

> `encryption_key_id` is intentionally excluded — it is an internal infrastructure concern and must never be sent to clients.

---

### `StudentDocumentListItem`

Compact row for the student documents tab list. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | — |
| `document_type` | `DocumentType` | — |
| `document_name` | `str` | — |
| `is_verified` | `bool \| None` | — |
| `uploaded_at` | `datetime \| None` | — |
| `file_size_bytes` | `int \| None` | — |
| `mime_type` | `str \| None` | — |

> **Intentionally excluded:** `notes`, `storage_path`, `is_encrypted`, `encryption_key_id`, `verified_by`, `verified_at` — only needed in the full detail view or download flow.

---

## `class_history.py`

> **There is no `ClassHistoryUpdate` schema — this is intentional.**
> Class history records are an **immutable append-only audit trail**. They are never mutated via the API after insertion.

### `ClassHistoryCreate`

**`POST /students/{id}/class-history`**

`strict=True, extra="forbid"` · append-only — calling this endpoint also atomically sets all previous records for the student to `is_current = False`

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `class_id` | `int` | **required** | FK → `classes.class_id` — destination class |
| `academic_year_id` | `int` | **required** | FK → `academic_years.id` — must match the active academic year |
| `moved_from_class_id` | `int \| None` | — | FK → `classes.class_id` — source class; `null` for initial enrollment |
| `reason` | `str \| None` | `max_length=255` | e.g. `"promoted"`, `"section_transfer"`, `"stream_change"`, `"lateral_entry"` |
| `notes` | `str \| None` | `max_length=1000` | Additional admin notes |

**System-owned fields never accepted:** `student_id`, `school_id`, `created_by`, `is_current`, `moved_at`, `id`.

---

### `ClassHistoryResponse`

Full class history record response. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | PK |
| `student_id` | `int` | FK → `students.student_id` |
| `school_id` | `int` | Tenant isolation key (read-only) |
| `class_id` | `int` | FK → `classes.class_id` — assigned class |
| `academic_year_id` | `int` | FK → `academic_years.id` |
| `moved_from_class_id` | `int \| None` | Source class; `null` for initial enrollment |
| `moved_at` | `datetime \| None` | Server-set timestamp of the assignment |
| `reason` | `str \| None` | Reason for the class change |
| `notes` | `str \| None` | — |
| `is_current` | `bool \| None` | `True` = current assignment; `False` = historical. Set atomically by the service layer — **never sent by the client** |
| `created_by` | `UUID \| None` | UUID of the staff member who recorded this assignment (from JWT) |

---

### `ClassHistoryListItem`

```python
ClassHistoryListItem = ClassHistoryResponse  # type alias
```

A student's class history is short (typically one record per academic year) and always needs full context to render the academic timeline. The list item is identical to the full response.

---

## `student_measurement.py`

> This is a **uniform sizing** table — not a health or BMI table.
> Only shirt, trouser/skirt, and shoe sizes are tracked. No health fields exist.

### `StudentMeasurementUpsert`

**`PUT /students/{id}/measurements`**

`extra="forbid"` · all fields optional (upsert semantics) · at most one record per student (UNIQUE on `student_id`)

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `shirt_size` | `str \| None` | `max_length=20` | e.g. `"M"`, `"L"`, `"34"` |
| `trouser_skirt_size` | `str \| None` | `max_length=20` | Standard or numeric waist/length |
| `shoe_size` | `str \| None` | `max_length=20` | UK/EU/US formats, e.g. `"5"`, `"38"`, `"6US"` |
| `measured_date` | `date \| None` | — | When measurements were taken; defaults to current date if omitted |

**System-owned fields never accepted:** `student_id`, `school_id`, `id`, `updated_at`.

The server upserts atomically: creates a new record if none exists for this student, otherwise updates only the provided fields.

---

### `StudentMeasurementResponse`

Full measurement record response. `from_attributes=True`.

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | PK |
| `student_id` | `int` | FK → `students.student_id` |
| `school_id` | `int` | Tenant isolation key (read-only) |
| `shirt_size` | `str \| None` | — |
| `trouser_skirt_size` | `str \| None` | — |
| `shoe_size` | `str \| None` | — |
| `measured_date` | `date \| None` | — |
| `updated_at` | `datetime \| None` | DB-managed, read-only |

---

## `__init__.py` — Public Surface

### `PaginatedResponse[T]`

Generic paginated list wrapper. `from_attributes=True`.

```python
from app.modules.student_management.schemas import PaginatedResponse, StudentListItem

# Usage as response_model:
@router.get("/students/", response_model=PaginatedResponse[StudentListItem])
async def list_students(...):
    ...
```

| Field | Type | Notes |
|---|---|---|
| `data` | `list[T]` | The page of items for this request |
| `total` | `int` | `ge=0` — total records matching the query across all pages |
| `limit` | `int` | `ge=1` — maximum records returned in this response |
| `offset` | `int` | `ge=0` — zero-based offset from the start of the result set |

---

### `__all__` Export Reference

```python
# Generic
PaginatedResponse

# Enums
AcademicStatus
RelationshipType
DocumentType

# Student
ProfileSummary          # helper (response-only)
StudentCreate           # request
StudentUpdate           # request
StudentStatusUpdate     # request
StudentListItem         # response
StudentResponse         # response

# StudentContact
StudentContactCreate        # request
StudentContactUpdate        # request
StudentContactSetPrimary    # request
StudentContactResponse      # response
StudentContactListItem      # response (type alias → StudentContactResponse)

# StudentDocument
StudentDocumentCreate   # request
StudentDocumentVerify   # request
StudentDocumentResponse # response
StudentDocumentListItem # response

# ClassHistory  (no ClassHistoryUpdate — history is immutable)
ClassHistoryCreate      # request
ClassHistoryResponse    # response
ClassHistoryListItem    # response (type alias → ClassHistoryResponse)

# StudentMeasurement  (PUT upsert — all fields optional)
StudentMeasurementUpsert    # request
StudentMeasurementResponse  # response
```

---

## Security Invariants

These rules must never be broken. They were verified by the functional test suite.

| Invariant | How it is enforced |
|---|---|
| `school_id` absent from all Create/Update schemas | `extra="forbid"` + field excluded from schema definition |
| `student_id` absent from contact/document/history/measurement write schemas | Field excluded; value comes from URL path in every case |
| `uploaded_by`, `verified_by`, `verified_at` absent from document write schemas | System-owned; set from JWT and server timestamp |
| `is_current`, `moved_at`, `created_by` absent from `ClassHistoryCreate` | Append-only; managed atomically by service layer |
| `user_id` absent from `StudentUpdate` | Immutable after enrollment |
| Unknown request fields rejected | `ConfigDict(extra="forbid")` on all Create/Update/action schemas |

---

## Compatibility Notes

The following suppressions appear throughout the schema files. They exist because the **Python runtime is 3.10.13** while `pyproject.toml` targets `>=3.11` and ruff lints against `py311`.

| Suppression | Reason |
|---|---|
| `# noqa: UP042` on every `str, Enum` declaration | `StrEnum` (ruff's suggestion) requires Python ≥ 3.11; `str, Enum` works on 3.10 |
| `# noqa: UP017` on every `dt.timezone.utc` usage | `datetime.UTC` alias requires Python ≥ 3.11; `timezone.utc` works on 3.10 |
| `# noqa: TCH003` on `UUID` and `datetime` runtime imports | Pydantic v2 resolves annotations at import time; these cannot be in `TYPE_CHECKING` blocks |

> **Do not "fix" these suppressions** without first confirming the production runtime has been upgraded to Python 3.11+.
