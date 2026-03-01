# HR Module — Service Layer

## Table of Contents

1. [Overview](#overview)
2. [Architecture Position](#architecture-position)
3. [Files in This Directory](#files-in-this-directory)
4. [Mandatory Architecture Rules](#mandatory-architecture-rules)
5. [Constructor Pattern & Dependency Injection](#constructor-pattern--dependency-injection)
6. [current_user Contract](#current_user-contract)
7. [Exception Catalogue](#exception-catalogue)
8. [Repository Bug Fixed During This Work](#repository-bug-fixed-during-this-work)
9. [teacher_service.py — TeacherService](#teacher_servicepy--teacherservice)
10. [attendance_service.py — AttendanceService](#attendance_servicepy--attendanceservice)
11. [leave_service.py — LeaveAndDevelopmentService](#leave_servicepy--leaveanddevelopmentservice)
12. [collaboration_service.py — CollaborationService](#collaboration_servicepy--collaborationservice)
13. [__init__.py — Public Surface](#__init__py--public-surface)
14. [Cross-Cutting Decisions](#cross-cutting-decisions)
15. [Known Limitations & Future Work](#known-limitations--future-work)

---

## Overview

This directory contains the **service layer** for the HR module (Module 9) of AcadionAI. Services sit between the API router layer and the repository layer. They are the sole owners of:

- **Business rules** — what is allowed vs. forbidden in domain terms
- **Transaction boundaries** — every `session.commit()` in the HR module lives here
- **Permission enforcement** — role checks happen before any DB call
- **ORM → Pydantic conversion** — repositories return ORM objects; services return Pydantic schemas

Repositories never commit. Endpoints never contain business logic. Services are the only layer that does both.

---

## Architecture Position

```
HTTP Request
     │
     ▼
┌─────────────────────┐
│   API Router / v1   │  ← validates request schema, extracts current_user
└─────────────────────┘
     │  calls
     ▼
┌─────────────────────┐
│   Service Layer     │  ← THIS DIRECTORY — business rules, commits, permission checks
└─────────────────────┘
     │  calls
     ▼
┌─────────────────────┐
│  Repository Layer   │  ← only flush(), returns ORM objects, no business logic
└─────────────────────┘
     │  calls
     ▼
┌─────────────────────┐
│   SQLAlchemy ORM    │  ← async sessions, PostgreSQL via asyncpg
└─────────────────────┘
```

---

## Files in This Directory

| File | Class | Lines | Purpose |
|------|-------|-------|---------|
| `teacher_service.py` | `TeacherService` | 485 | Teacher CRUD, employment statuses, subject assignments |
| `attendance_service.py` | `AttendanceService` | 508 | Shift CRUD, check-in/out, manual attendance, stats |
| `leave_service.py` | `LeaveAndDevelopmentService` | 590 | Leave workflow, PD activities, feedback cycles, 360° feedback |
| `collaboration_service.py` | `CollaborationService` | 737 | Wall posts, comments, likes, tasks, inventory |
| `__init__.py` | — | 20 | Re-exports all four service classes |
| `README.md` | — | — | This file |

**Total: 56 public service methods** across 4 service classes.

---

## Mandatory Architecture Rules

These rules are enforced in every method across all four service files. Violating any of them is a bug, not a style issue.

### RULE 1 — Commit Pattern
`await session.commit()` is called **exactly once per mutating method, at the very end**, after all repository calls. No manual `rollback()` is ever called — SQLAlchemy's session lifecycle handles cleanup when exceptions propagate. Read-only methods (list, get) never call commit.

```python
# Correct pattern — ALL mutations end like this:
await self.repo.do_something(...)
await self.session.commit()
return SomeSchema.model_validate(result)
```

### RULE 2 — school_id Source
`school_id` is **always and exclusively** read from `current_user["school_id"]`. It is never accepted as a raw integer from an endpoint parameter. This enforces multi-tenant isolation — a user can never accidentally (or maliciously) operate on another school's data.

```python
# Every service method starts like this:
school_id: int = current_user["school_id"]
```

### RULE 3 — ORM Objects In, Schemas Out
Repositories return ORM model instances. Services convert them to Pydantic response schemas using `SchemaClass.model_validate(orm_instance)`. Endpoints receive Pydantic schemas, never SQLAlchemy ORM objects. This prevents accidental lazy-loading in async contexts and maintains a clean API contract.

```python
return TeacherResponse.model_validate(teacher)  # ✓
return teacher  # ✗ — never return raw ORM
```

### RULE 4 — Permission Check Before DB Call
Role checks happen as the **first thing** in any permission-gated method, before any `await` call. If the user lacks the required role, we raise immediately and save a round-trip to the database.

```python
if role not in ("admin", "super_admin"):
    raise InsufficientPermissionsError(required_role="admin", user_role=role)
# Only now do we touch the database:
shift = await self.repo.get_shift(school_id, shift_id)
```

### RULE 5 — ResourceNotFoundError at the Service Layer
Repositories return `None` when a record is not found. Services are responsible for converting `None` into `ResourceNotFoundError`. Repositories do not raise `NotFoundError` (except in one legacy case in `add_comment` noted below).

### RULE 6 — No Redis in HR Services
HR data (attendance, tasks, wall posts) changes multiple times per day. No caching is applied. No `RedisClient` is imported or used in any HR service file.

### RULE 7 — Partial Update via model_dump(exclude_unset=True)
All update methods use Pydantic's `model_dump(exclude_unset=True)` to collect only the fields that were explicitly provided in the request body. Fields not sent are never overwritten with `None`.

```python
updates = data.model_dump(exclude_unset=True)
if not updates:
    return SomeSchema.model_validate(existing)  # no-op shortcut
```

### RULE 8 — Structured INFO Logging on Every Mutation
Every method that writes to the database logs at INFO level using a structured format:

```
HR::<ServiceClass>::<method_name> school_id=<int> user_id=<uuid> [additional context]
```

Example:
```
HR::AttendanceService::check_in school_id=42 user_id=abc-123 is_late=True
```

---

## Constructor Pattern & Dependency Injection

All four services share an identical constructor signature:

```python
class SomeService:
    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = SomeRepository(session)
```

**Key decisions:**
- `__slots__` is used to prevent accidental attribute additions and reduce per-instance memory overhead.
- The service constructs its own repository from the session. Repositories do not need to be injected separately by the endpoint layer — the endpoint only injects the `AsyncSession`.
- `AsyncSession` is imported inside `TYPE_CHECKING` to avoid circular imports at runtime (the type annotation is only needed for static analysis).
- Services are constructed **per-request** at the endpoint layer. They are not singletons.

---

## current_user Contract

All service methods accept `current_user: dict[str, Any]`. This dict is populated by the FastAPI dependency at the auth layer and is guaranteed to contain the following keys:

| Key | Type | Description |
|-----|------|-------------|
| `"user_id"` | `str` (UUID string) | The authenticated user's UUID — must be cast with `UUID(current_user["user_id"])` when passed to repos |
| `"school_id"` | `int` | The school this user belongs to — always the source of truth for tenant isolation |
| `"role"` | `str` | One of `"admin"`, `"super_admin"`, `"teacher"`, `"staff"` |

**Why dict, not a typed dataclass?** The codebase's existing services (verified during pre-flight audit) use `dict[str, Any]` for `current_user`. This convention is followed for consistency.

---

## Exception Catalogue

The following exceptions from `app.core.exceptions` are used across all service files:

| Exception Class | When Raised | HTTP Equivalent |
|-----------------|-------------|-----------------|
| `ResourceNotFoundError(resource_type, resource_id)` | Repository returns `None` for a required record | 404 Not Found |
| `DuplicateResourceError(resource_type, conflicting_field)` | Attempting to create a record that already exists | 409 Conflict |
| `InsufficientPermissionsError(required_role, user_role)` | User's role is not in the allowed set | 403 Forbidden |
| `InvalidDataError(message)` | Business rule violation (wrong status, overlap, idempotency guard) | 422 Unprocessable Entity |

`InvalidDataError` is used broadly as the "business rule violation" exception because no separate `BusinessRuleViolationError` was found in `app.core.exceptions` during the pre-flight audit — `InvalidDataError` maps cleanly to this purpose.

---

## Repository Bug Fixed During This Work

Before writing the service layer, a real architectural bug was identified and fixed in `repositories.py`:

**File:** `app/modules/hr/repositories.py`
**Method:** `CollaborationRepository.toggle_like()`
**Bug:** The `DELETE` statement that removes a like from the `StaffWallLike` table was missing `school_id` in its `WHERE` clause. The `SELECT` that checks for an existing like correctly filtered on `school_id`, but the `DELETE` did not.

**Buggy code:**
```python
del_stmt = (
    delete(StaffWallLike)
    .where(StaffWallLike.post_id == post_id)
    .where(StaffWallLike.user_id == user_id)
    # school_id MISSING — violates R2
)
```

**Fixed code:**
```python
del_stmt = (
    delete(StaffWallLike)
    .where(StaffWallLike.school_id == school_id)  # ← ADDED
    .where(StaffWallLike.post_id == post_id)
    .where(StaffWallLike.user_id == user_id)
)
```

While the composite PK `(post_id, user_id)` makes a cross-school delete practically impossible, the architecture contract requires `school_id` in every mutation's WHERE clause on school-scoped tables. The fix is one line.

---

## teacher_service.py — TeacherService

**Repository used:** `TeacherRepository`
**Schema imports:** `TeacherCreate`, `TeacherUpdate`, `TeacherResponse`, `TeacherSummary`, `TeacherListResponse`, `TeacherSubjectCreate`, `TeacherSubjectUpdate`, `TeacherSubjectResponse`, `EmploymentStatusCreate`, `EmploymentStatusUpdate`, `EmploymentStatusResponse`

### Teacher — Read Methods

#### `list_teachers(current_user, *, limit, offset) → TeacherListResponse`
Returns a paginated list of all active, non-soft-deleted teachers for the school.

- Calls `repo.count(school_id=..., filters={"is_active": True})` for the total count.
- Calls `repo.list_active(school_id, limit, offset)` for the page.
- Each `Teacher` ORM is converted to `TeacherSummary.model_validate(t)` (lightweight, no subjects loaded).
- Returns `TeacherListResponse(total, limit, offset, items)`.
- No role restriction — any authenticated user in the school can list teachers.

#### `get_teacher(teacher_id, current_user) → TeacherResponse`
Returns full teacher detail including eagerly-loaded subjects.

- Uses `repo.get_with_subjects(school_id, teacher_id)` — a single query that uses `selectinload` to load `Teacher.subjects` in one extra SQL query, avoiding N+1.
- Raises `ResourceNotFoundError("Teacher", str(teacher_id))` if not found.
- No role restriction.

#### `get_teacher_by_user_id(user_id, current_user) → TeacherResponse`
Looks up a teacher by their authentication `user_id` (the UUID from the auth system, not the teacher primary key).

- Uses `repo.get_by_user_id(school_id, user_id)`.
- Raises `ResourceNotFoundError("Teacher", str(user_id))` if not found.

### Teacher — Write Methods

#### `create_teacher(data: TeacherCreate, current_user) → TeacherResponse`
Creates a new teacher profile.

**Business rules enforced:**
1. **Duplicate check:** Calls `repo.exists_by(school_id=school_id, user_id=data.user_id)`. If a teacher with this `user_id` already exists in the school, raises `DuplicateResourceError("Teacher", "user_id")`. This guard runs before the INSERT to provide a clear error — not relying on a DB constraint violation.
2. `school_id` is injected from `current_user["school_id"]`, not from the request body.
3. Uses `data.model_dump(exclude_unset=True)` so only explicitly-provided fields are written.
4. After `session.commit()`, re-fetches via `get_with_subjects()` to return full detail including the (empty at creation) subjects list.

#### `update_teacher(teacher_id, data: TeacherUpdate, current_user) → TeacherResponse`
Partial update on teacher fields.

**Business rules enforced:**
1. Fetch-first: verifies the teacher exists in this school before updating. Raises `ResourceNotFoundError` if not.
2. No-op shortcut: if `exclude_unset=True` yields an empty dict (nothing was sent), returns current state immediately without hitting the DB again.
3. `user_id` cannot be updated — it's excluded from the `TeacherUpdate` schema by design.
4. After commit, re-fetches with `get_with_subjects` for consistency.

#### `deactivate_teacher(teacher_id, current_user) → TeacherResponse`
Sets `is_active=False` on a teacher without soft-deleting.

**Business rules enforced:**
1. **Role check first:** `role not in ("admin", "super_admin")` → `InsufficientPermissionsError`.
2. Fetch-first existence check.
3. **Idempotency guard:** if `teacher.is_active` is already `False`, raises `InvalidDataError("Teacher is already inactive")`. Prevents pointless double-writes.
4. Calls `repo.deactivate()` which sets the flag and flushes.
5. Commits and returns the updated teacher.

#### `reactivate_teacher(teacher_id, current_user) → TeacherResponse`
Sets `is_active=True`. Mirrors `deactivate_teacher` exactly with the inverse idempotency guard (`"Teacher is already active"`).

#### `delete_teacher(teacher_id, current_user) → None`
Soft-deletes a teacher (sets `deleted_at` timestamp via `BaseRepository.delete()`).

**Business rules enforced:**
1. Role check: admin/super_admin only.
2. Fetch-first existence check.
3. Soft delete — the record is not removed from the DB, just marked as deleted.
4. Returns `None` (204 No Content intent).

### Employment Status Methods

Employment statuses are lookup values (e.g., "Full-time", "Part-time", "Contract") configured per school. They are admin-managed reference data.

#### `list_employment_statuses(current_user) → list[EmploymentStatusResponse]`
Returns all statuses for the school. No role restriction.

#### `create_employment_status(data: EmploymentStatusCreate, current_user) → EmploymentStatusResponse`
Admin only. Creates a new status. `IntegrityError` from the repo is translated to `DuplicateResourceError` (handled inside `repo.create_status`).

#### `update_employment_status(status_id, data: EmploymentStatusUpdate, current_user) → EmploymentStatusResponse`
Admin only. Partial update. Raises `ResourceNotFoundError` if `repo.update_status` returns `None`.

### Teacher Subject Methods

`TeacherSubject` is a join-table entity with extra fields: `proficiency_level`, `years_teaching_subject`, `certification_number`, and the critical `is_primary` flag.

#### `assign_subject(teacher_id, data: TeacherSubjectCreate, current_user) → TeacherSubjectResponse`
Assigns a subject to a teacher.

**Business rules enforced:**
1. Verifies teacher exists in the school (separate from the repo's internal check).
2. **Duplicate subject check:** calls `repo.get_subjects(school_id, teacher_id)` and iterates the list, comparing `sub.subject_id == data.subject_id`. Raises `DuplicateResourceError("TeacherSubject", "subject_id")` if found. This service-level check gives a cleaner error than relying on a DB constraint.
3. If `data.is_primary=True`, the repository internally clears `is_primary` on all existing assignments before inserting — ensuring at most one primary subject per teacher at all times.

#### `update_subject_assignment(teacher_id, assignment_id, data: TeacherSubjectUpdate, current_user) → TeacherSubjectResponse`
Updates a teacher's subject record. Raises `ResourceNotFoundError` if the assignment doesn't exist or doesn't belong to a teacher in this school.

#### `remove_subject_assignment(teacher_id, assignment_id, current_user) → None`
Removes a subject assignment.

**Business rule enforced — the "last subject" guard:**
1. Fetches all of the teacher's subjects.
2. Finds the target assignment in the list.
3. If the target is `is_primary=True` AND it is the only subject (list length == 1), raises `InvalidDataError("Cannot remove the only subject assignment. Assign another subject first.")`.
4. This prevents a teacher from having zero subjects after removal of their sole primary assignment.

---

## attendance_service.py — AttendanceService

**Repository used:** `AttendanceRepository`
**Schema imports:** `StaffShiftCreate`, `StaffShiftUpdate`, `StaffShiftResponse`, `ShiftAssignRequest`, `ShiftAssignmentResponse`, `StaffAttendanceResponse`, `ManualAttendanceRequest`, `DailySummaryResponse`, `MonthlyStatsResponse`, `ExcuseLateRequest`, `StaffLateArrivalResponse`

### Shift Methods

#### `list_shifts(current_user) → list[StaffShiftResponse]`
Returns all shift templates for the school ordered by name. No role restriction.

#### `create_shift(data: StaffShiftCreate, current_user) → StaffShiftResponse`
Admin only. Creates a new shift template.

- If `data.is_default=True`, the repository internally clears `is_default` on all existing shifts in the same transaction before inserting. This guarantees at most one default shift per school at all times.
- The service does not need to handle this logic — it calls `repo.create_shift()` which owns the constraint.

#### `update_shift(shift_id, data: StaffShiftUpdate, current_user) → StaffShiftResponse`
Admin only. Partial update on a shift. Same `is_default` clearing logic applies if `is_default=True` is sent.

Raises `ResourceNotFoundError` if `repo.update_shift` returns `None`.

#### `assign_shift(data: ShiftAssignRequest, current_user) → ShiftAssignmentResponse`
Assigns (or reassigns) a staff member to a shift via an UPSERT. Any authenticated user can trigger this (e.g., self-service), but in practice the endpoint layer may restrict it to admins.

**Business rule enforced:** before performing the UPSERT, verifies that `data.shift_id` belongs to this school via `repo.get_shift(school_id, data.shift_id)`. Without this check, a user could assign themselves to a shift from another school if they somehow knew its ID.

#### `get_user_shift(user_id, current_user) → ShiftAssignmentResponse | None`
Returns `None` if the user has no shift assigned. Does not raise `ResourceNotFoundError` — the absence of a shift assignment is a valid state (the service returns `None` and the endpoint returns a 200 with null or a 404, depending on router design).

### Attendance — Self Check-in / Check-out

These methods implement the core attendance workflow for staff members recording their own attendance via the mobile/web app.

#### `check_in(current_user, check_in_time=None) → StaffAttendanceResponse`
A staff member marks their own check-in.

**Algorithm (in order):**
1. `today = dt.datetime.now(tz=dt.UTC).date()` — always UTC date.
2. `check_in_time` defaults to `dt.datetime.now(tz=dt.UTC)` if not provided.
3. `get_or_create_attendance(school_id, user_id, today)` — returns `(record, created: bool)`. If the record already existed, `created=False`.
4. **Idempotency guard:** if `not created and record.check_in_time is not None` → `InvalidDataError("Already checked in for today")`.
5. **Lateness computation:** fetches the user's shift assignment. If assigned:
   - `shift_start = datetime.combine(today, shift.start_time, tzinfo=dt.UTC)`
   - `grace_end = shift_start + timedelta(minutes=shift.grace_period_minutes)`
   - `is_late = check_in_time > grace_end`
   - `late_minutes = max(0, int((check_in_time - grace_end).total_seconds() / 60))` if late
6. Updates the attendance record: `check_in_time`, `status="present"`, `is_late`, `late_minutes`, `attendance_mode="app"`.
7. If late, also creates a `StaffLateArrival` record via `repo.create_late_arrival()`.
8. Single `session.commit()` commits both the attendance update and the late arrival record atomically.
9. Re-fetches the record and returns `StaffAttendanceResponse.model_validate(record)`.

#### `check_out(current_user, check_out_time=None) → StaffAttendanceResponse`
A staff member marks their own check-out.

**Business rules enforced:**
1. **No check-in guard:** if `record is None or record.check_in_time is None` → `InvalidDataError("No check-in found for today")`.
2. **Already checked-out guard:** if `record.check_out_time is not None` → `InvalidDataError("Already checked out for today")`.
3. **Time order guard:** if `check_out_time <= record.check_in_time` → `InvalidDataError("Check-out time must be after check-in time")`.
4. **Half-day computation:** `duration_minutes = (check_out_time - check_in_time).total_seconds() / 60`. If the user has a shift and `duration_minutes < shift.half_day_late_minutes`, the status is updated to `"half_day"` instead of `"present"`.

### Attendance — Admin Methods

#### `mark_attendance_manual(data: ManualAttendanceRequest, current_user) → StaffAttendanceResponse`
Admin override for marking any user's attendance on any date.

- Role check first.
- Uses `get_or_create_attendance` so it works for both creating a record (e.g., retroactive absence marking) and overriding an existing one.
- Sets `attendance_mode="manual"` to distinguish from `"app"` (self-service) and `"biometric"` (device-reported).

### Attendance — Query / Aggregation Methods

#### `get_attendance(user_id, date, current_user) → StaffAttendanceResponse`
Raises `ResourceNotFoundError` if no attendance record exists for the user/date combination.

#### `list_attendance(user_id, start_date, end_date, current_user) → list[StaffAttendanceResponse]`
Returns attendance records for a date range.

**Business rule:** non-admin users can only query their own records. If `user_id` is provided and is different from `current_user["user_id"]` and the caller is not admin, raises `InsufficientPermissionsError`.

#### `get_daily_summary(date, current_user) → DailySummaryResponse`
Computes a school-wide daily summary by calling `repo.get_daily_attendance()` (up to 200 records) and aggregating in Python:

```
present_count, absent_count, half_day_count, on_leave_count, holiday_count, total_staff
```

This is deliberately done in Python rather than SQL to keep the repository simple. For schools with > 200 staff, the `limit` on `get_daily_attendance` should be raised.

#### `get_monthly_stats(user_id, month, year, current_user) → MonthlyStatsResponse`
Computes a personal monthly summary. Non-admin users can only view their own stats (same ownership check as `list_attendance`).

Aggregates in Python from raw attendance records:
- `present_days`, `absent_days`, `half_days`, `on_leave_days`
- `late_days` (from `record.is_late`)
- `total_work_hours` (from `record.work_duration_minutes`, summed and divided by 60, rounded to 2 decimal places)

### Late Arrival

#### `excuse_late(late_arrival_id, data: ExcuseLateRequest, current_user) → StaffLateArrivalResponse`
Admin only. Marks a late arrival record as excused with an optional reason.

Raises `ResourceNotFoundError` if the record doesn't exist or doesn't belong to this school.

---

## leave_service.py — LeaveAndDevelopmentService

**Repository used:** `LeaveAndDevelopmentRepository`
**Schema imports:** `LeaveApplyRequest`, `LeaveDecisionRequest`, `LeaveListResponse`, `StaffLeaveResponse`, `StaffLeaveSummary`, `ProfessionalDevelopmentCreate`, `ProfessionalDevelopmentUpdate`, `ProfessionalDevelopmentResponse`, `FeedbackCycleCreate`, `FeedbackCycleUpdate`, `FeedbackCycleResponse`, `FeedbackSubmitRequest`, `StaffFeedbackResponse`

### Leave Workflow

The leave lifecycle follows a strict state machine:

```
(created) → pending → approved → (terminal)
                    → rejected → (terminal)
                    → cancelled → (terminal)
```

Only `pending` leaves can be acted on. Any attempt to approve/reject/cancel a non-pending leave raises `InvalidDataError`.

#### `apply_for_leave(data: LeaveApplyRequest, current_user) → StaffLeaveResponse`
A staff member submits a leave request.

**Business rule — overlap detection:**
1. Fetches all existing leaves for this user (up to 500).
2. For each leave with status `"pending"` or `"approved"`, checks for date overlap:
   ```python
   leave.start_date <= data.end_date AND leave.end_date >= data.start_date
   ```
   This is the standard interval overlap formula. If any overlap is found, raises `InvalidDataError("You already have a leave request covering this date range")`.
3. Only after passing the overlap check, creates the leave record via `repo.create_leave()`.
4. `user_id` is always `current_user["user_id"]` — users can only apply for their own leave.

#### `get_leave(leave_id, current_user) → StaffLeaveResponse`
Fetches a single leave record.

**Business rule:** non-admin users can only view their own leaves. If `leave.user_id != caller_id` and the role is not admin, raises `InsufficientPermissionsError`.

#### `list_my_leaves(current_user, status=None, *, limit, offset) → LeaveListResponse`
Returns paginated leaves belonging to the current user. Uses `repo.count_leaves` for total and `repo.list_leaves` for the page, returning `LeaveListResponse(total, limit, offset, items)`.

#### `list_all_leaves(current_user, user_id=None, status=None, *, limit, offset) → LeaveListResponse`
Admin only. Lists all leaves for the school with optional `user_id` and `status` filters.

#### `approve_leave(leave_id, data: LeaveDecisionRequest, current_user) → StaffLeaveResponse`
Admin only.

**Business rules enforced:**
1. Role check first.
2. Fetch-first existence check.
3. Status guard: `leave.status != "pending"` → `InvalidDataError("Leave request is not in pending status. Current status: {leave.status}")`.
4. Calls `repo.update_leave_status(status="approved", approved_by=current_user["user_id"], approved_at=now())`.
5. `approved_by` and `approved_at` are injected by the service — the endpoint never supplies these fields.

#### `reject_leave(leave_id, data: LeaveDecisionRequest, current_user) → StaffLeaveResponse`
Admin only. Identical logic to `approve_leave` but sets `status="rejected"`.

#### `cancel_leave(leave_id, current_user) → StaffLeaveResponse`
A staff member cancels their own pending leave.

**Business rules enforced:**
1. **Ownership check:** `leave.user_id != caller_id` → `InsufficientPermissionsError(required_role="owner")`. Only the leave owner can cancel — admins cannot cancel on behalf of staff.
2. **Status guard:** must be `"pending"`. If `"approved"` or `"rejected"`, raises `InvalidDataError("Only pending leave requests can be cancelled")`.
3. Reuses `repo.update_leave_status` with `status="cancelled"`.

### Professional Development

`StaffProfessionalDevelopment` tracks training, courses, certifications, and other career development activities logged by staff.

#### `log_development_activity(data: ProfessionalDevelopmentCreate, current_user) → ProfessionalDevelopmentResponse`
Creates a PD activity record.

- `user_id` is always `current_user["user_id"]` — users can only log for themselves.
- Uses `**data.model_dump(exclude_unset=True)` to pass all provided fields to `repo.create_development`.

#### `list_development_activities(current_user, user_id=None, *, limit, offset) → list[ProfessionalDevelopmentResponse]`
Non-admin users can only list their own activities. Admin can query any user by passing `user_id`.

If `user_id` is not provided, defaults to `current_user["user_id"]`.

#### `update_development_activity(activity_id, data: ProfessionalDevelopmentUpdate, current_user) → ProfessionalDevelopmentResponse`
Updates a PD activity.

**Business rule — ownership check:**
1. Fetches all PD activities for the school (up to 500) to find the target by `id`.
2. If the target's `user_id` doesn't match `caller_id` and the caller is not admin, raises `InsufficientPermissionsError`.
3. This fetch-to-check pattern avoids exposing a `get_development(school_id, dev_id)` method that doesn't exist on the repository. A dedicated `get_development` repo method would be cleaner — noted as future work.

### Feedback Cycles & 360° Feedback

Feedback cycles are time-bounded windows (defined by `start_date` and `end_date`) during which staff can submit peer reviews. Only one cycle can be `is_active=True` at a time (enforced at the repository level).

#### `create_feedback_cycle(data: FeedbackCycleCreate, current_user) → FeedbackCycleResponse`
Admin only. Creates a new cycle.

#### `list_feedback_cycles(current_user, *, limit, offset) → list[FeedbackCycleResponse]`
Returns all cycles for the school. No role restriction.

#### `get_active_feedback_cycle(current_user) → FeedbackCycleResponse`
Returns the current active cycle. Raises `ResourceNotFoundError("FeedbackCycle", "active")` if none exists.

#### `update_feedback_cycle(cycle_id, data: FeedbackCycleUpdate, current_user) → FeedbackCycleResponse`
Admin only. Raises `ResourceNotFoundError` if cycle not found.

#### `submit_feedback(data: FeedbackSubmitRequest, current_user) → StaffFeedbackResponse`
Submits a 360-degree feedback entry.

**Business rules enforced (in order):**
1. Verifies the cycle exists and belongs to this school (`repo.get_feedback_cycle`).
2. **Active cycle guard:** `not cycle.is_active` → `InvalidDataError("Feedback cycle is not active")`. Feedback cannot be submitted to a closed cycle.
3. **Self-feedback constraint:** if `data.feedback_type == "self"` but `data.reviewee_id != current_user["user_id"]` → `InvalidDataError("Self-feedback must be submitted for yourself")`.
4. **reviewer_id injection:** `reviewer_id` is **always** `current_user["user_id"]`. The request body cannot supply or override this field. This is a critical security invariant — you cannot submit feedback as someone else.
5. **Duplicate handling:** if `repo.submit_feedback` raises `DuplicateResourceError` (because a unique constraint on `(cycle_id, reviewer_id, reviewee_id)` fires), the service catches it and re-raises with a user-friendly message: `"You have already submitted feedback for this reviewee in this cycle"`.

#### `get_my_feedback_received(cycle_id, current_user) → list[StaffFeedbackResponse]`
Returns all feedback received by `current_user` in the specified cycle.

#### `get_feedback_given(cycle_id, current_user) → list[StaffFeedbackResponse]`
Returns all feedback submitted by `current_user` in the specified cycle.

---

## collaboration_service.py — CollaborationService

**Repository used:** `CollaborationRepository`
**Schema imports:** `StaffWallPostCreate`, `StaffWallPostUpdate`, `StaffWallPostResponse`, `StaffWallPostSummary`, `StaffWallCommentCreate`, `StaffWallCommentResponse`, `LikeToggleResponse`, `StaffTaskCreate`, `StaffTaskUpdate`, `StaffTaskResponse`, `StaffTaskSummary`, `TaskListResponse`, `TaskStatusUpdateRequest`, `InventoryAssignRequest`, `InventoryReturnRequest`, `StaffInventoryAssignmentResponse`

**Module-level constant:**
```python
_TASK_TRANSITIONS: dict[str, set[str]] = {
    "assigned":    {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
}
```
This defines the entire task state machine. States not present as keys (`"completed"`, `"cancelled"`) are terminal — no further transitions are possible.

### Wall Post Methods

#### `list_posts(current_user, visibility_filter=None, department_filter=None, *, limit, offset) → list[StaffWallPostSummary]`
Returns a page of posts with enriched like/comment counts.

**Algorithm:**
1. Calls `repo.list_posts(school_id, visibility_filter, department_filter, limit, offset)`.
2. For each post: calls `repo.get_like_count(school_id, post.id)` — one extra query per post.
3. `comment_count` is derived from `len(post.comments)` if the post has a loaded `comments` relationship, otherwise `0`.
4. Constructs `StaffWallPostSummary.model_validate(post)` and sets `.like_count` and `.comment_count` directly.

**Known N+1:** the like count loop is O(n) queries. This is intentional for the initial implementation and documented inline with `NOTE: This performs N+1 queries for like counts`. A batch CTE that fetches all counts in a single `GROUP BY` query is the correct optimisation path.

#### `get_post(post_id, current_user) → StaffWallPostResponse`
Returns full post detail. Populates `like_count` and `comment_count` from separate queries.

#### `create_post(data: StaffWallPostCreate, current_user) → StaffWallPostResponse`
`posted_by` is always `current_user["user_id"]`. Any authenticated staff member can post.

#### `update_post(post_id, data: StaffWallPostUpdate, current_user) → StaffWallPostResponse`
**Ownership enforcement:** `post.posted_by != current_user["user_id"]` and not admin → `InsufficientPermissionsError`. After updating, calls `self.get_post()` to return the fully-enriched response (including fresh like/comment counts).

#### `delete_post(post_id, current_user) → None`
Same ownership check as `update_post`.

#### `pin_post(post_id, pin: bool, current_user) → StaffWallPostResponse`
Admin only. Calls `repo.pin_post(school_id, post_id, pin)` which handles setting `is_pinned`. Returns enriched post via `self.get_post()`.

### Comment Methods

#### `add_comment(post_id, data: StaffWallCommentCreate, current_user) → StaffWallCommentResponse`
`commented_by` is always `current_user["user_id"]`. Any authenticated user can comment.

The repository's `add_comment` internally verifies the post exists (it uses a `joinedload` on the post FK) — this is the one place where the repo raises `ResourceNotFoundError` directly, which the service propagates unchanged.

#### `delete_comment(comment_id, current_user) → None`
**Special implementation note:** the `CollaborationRepository` has no `get_comment(comment_id)` method — only `list_comments(post_id)` and `delete_comment(comment_id)`. To check ownership before deleting, the service performs a direct SQLAlchemy `select(StaffWallComment)` using the session. This is a deliberate trade-off: adding a `get_comment` method to the repository would be the cleanest solution (noted in future work), but using the session directly inside the service is acceptable here since it preserves the school-isolation WHERE clause.

**Ownership check:** `comment.commented_by != current_user["user_id"]` and not admin → `InsufficientPermissionsError`.

### Like Methods

#### `toggle_like(post_id, current_user) → LikeToggleResponse`
Toggles the like state for the current user on a post.

**Algorithm:**
1. Verifies the post exists via `repo.get_post()`. Raises `ResourceNotFoundError` if not.
2. Calls `repo.toggle_like(school_id, post_id, user_id)` → returns `True` (just liked) or `False` (just unliked).
3. Calls `repo.get_like_count(school_id, post_id)` for the updated total.
4. Single `session.commit()` atomically commits the like insert/delete and queries the count.
5. Returns `LikeToggleResponse(post_id=post_id, liked=liked, like_count=like_count)`.

Note: the bug in `repo.toggle_like`'s DELETE statement (missing `school_id`) was fixed as part of this work — see [Repository Bug Fixed During This Work](#repository-bug-fixed-during-this-work).

### Task Methods

#### `list_my_tasks(current_user, status=None, *, limit, offset) → TaskListResponse`
Returns tasks assigned **to** the current user. Uses `repo.count_tasks` and `repo.list_tasks` with `assigned_to=user_id`.

#### `list_assigned_tasks(current_user, status=None, *, limit, offset) → TaskListResponse`
Returns tasks assigned **by** the current user. Uses `repo.list_tasks` with `assigned_by=user_id`.

#### `list_all_tasks(current_user, assigned_to=None, status=None, *, limit, offset) → TaskListResponse`
Admin only. Lists all tasks for the school with optional filters.

#### `get_task(task_id, current_user) → StaffTaskResponse`
**Visibility rule:** non-admin users can only see tasks they are either `assigned_to` or `assigned_by`. If neither, raises `InsufficientPermissionsError`.

```python
is_admin = role in ("admin", "super_admin")
is_involved = (
    task.assigned_to == current_user["user_id"]
    or task.assigned_by == current_user["user_id"]
)
if not is_admin and not is_involved:
    raise InsufficientPermissionsError(...)
```

#### `create_task(data: StaffTaskCreate, current_user) → StaffTaskResponse`
`assigned_by` is always `current_user["user_id"]`. Initial status (`"assigned"`) is set by the repository.

#### `update_task_status(task_id, data: TaskStatusUpdateRequest, current_user) → StaffTaskResponse`
Applies state-machine transition rules using the module-level `_TASK_TRANSITIONS` dict.

**Business rules enforced:**
1. Fetch-first existence check.
2. **Permission:** only the assignee (`assigned_to`) or admin can change status. The creator (`assigned_by`) cannot change status — they can only update metadata via `update_task`.
3. **State-machine:** looks up `_TASK_TRANSITIONS[task.status]`. If the requested `data.status` is not in the allowed set, raises `InvalidDataError` with a descriptive message including the current state and valid transitions. If `task.status` is a terminal state (not a key in `_TASK_TRANSITIONS`), the lookup returns `None` and any transition attempt raises the error.
4. **completed_at injection:** if transitioning to `"completed"`, `completed_at = dt.datetime.now(tz=dt.UTC)` is set by the service. The request body cannot supply this timestamp.

#### `update_task(task_id, data: StaffTaskUpdate, current_user) → StaffTaskResponse`
Updates task metadata (title, description, priority, due_date, attachment_urls). **Only the creator** (`assigned_by`) or admin may update metadata. The assignee cannot modify task metadata — they can only update the status.

### Inventory Assignment Methods

#### `assign_inventory(data: InventoryAssignRequest, current_user) → StaffInventoryAssignmentResponse`
Admin only. Creates an inventory assignment with initial status `"assigned"` (set by the repository). `assigned_date` defaults to today if not provided.

#### `return_inventory(assignment_id, data: InventoryReturnRequest, current_user) → StaffInventoryAssignmentResponse`
Admin only. Marks an assignment as returned.

**Business rule — status guard:**
1. Fetches the assignment via `repo.update_inventory_assignment(school_id, assignment_id, {})` (an empty-update fetch). Raises `ResourceNotFoundError` if not found.
2. If `result.status != "assigned"`, raises `InvalidDataError("Inventory assignment is not in 'assigned' status. Current status: '{result.status}'")`— prevents double-returning.
3. Sets `status="returned"` and `return_date` (defaults to today if `data.return_date` is `None`).

#### `list_inventory_assignments(current_user, user_id=None, status=None, *, limit, offset) → list[StaffInventoryAssignmentResponse]`
Non-admin users can only see their own assignments — `user_id` is forced to `current_user["user_id"]` regardless of what was passed.

---

## __init__.py — Public Surface

```python
from app.modules.hr.services.attendance_service import AttendanceService
from app.modules.hr.services.collaboration_service import CollaborationService
from app.modules.hr.services.leave_service import LeaveAndDevelopmentService
from app.modules.hr.services.teacher_service import TeacherService

__all__ = [
    "AttendanceService",
    "CollaborationService",
    "LeaveAndDevelopmentService",
    "TeacherService",
]
```

Consumers import from the package root:
```python
from app.modules.hr.services import TeacherService, AttendanceService
```

---

## Cross-Cutting Decisions

### Why `dict[str, Any]` for current_user?
The pre-flight audit of existing service files in the codebase revealed this pattern was already established. A typed `CurrentUser` dataclass would be cleaner, but changing the contract is a broader codebase refactor. The dict keys `"user_id"`, `"school_id"`, and `"role"` are treated as a de facto interface.

### Why no BiometricService?
The `BiometricRepository` exists in `repositories.py` but biometric processing is a background worker concern, not a synchronous API concern. Biometric services would live in `workers/` rather than the service layer. No `BiometricService` was created as part of this work.

### UTC Everywhere
All `datetime.now()` calls use `dt.datetime.now(tz=dt.UTC)`. The codebase uses `dt.UTC` (Python 3.11+ alias for `datetime.timezone.utc`) confirmed during the repository pre-flight audit.

### model_validate vs from_orm
All ORM → Pydantic conversions use `SchemaClass.model_validate(orm_instance)` (Pydantic v2 API). `from_orm()` is the Pydantic v1 method and is not used anywhere in this codebase.

### exclude_unset=True on All Updates
Every update schema uses `data.model_dump(exclude_unset=True)`. This means only fields explicitly included in the request JSON are written. Omitting a field is different from setting it to `null` — omitting it means "don't touch this field".

---

## Known Limitations & Future Work

| Issue | Location | Recommendation |
|-------|----------|----------------|
| N+1 queries for like counts | `CollaborationService.list_posts` | Replace with a single `GROUP BY` query or lateral join returning all counts at once |
| PD activity ownership fetch loads all records | `LeaveAndDevelopmentService.update_development_activity` | Add `get_development(school_id, dev_id)` to `LeaveAndDevelopmentRepository` |
| No `get_comment` on repository | `CollaborationService.delete_comment` | Add `get_comment(school_id, comment_id) → StaffWallComment \| None` to `CollaborationRepository` |
| `list_assigned_tasks` total count uses `assigned_to=None` | `CollaborationService.list_assigned_tasks` | Should use a dedicated `count_tasks_by_assigner` or pass `assigned_by` to `count_tasks` once the repo supports it |
| Leave overlap check fetches up to 500 | `LeaveAndDevelopmentService.apply_for_leave` | Replace with a DB-side overlap query using `AND` on date ranges to avoid the Python loop |
| PD update ownership fetches up to 500 | `LeaveAndDevelopmentService.update_development_activity` | Same — dedicated `get_development` repo method is the right fix |
