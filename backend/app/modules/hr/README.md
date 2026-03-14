# HR Module (Module 9) — Complete Implementation Reference

**AcadionAI · FastAPI Multi-Tenant School ERP**  
**Path:** `app/modules/hr/` · **API prefix:** `/api/v1/hr`  
**Date written:** 2026-02-26  
**Last updated:** 2026-03-10 — Endpoint Enhancement Pass

---

## Table of Contents

1. [Overview](#1-overview)
2. [File Map — What Was Created / Modified](#2-file-map)
3. [Architecture & Design Decisions](#3-architecture--design-decisions)
4. [Authentication & Authorization Model](#4-authentication--authorization-model)
5. [Services Layer](#5-services-layer)
   - 5.1 [TeacherService (+ new method)](#51-teacherservice)
   - 5.2 [AttendanceService (+ new method)](#52-attendanceservice)
   - 5.3 [BiometricService (NEW FILE)](#53-biometricservice-new-file)
   - 5.4 [LeaveAndDevelopmentService](#54-leavedevlopmentservice)
   - 5.5 [CollaborationService](#55-collaborationservice)
6. [API Endpoint Layer — hr.py (70 routes)](#6-api-endpoint-layer--hrpy-70-routes)
   - 6.1 [Employment Statuses](#61-employment-statuses-3-routes)
   - 6.2 [Teacher Management](#62-teacher-management-8-routes)
   - 6.3 [Teacher Subject Assignments](#63-teacher-subject-assignments-4-routes)
   - 6.4 [Shift Management](#64-shift-management-5-routes)
   - 6.5 [Attendance](#65-attendance-7-routes)
   - 6.6 [Late Arrivals](#66-late-arrivals-2-routes)
   - 6.7 [Biometric Devices](#67-biometric-devices-4-routes)
   - 6.8 [Leaves](#68-leaves-7-routes)
   - 6.9 [Professional Development](#69-professional-development-3-routes)
   - 6.10 [Feedback Cycles](#610-feedback-cycles-4-routes)
   - 6.11 [Staff Feedback](#611-staff-feedback-3-routes)
   - 6.12 [Staff Wall](#612-staff-wall-9-routes)
   - 6.13 [Staff Tasks](#613-staff-tasks-7-routes)
   - 6.14 [Staff Inventory](#614-staff-inventory-3-routes)
7. [Path Ordering Rules & Audit](#7-path-ordering-rules--audit)
8. [Dependency Injection Pattern](#8-dependency-injection-pattern)
9. [Router Registration](#9-router-registration)
10. [Validation Summary](#10-validation-summary)
11. [Known Lint Warnings (Non-Critical)](#11-known-lint-warnings-non-critical)
12. [Database Tables Touched](#12-database-tables-touched)
13. [Extension Points](#13-extension-points)

---

## 1. Overview

The HR module is the **Human Resources domain** of AcadionAI. It manages every
aspect of school staff life-cycle: from hiring to daily attendance, leave
management, professional development, peer feedback, inter-staff collaboration,
task assignment, and physical inventory (laptops, chairs, etc.) issued to staff.

The module follows AcadionAI's strict **thin-API / rich-service** layering:

```
HTTP Request
    ↓
app/api/v1/hr.py            ← THIN: validate body, auth, call service, return
    ↓
app/modules/hr/services/    ← BUSINESS LOGIC lives here
    ↓
app/modules/hr/repositories.py  ← DB queries only
    ↓
PostgreSQL (Supabase)
```

> **Rule:** `hr.py` contains **zero business logic**. Every endpoint is 5–10
> lines: receive body → inject deps → instantiate service → call one method →
> return result.

---

## 2. File Map

| Action | File | Description |
|--------|------|-------------|
| **CREATED** | `app/api/v1/hr.py` | 1,390 lines — all 70 HTTP endpoints |
| **CREATED** | `app/modules/hr/services/biometric_service.py` | 179 lines — new BiometricService |
| **MODIFIED** | `app/modules/hr/services/teacher_service.py` | Added `list_teacher_subjects()` method |
| **MODIFIED** | `app/modules/hr/services/attendance_service.py` | Added `list_late_arrivals()` method |
| **MODIFIED** | `app/modules/hr/services/__init__.py` | Added BiometricService to exports |
| **MODIFIED** | `app/api/router.py` | Registered HR router under `/v1` |
| **MODIFIED** ✨ | `app/modules/hr/schemas/teacher.py` | Added 5 new schemas: `TeacherSubjectBriefResponse`, `TeacherWithSubjectsResponse`, `TeacherTimetableSlot`, `TeacherTimetableResponse`, `TeacherClassResponse` |
| **MODIFIED** ✨ | `app/modules/hr/schemas/__init__.py` | Exported the 5 new schemas |
| **MODIFIED** ✨ | `app/modules/hr/repositories.py` | Added 3 new `TeacherRepository` methods: `list_teachers_filtered`, `get_teacher_timetable`, `get_teacher_classes` |
| **MODIFIED** ✨ | `app/modules/hr/services/teacher_service.py` | Added 3 new methods: `list_teachers_filtered`, `get_teacher_timetable`, `get_teacher_classes` |
| **MODIFIED** ✨ | `app/modules/hr/api.py` | Enhanced `GET /teachers`; added `GET /teachers/{id}/timetable` and `GET /teachers/{id}/classes` |

✨ = changed in the 2026-03-10 enhancement pass

### Line counts

| File | Lines |
|------|-------|
| `app/api/v1/hr.py` | ~1,462 (was 1,390) |
| `app/modules/hr/services/biometric_service.py` | 179 |
| `app/modules/hr/services/teacher_service.py` | ~590 (was ~505) |
| `app/modules/hr/repositories.py` | expanded by ~120 lines |

---

## 3. Architecture & Design Decisions

### Thin API layer
Every endpoint function follows the same 5-step skeleton — no exceptions:

```python
@router.post("/some-resource", status_code=201)
async def create_something(
    body:    BodySchema,
    db:      AsyncSession = Depends(get_db),
    user:    dict         = _any_staff,
    _module: dict         = _hr_module,
) -> ResponseSchema:
    svc = SomeService(session=db)
    return await svc.create_something(body, user)
```

### No try/except in endpoints
All exception handling is done inside services. Services raise typed exceptions
from `app.core.exceptions` (e.g. `ResourceNotFoundError`,
`InsufficientPermissionsError`, `BusinessRuleError`). FastAPI's global exception
handlers in `app/core/exceptions.py` convert them to the correct HTTP responses.

### Service instantiation inside every endpoint
`SomeService(session=db)` is called at the **start of each endpoint function**,
not at module level. This is intentional: it ensures the `AsyncSession` passed
in is the one tied to that specific request's transaction scope.

### Transaction ownership
Services call `await self.session.commit()`. Repositories only call `await
self.session.flush()`. This ensures atomicity is controlled at the service layer.

### Async throughout
All DB calls are `async/await` using `sqlalchemy.ext.asyncio.AsyncSession`.

---

## 4. Authentication & Authorization Model

### JWT Authentication (Supabase)
Every request must carry a valid `Authorization: Bearer <JWT>` header issued by
Supabase. The dependency `get_current_user` validates the JWT against
`SUPABASE_JWT_SECRET` and returns a `dict[str, Any]` with these keys:

| Key | Type | Example |
|-----|------|---------|
| `user_id` | `str` (UUID) | `"d2a3..."` |
| `email` | `str` | `"alice@school.com"` |
| `school_id` | `int` | `42` |
| `role` | `str` | `"teacher"` |
| `is_active` | `bool` | `True` |
| `exp` | `int` | Unix timestamp |

### Module Guard
`require_module("hr")` checks that the authenticated user's school has the `hr`
module enabled in the `school_modules` table (`slug = "hr"`). If the module is
not subscribed, the request is rejected before reaching the endpoint body.

The dependency is registered as a **side-effect guard** — its return value is
always ignored:

```python
_module: dict = _hr_module   # runs the check; return value unused
```

### Role Hierarchy

| Dependency | Allowed roles | Used for |
|------------|--------------|---------|
| `_any_staff` | Any valid JWT role | Reading own data, submitting leaves, attendance |
| `_admin` | `admin`, `super_admin` | CRUD on teachers, shifts, devices, leave decisions |

Some endpoints declare `_any_staff` but the **service itself** applies further
role-based scoping (e.g., `list_late_arrivals` — non-admins see only their own
records).

### Dependency Singletons (file-level)

Declared once at the top of `hr.py`, referenced in each endpoint signature:

```python
_hr_module = Depends(require_module("hr"))
_any_staff = Depends(get_current_user)
_admin     = Depends(require_role(["admin", "super_admin"]))
```

FastAPI resolves these correctly — they are not shared state, each request gets
its own resolved value.

---

## 5. Services Layer

### 5.1 TeacherService

**File:** `app/modules/hr/services/teacher_service.py`

**Pre-existing methods (unchanged):**

| Method | Description |
|--------|-------------|
| `list_teachers` | Paginated list of teachers for a school |
| `get_teacher` | Fetch single teacher by ID (school-scoped) |
| `create_teacher` | Create teacher record + link to user profile |
| `update_teacher` | Partial update of teacher fields |
| `delete_teacher` | Hard delete (admin only) |
| `deactivate_teacher` | Set `is_active = False` |
| `reactivate_teacher` | Set `is_active = True` |
| `get_teacher_by_user_id` | Look up teacher by auth user UUID |
| `assign_subject` | Assign a subject to a teacher |
| `update_subject_assignment` | Modify existing subject assignment |
| `remove_subject_assignment` | Delete a subject assignment |
| `list_employment_statuses` | List all employment statuses for school |
| `create_employment_status` | Create a new employment status |
| `update_employment_status` | Update an employment status |

**ADDED — `list_teacher_subjects`** (line 106 in teacher_service.py):

```python
async def list_teacher_subjects(
    self,
    teacher_id: int,
    current_user: dict[str, Any],
) -> list[TeacherSubjectResponse]:
```

**What it does:**
1. Extracts `school_id` from `current_user`
2. Fetches the teacher with `self.repo.get(teacher_id, school_id=school_id)` to
   verify it belongs to the school — raises `ResourceNotFoundError` if not found
3. Calls `self.repo.get_subjects(school_id, teacher_id)` to get all
   `teacher_subjects` rows
4. Returns `list[TeacherSubjectResponse]`

**Why it was missing:** The repository had `get_subjects()` but no service
wrapper existed, so the endpoint layer had no way to call it safely.

---

**ADDED ✨ — `list_teachers_filtered`** (2026-03-10):

```python
async def list_teachers_filtered(
    self,
    school_id: int,
    subject_id: int | None = None,
    is_active: bool | None = None,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
```

Thin delegation to `self.repo.list_teachers_filtered(...)`. Returns `list[dict]`
ready for `TeacherWithSubjectsResponse(**r)` construction in the API layer.

---

**ADDED ✨ — `get_teacher_timetable`** (2026-03-10):

```python
async def get_teacher_timetable(
    self,
    teacher_id: int,
    school_id: int,
    academic_year_id: int,
) -> dict:
```

1. Validates teacher exists via `self.repo.get(teacher_id, school_id=school_id)`.
2. Raises `ResourceNotFoundError("Teacher", str(teacher_id))` if not found.
3. Delegates to `self.repo.get_teacher_timetable(...)`.
4. Returns `{"teacher_id": ..., "academic_year_id": ..., "schedule": [...]}`.

---

**ADDED ✨ — `get_teacher_classes`** (2026-03-10):

```python
async def get_teacher_classes(
    self,
    teacher_id: int,
    school_id: int,
    academic_year_id: int,
) -> list[dict]:
```

1. Validates teacher exists (same pattern).
2. Delegates to `self.repo.get_teacher_classes(...)`.
3. Returns `list[dict]` of distinct class-subject pairs.

---

### 5.2 AttendanceService

**File:** `app/modules/hr/services/attendance_service.py`

**Pre-existing methods (unchanged):**

| Method | Description |
|--------|-------------|
| `check_in` | Record staff check-in punch |
| `check_out` | Record staff check-out punch |
| `mark_attendance_manual` | Admin-initiated manual attendance entry |
| `get_attendance` | Get single attendance record for user + date |
| `list_attendance` | Paginated list of attendance records for a user |
| `get_daily_summary` | Aggregate present/absent/late counts for a day |
| `get_monthly_stats` | Per-user attendance stats for a month |
| `excuse_late` | Admin marks a late arrival as excused |
| `list_shifts` | List all shift templates |
| `create_shift` | Create a new shift |
| `update_shift` | Modify a shift |
| `assign_shift` | Assign a shift to a user |
| `get_user_shift` | Get current shift assignment for a user |

**ADDED — `list_late_arrivals`** (line 477 in attendance_service.py):

```python
async def list_late_arrivals(
    self,
    current_user: dict[str, Any],
    user_id: UUID | None = None,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[StaffLateArrivalResponse]:
```

**What it does:**
1. Extracts `school_id` and `role` from `current_user`
2. **Role-scoping:** if the caller is NOT `admin`/`super_admin`, the method
   forces `user_id = UUID(current_user["user_id"])` — non-admins can never see
   other people's late arrivals, regardless of what they pass in the query
3. Delegates to `self.repo.list_late_arrivals(school_id, user_id, limit, offset)`
4. Returns `list[StaffLateArrivalResponse]`

**Why it was missing:** `AttendanceRepository.list_late_arrivals()` existed in
the repository (line 716 of `repositories.py`) but no service wrapper had been
written, so there was no safe, role-aware path for the API to use.

---

### 5.3 BiometricService (NEW FILE)

**File:** `app/modules/hr/services/biometric_service.py` (179 lines)

**Purpose:** Manage physical biometric devices (fingerprint scanners, face
recognition terminals) and ingest the raw punch logs they emit.

```python
class BiometricService:
    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BiometricRepository(session)
```

**Methods:**

#### `list_devices(current_user) → list[BiometricDeviceResponse]`
- **Auth:** admin/super_admin only (enforced inside service)
- Calls `self.repo.list_devices(school_id)`
- Returns all devices registered for the school

#### `create_device(data, current_user) → BiometricDeviceResponse`
- **Auth:** admin/super_admin only
- Calls `self.repo.create_device(school_id, **data.model_dump(exclude_unset=True))`
- Commits the session
- Logs at INFO level: `HR::BiometricService::create_device school_id=... user_id=... device_id=...`
- Returns the created device

#### `update_device(device_id, data, current_user) → BiometricDeviceResponse`
- **Auth:** admin/super_admin only
- Fetches updates dict with `data.model_dump(exclude_unset=True)` — only
  fields that were actually sent in the request body are applied (true PATCH
  semantics)
- Calls `self.repo.update_device(school_id, device_id, updates)`
- Raises `ResourceNotFoundError("BiometricDevice", str(device_id))` if device
  not found or belongs to different school
- Commits, logs, returns updated device

#### `ingest_logs(data, current_user) → BiometricProcessResult`
- **Auth:** admin/super_admin only
- Verifies the device exists with `self.repo.get_device(school_id, data.device_id)`
  — raises `ResourceNotFoundError` if not found
- Converts each `BiometricLogEntry` in `data.logs` to a dict via
  `entry.model_dump()`
- Calls `self.repo.bulk_insert_logs(school_id, device_id, log_dicts)` which
  returns the count of rows inserted
- Calls `self.repo.update_last_sync(school_id, device_id)` to stamp the device
  with the current timestamp
- Commits and returns:

```python
BiometricProcessResult(
    device_id=data.device_id,
    logs_processed=count,
    attendance_records_created=0,   # real-time processing is async worker's job
    attendance_records_updated=0,
    errors=[],
)
```

> **Design note:** The API layer only **stores** the raw logs. Converting those
> logs into `staff_attendance` records is the job of a separate background
> worker (e.g. Celery/ARQ task). The `attendance_records_created` and
> `attendance_records_updated` fields exist in `BiometricProcessResult` to
> carry worker output in future; they are `0` in the synchronous path.

---

### 5.4 LeaveAndDevelopmentService

**File:** `app/modules/hr/services/leave_service.py`  
**Status:** Pre-existing — no changes made.

| Method | Description |
|--------|-------------|
| `apply_for_leave` | Staff submits leave request |
| `list_my_leaves` | Staff sees their own leave history |
| `list_pending_leaves` | Admin sees all pending leave requests |
| `list_all_leaves` | Admin sees all leave records (any status) |
| `get_leave` | Fetch single leave record |
| `approve_leave` | Admin approves a leave |
| `reject_leave` | Admin rejects a leave with a reason |
| `cancel_leave` | Staff cancels their own pending leave |
| `log_development_activity` | Log a professional development activity |
| `list_development_activities` | List PD activities for a user |
| `update_development_activity` | Update a PD activity record |
| `create_feedback_cycle` | Admin creates a feedback cycle |
| `list_feedback_cycles` | List all feedback cycles |
| `get_active_feedback_cycle` | Get the currently active cycle |
| `update_feedback_cycle` | Update a feedback cycle |
| `submit_feedback` | Staff submits feedback to a colleague |
| `get_feedback_received` | Get all feedback received by current user |
| `get_feedback_given` | Get all feedback submitted by current user |

---

### 5.5 CollaborationService

**File:** `app/modules/hr/services/collaboration_service.py`  
**Status:** Pre-existing — no changes made.

| Method | Description |
|--------|-------------|
| `list_wall_posts` | Paginated list of wall posts |
| `create_wall_post` | Create a new staff wall post |
| `get_wall_post` | Fetch single post |
| `update_wall_post` | Edit own post (or admin edits any) |
| `delete_wall_post` | Delete own post (or admin deletes any) |
| `pin_wall_post` | Admin pins/unpins a post |
| `add_wall_comment` | Add a comment to a post |
| `delete_wall_comment` | Delete own comment (or admin) |
| `toggle_like` | Like or unlike a post |
| `list_my_tasks` | Tasks assigned to current user |
| `list_assigned_tasks` | Tasks that current user assigned to others |
| `list_all_tasks` | Admin: all tasks in school |
| `create_task` | Create and assign a new task |
| `get_task` | Fetch a single task |
| `update_task` | Admin or creator updates task details |
| `update_task_status` | Assignee updates task progress status |
| `list_inventory_assignments` | List equipment issued to staff |
| `assign_inventory` | Issue an inventory item to a staff member |
| `return_inventory` | Record a return of inventory |

---

## 6. API Endpoint Layer — hr.py (70 routes)

**File:** `app/api/v1/hr.py` (1,390 lines)  
**Router:** `APIRouter(prefix="/hr", tags=["HR"])`  
**Full URL base:** `https://yourdomain.com/api/v1/hr/`

Every endpoint is annotated below with:
- HTTP method + path
- Query/path parameters
- Request body schema
- Response schema
- Role requirement
- Which service method is called

---

### 6.1 Employment Statuses (3 routes)

Employment statuses are school-defined labels like "Permanent", "Contract",
"Probation" that categorise teacher employment types.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 1 | `GET` | `/employment-statuses` | — | `list[EmploymentStatusResponse]` | admin | `TeacherService.list_employment_statuses` |
| 2 | `POST` | `/employment-statuses` | `EmploymentStatusCreate` | `EmploymentStatusResponse` 201 | admin | `TeacherService.create_employment_status` |
| 3 | `PATCH` | `/employment-statuses/{status_id}` | `EmploymentStatusUpdate` | `EmploymentStatusResponse` | admin | `TeacherService.update_employment_status` |

**Query params — GET `/employment-statuses`:**
- `limit: int = Query(50, ge=1, le=200)`
- `offset: int = Query(0, ge=0)`

---

### 6.2 Teacher Management (10 routes)

Core CRUD for teachers. Teachers are linked to `profiles` (auth users) and
`employment_statuses`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 4 | `GET` | `/teachers` | — | `list[TeacherWithSubjectsResponse]` ✨ | any staff | `TeacherService.list_teachers_filtered` ✨ |
| 5 | `POST` | `/teachers` | `TeacherCreate` | `TeacherResponse` 201 | admin | `TeacherService.create_teacher` |
| 6 | `GET` | `/teachers/by-user/{user_id}` | — | `TeacherResponse` | any staff | `TeacherService.get_teacher_by_user_id` |
| 7 | `GET` | `/teachers/{teacher_id}` | — | `TeacherResponse` | any staff | `TeacherService.get_teacher` |
| 8 | `PATCH` | `/teachers/{teacher_id}` | `TeacherUpdate` | `TeacherResponse` | admin | `TeacherService.update_teacher` |
| 9 | `DELETE` | `/teachers/{teacher_id}` | — | `204 No Content` | admin | `TeacherService.delete_teacher` |
| 10 | `POST` | `/teachers/{teacher_id}/deactivate` | — | `TeacherResponse` | admin | `TeacherService.deactivate_teacher` |
| 11 | `POST` | `/teachers/{teacher_id}/reactivate` | — | `TeacherResponse` | admin | `TeacherService.reactivate_teacher` |
| 11a ✨ | `GET` | `/teachers/{teacher_id}/timetable` | — | `TeacherTimetableResponse` | any staff | `TeacherService.get_teacher_timetable` |
| 11b ✨ | `GET` | `/teachers/{teacher_id}/classes` | — | `list[TeacherClassResponse]` | any staff | `TeacherService.get_teacher_classes` |

✨ = new or changed in the 2026-03-10 enhancement pass

**Query params — GET `/teachers`:**
- `limit: int = Query(50, ge=1, le=200)`
- `offset: int = Query(0, ge=0)`
- `subject_id: int | None = Query(None)` ✨ — filter to teachers who teach this subject
- `is_active: bool | None = Query(None)` ✨ — filter by active status

**Query params — GET `/teachers/{teacher_id}/timetable`:** ✨
- `academic_year_id: int` (required)

**Query params — GET `/teachers/{teacher_id}/classes`:** ✨
- `academic_year_id: int` (required)

**Path param types:**
- `{user_id}` → `uuid.UUID` (the Supabase/auth user ID)
- `{teacher_id}` → `int` (the `teachers.teacher_id` PK)

> **Critical path ordering:** Route 6 (`/teachers/by-user/{user_id}`) is
> registered **before** route 7 (`/teachers/{teacher_id}`). The two new
> sub-resource routes (`/timetable`, `/classes`) are at depth 3 and cannot
> shadow depth-2 routes — no ordering risk.

---

### 6.2a Cross-Module Boundary Note (Timetable & Classes Routes) ✨

`GET /teachers/{teacher_id}/timetable` and `GET /teachers/{teacher_id}/classes`
both query tables owned by other modules (`timetable_slots`, `periods`,
`classes`, `subjects`). The HR module is **strictly forbidden** from importing
ORM models from those modules. Both endpoints use `sqlalchemy.text()` raw SQL
queries exclusively. This is verified by:

```
grep -r "from app.modules.timetable" app/modules/hr/  → 0 matches
grep -r "from app.modules.academic" app/modules/hr/   → 0 matches
```

---

### 6.3 Teacher Subject Assignments (4 routes)

Assign subjects from the school's subject catalogue to a specific teacher.
Stored in the `teacher_subjects` join table.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 12 | `GET` | `/teachers/{teacher_id}/subjects` | — | `list[TeacherSubjectResponse]` | any staff | `TeacherService.list_teacher_subjects` ✨ |
| 13 | `POST` | `/teachers/{teacher_id}/subjects` | `TeacherSubjectCreate` | `TeacherSubjectResponse` 201 | admin | `TeacherService.assign_subject` |
| 14 | `PATCH` | `/teachers/{teacher_id}/subjects/{assignment_id}` | `TeacherSubjectUpdate` | `TeacherSubjectResponse` | admin | `TeacherService.update_subject_assignment` |
| 15 | `DELETE` | `/teachers/{teacher_id}/subjects/{assignment_id}` | — | `204 No Content` | admin | `TeacherService.remove_subject_assignment` |

✨ = backed by a newly added service method

---

### 6.4 Shift Management (5 routes)

Shifts define working hours (e.g., "Morning 7am–3pm"). They are created by
admins and assigned to individual staff.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 16 | `GET` | `/shifts` | — | `list[StaffShiftResponse]` | any staff | `AttendanceService.list_shifts` |
| 17 | `POST` | `/shifts` | `StaffShiftCreate` | `StaffShiftResponse` 201 | admin | `AttendanceService.create_shift` |
| 18 | `PATCH` | `/shifts/{shift_id}` | `StaffShiftUpdate` | `StaffShiftResponse` | admin | `AttendanceService.update_shift` |
| 19 | `POST` | `/shifts/assign` | `ShiftAssignRequest` | `ShiftAssignmentResponse` 201 | admin | `AttendanceService.assign_shift` |
| 20 | `GET` | `/shifts/assignment/{user_id}` | — | `ShiftAssignmentResponse` | any staff | `AttendanceService.get_user_shift` |

> **Path ordering note:** Routes 19 and 20 use static sub-paths `/assign` and
> `/assignment/{user_id}` which do not conflict with the `{shift_id}` param
> routes above them. No ordering risk here.

---

### 6.5 Attendance (7 routes)

Records daily staff attendance. Supports self-service check-in/out plus
admin-driven manual corrections.

| # | Method | Path | Query params | Body | Response | Role | Service call |
|---|--------|------|-------------|------|----------|------|-------------|
| 21 | `POST` | `/attendance/check-in` | — | `CheckInRequest` | `StaffAttendanceResponse` | any staff | `AttendanceService.check_in` |
| 22 | `POST` | `/attendance/check-out` | — | `CheckOutRequest` | `StaffAttendanceResponse` | any staff | `AttendanceService.check_out` |
| 23 | `POST` | `/attendance/manual` | — | `ManualAttendanceRequest` | `StaffAttendanceResponse` 201 | admin | `AttendanceService.mark_attendance_manual` |
| 24 | `GET` | `/attendance/summary/daily` | `date` | — | `DailySummaryResponse` | admin | `AttendanceService.get_daily_summary` |
| 25 | `GET` | `/attendance/stats/monthly/{user_id}` | `year`, `month` | — | `MonthlyStatsResponse` | admin | `AttendanceService.get_monthly_stats` |
| 26 | `GET` | `/attendance/{user_id}/{date}` | — | — | `StaffAttendanceResponse` | any staff | `AttendanceService.get_attendance` |
| 27 | `GET` | `/attendance/{user_id}` | `limit`, `offset` | — | `list[StaffAttendanceResponse]` | any staff | `AttendanceService.list_attendance` |

**Detailed query parameters:**

- `GET /attendance/summary/daily` → `date: datetime.date = Query(...)`
- `GET /attendance/stats/monthly/{user_id}` → `year: int = Query(...)`, `month: int = Query(..., ge=1, le=12)`
- `GET /attendance/{user_id}` → `limit: int = Query(50, ge=1, le=200)`, `offset: int = Query(0, ge=0)`

> **Critical path ordering:** Routes 24 and 25 (`/attendance/summary/daily`,
> `/attendance/stats/monthly/{user_id}`) are registered **before** routes 26 and
> 27 (`/attendance/{user_id}/{date}`, `/attendance/{user_id}`). Without this,
> `"summary"` and `"stats"` would be parsed as user UUIDs and fail with 422.

---

### 6.6 Late Arrivals (2 routes)

`staff_late_arrivals` records are created automatically when a check-in is after
the shift start time. Admins can excuse them.

| # | Method | Path | Query params | Body | Response | Role | Service call |
|---|--------|------|-------------|------|----------|------|-------------|
| 28 | `GET` | `/late-arrivals` | `user_id?`, `limit`, `offset` | — | `list[StaffLateArrivalResponse]` | any (scoped) | `AttendanceService.list_late_arrivals` ✨ |
| 29 | `POST` | `/late-arrivals/{late_arrival_id}/excuse` | — | `ExcuseLateRequest` | `StaffLateArrivalResponse` | admin | `AttendanceService.excuse_late` |

**Role scoping in `list_late_arrivals`:**  
Non-admin callers: the `user_id` query param is silently **ignored** and
replaced with the caller's own user ID inside the service. Admin/super_admin
callers: `user_id` is optional — omit to see all school records.

---

### 6.7 Biometric Devices (4 routes)

Manages physical time-and-attendance hardware. All four endpoints are
admin-only.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 30 | `GET` | `/biometric/devices` | — | `list[BiometricDeviceResponse]` | admin | `BiometricService.list_devices` |
| 31 | `POST` | `/biometric/devices` | `BiometricDeviceCreate` | `BiometricDeviceResponse` 201 | admin | `BiometricService.create_device` |
| 32 | `PATCH` | `/biometric/devices/{device_id}` | `BiometricDeviceUpdate` | `BiometricDeviceResponse` | admin | `BiometricService.update_device` |
| 33 | `POST` | `/biometric/ingest` | `BiometricLogIngestRequest` | `BiometricProcessResult` | admin | `BiometricService.ingest_logs` |

**`BiometricLogIngestRequest` shape:**
```json
{
  "device_id": 3,
  "logs": [
    {
      "user_id": "uuid-of-staff",
      "biometric_user_id": "EMP0042",
      "log_timestamp": "2026-02-26T08:03:11Z",
      "direction": "in"
    }
  ]
}
```

**`BiometricProcessResult` response shape:**
```json
{
  "device_id": 3,
  "logs_processed": 47,
  "attendance_records_created": 0,
  "attendance_records_updated": 0,
  "errors": []
}
```

> `attendance_records_created` and `attendance_records_updated` are always `0`
> in the synchronous path. A background worker converts raw logs to attendance
> records asynchronously.

---

### 6.8 Leaves (7 routes)

Full leave management: apply, list, approve, reject, cancel.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 34 | `POST` | `/leaves` | `LeaveApplyRequest` | `StaffLeaveResponse` 201 | any staff | `LeaveAndDevelopmentService.apply_for_leave` |
| 35 | `GET` | `/leaves/me` | — | `list[StaffLeaveResponse]` | any staff | `LeaveAndDevelopmentService.list_my_leaves` |
| 36 | `GET` | `/leaves/pending` | — | `LeaveListResponse` | admin | `LeaveAndDevelopmentService.list_pending_leaves` |
| 37 | `GET` | `/leaves` | — | `LeaveListResponse` | admin | `LeaveAndDevelopmentService.list_all_leaves` |
| 38 | `GET` | `/leaves/{leave_id}` | — | `StaffLeaveResponse` | any staff | `LeaveAndDevelopmentService.get_leave` |
| 39 | `POST` | `/leaves/{leave_id}/approve` | `LeaveDecisionRequest` | `StaffLeaveResponse` | admin | `LeaveAndDevelopmentService.approve_leave` |
| 40 | `POST` | `/leaves/{leave_id}/reject` | `LeaveDecisionRequest` | `StaffLeaveResponse` | admin | `LeaveAndDevelopmentService.reject_leave` |
| 41 | `POST` | `/leaves/{leave_id}/cancel` | — | `StaffLeaveResponse` | any staff | `LeaveAndDevelopmentService.cancel_leave` |

> **Critical path ordering:** Routes 35 (`/leaves/me`) and 36
> (`/leaves/pending`) are registered **before** route 38 (`/leaves/{leave_id}`).
> Without this, FastAPI would try to parse `"me"` and `"pending"` as integer
> leave IDs.

**Query params — GET `/leaves/me`:** `limit`, `offset`  
**Query params — GET `/leaves/pending`:** `limit`, `offset`  
**Query params — GET `/leaves`:** `limit`, `offset`

---

### 6.9 Professional Development (3 routes)

Staff log their professional development activities (workshops, certifications,
conferences). Stored in `staff_professional_development`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 42 | `POST` | `/development` | `ProfessionalDevelopmentCreate` | `ProfessionalDevelopmentResponse` 201 | any staff | `LeaveAndDevelopmentService.log_development_activity` |
| 43 | `GET` | `/development` | — | `list[ProfessionalDevelopmentResponse]` | any staff | `LeaveAndDevelopmentService.list_development_activities` |
| 44 | `PATCH` | `/development/{activity_id}` | `ProfessionalDevelopmentUpdate` | `ProfessionalDevelopmentResponse` | any staff | `LeaveAndDevelopmentService.update_development_activity` |

**Query params — GET `/development`:** `user_id?` (admin sees any user; non-admin forced to own)

---

### 6.10 Feedback Cycles (4 routes)

Feedback cycles define a time window during which peer reviews are open.
Stored in `staff_feedback_cycles`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 45 | `GET` | `/feedback/cycles` | — | `list[FeedbackCycleResponse]` | any staff | `LeaveAndDevelopmentService.list_feedback_cycles` |
| 46 | `POST` | `/feedback/cycles` | `FeedbackCycleCreate` | `FeedbackCycleResponse` 201 | admin | `LeaveAndDevelopmentService.create_feedback_cycle` |
| 47 | `GET` | `/feedback/cycles/active` | — | `FeedbackCycleResponse` | any staff | `LeaveAndDevelopmentService.get_active_feedback_cycle` |
| 48 | `PATCH` | `/feedback/cycles/{cycle_id}` | `FeedbackCycleUpdate` | `FeedbackCycleResponse` | admin | `LeaveAndDevelopmentService.update_feedback_cycle` |

> **Critical path ordering:** Route 47 (`/feedback/cycles/active`) is registered
> **before** route 48 (`/feedback/cycles/{cycle_id}`). Without this, FastAPI
> would parse `"active"` as a cycle ID integer and fail with 422.

---

### 6.11 Staff Feedback (3 routes)

Individual feedback submissions between staff members. Stored in
`staff_feedback`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 49 | `POST` | `/feedback` | `FeedbackSubmitRequest` | `StaffFeedbackResponse` 201 | any staff | `LeaveAndDevelopmentService.submit_feedback` |
| 50 | `GET` | `/feedback/received` | — | `list[StaffFeedbackResponse]` | any staff | `LeaveAndDevelopmentService.get_feedback_received` |
| 51 | `GET` | `/feedback/given` | — | `list[StaffFeedbackResponse]` | any staff | `LeaveAndDevelopmentService.get_feedback_given` |

**Query params — GET `/feedback/received`:** `cycle_id?`  
**Query params — GET `/feedback/given`:** `cycle_id?`

---

### 6.12 Staff Wall (9 routes)

A social-media-style notice board for the staff. Posts, comments, likes, and
pinning. Stored across `staff_wall_posts`, `staff_wall_comments`,
`staff_wall_likes`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 52 | `GET` | `/wall` | — | `list[StaffWallPostSummary]` | any staff | `CollaborationService.list_wall_posts` |
| 53 | `POST` | `/wall` | `StaffWallPostCreate` | `StaffWallPostResponse` 201 | any staff | `CollaborationService.create_wall_post` |
| 54 | `GET` | `/wall/{post_id}` | — | `StaffWallPostResponse` | any staff | `CollaborationService.get_wall_post` |
| 55 | `PATCH` | `/wall/{post_id}` | `StaffWallPostUpdate` | `StaffWallPostResponse` | any staff | `CollaborationService.update_wall_post` |
| 56 | `DELETE` | `/wall/{post_id}` | — | `204 No Content` | any staff | `CollaborationService.delete_wall_post` |
| 57 | `POST` | `/wall/{post_id}/pin` | — | `StaffWallPostResponse` | admin | `CollaborationService.pin_wall_post` |
| 58 | `POST` | `/wall/{post_id}/comments` | `StaffWallCommentCreate` | `StaffWallCommentResponse` 201 | any staff | `CollaborationService.add_wall_comment` |
| 59 | `DELETE` | `/wall/comments/{comment_id}` | — | `204 No Content` | any staff | `CollaborationService.delete_wall_comment` |
| 60 | `POST` | `/wall/{post_id}/like` | — | `LikeToggleResponse` | any staff | `CollaborationService.toggle_like` |

**Query params — GET `/wall`:** `limit`, `offset`, `pinned_only?`

> **Path ordering nuance for route 59:** `DELETE /wall/comments/{comment_id}`
> uses a different second-level segment (`comments`) than `DELETE
> /wall/{post_id}`. FastAPI correctly distinguishes these because the
> `DELETE /wall/{post_id}` route only matches paths of exactly
> `/wall/<something>` (no third segment). No ordering issue, but the route is
> explicitly placed after the `{post_id}` group to be safe.

---

### 6.13 Staff Tasks (7 routes)

Task assignment system for inter-staff delegation. Stored in `staff_tasks`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 61 | `GET` | `/tasks/mine` | — | `list[StaffTaskResponse]` | any staff | `CollaborationService.list_my_tasks` |
| 62 | `GET` | `/tasks/assigned-by-me` | — | `list[StaffTaskResponse]` | any staff | `CollaborationService.list_assigned_tasks` |
| 63 | `GET` | `/tasks` | — | `TaskListResponse` | admin | `CollaborationService.list_all_tasks` |
| 64 | `POST` | `/tasks` | `StaffTaskCreate` | `StaffTaskResponse` 201 | any staff | `CollaborationService.create_task` |
| 65 | `GET` | `/tasks/{task_id}` | — | `StaffTaskResponse` | any staff | `CollaborationService.get_task` |
| 66 | `PATCH` | `/tasks/{task_id}` | `StaffTaskUpdate` | `StaffTaskResponse` | any staff | `CollaborationService.update_task` |
| 67 | `POST` | `/tasks/{task_id}/status` | `TaskStatusUpdateRequest` | `StaffTaskResponse` | any staff | `CollaborationService.update_task_status` |

**Query params — GET `/tasks/mine`:** `limit`, `offset`, `status?`  
**Query params — GET `/tasks/assigned-by-me`:** `limit`, `offset`, `status?`  
**Query params — GET `/tasks`:** `limit`, `offset`, `status?`, `assigned_to?`

> **Critical path ordering:** Routes 61 (`/tasks/mine`) and 62
> (`/tasks/assigned-by-me`) are registered **before** route 65
> (`/tasks/{task_id}`). Without this, `"mine"` and `"assigned-by-me"` would be
> parsed as integer task IDs.

---

### 6.14 Staff Inventory (3 routes)

Track physical items (laptops, projectors, chairs, etc.) issued to staff.
Stored in `staff_inventory_assignments`.

| # | Method | Path | Body | Response | Role | Service call |
|---|--------|------|------|----------|------|-------------|
| 68 | `GET` | `/inventory` | — | `list[StaffInventoryAssignmentResponse]` | any staff | `CollaborationService.list_inventory_assignments` |
| 69 | `POST` | `/inventory` | `InventoryAssignRequest` | `StaffInventoryAssignmentResponse` 201 | admin | `CollaborationService.assign_inventory` |
| 70 | `POST` | `/inventory/{assignment_id}/return` | `InventoryReturnRequest` | `StaffInventoryAssignmentResponse` | admin | `CollaborationService.return_inventory` |

**Query params — GET `/inventory`:** `user_id?`, `limit`, `offset`

---

## 7. Path Ordering Rules & Audit

FastAPI matches routes in **registration order**. A route with a path parameter
like `/{id}` will shadow any subsequent static routes at the same level. All
eight critical orderings were verified programmatically:

| Static path (must be first) | Shadowed param path | Result |
|-----------------------------|---------------------|--------|
| `GET /teachers/by-user/{user_id}` | `GET /teachers/{teacher_id}` | ✅ route index 5 < 8 |
| `GET /leaves/me` | `GET /leaves/{leave_id}` | ✅ route index 34 < 37 |
| `GET /leaves/pending` | `GET /leaves/{leave_id}` | ✅ route index 35 < 37 |
| `GET /feedback/cycles/active` | `PATCH /feedback/cycles/{cycle_id}` | ✅ route index 46 < 47 |
| `GET /tasks/mine` | `GET /tasks/{task_id}` | ✅ route index 60 < 65 |
| `GET /tasks/assigned-by-me` | `GET /tasks/{task_id}` | ✅ route index 61 < 65 |
| `GET /attendance/summary/daily` | `GET /attendance/{user_id}` | ✅ route index 23 < 26 |
| `GET /attendance/stats/monthly/{user_id}` | `GET /attendance/{user_id}` | ✅ route index 24 < 26 |

---

## 8. Dependency Injection Pattern

### File-level singletons
Declared once at the top of `hr.py`:

```python
_hr_module = Depends(require_module("hr"))   # module guard
_any_staff = Depends(get_current_user)        # any authenticated user
_admin     = Depends(require_role(["admin", "super_admin"]))
```

### Per-endpoint usage
```python
@router.get("/some-endpoint")
async def my_endpoint(
    db:      AsyncSession = Depends(get_db),   # always inline — per-request session
    user:    dict         = _any_staff,         # resolves get_current_user
    _module: dict         = _hr_module,         # runs module guard, return unused
) -> SomeSchema:
    svc = SomeService(session=db)
    return await svc.do_something(user)
```

### Why `get_db` is always inline
`Depends(get_db)` is placed inline in every endpoint (not as a singleton) because
the `AsyncSession` it yields is tied to the request lifecycle. Declaring it as
a module-level singleton would not cause a bug in FastAPI (FastAPI re-resolves
dependencies per request regardless), but inline placement makes the code's intent
unambiguous.

### Import paths
```python
from app.dependencies.auth        import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.db.session               import get_db
```

All three can also be imported from `app.dependencies` (re-export), but the
direct paths are used in `hr.py` for clarity.

---

## 9. Router Registration

**File:** `app/api/router.py`

```python
# Line 26 (in imports block)
from app.api.v1.hr import router as hr_router

# Line 54 (in include_router block)
api_router.include_router(hr_router, prefix="/v1", tags=["HR"])
```

**Resulting URL structure:**

```
/api          ← app-level prefix in app/main.py
 └── /v1      ← prefix in api_router.include_router(hr_router, prefix="/v1")
      └── /hr ← prefix inside hr.py: APIRouter(prefix="/hr")
           ├── /employment-statuses
           ├── /teachers
           ├── /shifts
           ├── /attendance
           ├── /late-arrivals
           ├── /biometric
           ├── /leaves
           ├── /development
           ├── /feedback
           ├── /wall
           ├── /tasks
           └── /inventory
```

**Full base URL example:** `https://api.acadionai.com/api/v1/hr/teachers`

---

## 10. Validation Summary

All files passed every validation check:

### Syntax validation
```
✅  app/api/v1/hr.py
✅  app/modules/hr/services/biometric_service.py
✅  app/modules/hr/services/teacher_service.py
✅  app/modules/hr/services/attendance_service.py
✅  app/modules/hr/services/__init__.py
✅  app/api/router.py
✅  app/modules/hr/schemas/teacher.py          (2026-03-10 ✨)
✅  app/modules/hr/schemas/__init__.py          (2026-03-10 ✨)
✅  app/modules/hr/repositories.py             (2026-03-10 ✨)
```
*(validated via `python -c "import ast; ast.parse(open(f).read())"` for each file)*

### Route count
```
70 original routes + 2 new routes (2026-03-10) = 72 routes
```

### Dependency completeness
```
[OK]  get_current_user imported
[OK]  require_role imported
[OK]  require_module imported
[OK]  get_db imported
[OK]  AsyncSession imported
[OK]  module guard singleton defined
[OK]  any-staff singleton defined
[OK]  admin singleton defined
```

### Service instantiation counts
```
AttendanceService:         14 instantiations
BiometricService:           4 instantiations
CollaborationService:      19 instantiations
LeaveAndDevelopmentService: 18 instantiations
TeacherService:            17 instantiations  (was 15 — +2 for new routes)
                           ──
Total:                     72  (= route count ✓)
```

### Path ordering
All 8 original critical pairs verified — static routes all precede their
parameterised counterparts. The 2 new routes use depth-3 paths and do not
create any new ordering risks.

---

## 11. Known Lint Warnings (Non-Critical)

All 70 endpoints produce a **B008 / Pylance** warning:
```
Do not perform function calls in default argument values
```
This fires on patterns like:
```python
user: dict = _any_staff   # where _any_staff = Depends(get_current_user)
```

**This is expected and correct FastAPI idiom.** The same pattern is used in
every other router in this codebase (e.g., `app/api/v1/academic.py`). The
warning is a false positive from flake8's B008 rule and Pylance — FastAPI's
dependency injection system is specifically designed to use `Depends()` in
default argument positions.

If you want to suppress these without changing behaviour, add `# noqa: B008`
to each `Depends()` call, or add `B008` to the `ignore` list in `pyproject.toml`:
```toml
[tool.ruff.lint]
ignore = ["S101", "B008"]
```

---

## 12. Database Tables Touched

| Table | Module feature | Operations |
|-------|---------------|-----------|
| `employment_statuses` | Employment status management | SELECT, INSERT, UPDATE |
| `teachers` | Teacher CRUD | SELECT, INSERT, UPDATE, DELETE |
| `teacher_subjects` | Subject assignment | SELECT, INSERT, UPDATE, DELETE |
| `staff_shifts` | Shift templates | SELECT, INSERT, UPDATE |
| `staff_shift_assignments` | Shift-to-user mapping | SELECT, INSERT |
| `staff_attendance` | Daily punch records | SELECT, INSERT, UPDATE |
| `staff_late_arrivals` | Late arrival records | SELECT, UPDATE |
| `biometric_devices` | Device registry | SELECT, INSERT, UPDATE |
| `biometric_logs` | Raw punch logs | SELECT, INSERT (bulk) |
| `staff_leaves` | Leave requests | SELECT, INSERT, UPDATE |
| `staff_professional_development` | PD activity log | SELECT, INSERT, UPDATE |
| `staff_feedback_cycles` | Feedback periods | SELECT, INSERT, UPDATE |
| `staff_feedback` | Peer feedback submissions | SELECT, INSERT |
| `staff_wall_posts` | Wall posts | SELECT, INSERT, UPDATE, DELETE |
| `staff_wall_comments` | Post comments | SELECT, INSERT, DELETE |
| `staff_wall_likes` | Post likes | SELECT, INSERT, DELETE |
| `staff_tasks` | Task assignments | SELECT, INSERT, UPDATE |
| `staff_inventory_assignments` | Equipment issuance | SELECT, INSERT, UPDATE |

---

## 13. Extension Points

### Adding a new endpoint
1. Add a service method to the appropriate service file
2. Create or reuse a schema in `app/modules/hr/schemas/`
3. Add the `@router.xxx` handler in `hr.py` following the thin-API pattern
4. **Check path ordering** if the new path might shadow an existing `/{id}` route

### Adding a new service
1. Create `app/modules/hr/services/your_service.py`
2. Export from `app/modules/hr/services/__init__.py`
3. Import in `hr.py`

### Enabling the HR module for a school
The `require_module("hr")` guard queries `school_modules` where
`school_id = <caller's school>` AND `slug = "hr"` AND `is_enabled = true`.
Insert this row to unlock the module for a school:

```sql
INSERT INTO school_modules (school_id, slug, is_enabled)
VALUES (<school_id>, 'hr', true);
```

### Background worker for biometric log processing
`POST /biometric/ingest` stores raw logs in `biometric_logs` with
`processed = false`. A worker (Celery/ARQ task) should periodically:
1. Query `biometric_logs WHERE processed = false`
2. Pair `in`/`out` punches to create/update `staff_attendance` records
3. Flag `processed = true` on each log row
4. Return real counts via a separate status API

---

*This document was auto-generated and manually verified against the implementation on 2026-02-26.*
