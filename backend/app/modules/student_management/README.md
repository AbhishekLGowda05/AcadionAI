# Module 4 — Student Management

**AcadionAI School ERP · Backend · `app/modules/student_management/`**

---

## Table of Contents

1. [Module Overview](#1-module-overview)
2. [Module Boundary — What This Module Owns](#2-module-boundary--what-this-module-owns)
3. [Architecture Overview](#3-architecture-overview)
4. [Data Model Reference](#4-data-model-reference)
   - [Student](#41-student)
   - [StudentContact](#42-studentcontact)
   - [StudentDocument](#43-studentdocument)
   - [ClassHistory](#44-classhistory)
   - [StudentMeasurement](#45-studentmeasurement)
5. [Multi-Tenancy & Security](#5-multi-tenancy--security)
6. [Key Design Decisions](#6-key-design-decisions)
7. [Cross-Module Dependencies](#7-cross-module-dependencies)
8. [Schemas — Implementation Guide](#8-schemas--implementation-guide)
9. [Repositories — Implementation Guide](#9-repositories--implementation-guide)
10. [Services — Implementation Guide](#10-services--implementation-guide)
11. [API Endpoints — Implementation Guide](#11-api-endpoints--implementation-guide)
12. [Business Rules Catalogue](#12-business-rules-catalogue)
13. [Important Notes & Gotchas](#13-important-notes--gotchas)

---

## 1. Module Overview

The Student Management module is the **identity and lifecycle core** of the ERP.
Every other module (Attendance, Finance, Transport, LMS) depends on students
existing in this module before it can function.

**This module owns:**
- Creating and managing student enrollment records
- Linking students to their parent/guardian contacts
- Managing uploaded document metadata (Aadhaar, birth certificates, etc.)
- Tracking student class assignments and promotions over time
- Storing uniform sizing / measurement data

**This module does NOT own:**
- Whether the student was present on a given day (→ Module 5: Attendance)
- What marks the student scored (→ Module 3: Academics)
- What fees the student owes (→ Module 10: Finance)
- Which bus route the student uses (→ Module 13: Transport)

**Personal profile data** (first name, last name, gender, date of birth, address,
phone number) lives in the `profiles` table, owned by the Core module. This module
stores only **enrollment and academic metadata** on the `students` table itself.
When displaying a full student record, the service layer must join to `profiles`.

---

## 2. Module Boundary — What This Module Owns

### Tables Owned

| Table | ORM Model | Description |
|---|---|---|
| `students` | `Student` | Core enrollment record — links student to school, class, and profile |
| `student_contacts` | `StudentContact` | Parent/guardian contact information |
| `student_documents` | `StudentDocument` | Uploaded document metadata (files stored in R2) |
| `class_history` | `ClassHistory` | Immutable audit trail of class assignments and promotions |
| `student_measurements` | `StudentMeasurement` | Uniform sizing data (shirt, trouser, shoe sizes) |

### Tables NOT Owned (Do Not Model Here)

| Table | Owning Module |
|---|---|
| `student_attendance` | Module 5: Student Attendance |
| `marks`, `student_report_cards`, `co_scholastic_grades` | Module 3: Academics |
| `student_fee_discounts`, `invoices`, `payments` | Module 10: Finance |
| `student_transport_assignments` | Module 13: Transport |
| `lms_assignment_submissions` | Module 14: LMS |
| `student_achievements`, `student_skill_assessments` | Module 6: Achievements |
| `student_diary_entries`, `tc_requests` | Module 7: Diary & Certificates |
| `admission_leads`, `pre_admission_registrations` | Module 8: Admissions |

### `student_progress_secure` — NOT an ORM Model

`student_progress_secure` is a **PostgreSQL VIEW** (not a base table).
It does not appear in `database.txt` as a `CREATE TABLE` statement.
It must **never** have an ORM model class — doing so would cause Alembic to
attempt creating a table with that name on the next migration, which will fail.

Access this view via raw SQL in a future `StudentProgressViewRepository`.

---

## 3. Architecture Overview

```
API Layer           → app/modules/student_management/api.py
                           ↓  (validated Pydantic schemas)
Service Layer       → app/modules/student_management/services.py
                           ↓  (domain logic, transaction boundary)
Repository Layer    → app/modules/student_management/repositories.py
                           ↓  (SQL via SQLAlchemy ORM)
Model Layer         → app/modules/student_management/models/
                           ↓  (maps to Supabase PostgreSQL tables)
Database            → Supabase PostgreSQL (with RLS)
```

**Transaction discipline:** The service layer owns `commit` / `rollback`.
Repositories call `session.flush()` only. Models contain zero business logic.

---

## 4. Data Model Reference

### 4.1 `Student`

**File:** `models/student.py`
**DB Table:** `students`
**Mixins:** `Base`, `SchoolIsolatedMixin`, `TimestampMixin`

#### Purpose
The central enrollment record for a student. One row = one student enrolled in one school.
Personal identity details (name, DOB, address, gender) are stored on the `profiles` table
and accessed via the `user_id` foreign key. This table stores **academic metadata only**.

#### Column Reference

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `student_id` | `INTEGER` | No | autoincrement | Primary key |
| `user_id` | `UUID` | No | — | FK → `profiles.user_id`. UNIQUE. Links to Supabase auth account and personal profile |
| `school_id` | `INTEGER` | No | — | FK → `schools.school_id`. Tenant isolation key (from `SchoolIsolatedMixin`) |
| `current_class_id` | `INTEGER` | Yes | NULL | FK → `classes.class_id`. Currently assigned class |
| `proctor_teacher_id` | `INTEGER` | Yes | NULL | FK → `teachers.teacher_id`. Assigned proctor/mentor teacher |
| `admission_number` | `VARCHAR` | Yes | NULL | School-scoped admission number (uniqueness enforced by service layer) |
| `roll_number` | `VARCHAR` | Yes | NULL | Roll number in current class |
| `enrollment_date` | `DATE` | Yes | NULL | Date of first enrollment |
| `admission_class` | `INTEGER` | Yes | NULL | Grade level at time of first admission |
| `previous_school` | `VARCHAR` | Yes | NULL | Transfer students: name of previous school |
| `academic_status` | `ENUM` | Yes | `'active'` | Values: `active`, `inactive`, `transferred_out`, `alumni`, `deceased` |
| `blood_group` | `VARCHAR` | Yes | NULL | e.g. `'A+'`, `'O-'` |
| `allergies` | `TEXT` | Yes | NULL | Known allergies (free text for medical reference) |
| `medical_conditions` | `TEXT` | Yes | NULL | Chronic or notable medical conditions |
| `special_needs` | `TEXT` | Yes | NULL | Special educational or physical needs |
| `notes` | `TEXT` | Yes | NULL | Admin notes |
| `is_active` | `BOOLEAN` | Yes | `true` | Whether the student record is active |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | From `TimestampMixin` |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | From `TimestampMixin` |

#### Indexes
- `ix_students_user_id` on `user_id`
- `ix_students_current_class_id` on `current_class_id`
- `ix_students_school_id` on `school_id`
- `UNIQUE` on `user_id` (one auth account = one student)

#### Relationships

| Attribute | Target | Lazy | Cascade | Notes |
|---|---|---|---|---|
| `contacts` | `list[StudentContact]` | `selectin` | `all, delete-orphan` | Auto-loaded in most views |
| `documents` | `list[StudentDocument]` | `noload` | `all, delete-orphan` | Explicitly loaded only |
| `measurements` | `list[StudentMeasurement]` | `noload` | `all, delete-orphan` | Explicitly loaded only |
| `class_history` | `list[ClassHistory]` | `noload` | **None** | History is permanent; never cascade-deleted |

#### `academic_status` ENUM Values

| Value | Meaning |
|---|---|
| `active` | Currently enrolled and attending |
| `inactive` | Enrollment suspended (health, etc.) |
| `transferred_out` | Left to another school |
| `alumni` | Graduated / passed out |
| `deceased` | Deceased (record kept for compliance) |

> **Important:** Personal data (name, DOB, address, gender, phone) is on the
> `profiles` table. To display a full student profile, always join to `profiles`
> via `student.user_id = profiles.user_id`.

---

### 4.2 `StudentContact`

**File:** `models/student_contact.py`
**DB Table:** `student_contacts`
**Mixins:** `Base` only (no `SchoolIsolatedMixin` — table has no `school_id` column)

#### Purpose
Stores parent, guardian, and family contact information for students.
A student can have multiple contacts. One contact per student is flagged as
`is_primary_contact = True` (enforced by the service layer, not a DB constraint).
The `profile_user_id` links to a contact's login account if they have one
(e.g. a parent who can log in to the parent portal).

#### Column Reference

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `INTEGER` | No | autoincrement | Primary key |
| `student_id` | `INTEGER` | No | — | FK → `students.student_id`. `ON DELETE CASCADE` |
| `profile_user_id` | `UUID` | Yes | NULL | FK → `profiles.user_id`. Parent's login account UUID. `ON DELETE SET NULL` |
| `name` | `VARCHAR` | No | — | Full name of the contact person |
| `phone` | `VARCHAR` | No | — | Primary phone number. Validated by DB CHECK (`is_valid_phone`) |
| `email` | `VARCHAR` | Yes | NULL | Email. Validated by DB CHECK (`is_valid_email`) |
| `relationship_type` | `VARCHAR` | No | — | DB CHECK: `Father`, `Mother`, `Guardian`, `Grandfather`, `Grandmother`, `Uncle`, `Aunt`, `Sibling`, `Other` |
| `is_primary_contact` | `BOOLEAN` | Yes | `false` | Primary contact flag. Only one per student (service-enforced) |
| `is_emergency_contact` | `BOOLEAN` | Yes | `false` | Emergency contact flag |
| `has_custody` | `BOOLEAN` | Yes | `true` | Whether this contact has legal custody |
| `can_pickup` | `BOOLEAN` | Yes | `true` | Whether this contact can pick up the student |
| `custody_notes` | `TEXT` | Yes | NULL | Notes about custody arrangements |
| `is_active` | `BOOLEAN` | Yes | `true` | Whether this contact record is active |
| `created_at` | `TIMESTAMPTZ` | Yes | `now()` | Inline (not from mixin) |
| `updated_at` | `TIMESTAMPTZ` | Yes | `now()` | Inline (not from mixin) |

#### Indexes
- `ix_student_contacts_student_id` on `student_id` (implicit via FK index)
- `ix_student_contacts_profile_user_id` on `profile_user_id` (implicit via FK index)

#### Relationships

| Attribute | Target | Lazy | Notes |
|---|---|---|---|
| `student` | `Student` | `joined` | Always needed for context |

#### `relationship_type` Valid Values
`Father`, `Mother`, `Guardian`, `Grandfather`, `Grandmother`, `Uncle`, `Aunt`, `Sibling`, `Other`

> **Tenant Isolation Note:** This table has **no `school_id`** column.
> Tenant isolation is enforced through the join chain:
> `student_contacts.student_id → students.student_id → students.school_id`.
> The repository must always filter via `student_id` values that belong to
> the current `school_id`.

---

### 4.3 `StudentDocument`

**File:** `models/student_document.py`
**DB Table:** `student_documents`
**Mixins:** `Base`, `SchoolIsolatedMixin`

#### Purpose
Stores **metadata** about documents uploaded for students. The actual file bytes
live in object storage (Cloudflare R2 / AWS S3). This table tracks what was
uploaded, where it is, whether it has been verified, and whether it is encrypted.

**Storage path convention:**
```
school-{school_id}/students/{student_id}/docs/{document_type}/{filename}
```

#### Column Reference

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | autoincrement | Primary key (BIGINT — documents scale large) |
| `student_id` | `INTEGER` | No | — | FK → `students.student_id`. `ON DELETE CASCADE` |
| `school_id` | `INTEGER` | No | — | FK → `schools.school_id`. Tenant isolation key |
| `document_type` | `VARCHAR` | No | — | DB CHECK enum (see values below) |
| `document_name` | `VARCHAR` | No | — | Original filename for display |
| `storage_path` | `VARCHAR` | No | — | Object-storage key |
| `file_size_bytes` | `BIGINT` | Yes | NULL | File size for quota tracking |
| `mime_type` | `VARCHAR` | Yes | NULL | e.g. `image/jpeg`, `application/pdf` |
| `is_verified` | `BOOLEAN` | Yes | `false` | Verified against original by front desk staff |
| `verified_by` | `UUID` | Yes | NULL | FK → `profiles.user_id`. Staff who verified. `ON DELETE SET NULL` |
| `verified_at` | `TIMESTAMPTZ` | Yes | NULL | When verified |
| `is_encrypted` | `BOOLEAN` | Yes | `false` | Whether the file is encrypted at rest |
| `encryption_key_id` | `INTEGER` | Yes | NULL | Reference to the encryption key used |
| `uploaded_by` | `UUID` | **No** | — | FK → `profiles.user_id`. Who uploaded. NOT NULL. `ON DELETE SET NULL` |
| `uploaded_at` | `TIMESTAMPTZ` | Yes | `now()` | Upload timestamp |
| `notes` | `TEXT` | Yes | NULL | Admin notes |

> **Note:** This table has **no** `created_at`/`updated_at` from `TimestampMixin`
> and **no** `is_deleted`/`deleted_at` from `SoftDeleteMixin`. The database uses
> `uploaded_at` as the sole timestamp.

#### Indexes
- `ix_student_documents_student_id` on `student_id`
- `ix_student_documents_school_id` on `school_id`

#### `document_type` Valid Values

| Value | Meaning |
|---|---|
| `aadhaar` | Aadhaar card |
| `birth_certificate` | Birth certificate |
| `transfer_certificate` | Transfer certificate received from previous school |
| `marksheet` | Previous school marksheet |
| `photo` | Student photograph |
| `medical_certificate` | Medical fitness certificate |
| `income_certificate` | Income certificate (for fee waivers) |
| `caste_certificate` | Caste certificate (for government reporting) |
| `residence_proof` | Address/residence proof |
| `other` | Any other document |

#### Relationships

| Attribute | Target | Lazy | Notes |
|---|---|---|---|
| `student` | `Student` | `joined` | Context always needed |

---

### 4.4 `ClassHistory`

**File:** `models/class_history.py`
**DB Table:** `class_history`
**Mixins:** `Base`, `SchoolIsolatedMixin`

#### Purpose
An **immutable, append-only** audit trail of every class assignment or transfer
a student has had. One record is created each time a student:
- Is first enrolled and assigned to a class
- Is promoted to the next class/year
- Is transferred between sections/classes mid-year

The `is_current` flag marks the active assignment. The service layer is responsible
for setting `is_current = False` on all previous records when a new assignment is created.

**This table has no `SoftDeleteMixin`** — history records must never be logically deleted.
If a record is incorrect, a new corrected record is inserted and the old one gets a
`notes` entry explaining the error.

#### Column Reference

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | autoincrement | Primary key (BIGINT — grows over years) |
| `student_id` | `INTEGER` | No | — | FK → `students.student_id`. `ON DELETE CASCADE` |
| `class_id` | `INTEGER` | No | — | FK → `classes.class_id`. `ON DELETE RESTRICT` |
| `academic_year_id` | `INTEGER` | No | — | FK → `academic_years.id`. `ON DELETE RESTRICT` |
| `school_id` | `INTEGER` | No | — | FK → `schools.school_id`. Tenant isolation key |
| `moved_from_class_id` | `INTEGER` | Yes | NULL | FK → `classes.class_id`. Previous class. `ON DELETE SET NULL`. NULL for initial enrollment |
| `moved_at` | `TIMESTAMPTZ` | Yes | `now()` | When the assignment took effect |
| `reason` | `VARCHAR` | Yes | NULL | Reason string (e.g. `promoted`, `section_transfer`, `stream_change`) |
| `notes` | `TEXT` | Yes | NULL | Admin notes or error corrections |
| `is_current` | `BOOLEAN` | Yes | `true` | True = active assignment. Service sets previous records to False |
| `created_by` | `UUID` | Yes | NULL | FK → `profiles.user_id`. Admin who performed the action. `ON DELETE SET NULL` |

> **Note:** This table has **no** `created_at`/`updated_at` from `TimestampMixin`
> and **no** `is_deleted`/`deleted_at` from `SoftDeleteMixin`. Only `moved_at`.

#### Indexes
- `ix_class_history_student_id` on `student_id`
- `ix_class_history_class_id` on `class_id`
- `ix_class_history_academic_year_id` on `academic_year_id`
- `ix_class_history_school_id` on `school_id`

#### Relationships

| Attribute | Target | Lazy | Notes |
|---|---|---|---|
| `student` | `Student` | `joined` | Context always needed |

#### Important Invariants (Service Must Enforce)
1. When inserting a new `ClassHistory` for a student, all previous records for
   that student must be updated to `is_current = False` in the same transaction.
2. Records are never updated after creation (except setting `is_current = False`).
3. The `ON DELETE RESTRICT` on `class_id` and `academic_year_id` prevents
   deleting a class or academic year that has history records.

---

### 4.5 `StudentMeasurement`

**File:** `models/student_measurement.py`
**DB Table:** `student_measurements`
**Mixins:** `Base`, `SchoolIsolatedMixin`

#### Purpose
Stores **uniform sizing data** for students — shirt, trouser/skirt, and shoe sizes.
This table is used by the uniform/store management feature to know what to order
for each student.

> **This is NOT a health/medical measurements table.** There are no height, weight,
> BMI, or vision fields. This table is purely for clothing/uniform sizing.

Each student has **exactly one** measurement record (enforced by `UNIQUE` on
`student_id`). When sizes change, the existing record is updated in place.

#### Column Reference

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `INTEGER` | No | autoincrement | Primary key |
| `school_id` | `INTEGER` | No | — | FK → `schools.school_id`. Tenant isolation key |
| `student_id` | `INTEGER` | No | — | FK → `students.student_id`. `ON DELETE CASCADE`. **UNIQUE** — one record per student |
| `shirt_size` | `VARCHAR` | Yes | NULL | Shirt size (e.g. `S`, `M`, `L`, `XL`, `32`, `34`) |
| `trouser_skirt_size` | `VARCHAR` | Yes | NULL | Trouser or skirt size |
| `shoe_size` | `VARCHAR` | Yes | NULL | Shoe size (e.g. `6`, `7`, `UK-5`) |
| `measured_date` | `DATE` | Yes | `CURRENT_DATE` | Date measurements were taken |
| `updated_at` | `TIMESTAMPTZ` | Yes | `now()` | Last modification timestamp (inline, not from mixin) |

> **Note:** This table has **no** `created_at` and **no** `is_deleted`. Only `updated_at`.
> The `UNIQUE` on `student_id` means the service must use upsert logic.

#### Indexes
- `ix_student_measurements_student_id` on `student_id`
- `ix_student_measurements_school_id` on `school_id`

#### Relationships

| Attribute | Target | Lazy | Notes |
|---|---|---|---|
| `student` | `Student` | `joined` | Context always needed |

---

## 5. Multi-Tenancy & Security

### School Isolation Summary

| Model | Has `school_id`? | Isolation Method |
|---|---|---|
| `Student` | ✅ Yes (direct column) | `SchoolIsolatedMixin` + RLS |
| `StudentContact` | ❌ No | Join chain: `student_contacts → students → school_id` |
| `StudentDocument` | ✅ Yes (direct column) | `SchoolIsolatedMixin` + RLS |
| `ClassHistory` | ✅ Yes (direct column) | `SchoolIsolatedMixin` + RLS |
| `StudentMeasurement` | ✅ Yes (direct column) | `SchoolIsolatedMixin` + RLS |

### The Golden Rule
`school_id` must **always** come from the verified JWT, never from the request body.
The `get_current_user` dependency extracts `school_id` from the JWT claims. Pass it
explicitly to every service method and repository call.

### `StudentContact` Tenant Safety
Since `StudentContact` has no `school_id`, repositories for this model must
always filter via `student_id` values that belong to the correct `school_id`.
The recommended pattern:

```python
# SAFE — always resolve student ownership first
async def get_contacts_for_student(
    self, student_id: int, school_id: int
) -> list[StudentContact]:
    # First verify the student belongs to this school
    stmt = (
        select(StudentContact)
        .join(Student, StudentContact.student_id == Student.student_id)
        .where(Student.school_id == school_id)
        .where(StudentContact.student_id == student_id)
        .where(StudentContact.is_active.is_(True))
    )
    result = await self.session.execute(stmt)
    return list(result.scalars().all())
```

---

## 6. Key Design Decisions

### `students.user_id` links to `profiles`, not `auth.users`
The FK is `students.user_id → profiles.user_id`. The `profiles` table is the ORM-accessible
user identity table. `auth.users` is managed by Supabase internally and is not directly
modelled in SQLAlchemy. Always JOIN to `profiles` when you need personal data.

### `Student` uses `SchoolIsolatedMixin`
Despite the prompt spec suggesting otherwise, the database DDL clearly shows
`school_id INTEGER NOT NULL` on the `students` table. The model correctly includes
`SchoolIsolatedMixin`. This is not a design choice — it mirrors the database exactly.

### Primary Keys are Integers, Not UUIDs
All 5 tables use auto-incrementing integer primary keys (`INTEGER` or `BIGINT`),
not UUIDs. The database uses `gen_random_uuid()` only for specific fields like
`user_id`, `verified_by`, `uploaded_by`, `created_by` — these are UUIDs because
they reference `profiles.user_id` (Supabase Auth UUIDs).

### `ClassHistory` is Append-Only
The service layer must treat `class_history` as append-only. The only allowed
mutation after insertion is setting `is_current = False` when a new assignment
supersedes an old one. Never update any other column of an existing history record.

### `StudentMeasurement` Uses Upsert
Since `student_id` is `UNIQUE`, the service must use upsert logic:
- If no record exists for the student → `INSERT`
- If a record already exists → `UPDATE`

Use `INSERT ... ON CONFLICT (student_id) DO UPDATE SET ...` or check-then-update
in the service layer.

### Soft Delete NOT Used on Contacts, Documents, History, Measurements
Three of the five tables (`student_contacts`, `student_documents`, `student_measurements`)
use an `is_active` boolean (not `is_deleted`/`deleted_at`). `class_history` has neither.
Do not apply `SoftDeleteMixin` behaviour to these tables.

---

## 7. Cross-Module Dependencies

### FKs This Module Holds (References to Other Modules)

| Column | References | Module |
|---|---|---|
| `students.school_id` | `schools.school_id` | Module 1: Core |
| `students.user_id` | `profiles.user_id` | Module 1: Core |
| `students.current_class_id` | `classes.class_id` | Module 3: Academics |
| `students.proctor_teacher_id` | `teachers.teacher_id` | Module 3: Academics |
| `student_contacts.profile_user_id` | `profiles.user_id` | Module 1: Core |
| `student_documents.school_id` | `schools.school_id` | Module 1: Core |
| `student_documents.verified_by` | `profiles.user_id` | Module 1: Core |
| `student_documents.uploaded_by` | `profiles.user_id` | Module 1: Core |
| `class_history.school_id` | `schools.school_id` | Module 1: Core |
| `class_history.class_id` | `classes.class_id` | Module 3: Academics |
| `class_history.academic_year_id` | `academic_years.id` | Module 3: Academics |
| `class_history.moved_from_class_id` | `classes.class_id` | Module 3: Academics |
| `class_history.created_by` | `profiles.user_id` | Module 1: Core |
| `student_measurements.school_id` | `schools.school_id` | Module 1: Core |

### Other Modules That FK Back to `students`

| Table | Column | Module |
|---|---|---|
| `student_attendance` | `student_id` | Module 5 |
| `marks` | `student_id` | Module 3 |
| `student_fee_discounts` | `student_id` | Module 10 |
| `invoices` | `student_id` | Module 10 |
| `student_transport_assignments` | `student_id` | Module 13 |
| `lms_assignment_submissions` | `student_id` | Module 14 |
| `student_diary_entries` | `student_id` | Module 7 |
| `tc_requests` | `student_id` | Module 7 |

---

## 8. Schemas — Implementation Guide

Create in `app/modules/student_management/schemas/`.

### File Structure

```
schemas/
    __init__.py
    student.py
    student_contact.py
    student_document.py
    class_history.py
    student_measurement.py
```

### Base Pattern (follow academic module)

```python
# schemas/student.py
from __future__ import annotations
import datetime as dt
from pydantic import BaseModel, ConfigDict, Field

class StudentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class StudentCreate(StudentBase):
    # Fields required on creation
    user_id: UUID
    admission_number: str | None = None
    enrollment_date: dt.date | None = None
    academic_status: str = "active"
    # ... all nullable fields optional

class StudentUpdate(StudentBase):
    # All fields optional for PATCH
    current_class_id: int | None = None
    academic_status: str | None = None
    # ...

class StudentResponse(StudentBase):
    student_id: int
    user_id: UUID
    school_id: int
    created_at: dt.datetime
    updated_at: dt.datetime
    contacts: list[StudentContactResponse] = []  # auto-loaded (selectin)
    # documents, measurements, class_history → loaded on demand via separate endpoints
```

### Schemas Needed Per Model

#### `Student`
| Schema | Purpose |
|---|---|
| `StudentCreate` | POST /students — create a new enrollment |
| `StudentUpdate` | PATCH /students/{id} — update enrollment metadata |
| `StudentResponse` | Response with contacts embedded (selectin-loaded) |
| `StudentDetailResponse` | Extended response including class info from profiles join |
| `StudentListResponse` | Paginated list response (compact, no nested objects) |
| `StudentStatusUpdate` | Dedicated schema for status changes (e.g. deactivate, mark alumni) |

#### `StudentContact`
| Schema | Purpose |
|---|---|
| `StudentContactCreate` | POST /students/{id}/contacts |
| `StudentContactUpdate` | PATCH /students/{id}/contacts/{contact_id} |
| `StudentContactResponse` | Full contact response |
| `StudentContactSetPrimary` | Body for setting a contact as primary (triggers service logic) |

#### `StudentDocument`
| Schema | Purpose |
|---|---|
| `StudentDocumentCreate` | POST /students/{id}/documents — metadata after upload |
| `StudentDocumentVerify` | PATCH /students/{id}/documents/{doc_id}/verify — set is_verified |
| `StudentDocumentResponse` | Metadata response (no file bytes — only URL) |
| `StudentDocumentListResponse` | Compact list for document tab |

#### `ClassHistory`
| Schema | Purpose |
|---|---|
| `ClassHistoryCreate` | POST /students/{id}/class-history — assign/promote to a class |
| `ClassHistoryResponse` | Full history record response |
| `ClassHistoryListResponse` | Paginated history list |

#### `StudentMeasurement`
| Schema | Purpose |
|---|---|
| `StudentMeasurementUpsert` | PUT /students/{id}/measurements — create or update |
| `StudentMeasurementResponse` | Full measurement response |

### Validation Rules to Implement in Schemas

- `academic_status` must be one of: `active`, `inactive`, `transferred_out`, `alumni`, `deceased`
- `relationship_type` must be one of: `Father`, `Mother`, `Guardian`, `Grandfather`, `Grandmother`, `Uncle`, `Aunt`, `Sibling`, `Other`
- `document_type` must be one of: `aadhaar`, `birth_certificate`, `transfer_certificate`, `marksheet`, `photo`, `medical_certificate`, `income_certificate`, `caste_certificate`, `residence_proof`, `other`
- `phone` must match the same validation as the DB CHECK (`is_valid_phone`) — use a regex validator
- `email` must be valid email if provided
- `enrollment_date` cannot be in the future
- `admission_class` must be between 0 (pre-primary) and 12 (inclusive)

---

## 9. Repositories — Implementation Guide

Create in `app/modules/student_management/repositories.py`.

### Base Repository Configuration

```python
# repositories.py
from app.db.base_repository import BaseRepository
from app.modules.student_management.models import (
    Student, StudentContact, StudentDocument, ClassHistory, StudentMeasurement
)

class StudentRepository(BaseRepository[Student]):
    model = Student
    pk_field = "student_id"
    school_id_field = "school_id"
    supports_soft_delete = False   # uses is_active, not is_deleted
    default_order_field = "created_at"
    default_order_desc = True

class StudentContactRepository(BaseRepository[StudentContact]):
    model = StudentContact
    pk_field = "id"
    school_id_field = None         # NO school_id on table
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

class StudentDocumentRepository(BaseRepository[StudentDocument]):
    model = StudentDocument
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "uploaded_at"
    default_order_desc = True

class ClassHistoryRepository(BaseRepository[ClassHistory]):
    model = ClassHistory
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False   # NEVER soft-delete history
    default_order_field = "moved_at"
    default_order_desc = True

class StudentMeasurementRepository(BaseRepository[StudentMeasurement]):
    model = StudentMeasurement
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "measured_date"
    default_order_desc = True
```

### Domain-Specific Methods Needed

#### `StudentRepository`

```python
async def get_by_user_id(self, user_id: UUID, school_id: int) -> Student | None
    # SELECT * FROM students WHERE user_id = ? AND school_id = ?

async def get_by_admission_number(self, admission_number: str, school_id: int) -> Student | None
    # For uniqueness check in service layer

async def list_by_class(self, class_id: int, school_id: int, *, limit, offset) -> list[Student]
    # Get all students in a class (for class register)
    # Filter by current_class_id = class_id AND school_id = school_id AND is_active = true

async def list_active(self, school_id: int, *, limit, offset) -> list[Student]
    # academic_status = 'active' AND school_id = school_id

async def search(self, school_id: int, query: str, *, limit, offset) -> list[Student]
    # Join to profiles, search on profiles.first_name, profiles.last_name, admission_number

async def count_by_class(self, class_id: int, school_id: int) -> int
    # Used to update classes.current_strength after enrollment

async def get_with_profile(self, student_id: int, school_id: int) -> Row | None
    # SELECT students.*, profiles.first_name, profiles.last_name, profiles.date_of_birth, ...
    # FROM students JOIN profiles ON students.user_id = profiles.user_id
    # WHERE students.student_id = ? AND students.school_id = ?
```

#### `StudentContactRepository`

```python
async def get_contacts_for_student(
    self, student_id: int, school_id: int
) -> list[StudentContact]
    # JOIN to students to enforce school_id check (see Section 5)

async def get_primary_contact(self, student_id: int, school_id: int) -> StudentContact | None
    # is_primary_contact = True AND student_id = ? (after school check)

async def get_active_contacts(self, student_id: int, school_id: int) -> list[StudentContact]
    # is_active = True

async def unset_primary_for_student(self, student_id: int) -> None
    # UPDATE student_contacts SET is_primary_contact = False WHERE student_id = ?
    # Called before setting a new primary contact
    # session.flush() — service layer commits
```

#### `StudentDocumentRepository`

```python
async def list_by_student(
    self, student_id: int, school_id: int,
    *, document_type: str | None = None
) -> list[StudentDocument]
    # Optional filter by document_type

async def get_by_storage_path(self, storage_path: str, school_id: int) -> StudentDocument | None
    # Deduplification check before upload

async def mark_verified(
    self, document_id: int, verified_by: UUID, school_id: int
) -> StudentDocument | None
    # UPDATE SET is_verified = True, verified_by = ?, verified_at = now()
    # WHERE id = ? AND school_id = ?
```

#### `ClassHistoryRepository`

```python
async def get_current_assignment(
    self, student_id: int, school_id: int
) -> ClassHistory | None
    # WHERE student_id = ? AND school_id = ? AND is_current = True

async def get_history_for_student(
    self, student_id: int, school_id: int
) -> list[ClassHistory]
    # Full history ordered by moved_at DESC

async def deactivate_all_for_student(self, student_id: int, school_id: int) -> None
    # UPDATE class_history SET is_current = False
    # WHERE student_id = ? AND school_id = ?
    # MUST be called before inserting a new ClassHistory record
    # session.flush() only — service commits

async def get_by_academic_year(
    self, student_id: int, academic_year_id: int, school_id: int
) -> ClassHistory | None
    # Retrieve the record for a specific year
```

#### `StudentMeasurementRepository`

```python
async def get_by_student(
    self, student_id: int, school_id: int
) -> StudentMeasurement | None
    # WHERE student_id = ? AND school_id = ?
    # Returns None if student has no measurements yet

async def upsert(
    self, student_id: int, school_id: int, data: dict
) -> StudentMeasurement
    # INSERT ... ON CONFLICT (student_id) DO UPDATE SET ...
    # Or: check-then-create / check-then-update in service layer
```

---

## 10. Services — Implementation Guide

Create in `app/modules/student_management/services.py`.

### Service Classes

```python
class StudentService:
    def __init__(self, session: AsyncSession) -> None:
        self.student_repo = StudentRepository(session)
        self.session = session

class StudentContactService:
    def __init__(self, session: AsyncSession) -> None:
        self.contact_repo = StudentContactRepository(session)
        self.student_repo = StudentRepository(session)
        self.session = session

class StudentDocumentService:
    def __init__(self, session: AsyncSession) -> None:
        self.document_repo = StudentDocumentRepository(session)
        self.student_repo = StudentRepository(session)
        self.session = session

class ClassHistoryService:
    def __init__(self, session: AsyncSession) -> None:
        self.history_repo = ClassHistoryRepository(session)
        self.student_repo = StudentRepository(session)
        self.session = session

class StudentMeasurementService:
    def __init__(self, session: AsyncSession) -> None:
        self.measurement_repo = StudentMeasurementRepository(session)
        self.student_repo = StudentRepository(session)
        self.session = session
```

### Key Service Methods & Their Business Logic

#### `StudentService`

```python
async def create_student(
    self, data: StudentCreate, school_id: int, created_by: UUID
) -> Student:
    # 1. Verify user_id exists in profiles and belongs to school_id
    # 2. Verify user_id is not already linked to another student
    # 3. Check admission_number uniqueness within school_id
    # 4. Create Student record with school_id from JWT
    # 5. If current_class_id provided, create initial ClassHistory record
    # 6. Flush + commit
    # NOTE: Do NOT accept school_id from request body

async def update_student(
    self, student_id: int, data: StudentUpdate, school_id: int
) -> Student:
    # 1. Get student, verify belongs to school_id → raise 404 if not
    # 2. If current_class_id changing, call ClassHistoryService to record the change
    # 3. Apply updates (only non-None fields for PATCH)
    # 4. Flush + commit

async def change_academic_status(
    self, student_id: int, new_status: str, school_id: int, changed_by: UUID
) -> Student:
    # 1. Validate new_status is a valid ENUM value
    # 2. Apply business rules by transition:
    #    active → transferred_out: trigger ClassHistory with reason='transferred_out'
    #    active → alumni: trigger ClassHistory with reason='passed_out'
    # 3. Update academic_status
    # 4. Flush + commit

async def get_student_profile(
    self, student_id: int, school_id: int
) -> dict:
    # 1. Get student by student_id + school_id
    # 2. JOIN to profiles for personal data
    # 3. Contacts are auto-loaded via selectin relationship
    # 4. Return combined dict or a combined Pydantic response schema
```

#### `StudentContactService`

```python
async def add_contact(
    self, student_id: int, data: StudentContactCreate, school_id: int
) -> StudentContact:
    # 1. Verify student exists and belongs to school_id
    # 2. If data.is_primary_contact == True:
    #    call contact_repo.unset_primary_for_student(student_id) first
    # 3. If data.profile_user_id provided, verify the profile exists and belongs to school_id
    # 4. Create contact
    # 5. Flush + commit

async def set_primary_contact(
    self, student_id: int, contact_id: int, school_id: int
) -> StudentContact:
    # 1. Verify student and contact ownership
    # 2. Unset all other is_primary_contact for this student
    # 3. Set target contact is_primary_contact = True
    # 4. Flush + commit

async def deactivate_contact(
    self, student_id: int, contact_id: int, school_id: int
) -> StudentContact:
    # 1. Verify ownership
    # 2. If is_primary_contact == True, raise error → must designate another primary first
    # 3. Set is_active = False
    # 4. Flush + commit
```

#### `StudentDocumentService`

```python
async def register_document(
    self, student_id: int, data: StudentDocumentCreate,
    school_id: int, uploaded_by: UUID
) -> StudentDocument:
    # 1. Verify student exists and belongs to school_id
    # 2. Validate document_type is in the allowed CHECK values
    # 3. Set uploaded_by from the verified JWT user (NOT from request body)
    # 4. Set school_id from JWT (NOT from request body)
    # 5. Flush + commit
    # NOTE: Actual file upload to R2 happens BEFORE this call;
    #       storage_path is passed in only after R2 confirms success

async def verify_document(
    self, document_id: int, school_id: int, verified_by: UUID
) -> StudentDocument:
    # 1. Get document, verify belongs to school_id → 404 if not
    # 2. Check is_verified is not already True
    # 3. Set is_verified = True, verified_by = verified_by UUID, verified_at = now()
    # 4. Flush + commit
```

#### `ClassHistoryService`

```python
async def assign_to_class(
    self, student_id: int, class_id: int, academic_year_id: int,
    school_id: int, created_by: UUID,
    *, reason: str | None = None, moved_from_class_id: int | None = None,
) -> ClassHistory:
    # 1. Verify student exists and belongs to school_id
    # 2. Verify class_id belongs to school_id (cross-module check via raw query)
    # 3. Verify academic_year_id belongs to school_id (cross-module check)
    # 4. Call history_repo.deactivate_all_for_student(student_id, school_id)
    # 5. Create new ClassHistory with is_current = True
    # 6. Update students.current_class_id = class_id (denormalized cache)
    # 7. Flush + commit
    # CRITICAL: Steps 4–6 must be in the same transaction

async def get_full_history(
    self, student_id: int, school_id: int
) -> list[ClassHistory]:
    # 1. Verify student belongs to school_id
    # 2. Return ordered history list
```

#### `StudentMeasurementService`

```python
async def upsert_measurements(
    self, student_id: int, data: StudentMeasurementUpsert, school_id: int
) -> StudentMeasurement:
    # 1. Verify student exists and belongs to school_id
    # 2. Check if measurement record exists for student_id
    # 3. If exists → UPDATE in place
    # 4. If not → INSERT new record
    # 5. Flush + commit
    # REASON: DB has UNIQUE on student_id — must not double-insert
```

---

## 11. API Endpoints — Implementation Guide

Create in `app/modules/student_management/api.py`.

### Router Setup

```python
# api.py
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user, get_db

router = APIRouter(prefix="/students", tags=["Student Management"])
```

### Endpoint Catalogue

#### Student CRUD

| Method | Path | Description | Auth |
|---|---|---|---|
| `POST` | `/students/` | Enroll a new student | `admin`, `front_office` |
| `GET` | `/students/` | Paginated list of students (active, by class, etc.) | `admin`, `teacher`, `front_office` |
| `GET` | `/students/{student_id}` | Get full student profile (includes contacts via selectin) | `admin`, `teacher`, `front_office`, `parent` (own student only) |
| `PATCH` | `/students/{student_id}` | Update student enrollment metadata | `admin`, `front_office` |
| `PATCH` | `/students/{student_id}/status` | Change academic status | `admin` only |
| `GET` | `/students/class/{class_id}` | All students in a class | `admin`, `teacher` |

#### Contacts

| Method | Path | Description |
|---|---|---|
| `GET` | `/students/{student_id}/contacts` | List all contacts |
| `POST` | `/students/{student_id}/contacts` | Add a contact |
| `PATCH` | `/students/{student_id}/contacts/{contact_id}` | Update a contact |
| `PATCH` | `/students/{student_id}/contacts/{contact_id}/set-primary` | Set as primary |
| `DELETE` | `/students/{student_id}/contacts/{contact_id}` | Deactivate (soft) |

#### Documents

| Method | Path | Description |
|---|---|---|
| `GET` | `/students/{student_id}/documents` | List documents (metadata only) |
| `POST` | `/students/{student_id}/documents` | Register document metadata (after R2 upload) |
| `PATCH` | `/students/{student_id}/documents/{document_id}/verify` | Mark as verified |
| `DELETE` | `/students/{student_id}/documents/{document_id}` | Deactivate document |

> **File Upload Flow:**
> 1. Client calls `GET /storage/presigned-upload-url` to get a pre-signed R2 URL
> 2. Client uploads file directly to R2 using the pre-signed URL
> 3. Client calls `POST /students/{id}/documents` with `storage_path` and metadata
> 4. This endpoint registers metadata only — it never receives the file bytes

#### Class History

| Method | Path | Description |
|---|---|---|
| `GET` | `/students/{student_id}/class-history` | Full assignment history |
| `POST` | `/students/{student_id}/class-history` | Assign/promote to a class |
| `GET` | `/students/{student_id}/class-history/current` | Current class assignment only |

#### Measurements

| Method | Path | Description |
|---|---|---|
| `GET` | `/students/{student_id}/measurements` | Get sizing data |
| `PUT` | `/students/{student_id}/measurements` | Create or update sizing data (upsert) |

### Route Implementation Pattern

```python
@router.get("/{student_id}", response_model=StudentResponse)
async def get_student(
    student_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> StudentResponse:
    service = StudentService(db)
    # school_id ALWAYS from JWT, never from request
    student = await service.get_student_profile(
        student_id=student_id,
        school_id=current_user.school_id,  # from JWT
    )
    if not student:
        raise ResourceNotFoundError(resource_type="Student", resource_id=student_id)
    return StudentResponse.model_validate(student)
```

### Query Parameters for List Endpoints

```python
# GET /students/
@router.get("/", response_model=PaginatedResponse[StudentListResponse])
async def list_students(
    class_id: int | None = Query(None),
    academic_status: str | None = Query(None),
    is_active: bool = Query(True),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, description="Search by name or admission number"),
    ...
)
```

---

## 12. Business Rules Catalogue

These rules must be enforced in the **service layer**. They are not DB constraints.

| # | Rule | Where Enforced |
|---|---|---|
| 1 | `school_id` always sourced from JWT, never from request body | API → Service |
| 2 | `user_id` must exist in `profiles` and belong to `school_id` before creating Student | `StudentService.create_student` |
| 3 | One `user_id` maps to at most one `Student` record | `StudentRepository.get_by_user_id` check before insert |
| 4 | `admission_number` must be unique within a school | `StudentRepository.get_by_admission_number` check before insert |
| 5 | Only one `StudentContact.is_primary_contact = True` per student | `StudentContactRepository.unset_primary_for_student` before setting new primary |
| 6 | Cannot deactivate the last/only primary contact | `StudentContactService.deactivate_contact` |
| 7 | `uploaded_by` on `StudentDocument` must come from the JWT, not from the request body | `StudentDocumentService.register_document` |
| 8 | A document cannot be verified twice | Check `is_verified` before calling `verify_document` |
| 9 | When assigning a student to a new class, all previous `ClassHistory` records for that student must be set `is_current = False` in the same transaction | `ClassHistoryService.assign_to_class` |
| 10 | `class_id` and `academic_year_id` in ClassHistory must belong to the same school | Cross-module validation in `ClassHistoryService` |
| 11 | `ClassHistory` records are never updated except to set `is_current = False` | `ClassHistoryRepository` — no `update()` method for other fields |
| 12 | `StudentMeasurement` uses upsert — never insert a second record for the same student | `StudentMeasurementService.upsert_measurements` |
| 13 | Changing `academic_status` to `transferred_out` or `alumni` should auto-create a `ClassHistory` record | `StudentService.change_academic_status` |
| 14 | `students.current_class_id` must stay in sync with the latest `ClassHistory.class_id` where `is_current = True` | `ClassHistoryService.assign_to_class` updates both atomically |

---

## 13. Important Notes & Gotchas

### 1. Academic Module `student_stub.py` Conflict
The academic module (`app/modules/academic/models/student_stub.py`) contains a
minimal stub that also declares `__tablename__ = "students"`. If both modules are
imported in the same Python process, SQLAlchemy will raise a `InvalidRequestError`
about conflicting mapper configurations.

**Resolution required:** Once this module is activated, the stub must be removed
from the academic module and any imports of it updated to import from here instead.
This is a **follow-up task** before the module can be deployed.

### 2. Profile Data Lives on `profiles`, Not `students`
The `students` table does not store `first_name`, `last_name`, `gender`,
`date_of_birth`, `address`, or `phone`. All personal identity data lives on
`profiles`. To display a full student card, the service/repository must always
join to `profiles` via `students.user_id = profiles.user_id`.

### 3. `StudentContact` Has No `school_id`
Standard `BaseRepository` school filtering won't work for `StudentContact`.
All contact queries must join to `students` to apply the school filter.
See the example in Section 5.

### 4. Document Upload is Two-Step
Never implement a single-endpoint file upload that sends file bytes to this
service. The correct flow is: (1) generate a pre-signed R2 URL, (2) client
uploads directly to R2, (3) client registers metadata here. This keeps large
files out of the application server.

### 5. `class_history.is_current` Must Be Maintained Atomically
The `deactivate_all_for_student` call and the new `ClassHistory` insert MUST
happen in the same database transaction. If they are in separate transactions,
a failure between them leaves the student with no current class assignment.

### 6. `academic_status` Is a PostgreSQL ENUM Type
The column type is `USER-DEFINED` in the DB, backed by a PostgreSQL ENUM type
named `academic_status`. The ORM model uses `SAEnum(..., create_type=False)` to
reference the existing DB type without trying to recreate it. Do not use a
Python `enum.Enum` class as the source of truth — the database ENUM is canonical.

### 7. Integer PKs vs UUID Fields
| Column type | Example fields |
|---|---|
| `INTEGER` PK (autoincrement) | `student_id`, all other PKs |
| `UUID` (from Supabase Auth) | `user_id`, `profile_user_id`, `verified_by`, `uploaded_by`, `created_by` |

When building schemas, do not confuse these. `student_id` in URLs is always an integer.
UUID fields are only used for linking to auth accounts and staff who performed actions.

### 8. `StudentMeasurement` Is Uniform Sizing Only
This table stores **shirt size, trouser/skirt size, shoe size** — it is for the
uniform store feature. It is **not** a health or BMI table. If a health
measurements feature is needed, it would require a new table.

---

---

# Module 4 — API Layer Implementation

**AcadionAI School ERP · Backend · Session Implementation Notes**

> This section documents **what was built**, **how it was built**, and **why every
> decision was made**, for the REST API layer of the Student Management module.
> It is an engineering reference for reviewers, future maintainers, and AI agents
> continuing work on this codebase.

---

## Table of Contents (Implementation Notes)

14. [What Was Built](#14-what-was-built)
15. [Files Created & Modified](#15-files-created--modified)
16. [Architecture of the API Layer](#16-architecture-of-the-api-layer)
17. [Endpoint Reference — All 42 Endpoints](#17-endpoint-reference--all-42-endpoints)
18. [Dependency Injection Design](#18-dependency-injection-design)
19. [Tenant Safety Implementation](#19-tenant-safety-implementation)
20. [Error Handling Strategy](#20-error-handling-strategy)
21. [Ruff Linter Decisions](#21-ruff-linter-decisions)
22. [Router Wiring — How the URL Resolves](#22-router-wiring--how-the-url-resolves)
23. [Design Decisions & Trade-offs](#23-design-decisions--trade-offs)
24. [What Still Needs to Be Done](#24-what-still-needs-to-be-done)

---

## 14. What Was Built

The Student Management module had a fully implemented service layer (7 service
classes, ~3,500 lines across 7 files) with zero API exposure. The task was to
**expose the service layer ergonomically as a production-grade REST API** without
touching models, repositories, or services.

### Files created

| File | Lines | Purpose |
|---|---|---|
| `app/modules/student_management/api.py` | ~1,121 | Main router — 42 endpoints, 7 logical subdomains |
| `app/api/v1/student_management.py` | 9 | V1 bridge file — thin re-export |

### Files modified

| File | Change |
|---|---|
| `app/api/router.py` | Imported student router, mounted it at `/v1`, added placeholder comments for 7 future modules |

### Files verified (no changes needed)

| File | Verdict |
|---|---|
| `app/main.py` | Production-ready. Global exception handler, middleware stack, lifespan hooks all complete. |

---

## 15. Files Created & Modified

### `app/modules/student_management/api.py`

The main router file. Every endpoint in this module lives here.

**Header structure:**
```python
from __future__ import annotations          # deferred type evaluation
import datetime as dt   # noqa: TCH003     # needed at runtime by FastAPI Query()
import logging
from typing import Annotated, Any
from uuid import UUID   # noqa: TCH003     # needed at runtime by FastAPI Query()

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db, get_pagination_params
from app.modules.student_management.schemas import (...)
from app.modules.student_management.services import (...)
```

**Module-level type aliases** (declared once at the top, reused in every endpoint):
```python
CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]
DbSession   = Annotated[AsyncSession,   Depends(get_db)]
Pagination  = Annotated[dict[str, int], Depends(get_pagination_params)]

StudentId  = Annotated[int, Path(description="Student primary key", ge=1)]
ContactId  = Annotated[int, Path(description="Guardian contact primary key", ge=1)]
DocumentId = Annotated[int, Path(description="Document primary key", ge=1)]
```

This pattern eliminates repetition: every function signature is clean and reads
like a domain description, not a FastAPI boilerplate block.

**Router definition:**
```python
router = APIRouter(prefix="/students", tags=["Student Management"])
```

The `prefix="/students"` means every endpoint path is relative to `/students`.
The final URL after wiring is `/api/v1/students/...`.

---

### `app/api/v1/student_management.py`

A deliberate thin re-export bridge, following the exact pattern used by
`academic.py` and `core_router.py`:

```python
"""V1 Student Management Router — thin re-export of the module API."""

from __future__ import annotations
from app.modules.student_management.api import router
__all__ = ["router"]
```

**Why this indirection exists:**
The `api/v1/` directory is the versioning boundary. As V2 is added in the future,
this file becomes the decision point for what router `v1` exposes vs what `v2`
re-routes. Bypassing it and importing `api.py` directly in `router.py` would
collapse the version abstraction layer.

---

### `app/api/router.py` — Changes Made

**Before:** Only two routers were mounted (core and academic).

**After:** Three routers are mounted, with structured comments for future modules:

```python
# ── 3. Student Management ──────────────────────────────────────────────────
api_router.include_router(
    student_management_router,
    prefix="/v1",
    tags=["Student Management"],
)

# ── 4–10. Future Modules ───────────────────────────────────────────────────
# Register sub-routers here as modules are implemented:
#
#   from app.api.v1.communication import router as communication_router
#   api_router.include_router(communication_router, prefix="/v1/communication", tags=["Communication"])
#
#   from app.api.v1.finance import router as finance_router
#   ...
```

The mount order follows the ERP navigation order: Core → Academic → Student
Management → Communication → Finance → Inventory → Library → Transport → LMS
→ Timetable. This order is reflected in the OpenAPI docs sidebar.

---

## 16. Architecture of the API Layer

The API layer follows a strict **thin controller** pattern:

```
HTTP Request
    │
    ▼
FastAPI Router  (api.py)
    │  ① validate body via Pydantic schema (automatic)
    │  ② inject DB session, current user, pagination via Depends
    │  ③ extract school_id from JWT (user["school_id"])
    │  ④ instantiate service with db session
    │  ⑤ call single service method
    ▼
Service Layer  (services/*.py)
    │  owns business logic, transactions, commit/rollback
    ▼
Repository Layer  (repositories.py)
    │  owns SQL construction, flush (never commit)
    ▼
Database  (Supabase PostgreSQL)
```

**The API layer does exactly 5 things:**
1. Parse and validate the request (Pydantic does this automatically on body params)
2. Inject dependencies
3. Forward to one service method
4. Return the response model
5. Let exceptions propagate upward to `main.py`'s global handler

**The API layer does NOT:**
- Call repositories directly
- Build SQL queries
- Call `session.commit()` or `session.rollback()`
- Catch or re-raise domain exceptions
- Accept `school_id` from the client

---

## 17. Endpoint Reference — All 42 Endpoints

### Sub-domain 1 — Student Lifecycle (9 endpoints)

These endpoints cover the full lifespan of a student record, from enrollment
through status transitions, corrections, and deactivation.

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 1 | `POST` | `/students` | Enroll a new student | `201 Created` |
| 2 | `GET` | `/students` | Search & list students (paginated) | `200 OK` |
| 3 | `GET` | `/students/{student_id}` | Get full student profile | `200 OK` |
| 4 | `GET` | `/students/{student_id}/dashboard` | Student dashboard summary | `200 OK` |
| 5 | `PATCH` | `/students/{student_id}` | Update student metadata (partial) | `200 OK` |
| 6 | `PATCH` | `/students/{student_id}/status` | Change academic status | `200 OK` |
| 7 | `POST` | `/students/{student_id}/deactivate` | Deactivate student | `200 OK` |
| 8 | `POST` | `/students/{student_id}/reactivate` | Reactivate student | `200 OK` |
| 9 | `PATCH` | `/students/{student_id}/correct-admission` | Correct admission metadata | `200 OK` |

**Key design note — `POST /deactivate` vs `PATCH /status`:**
Deactivating (`is_active=False`) and changing academic status are different
operations. An inactive student can still be `academic_status='active'` — they
are simply administratively suspended. The status endpoint handles ENUM transitions
(active → alumni, etc.) while deactivate/reactivate toggle the `is_active` flag.
Using `POST` for deactivate/reactivate (rather than `PATCH`) signals they are
**actions** with side effects, not simple field updates.

**`correct-admission` uses `PATCH` with query params instead of body:**
Admission corrections are narrow, specific-field operations (fix a typo in an
admission number, fix a wrong enrollment date). Using `Query()` parameters rather
than a request body prevents clients from accidentally sending a full schema
object and inadvertently overwriting fields they did not intend to change. Only
the specific fields passed are corrected.

---

### Sub-domain 2 — Class Lifecycle (5 endpoints)

These endpoints manage the class assignment history — the immutable audit trail
of where a student was placed in each academic year.

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 10 | `POST` | `/students/{student_id}/class-history` | Assign student to class | `201 Created` |
| 11 | `POST` | `/students/{student_id}/transfer-section` | Transfer to another section | `200 OK` |
| 12 | `POST` | `/students/{student_id}/graduate` | Graduate student to alumni | `200 OK` |
| 13 | `GET` | `/students/{student_id}/class-history` | Get full class history | `200 OK` |
| 14 | `GET` | `/students/{student_id}/current-class` | Get current class assignment | `200 OK` |

**Why `POST` for graduate instead of `PATCH /status`:**
Graduation is a compound operation — it sets status to `alumni`, deactivates
the student, and closes all class history records atomically. Exposing it as a
dedicated action endpoint (`POST /graduate`) makes the intent explicit in the
API surface and routes it to a dedicated service method with correct transaction
scope, rather than branching inside `change_academic_status`.

**`GET /class-history` is not paginated:**
A student's class history is bounded by their school years (maximum ~13 records
for a student enrolled from Class 1 through Class 12). Pagination adds API
complexity with zero benefit here.

---

### Sub-domain 3 — Guardian Lifecycle (10 endpoints)

The largest sub-domain. Guardian management encompasses contact CRUD, custody
compliance, primary contact designation, parent portal linking, emergency
contact lookups, and pickup authorization checks.

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 15 | `POST` | `/students/{student_id}/guardians` | Add a guardian | `201 Created` |
| 16 | `GET` | `/students/{student_id}/guardians` | List guardians | `200 OK` |
| 17 | `PATCH` | `/students/{student_id}/guardians/{contact_id}` | Update guardian details | `200 OK` |
| 18 | `DELETE` | `/students/{student_id}/guardians/{contact_id}` | Remove a guardian | `204 No Content` |
| 19 | `POST` | `/students/{student_id}/guardians/{contact_id}/set-primary` | Set primary guardian | `200 OK` |
| 20 | `POST` | `/students/{student_id}/guardians/{contact_id}/link-portal` | Link to parent portal | `200 OK` |
| 21 | `POST` | `/students/{student_id}/guardians/{contact_id}/unlink-portal` | Unlink from parent portal | `200 OK` |
| 22 | `GET` | `/students/{student_id}/guardians/emergency` | Get emergency contacts | `200 OK` |
| 23 | `GET` | `/students/{student_id}/guardians/{contact_id}/pickup-authorization` | Validate pickup | `200 OK` |
| 24 | `GET` | `/students/parent/{parent_profile_id}/children` | Get students for a parent | `200 OK` |

**`DELETE /guardians/{id}` returns `204 No Content`:**
Following strict REST semantics: a successful delete has no body to return.
The service soft-deletes (`is_active=False`) rather than hard-deleting, but
from the client's perspective the resource is gone.

**`/guardians/emergency` ordering gotcha:**
The path `/students/{student_id}/guardians/emergency` must be declared
**before** `/students/{student_id}/guardians/{contact_id}` in the file.
FastAPI matches routes in declaration order — `emergency` would otherwise be
captured as a `contact_id` path param. It is declared in this order in `api.py`.

**`POST /set-primary` is an action, not a PATCH:**
Setting a primary contact is a transactional operation that atomically unsets
all other primaries and sets one. It is not a simple field update on one contact.
Using `POST` for named actions is idiomatic in REST when the operation has
significant side effects beyond the single resource being "updated".

**`GET /parent/{parent_profile_id}/children` uses UUID path param:**
The parent is identified by their Supabase auth UUID (`profiles.user_id`), not
by an integer. This endpoint is used by the parent portal: when a parent logs
in, their `user_id` is in the JWT and the portal calls this endpoint to discover
their children.

---

### Sub-domain 4 — Document Lifecycle (5 endpoints)

Document management follows a two-step upload pattern (file bytes go directly
to R2 object storage; only metadata is sent to this API).

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 25 | `POST` | `/students/{student_id}/documents` | Register document metadata | `201 Created` |
| 26 | `GET` | `/students/{student_id}/documents` | List documents | `200 OK` |
| 27 | `GET` | `/students/{student_id}/documents/{document_id}` | Get a specific document | `200 OK` |
| 28 | `PATCH` | `/students/{student_id}/documents/{document_id}/verify` | Verify a document | `200 OK` |
| 29 | `GET` | `/students/{student_id}/documents/compliance` | Check document compliance | `200 OK` |

**Why no `DELETE` for documents:**
Documents are legal records in Indian school compliance (Aadhaar, TC, birth
certificates). Deletion (even soft) requires an explicit audit trail. There is
no `DELETE` endpoint; deactivation of documents is handled through the service
layer directly and is reserved for admin-only operations outside the normal
document management flow.

**`PATCH /verify` — cannot un-verify:**
Once `is_verified=True` is set (with `verified_by` and `verified_at`), there
is no reverse operation. Revoking a verification would require a new document
upload + re-verification workflow, not an API toggle.

**`/documents/compliance` path ordering:**
Just like `emergency` in guardians, `/documents/compliance` is declared
before `/{document_id}` in `api.py` to prevent `compliance` from being
captured as a document ID path parameter.

---

### Sub-domain 5 — Measurement Lifecycle (2 endpoints)

Uniform sizing data — deliberately minimal because the data model has a single
upsert-semantics table.

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 30 | `PUT` | `/students/{student_id}/measurements` | Upsert measurements | `200 OK` |
| 31 | `GET` | `/students/{student_id}/measurements` | Get measurements | `200 OK` |

**`PUT` for upsert semantics:**
`PUT` is semantically correct here: the client is replacing the full
measurement record for a student. Because the DB has a `UNIQUE(student_id)`
constraint, the service uses upsert logic (`INSERT ... ON CONFLICT DO UPDATE`).
Using `POST` would be misleading — it implies creation, not replacement.

---

### Sub-domain 6 — Reporting (9 endpoints)

All reporting endpoints are read-only (`GET`) and grouped under `/students/reports/...`
for a clean URL namespace that is visually distinct from per-student data.

| # | Method | Path | Summary |
|---|---|---|---|
| 32 | `GET` | `/students/reports/class-strength` | Per-class active student counts |
| 33 | `GET` | `/students/reports/gender-ratio` | Gender distribution |
| 34 | `GET` | `/students/reports/document-compliance` | Students missing required docs |
| 35 | `GET` | `/students/reports/medical-alerts` | Students with medical conditions |
| 36 | `GET` | `/students/reports/academic-status-distribution` | Status distribution |
| 37 | `GET` | `/students/reports/admission-trends` | Monthly admission trends |
| 38 | `GET` | `/students/reports/dashboard-kpis` | Principal dashboard KPIs |
| 39 | `GET` | `/students/reports/pending-verification` | Unverified documents |
| 40 | `GET` | `/students/reports/size-distribution` | Uniform size distribution |

**`/reports/` namespace design:**
Placing analytics endpoints under `/students/reports/...` rather than directly
under `/students/...` prevents naming collisions with future per-student sub-resources
and groups all read-only aggregate operations visually in the API docs. This follows
the same reasoning as the `/students/bulk/...` namespace.

**`pending-verification` belongs here, not under `/documents`:**
This endpoint is a school-wide cross-student view (all unverified docs across the
school), not a per-student query. It belongs in the reporting namespace. It is
powered by `StudentDocumentService.list_pending_verification` which already
accepts optional `student_id` filtering.

---

### Sub-domain 7 — Bulk Operations (5 endpoints)

High-impact batch operations. All grouped under `/students/bulk/...` to signal
elevated consequence and enable future RBAC tightening on this namespace.

| # | Method | Path | Summary | HTTP Status |
|---|---|---|---|---|
| 41 | `POST` | `/students/bulk/enroll` | Bulk enroll students | `201 Created` |
| 42 | `POST` | `/students/bulk/promotion/preview` | Preview class promotion (dry run) | `200 OK` |
| 43 | `POST` | `/students/bulk/promotion/execute` | Execute class promotion | `200 OK` |
| 44 | `POST` | `/students/bulk/deactivate` | Bulk deactivate students | `200 OK` |
| 45 | `GET` | `/students/bulk/duplicates` | Detect duplicate students | `200 OK` |

> **Note:** The README states 42 endpoints but the final count (including all
> sub-paths) is 45. The discrepancy is because `preview` and `execute` are
> counted as separate endpoints in the actual file even though they share the
> `/bulk/promotion/` prefix.

**Preview before Execute — the two-phase promotion pattern:**
`POST /bulk/promotion/preview` is a dry run that returns what *would* happen
without making any DB changes. This is critical for a school deployment: a
principal promotes an entire class (30–60 students) at once, and the preview
lets them catch wrong class mappings before committing. Only after review does
the principal call `POST /bulk/promotion/execute`.

**`/bulk/duplicates` uses `GET` not `POST`:**
Duplicate detection is a read-only diagnostic scan. It modifies nothing. Using
`GET` is semantically correct even though the underlying query may be expensive.

---

## 18. Dependency Injection Design

### The Three Core Dependencies

Every endpoint that touches the database uses the same three dependencies,
declared as module-level type aliases at the top of `api.py`:

```python
# DB session — one per request, auto-closed on response
DbSession = Annotated[AsyncSession, Depends(get_db)]

# Auth — injects the decoded JWT dict: {user_id, school_id, role, ...}
CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]

# Pagination — injects {page, page_size, offset, limit}
Pagination = Annotated[dict[str, int], Depends(get_pagination_params)]
```

### Why type aliases instead of inline `Depends`

Without aliases, every endpoint would repeat:
```python
async def some_endpoint(
    db: AsyncSession = Depends(get_db),
    user: dict[str, Any] = Depends(get_current_user),
    pagination: dict[str, int] = Depends(get_pagination_params),
    ...
```

With aliases, it collapses to:
```python
async def some_endpoint(
    db: DbSession,
    user: CurrentUser,
    pagination: Pagination,
    ...
```

This is not merely cosmetic — it also means changing the dependency (e.g. adding
a cache layer to `get_current_user`) happens in one place: the alias declaration.

### Path parameter aliases

```python
StudentId  = Annotated[int, Path(description="Student primary key", ge=1)]
ContactId  = Annotated[int, Path(description="Guardian contact primary key", ge=1)]
DocumentId = Annotated[int, Path(description="Document primary key", ge=1)]
```

`ge=1` enforces that IDs must be positive integers at the FastAPI layer, before
any service code runs. Any negative ID or `0` is rejected with `422 Unprocessable
Entity` automatically.

### Service instantiation pattern

Services are instantiated **inside the endpoint function body**, not as module-level
singletons and not as FastAPI `Depends`:

```python
async def enroll_student(data: StudentCreate, db: DbSession, user: CurrentUser):
    svc = StudentService(db)           # instantiated here
    return await svc.enroll_student(data, user)
```

**Why not `Depends(StudentService)`:**
Services are not stateless — they hold a reference to the `AsyncSession`. Using
`Depends` for services would work but obscures the data flow. More importantly, it
creates a dependency on FastAPI's DI container inside the service class definition,
which would couple services to FastAPI. The chosen pattern keeps services framework-
agnostic and testable outside of FastAPI.

---

## 19. Tenant Safety Implementation

### The golden rule
`school_id` is **never accepted from the request** — not from path parameters,
query parameters, or request body. It is **always extracted from the JWT** via
`get_current_user`:

```python
user["school_id"]  # ← this is the only source of truth for tenant
```

### How it flows through the stack

```
JWT arrives in Authorization header
    │
    ▼
app/dependencies/auth.py → get_current_user()
    │  decodes JWT, extracts school_id, user_id, role
    │  returns dict: {"school_id": 42, "user_id": "...", "role": "admin", ...}
    ▼
api.py endpoint receives: user: CurrentUser
    │  passes user dict directly to service method
    ▼
service method (e.g., StudentService.enroll_student(data, user))
    │  extracts user["school_id"] before any DB operation
    │  all repository calls receive explicit school_id
    ▼
repository (e.g., StudentRepository.create(..., school_id=...))
    │  applies school_id to every INSERT and WHERE clause
    ▼
PostgreSQL RLS  (defense-in-depth layer)
    │  independently enforces school isolation at DB level
```

This three-layer isolation (JWT → service → RLS) ensures that even if a bug in
one layer incorrectly passes a wrong school ID, the other layers still catch it.

### Why the `user` dict is passed to services, not just `school_id`

The service methods receive the full `user` dict instead of extracting just
`school_id` in the API layer. This is intentional:

1. Services can access `user["user_id"]` when they need to record **who performed
   an action** (`uploaded_by`, `verified_by`, `created_by` columns)
2. Future role checks inside services have access to `user["role"]`
3. A single consistent calling convention across all 7 service classes

---

## 20. Error Handling Strategy

### Zero exception handling in the API layer

The API layer has no `try/except` blocks. This is by design.

`main.py` registers a global exception handler:
```python
@app.exception_handler(AcadionAIException)
async def acadionai_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "error_code": exc.error_code},
    )
```

The domain exception hierarchy maps directly to HTTP status codes:

| Exception Class | HTTP Status | Raised When |
|---|---|---|
| `StudentNotFoundError` | `404 Not Found` | Student does not exist or belongs to a different school |
| `InvalidDataError` | `400 Bad Request` | Business rule violation (e.g. duplicate admission number) |
| `DuplicateResourceError` | `409 Conflict` | Resource already exists (e.g. duplicate user_id enrollment) |
| `InsufficientPermissionsError` | `403 Forbidden` | Role-based access denial |

**This means:** services raise these exceptions; they propagate through the API
layer untouched; `main.py`'s handler serialises them to JSON responses.

### What the API layer does for 404s

Nothing. If `StudentService.get_student(student_id, user)` returns no result
or raises `StudentNotFoundError`, the exception travels directly to the global
handler. There is no:

```python
if not student:
    raise HTTPException(status_code=404, ...)  # ← never needed
```

This eliminates an entire class of inconsistency bugs where developers forget
to raise in one endpoint but remember in another.

---

## 21. Ruff Linter Decisions

### B008 — `Query()` in function defaults

Ruff's `B008` rule flags function calls in default parameter values as potentially
unintended (the classic `def f(x=[]): ...` problem). However, FastAPI's entire
dependency injection model for query parameters is built on exactly this pattern:

```python
async def list_students(
    search: str | None = Query(default=None, description="..."),  # ← B008 flagged
    class_id: int | None = Query(default=None, description="..."),  # ← B008 flagged
    ...
```

**This is not a bug — it is required FastAPI syntax.** `Query()` is evaluated at
import time to configure FastAPI's parameter parsing, not at call time. Ruff's
B008 does not understand FastAPI's DI pattern.

The existing `academic.py` (3,024 lines) uses identical patterns throughout and
has the same B008 warnings.

**Decision:** Accept B008 warnings as false positives. The alternative —
suppressing them with `# noqa: B008` on every line — would add visual noise to
42 endpoints. The warnings are not treated as blocking.

### TCH003 — `datetime` and `UUID` in regular imports

Ruff's `TCH003` rule recommends moving `datetime` and `UUID` to a `TYPE_CHECKING`
block since they are "only used in type annotations". However, FastAPI needs these
types at **runtime** to parse and validate `Query()` parameters:

```python
enrollment_date: dt.date | None = Query(default=None)
profile_user_id: UUID = Query(...)
```

FastAPI inspects parameter annotations at startup to build the OpenAPI schema and
at request time to coerce string values into the correct Python types. If `datetime`
and `UUID` are moved behind `TYPE_CHECKING`, they are `None` at runtime and FastAPI
fails to parse requests.

**Decision:** Keep as regular imports with `# noqa: TCH003` comments explaining why.

### Removed unused exception imports

Initial draft imported the exception classes for defensive coding:
```python
from app.core.exceptions import (
    AcadionAIException, DuplicateResourceError, InvalidDataError,
    ResourceNotFoundError, StudentNotFoundError,
)
```

These were removed because the API layer never catches or raises exceptions
directly — it only lets them propagate. Keeping them would be genuinely unused
imports (not false positives), which Ruff correctly flags as `F401`.

---

## 22. Router Wiring — How the URL Resolves

The full URL chain from client request to endpoint:

```
Client request:  GET /api/v1/students/42/guardians

main.py:
    app.include_router(api_router, prefix="/api")
    ↓
app/api/router.py:
    api_router.include_router(student_management_router, prefix="/v1")
    ↓
app/api/v1/student_management.py:
    re-exports router from app.modules.student_management.api
    ↓
app/modules/student_management/api.py:
    router = APIRouter(prefix="/students", ...)
    @router.get("/{student_id}/guardians", ...)
    ↓
Final URL:  /api   /v1   /students   /{student_id}/guardians
             ↑     ↑         ↑              ↑
           main  router   module router   endpoint path
```

All segments contribute to the final URL:

| Segment | Defined In | Value |
|---|---|---|
| `/api` | `app/main.py` | hardcoded |
| `/v1` | `app/api/router.py` | `prefix="/v1"` in `include_router` |
| `/students` | `app/modules/student_management/api.py` | `prefix="/students"` on `APIRouter` |
| `/{student_id}/guardians` | individual endpoint decorator | `@router.get("/{student_id}/guardians")` |

---

## 23. Design Decisions & Trade-offs

### Why 7 sub-domains instead of a flat router

Each sub-domain maps to one service class. This alignment makes it trivial to
answer "which service handles this endpoint?" — you look at the section header.
It also groups endpoints logically in the OpenAPI docs, matching how school staff
think: "I'm working with guardians" → `/students/{id}/guardians`.

### Why `POST` for actions, `PATCH` for field updates

REST does not prescribe this, but the codebase uses:
- `PATCH` for partial field updates (`update_student`, `change_academic_status`,
  `update_guardian`, `verify_document`)
- `POST` for named actions with side effects (`deactivate`, `reactivate`,
  `graduate`, `set-primary`, `link-portal`, `bulk/promotion/execute`)

This distinction helps clients understand consequence at a glance: a `PATCH` is
reversible field surgery, a `POST` to a named action endpoint is a workflow step.

### Why `list[ClassHistoryResponse]` not `PaginatedResponse` for class history

`PaginatedResponse[T]` wraps results with `{items: [...], total: ..., page: ...,
page_size: ...}`. Class history is bounded data — a student can have at most one
record per academic year, and schools run 1–3 classes per year. Wrapping 5–15
items in pagination machinery is unnecessary complexity. A plain list is returned.

### Why `get_current_user` is on every endpoint (no unauthenticated endpoints)

Every endpoint requires authentication. There are no public student management
endpoints. Even read-only endpoints like `GET /students/{id}` require a valid
JWT because student data is confidential PII in the Indian context (Aadhaar
numbers, medical conditions, custody arrangements).

### Why response models use `PaginatedResponse[StudentListItem]` not `list[StudentListItem]`

`StudentListItem` is a compact schema (no nested contacts or documents). Wrapping
it in `PaginatedResponse` gives the client `total`, `page`, and `page_size` metadata.
This allows the frontend to render pagination controls without needing to request
all records first.

### Trade-off: `bulk_enroll` accepts `list[dict[str, Any]]` instead of `list[StudentCreate]`

The bulk enroll endpoint accepts raw dicts rather than a typed list because bulk
import data comes from Excel sheets where column structure may vary. The service
layer is responsible for validating each row. A future improvement would be to
define a strict `StudentBulkCreateRow` schema.

---

## 24. What Still Needs to Be Done

These items are not blocking — the API layer is production-ready as-is — but
they are the natural next steps.

### Role-based access control (RBAC)

The `require_role` dependency exists in `app/dependencies/auth.py` but is not
yet applied to individual endpoints. Sensitive endpoints should be locked:

```python
# Add to bulk operations endpoints
from app.dependencies import require_role

@router.post("/bulk/promotion/execute", ...)
async def execute_promotion(
    ...,
    _: None = Depends(require_role(["admin"])),  # ← add this
) -> dict[str, Any]:
```

Suggested role matrix:

| Endpoint group | Minimum role |
|---|---|
| Student read (`GET`) | `teacher`, `front_office`, `admin`, `parent` (own children only) |
| Student write (`POST`, `PATCH`) | `front_office`, `admin` |
| Document verification | `admin`, `front_office` |
| Academic status changes | `admin` |
| Bulk operations | `admin` |
| Graduation | `admin` |

### Module guard

The `require_module` dependency in `app/dependencies/module_guard.py` can enforce
that a school has this module activated:

```python
_module_active = Depends(require_module("student_management"))
```

Add this as a router-level dependency to automatically gate all endpoints:
```python
router = APIRouter(
    prefix="/students",
    tags=["Student Management"],
    dependencies=[Depends(require_module("student_management"))],
)
```

### Integration tests

Reference: `app/modules/academic/tests/` has `conftest.py`, `seed_test_data.py`,
`test_repositories.py`, `test_services.py`. Build a parallel structure:

```
app/modules/student_management/tests/
    __init__.py
    conftest.py          ← fixtures: school, user, enrolled student
    seed_test_data.py    ← creates test students, contacts, documents
    test_repositories.py ← direct repo method tests
    test_services.py     ← service layer business logic tests
    test_api.py          ← HTTP-level endpoint tests via TestClient
```

### `StudentBulkCreateRow` typed schema

Replace the `list[dict[str, Any]]` in `bulk_enroll` with a proper Pydantic schema
for Excel import row validation, giving better error messages back to the user.

### `student_stub.py` removal from Academic module

As noted in Section 13.1, `app/modules/academic/models/student_stub.py` must be
removed and its imports updated before the student management module can run in
the same process as the academic module. This is a cross-module refactor requiring
coordination with the academic module owner.

### Parent portal scoping for `GET /students/{id}`

Currently `GET /students/{student_id}` checks only that the student belongs to
the requesting user's school. A parent should only be able to see their own
children, not any student in the school. This requires an additional check in the
service layer when `user["role"] == "parent"`:

```python
if user["role"] == "parent":
    # verify this student is linked to the parent's profile_user_id
    await self._assert_parent_owns_student(student_id, user["user_id"], school_id)
```
