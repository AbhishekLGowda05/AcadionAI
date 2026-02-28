# HR / Staff Management Module — Models Layer

> **Module 9 · AcadionAI School ERP**
> Status: **Models complete** · Repositories, services, schemas, and API endpoints are pending.

---

## Table of Contents

1. [Overview](#overview)
2. [File Structure](#file-structure)
3. [Architecture & Conventions](#architecture--conventions)
4. [Model Inventory (17 Tables)](#model-inventory-17-tables)
   - [teacher.py — Staff Identity](#1-teacherpy--staff-identity)
   - [attendance.py — Shifts & Daily Attendance](#2-attendancepy--shifts--daily-attendance)
   - [biometric.py — Device Registry & Punch Logs](#3-biometricpy--device-registry--punch-logs)
   - [leaves.py — Leave Management](#4-leavespy--leave-management)
   - [development.py — Professional Growth & Feedback](#5-developmentpy--professional-growth--feedback)
   - [collaboration.py — Social Wall, Tasks & Inventory](#6-collaborationpy--social-wall-tasks--inventory)
5. [Relationship Map](#relationship-map)
6. [Cross-Module Foreign Keys](#cross-module-foreign-keys)
7. [Performance Indexes](#performance-indexes)
8. [PostgreSQL-Specific Column Types](#postgresql-specific-column-types)
9. [Mixins Applied](#mixins-applied)
10. [Import Guide](#import-guide)
11. [Design Decisions & Rationale](#design-decisions--rationale)
12. [What Is NOT in This Layer](#what-is-not-in-this-layer)

---

## Overview

The HR module owns **17 PostgreSQL tables** mapped across **6 model files**. It covers the
full lifecycle of staff within a school: identity, attendance & shifts, biometric
integration, leave management, professional development, 360° feedback, a social
collaboration wall, task assignments, and inventory tracking.

Every table that holds school-specific data uses the `SchoolIsolatedMixin` to enforce
multi-tenant isolation. The `school_id` column is sourced exclusively from the JWT —
never from request bodies or query parameters.

---

## File Structure

```
app/modules/hr/
├── __init__.py                  ← Public surface (what other modules import)
└── models/
    ├── __init__.py              ← Re-exports all 17 models
    ├── readme.md                ← This file
    ├── teacher.py               ← EmploymentStatus, Teacher, TeacherSubject
    ├── attendance.py            ← StaffShift, StaffShiftAssignment, StaffAttendance, StaffLateArrival
    ├── biometric.py             ← BiometricDevice, BiometricLog
    ├── leaves.py                ← StaffLeave
    ├── development.py           ← StaffProfessionalDevelopment, StaffFeedbackCycle, StaffFeedback
    └── collaboration.py         ← StaffWallPost, StaffWallComment, StaffWallLike, StaffTask, StaffInventoryAssignment
```

---

## Architecture & Conventions

| Rule | Implementation |
|---|---|
| ORM style | SQLAlchemy 2.0 — `Mapped[T]` + `mapped_column()` everywhere. Zero `Column()` usage. |
| Forward annotations | Every file starts with `from __future__ import annotations` to prevent circular imports. |
| Naming | Class names are **singular** (`Teacher`). Table names are **plural** (`teachers`), matching the existing PostgreSQL schema exactly. |
| Nullable syntax | Pipe union `Mapped[str \| None]` — never `Optional[str]`. |
| Relationship strings | All `relationship()` type hints and first arguments use **string references** (`"TeacherSubject"`) to avoid import-time resolution. |
| FK strings | All `ForeignKey()` calls use `"table.column"` string format — never Python attribute references. |
| Cross-module boundary | FKs to tables owned by other modules (profiles, schools, subjects, inventory\_items) use string FK only. **No Python import, no `relationship()`**. |
| Lazy strategies | `lazy="selectin"` for one-to-many (lists). `lazy="joined"` for many-to-one (single objects). |
| Cascades | `cascade="all, delete-orphan"` on parent→child relationships where children are meaningless without their parent. |
| Debugging | Every model has `__repr__` returning a human-readable string with the primary key and tenant key. |
| No business logic | Models are pure data definitions. No validation, no state mutation, no service calls. |

---

## Model Inventory (17 Tables)

### 1. `teacher.py` — Staff Identity

#### `EmploymentStatus`
> Table: `employment_statuses` · Lookup table for employment status values (Full-time, Part-time, Contract, Probation, etc.)

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `status_id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `status_name` | `String` | NOT NULL | e.g. "Full-time" |
| `description` | `Text` | nullable | |
| `is_active` | `Boolean` | default `True` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:** None outbound. Referenced by `Teacher.employment_status`.

---

#### `Teacher`
> Table: `teachers` · Master teacher/staff record. Soft-deletable — teachers are never hard-deleted.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `teacher_id` | `Integer` | **PK**, auto-increment | |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL, **UNIQUE** | Cross-module. Links to auth identity. |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `employment_status_id` | `Integer` | FK → employment\_statuses.status\_id, nullable | Intra-module |
| `employee_id` | `String` | nullable | School-assigned employee code |
| `hire_date` | `Date` | nullable | |
| `department` | `String` | nullable | e.g. "Science", "Admin" |
| `designation` | `String` | nullable | e.g. "HOD", "Senior Teacher" |
| `subject_specialization` | `String` | nullable | |
| `years_of_experience` | `Integer` | nullable, CHECK ≥ 0 (DB-level) | |
| `qualifications` | `JSONB` | NOT NULL, default `[]` | Array of qualification objects |
| `certifications` | `JSONB` | NOT NULL, default `[]` | Array of certification objects |
| `is_certified` | `Boolean` | default `False` | |
| `bio` | `Text` | nullable | |
| `is_active` | `Boolean` | default `True` | |
| `created_at` | `DateTime(tz)` | server\_default `now()` | Via `TimestampMixin` |
| `updated_at` | `DateTime(tz)` | server\_default `now()`, auto-updates | Via `TimestampMixin` |
| `is_deleted` | `Boolean` | default `False` | Via `SoftDeleteMixin` |
| `deleted_at` | `DateTime(tz)` | nullable | Via `SoftDeleteMixin` |

**Mixins:** `SchoolIsolatedMixin`, `TimestampMixin`, `SoftDeleteMixin`
**Indexes:**
- `ix_teachers_school_active` → `(school_id, is_active)`
- `ix_teachers_user_id` → `(user_id)` — also has UNIQUE constraint

**Relationships (outbound):**
| Name | Target | Type | Lazy | Cascade |
|---|---|---|---|---|
| `subjects` | `TeacherSubject` | one-to-many | `selectin` | `all, delete-orphan` |
| `employment_status` | `EmploymentStatus` | many-to-one | `joined` | — |

---

#### `TeacherSubject`
> Table: `teacher_subjects` · Links a teacher to a subject they are qualified to teach. The subject itself is owned by the academic module.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `teacher_id` | `Integer` | **FK → teachers.teacher\_id**, NOT NULL | Intra-module |
| `subject_id` | `Integer` | **FK → subjects.subject\_id**, NOT NULL | ⚠️ **Cross-module** (academic) |
| `is_primary` | `Boolean` | NOT NULL, default `False` | Is this the teacher's primary subject? |
| `proficiency_level` | `PG_ENUM(proficiency_level)` | NOT NULL, default `'intermediate'` | Values: `beginner`, `intermediate`, `advanced`, `expert`. `create_type=False`. |
| `years_teaching_subject` | `Integer` | default `0` | |
| `certification_number` | `String` | nullable | |
| `created_at` | `DateTime(tz)` | server\_default `now()` | Via `TimestampMixin` |
| `updated_at` | `DateTime(tz)` | server\_default `now()`, auto-updates | Via `TimestampMixin` |

**Mixins:** `TimestampMixin`
**Note:** No `SchoolIsolatedMixin` — tenant isolation is enforced through the parent `Teacher` record.

**Relationships (outbound):**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `teacher` | `Teacher` | many-to-one | `joined` |

**No relationship** to `Subject` — cross-module boundary. Joins are done at the repository layer.

---

### 2. `attendance.py` — Shifts & Daily Attendance

#### `StaffShift`
> Table: `staff_shifts` · Shift templates defining working hours, grace periods, and half-day thresholds.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `shift_name` | `String` | NOT NULL | e.g. "Morning Shift", "Afternoon Shift" |
| `start_time` | `Time` | NOT NULL | Time-of-day only (no date component) |
| `end_time` | `Time` | NOT NULL | Time-of-day only |
| `grace_period_minutes` | `Integer` | default `15` | Minutes before marking as late |
| `half_day_late_minutes` | `Integer` | default `120` | Minutes late → auto half-day |
| `is_default` | `Boolean` | default `False` | |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `assignments` | `StaffShiftAssignment` | one-to-many | `selectin` |

---

#### `StaffShiftAssignment`
> Table: `staff_shift_assignments` · Assigns exactly one active shift per staff member.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL, **UNIQUE** | Cross-module. One shift per user. |
| `shift_id` | `Integer` | **FK → staff\_shifts.id**, NOT NULL | Intra-module |
| `effective_from` | `Date` | server\_default `CURRENT_DATE` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `shift` | `StaffShift` | many-to-one | `joined` |

---

#### `StaffAttendance`
> Table: `staff_attendance` · Daily check-in/check-out record per staff member. `work_duration_minutes` is **computed by PostgreSQL** — read-only from Python.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BigInteger` | **PK**, auto-increment | High-volume table |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module |
| `attendance_date` | `Date` | NOT NULL, server\_default `CURRENT_DATE` | |
| `check_in_time` | `DateTime(tz)` | nullable | Set when staff checks in |
| `check_out_time` | `DateTime(tz)` | nullable | Set when staff checks out |
| `work_duration_minutes` | `Integer` | nullable, server\_default `None` | ⚠️ **DB-computed.** `EXTRACT(epoch FROM (check_out - check_in)) / 60`. Do NOT set from Python. |
| `status` | `String` | default `'absent'` | CHECK: `present`, `absent`, `half_day`, `on_leave`, `holiday` |
| `is_late` | `Boolean` | default `False` | |
| `late_minutes` | `Integer` | default `0` | |
| `attendance_mode` | `String` | default `'manual'` | CHECK: `manual`, `biometric`, `app`, `web` |
| `remarks` | `Text` | nullable | |
| `modified_by` | `UUID` | FK → profiles.user\_id, nullable | Cross-module. Tracks admin overrides. |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Indexes:**
- `ix_staff_attendance_school_user_date` → `(school_id, user_id, attendance_date)` — primary lookup for AI agent daily queries
- `ix_staff_attendance_school_date` → `(school_id, attendance_date)` — school-wide daily report

---

#### `StaffLateArrival`
> Table: `staff_late_arrivals` · Discrete late-arrival events with reason and excuse tracking.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module |
| `arrival_date` | `Date` | server\_default `CURRENT_DATE` | |
| `arrival_time` | `Time` | NOT NULL | Time-of-day only |
| `late_duration_minutes` | `Integer` | nullable | |
| `reason` | `Text` | nullable | |
| `is_excused` | `Boolean` | default `False` | |
| `recorded_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Indexes:**
- `ix_staff_late_arrivals_school_user` → `(school_id, user_id)`

---

### 3. `biometric.py` — Device Registry & Punch Logs

#### `BiometricDevice`
> Table: `biometric_devices` · Registered biometric hardware per school (fingerprint scanners, face readers, etc.).

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `device_name` | `String` | NOT NULL | |
| `device_ip` | `String` | nullable | Network address |
| `device_serial` | `String` | NOT NULL | Hardware serial number |
| `location` | `String` | nullable | Physical placement |
| `status` | `String` | default `'active'` | CHECK: `active`, `offline`, `maintenance` |
| `last_sync_at` | `DateTime(tz)` | nullable | Last successful data pull |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `logs` | `BiometricLog` | one-to-many | `selectin` |

---

#### `BiometricLog`
> Table: `biometric_logs` · Raw clock-in/out punches from biometric devices. The `processed` flag tracks whether the log has been reconciled into a `staff_attendance` record.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BigInteger` | **PK**, auto-increment | High-volume table |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `device_id` | `Integer` | FK → biometric\_devices.id, nullable | Intra-module. Nullable if device not yet matched. |
| `user_id` | `UUID` | FK → profiles.user\_id, nullable | Cross-module. Nullable if user not yet resolved. |
| `biometric_user_id` | `String` | nullable | Internal ID in the device's database |
| `log_timestamp` | `DateTime(tz)` | NOT NULL | When the punch occurred |
| `direction` | `String` | nullable | CHECK: `in`, `out`, `auto` |
| `processed` | `Boolean` | default `False` | Has this been converted to attendance? |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Indexes:**
- `ix_biometric_logs_school_device_processed` → `(school_id, device_id, processed)` — finding unprocessed logs per device
- `ix_biometric_logs_device_ts` → `(school_id, device_id, processed, log_timestamp)` — covering index for chronological processing of unprocessed logs (avoids post-index sort)

**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `device` | `BiometricDevice` | many-to-one (nullable) | `joined` |

---

### 4. `leaves.py` — Leave Management

#### `StaffLeave`
> Table: `staff_leaves` · Leave requests with a pending → approved/rejected workflow.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module. The applicant. |
| `leave_type` | `String` | NOT NULL | e.g. "sick", "casual", "earned" |
| `start_date` | `Date` | NOT NULL | |
| `end_date` | `Date` | NOT NULL | |
| `reason` | `Text` | nullable | |
| `status` | `String` | default `'pending'` | CHECK: `pending`, `approved`, `rejected` |
| `approved_by` | `UUID` | FK → profiles.user\_id, nullable | Cross-module. NULL until decision. |
| `approved_at` | `DateTime(tz)` | nullable | NULL until decision. |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Indexes:**
- `ix_staff_leaves_school_user_status` → `(school_id, user_id, status)` — filtering leaves by user and status for the dashboard

---

### 5. `development.py` — Professional Growth & Feedback

#### `StaffProfessionalDevelopment`
> Table: `staff_professional_development` · Records workshops, seminars, certifications, and courses attended by staff.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module |
| `activity_type` | `String` | nullable | CHECK: `workshop`, `seminar`, `certification`, `course` |
| `title` | `String` | NOT NULL | |
| `organizer` | `String` | nullable | |
| `start_date` | `Date` | nullable | |
| `end_date` | `Date` | nullable | |
| `duration_hours` | `Integer` | nullable | |
| `skills_gained` | `ARRAY(String)` | nullable | PostgreSQL text array |
| `certificate_url` | `String` | nullable | |
| `status` | `String` | default `'completed'` | CHECK: `planned`, `ongoing`, `completed` |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`

---

#### `StaffFeedbackCycle`
> Table: `staff_feedback_cycles` · Named review periods (e.g. "Q1 2026 Review") during which feedback is collected.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `cycle_name` | `String` | NOT NULL | |
| `start_date` | `Date` | NOT NULL | |
| `end_date` | `Date` | NOT NULL | |
| `is_active` | `Boolean` | default `True` | |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy | Cascade |
|---|---|---|---|---|
| `feedbacks` | `StaffFeedback` | one-to-many | `selectin` | `all, delete-orphan` |

---

#### `StaffFeedback`
> Table: `staff_feedback` · Individual feedback entries within a review cycle. Supports self, peer, supervisor, and subordinate review types.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `cycle_id` | `Integer` | **FK → staff\_feedback\_cycles.id**, NOT NULL | Intra-module |
| `reviewee_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module. Person being reviewed. |
| `reviewer_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module. Person giving the review. |
| `feedback_type` | `String` | nullable | CHECK: `self`, `peer`, `supervisor`, `subordinate` |
| `ratings` | `JSONB` | nullable | e.g. `{"punctuality": 4, "communication": 5}` |
| `qualitative_feedback` | `Text` | nullable | |
| `is_submitted` | `Boolean` | default `False` | |
| `submitted_at` | `DateTime(tz)` | nullable | Set when submitted |

**Mixins:** `SchoolIsolatedMixin`

**Constraints:**
| Name | Type | Columns | Notes |
|---|---|---|---|
| `uq_staff_feedback_cycle_reviewer_reviewee` | `UniqueConstraint` | `cycle_id, reviewee_id, reviewer_id` | One feedback entry per reviewer–reviewee pair per cycle |

**Indexes:**
| Name | Columns | Notes |
|---|---|---|
| `ix_staff_feedback_school_cycle` | `school_id, cycle_id` | Dashboard queries — all feedback for a given cycle within a school |

**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `cycle` | `StaffFeedbackCycle` | many-to-one | `joined` |

---

### 6. `collaboration.py` — Social Wall, Tasks & Inventory

#### `StaffWallPost`
> Table: `staff_wall_posts` · Posts on the staff social wall: announcements, updates, achievements, and questions.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BigInteger` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `post_type` | `String` | nullable | CHECK: `announcement`, `update`, `achievement`, `question` |
| `content` | `Text` | NOT NULL | |
| `image_urls` | `ARRAY(String)` | nullable | PostgreSQL text array |
| `document_urls` | `ARRAY(String)` | nullable | PostgreSQL text array |
| `visibility` | `String` | default `'all'` | CHECK: `all`, `teachers`, `admins`, `department` |
| `target_department` | `String` | nullable | Only set when `visibility='department'` |
| `is_pinned` | `Boolean` | default `False` | |
| `posted_by` | `UUID` | FK → profiles.user\_id, nullable | Cross-module |
| `posted_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy | Cascade |
|---|---|---|---|---|
| `comments` | `StaffWallComment` | one-to-many | `selectin` | `all, delete-orphan` |
| `likes` | `StaffWallLike` | one-to-many | `selectin` | `all, delete-orphan` |

---

#### `StaffWallComment`
> Table: `staff_wall_comments` · Threaded comments on staff wall posts.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BigInteger` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `post_id` | `BigInteger` | **FK → staff\_wall\_posts.id**, NOT NULL | Intra-module |
| `comment_text` | `Text` | NOT NULL | |
| `commented_by` | `UUID` | FK → profiles.user\_id, nullable | Cross-module |
| `commented_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `post` | `StaffWallPost` | many-to-one | `joined` |

---

#### `StaffWallLike`
> Table: `staff_wall_likes` · Like/reaction on a post. **Composite primary key** — no surrogate `id` column.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `post_id` | `BigInteger` | **PK**, FK → staff\_wall\_posts.id | Part of composite PK |
| `user_id` | `UUID` | **PK**, FK → profiles.user\_id | Part of composite PK. Cross-module. |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `liked_at` | `DateTime(tz)` | server\_default `now()` | |

**⚠️ Key Design Note:** This is the only table in the module without a surrogate integer PK. The primary key is `(post_id, user_id)`, ensuring one like per user per post at the database level.

**Mixins:** `SchoolIsolatedMixin`
**Relationships:**
| Name | Target | Type | Lazy |
|---|---|---|---|
| `post` | `StaffWallPost` | many-to-one | `joined` |

---

#### `StaffTask`
> Table: `staff_tasks` · Task assignments between staff members with priority, status tracking, and file attachments.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BigInteger` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `title` | `String` | NOT NULL | |
| `description` | `Text` | nullable | |
| `assigned_to` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module |
| `assigned_by` | `UUID` | FK → profiles.user\_id, nullable | Cross-module |
| `priority` | `String` | default `'medium'` | CHECK: `low`, `medium`, `high`, `urgent` |
| `status` | `String` | default `'assigned'` | CHECK: `assigned`, `in_progress`, `completed`, `cancelled` |
| `due_date` | `Date` | nullable | |
| `completed_at` | `DateTime(tz)` | nullable | Set by service when status → `completed` |
| `attachment_urls` | `ARRAY(String)` | nullable | PostgreSQL text array |
| `created_at` | `DateTime(tz)` | server\_default `now()` | |

**Mixins:** `SchoolIsolatedMixin`
**Indexes:**
- `ix_staff_tasks_school_assigned_due` → `(school_id, assigned_to, due_date)` — "my upcoming tasks" query
- `ix_staff_tasks_school_status` → `(school_id, status)` — school-wide task dashboard

---

#### `StaffInventoryAssignment`
> Table: `staff_inventory_assignments` · Tracks school assets (laptops, projectors, keys, etc.) assigned to staff members.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `Integer` | **PK**, auto-increment | |
| `school_id` | `Integer` | **FK → schools.school\_id**, NOT NULL, indexed | Via `SchoolIsolatedMixin` |
| `user_id` | `UUID` | **FK → profiles.user\_id**, NOT NULL | Cross-module |
| `inventory_item_id` | `Integer` | FK → inventory\_items.id, nullable | ⚠️ **Cross-module** (inventory). String FK only. |
| `inventory_serial_number` | `String` | nullable | Denormalized for quick lookups |
| `assigned_date` | `Date` | server\_default `CURRENT_DATE` | |
| `return_date` | `Date` | nullable | Set when item is returned |
| `status` | `String` | default `'assigned'` | CHECK: `assigned`, `returned`, `lost` |

**Mixins:** `SchoolIsolatedMixin`

---

## Relationship Map

```
┌─────────────────────┐        ┌──────────────────┐
│   EmploymentStatus  │◄───────│     Teacher      │ many-to-one (joined)
│ employment_statuses │        │     teachers     │
└─────────────────────┘        └────────┬─────────┘
                                        │ one-to-many (selectin, cascade)
                                        ▼
                               ┌──────────────────┐
                               │  TeacherSubject  │
                               │ teacher_subjects │───── ✕ ──→ subjects.subject_id (cross-module, FK only)
                               └──────────────────┘

┌─────────────────────┐        ┌────────────────────────┐
│     StaffShift      │◄───────│  StaffShiftAssignment  │ many-to-one (joined)
│    staff_shifts     │        │ staff_shift_assignments │
└─────────────────────┘        └────────────────────────┘
         │ one-to-many (selectin)
         ▼

┌─────────────────────┐        ┌──────────────────┐
│  BiometricDevice    │◄───────│  BiometricLog    │ many-to-one (joined)
│ biometric_devices   │        │  biometric_logs  │
└─────────────────────┘        └──────────────────┘
         │ one-to-many (selectin)
         ▼

┌─────────────────────┐        ┌──────────────────┐
│ StaffFeedbackCycle  │◄───────│  StaffFeedback   │ many-to-one (joined)
│staff_feedback_cycles│        │  staff_feedback  │
└─────────────────────┘        └──────────────────┘
         │ one-to-many (selectin, cascade)
         ▼

┌─────────────────────┐        ┌──────────────────┐       ┌──────────────────┐
│   StaffWallPost     │◄───────│ StaffWallComment │       │  StaffWallLike   │
│  staff_wall_posts   │◄───────│staff_wall_comments       │ staff_wall_likes │
└─────────────────────┘        └──────────────────┘       └──────────────────┘
  │ one-to-many (selectin, cascade)  many-to-one (joined)   many-to-one (joined)
  │                                                          composite PK (post_id, user_id)
  ▼

Standalone (no intra-module relationships):
  • StaffAttendance       • StaffLateArrival
  • StaffLeave            • StaffProfessionalDevelopment
  • StaffTask             • StaffInventoryAssignment
```

---

## Cross-Module Foreign Keys

These reference tables owned by other modules. They use **string FK only** — no Python import, no `relationship()` on the HR side.

| HR Column | Target | Owner Module | Notes |
|---|---|---|---|
| `*.school_id` | `schools.school_id` | core | Via `SchoolIsolatedMixin` on every table |
| `*.user_id` / `approved_by` / `modified_by` / `posted_by` / `commented_by` / `assigned_to` / `assigned_by` / `reviewee_id` / `reviewer_id` | `profiles.user_id` | core | UUID FK, present on 15 of 17 tables |
| `teacher_subjects.subject_id` | `subjects.subject_id` | academic | Integer FK |
| `staff_inventory_assignments.inventory_item_id` | `inventory_items.id` | inventory | Integer FK, nullable |

**Why no relationships?** Importing models across module boundaries creates circular import chains. Cross-module data fetching is handled in the repository layer using explicit SQLAlchemy joins.

---

## Performance Indexes

All indexes are defined in `__table_args__` tuples. These exist to support the AI Accountability Score Agent's daily aggregate queries and high-traffic dashboard endpoints.

| Index Name | Table | Columns | Purpose |
|---|---|---|---|
| `ix_teachers_school_active` | `teachers` | `school_id, is_active` | Active teacher listings |
| `ix_teachers_user_id` | `teachers` | `user_id` | UNIQUE lookup by auth identity |
| `ix_staff_attendance_school_user_date` | `staff_attendance` | `school_id, user_id, attendance_date` | Individual attendance lookup |
| `ix_staff_attendance_school_date` | `staff_attendance` | `school_id, attendance_date` | School-wide daily report |
| `ix_staff_late_arrivals_school_user` | `staff_late_arrivals` | `school_id, user_id` | Late arrival history per staff |
| `ix_biometric_logs_school_device_processed` | `biometric_logs` | `school_id, device_id, processed` | Unprocessed log batch pickup |
| `ix_biometric_logs_device_ts` | `biometric_logs` | `school_id, device_id, processed, log_timestamp` | Covering index for timestamp-sorted unprocessed log queries |
| `ix_staff_leaves_school_user_status` | `staff_leaves` | `school_id, user_id, status` | Leave dashboard filtering |
| `ix_staff_feedback_school_cycle` | `staff_feedback` | `school_id, cycle_id` | Cycle-scoped feedback dashboard |
| `ix_staff_tasks_school_assigned_due` | `staff_tasks` | `school_id, assigned_to, due_date` | "My tasks" sorted by deadline |
| `ix_staff_tasks_school_status` | `staff_tasks` | `school_id, status` | Task board by status |

---

## PostgreSQL-Specific Column Types

| Type | SQLAlchemy Import | Usage |
|---|---|---|
| `JSONB` | `from sqlalchemy.dialects.postgresql import JSONB` | `qualifications`, `certifications` (Teacher), `ratings` (StaffFeedback) |
| `ARRAY(String)` | `from sqlalchemy.dialects.postgresql import ARRAY` | `skills_gained`, `image_urls`, `document_urls`, `attachment_urls` |
| `PG_ENUM` | `from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM` | `proficiency_level` enum — `create_type=False` because it already exists in the database |
| `UUID` | `from sqlalchemy import UUID as SA_UUID` | All `user_id` columns — `SA_UUID(as_uuid=True)` |
| `Time` | `from sqlalchemy import Time` | `start_time`, `end_time` (StaffShift), `arrival_time` (StaffLateArrival) |
| `BigInteger` | `from sqlalchemy import BigInteger` | High-volume tables: `staff_attendance`, `biometric_logs`, `staff_wall_posts`, `staff_wall_comments`, `staff_tasks` |

---

## Mixins Applied

| Mixin | Import | Models Using It |
|---|---|---|
| `SchoolIsolatedMixin` | `from app.core.mixins import SchoolIsolatedMixin` | All 17 models (adds `school_id` FK + index) |
| `TimestampMixin` | `from app.core.mixins import TimestampMixin` | `Teacher`, `TeacherSubject` (adds `created_at`, `updated_at`) |
| `SoftDeleteMixin` | `from app.core.mixins import SoftDeleteMixin` | `Teacher` only (adds `is_deleted`, `deleted_at`, `soft_delete()` helper) |

**Note:** Most tables have their own `created_at` column defined directly (not via mixin) because they don't need `updated_at`. Only `Teacher` and `TeacherSubject` use the full `TimestampMixin` which provides both `created_at` and `updated_at`. `TeacherSubject` does **not** redefine these columns — they come exclusively from `TimestampMixin`.

---

## Import Guide

### From within the HR module
```python
from app.modules.hr.models.teacher import Teacher, TeacherSubject, EmploymentStatus
from app.modules.hr.models.attendance import StaffAttendance, StaffShift
```

### From other modules (use the public surface)
```python
from app.modules.hr import Teacher, StaffAttendance, StaffLeave
```

### Quick import of everything
```python
from app.modules.hr.models import (
    Teacher, TeacherSubject, EmploymentStatus,
    StaffShift, StaffShiftAssignment, StaffAttendance, StaffLateArrival,
    BiometricDevice, BiometricLog,
    StaffLeave,
    StaffProfessionalDevelopment, StaffFeedbackCycle, StaffFeedback,
    StaffWallPost, StaffWallComment, StaffWallLike, StaffTask, StaffInventoryAssignment,
)
```

---

## Design Decisions & Rationale

### 1. Teacher uses SoftDeleteMixin — other models don't
Teachers have employment history, linked exam records, timetable slots, and AI-generated reports. Hard-deleting a teacher would break referential integrity across the entire system. Other HR tables (attendance, tasks, wall posts) are transactional records that are never deleted at all — they simply accumulate.

### 2. TeacherSubject has no SchoolIsolatedMixin
Tenant isolation is enforced through the parent `Teacher` record. Since `TeacherSubject` always requires a `teacher_id` FK, and every `Teacher` has a `school_id`, the tenant boundary is inherently maintained. Adding a redundant `school_id` to `TeacherSubject` would violate normalization.

### 3. work_duration_minutes is read-only
This column uses a PostgreSQL `DEFAULT` expression that computes the value from `check_out_time - check_in_time`. It's mapped as `Mapped[int | None]` with `server_default=None` so SQLAlchemy never tries to write to it. The actual computation happens at the DB level.

### 4. StaffWallLike uses composite PK
The `(post_id, user_id)` composite primary key enforces "one like per user per post" at the database level without needing an application-level uniqueness check. There is no surrogate `id` column.

### 5. PG_ENUM with create_type=False
The `proficiency_level` enum type (`beginner`, `intermediate`, `advanced`, `expert`) already exists in the PostgreSQL schema. Setting `create_type=False` prevents SQLAlchemy from crashing on startup by trying to `CREATE TYPE` on an existing type.

### 6. BigInteger for high-volume tables
`staff_attendance`, `biometric_logs`, `staff_wall_posts`, `staff_wall_comments`, and `staff_tasks` use `BigInteger` PKs because these tables are expected to accumulate millions of rows across schools over time.

### 7. VARCHAR with CHECK vs PG_ENUM
Several columns (`status`, `attendance_mode`, `priority`, `visibility`, etc.) use `String` with a DB-level `CHECK` constraint instead of a PostgreSQL ENUM type. This makes adding new values a simple `ALTER TABLE ... DROP CONSTRAINT / ADD CONSTRAINT` instead of the more complex `ALTER TYPE ... ADD VALUE` workflow. The CHECK values are documented in this README and enforced by the database.

---

## What Is NOT in This Layer

This deliverable covers **models only**. The following are intentionally absent and will be built in subsequent phases:

| Component | Status | Location (planned) |
|---|---|---|
| Repositories | ❌ Not started | `app/modules/hr/repositories/` |
| Services | ❌ Not started | `app/modules/hr/services/` |
| Pydantic Schemas | ❌ Not started | `app/modules/hr/schemas/` |
| API Endpoints | ❌ Not started | `app/modules/hr/api.py` |
| Alembic Migrations | ❌ Not needed | Schema already exists in PostgreSQL |
| Unit Tests | ❌ Not started | `tests/unit/hr/` |

---

*Last updated: 26 February 2026*

---

## Changelog

### Code Review Pass — 26 Feb 2026

| # | File | Issue | Resolution |
|---|---|---|---|
| 1 | `teacher.py` | `TeacherSubject` — verify `created_at` / `updated_at` are not duplicated alongside `TimestampMixin` | ✅ **Confirmed correct.** Columns come exclusively from `TimestampMixin`; no direct definitions exist. |
| 2 | `attendance.py` | `StaffShiftAssignment.user_id` — verify `unique=True` is present | ✅ **Confirmed correct.** `unique=True` already set on `user_id`. |
| 3 | `biometric.py` | Missing covering index for timestamp-sorted queries on unprocessed logs | ✅ **Fixed.** Added `ix_biometric_logs_device_ts` on `(school_id, device_id, processed, log_timestamp)`. |
| 4 | `development.py` | `StaffFeedback` — no constraint preventing duplicate feedback per reviewer–reviewee pair in a cycle | ✅ **Fixed.** Added `UniqueConstraint("cycle_id", "reviewee_id", "reviewer_id")` and `Index("ix_staff_feedback_school_cycle", "school_id", "cycle_id")` in `__table_args__`. NOTE: Requires manual `ALTER TABLE` on existing DB since this module has no Alembic migrations. |
