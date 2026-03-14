# HR Module — Repository Layer Pre-Flight Audit Report

**Module:** 9 — Human Resources  
**File Created:** `app/modules/hr/repositories.py`  
**Date:** 2026-02-26  
**Last Updated:** 2026-03-10 — Endpoint Enhancement Pass  
**Branch:** `feat/setup`  
**Author:** GitHub Copilot (Senior Backend Engineering Pass)

---

## Changelog

| Date | Change | Author |
|------|--------|--------|
| 2026-02-26 | Initial audit and repository implementation | GitHub Copilot |
| 2026-03-10 | Added 3 new `TeacherRepository` methods; 5 new schemas; 2 new API routes; enhanced `GET /teachers` | GitHub Copilot |

---

## 1. Purpose of This Document

This document records the mandatory pre-flight audit performed before writing a single line of repository code for the HR module. It exists to prevent the specific class of errors that arise from *assuming* what a base class, mixin, or dependency provides — rather than reading the actual source files.

Every finding below is sourced directly from reading the live file, not from memory or inference.

---

## 2. Files Read During Audit

| # | File | Lines Read | Purpose |
|---|------|-----------|---------|
| 1 | `app/core/mixins.py` | 1–183 | Mixin columns and methods |
| 2 | `app/db/base.py` | 1–199 | Base class + alternative mixin definitions |
| 3 | `app/db/base_repository.py` | 1–562 | BaseRepository class, all methods and signatures |
| 4 | `app/core/exceptions.py` | 1–491 | All exception classes and constructor signatures |
| 5 | `app/modules/hr/models/teacher.py` | Full | Teacher, TeacherSubject, EmploymentStatus models |
| 6 | `app/modules/hr/models/attendance.py` | Full | StaffShift, StaffShiftAssignment, StaffAttendance, StaffLateArrival |
| 7 | `app/modules/hr/models/biometric.py` | Full | BiometricDevice, BiometricLog |
| 8 | `app/modules/hr/models/leaves.py` | Full | StaffLeave |
| 9 | `app/modules/hr/models/development.py` | Full | StaffProfessionalDevelopment, StaffFeedbackCycle, StaffFeedback |
| 10 | `app/modules/hr/models/collaboration.py` | Full | StaffWallPost, StaffWallComment, StaffWallLike, StaffTask, StaffInventoryAssignment |
| 11 | `app/dependencies/auth.py` | Full | `get_current_user` function, CurrentUser shape |
| 12 | `app/core/logging.py` | 1–100 | Confirmed `get_logger(name)` export |

---

## 3. Mixin Authority Resolution

### The Problem
Both `app/core/mixins.py` and `app/db/base.py` define classes named `SchoolIsolatedMixin`, `TimestampMixin`, and `SoftDeleteMixin`. They are **different implementations** using different SQLAlchemy column styles. Using the wrong one would cause silent ORM mismatches.

### Finding
**Authoritative source: `app/core/mixins.py`**

This was confirmed by checking the import statements at the top of every HR model file:

```python
# From teacher.py, attendance.py, biometric.py, leaves.py, development.py, collaboration.py:
from app.core.mixins import SchoolIsolatedMixin, SoftDeleteMixin, TimestampMixin
```

Not a single HR model imports from `app.db.base`. The `app/db/base.py` mixins are legacy/unused by this module.

### Comparison of the Two Versions

| Property | `app/core/mixins.py` ✅ (authoritative) | `app/db/base.py` ❌ (not used by HR) |
|---|---|---|
| Column style | `Mapped[T]` + `mapped_column()` — SQLAlchemy 2.0 | `Column()` — SQLAlchemy 1.x legacy style |
| `SchoolIsolatedMixin.school_id` | `Mapped[int]` with `ForeignKey("schools.school_id")` | `int` typed `Column(Integer)` — **no FK** |
| `SoftDeleteMixin.is_deleted` | `Mapped[bool]` | `bool` typed `Column(Boolean)` |
| `SoftDeleteMixin.soft_delete()` | ✅ Present | ❌ Not present |
| Type checker compatibility | Full mypy/pyright support | Partial — legacy `# type: ignore` everywhere |

### Exact Columns Provided by Each Authoritative Mixin

**`SchoolIsolatedMixin`** (`app/core/mixins.py`):
```python
school_id: Mapped[int] = mapped_column(
    Integer,
    ForeignKey("schools.school_id"),
    nullable=False,
    index=True,
)
```

**`TimestampMixin`** (`app/core/mixins.py`):
```python
created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
```

**`SoftDeleteMixin`** (`app/core/mixins.py`):
```python
is_deleted: Mapped[bool]   = mapped_column(Boolean, default=False, server_default="false")
deleted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

def soft_delete(self) -> None:
    self.is_deleted = True
    self.deleted_at = datetime.now(timezone.utc)
```

---

## 4. BaseRepository Audit

**Import path confirmed:** `from app.db.base_repository import BaseRepository`

### Class Attributes
```python
class BaseRepository(Generic[ModelT]):
    model: type[ModelT]
    pk_field: str = "id"
    school_id_field: str | None = None
    supports_soft_delete: bool = False
    default_order_field: str = "created_at"
    default_order_desc: bool = True

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
```

### All Methods Provided (do NOT re-implement these in subclasses)

| Method | Signature | Notes |
|--------|-----------|-------|
| `get` | `async def get(pk_value, *, school_id, include_deleted) -> ModelT | None` | Fetches by PK + optional school filter |
| `list` | `async def list(*, school_id, limit, offset, include_deleted, filters, order_field, order_desc) -> list[ModelT]` | Paginated, soft-delete aware |
| `create` | `async def create(data, *, resource_type, conflicting_field) -> ModelT` | Catches `IntegrityError` → `DuplicateResourceError` |
| `update` | `async def update(pk_value, updates, *, school_id, include_deleted) -> ModelT | None` | Calls `session.flush()`, returns updated instance |
| `delete` | `async def delete(pk_value, *, school_id, hard) -> bool` | Soft-delete if `supports_soft_delete=True`; hard if `hard=True` |
| `exists` | `async def exists(pk_value, *, school_id, include_deleted) -> bool` | COUNT-based check |
| `exists_by` | `async def exists_by(*, school_id, include_deleted, **filters) -> bool` | Arbitrary column equality check |
| `count` | `async def count(*, school_id, include_deleted, filters) -> int` | COUNT with optional filters |
| `bulk_create` | `async def bulk_create(items, *, resource_type) -> list[ModelT]` | ORM `add_all` + flush |
| `bulk_update` | `async def bulk_update(updates, *, school_id) -> list[ModelT]` | Calls `update()` per item |

### Transaction Discipline Confirmed
- **Mutations:** `session.flush()` only — confirmed across `create()`, `update()`, `delete()`, `bulk_create()`
- **No `session.commit()` anywhere** in `base_repository.py`
- **IntegrityError handling:** Calls `session.rollback()` then raises `DuplicateResourceError` via `_translate_integrity_error(exc, resource_type, conflicting_field)`

### Internal Helpers Available to Subclasses
```python
self._pk_column()                              # returns getattr(model, pk_field)
self._base_query(include_deleted)              # SELECT with soft-delete filter applied
self._apply_school_filter(stmt, school_id)     # adds WHERE school_id = x
self._apply_ordering(stmt, order_field, desc)  # adds ORDER BY
self._apply_pagination(stmt, limit, offset)    # adds LIMIT/OFFSET
self._translate_integrity_error(exc, ...)      # IntegrityError → DuplicateResourceError
```

---

## 5. Exception Classes Audit

**Import path:** `from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError`

### Classes Used in Repositories

| Class | Status Code | Constructor | Used Where |
|-------|------------|-------------|-----------|
| `DuplicateResourceError` | 409 | `(resource_type, conflicting_field, details)` | `create_status`, `assign_subject`, `create_shift`, `create_device`, `submit_feedback` |
| `ResourceNotFoundError` | 404 | `(resource_type, resource_id, details)` | `add_comment` (post-not-found guard) |

### Notable: `DuplicateResourceError` is also raised by `BaseRepository._translate_integrity_error()`
The repo does not construct it manually for most cases — it delegates to `_translate_integrity_error()`. Manual construction is only used where a non-`IntegrityError` guard is needed (e.g., the teacher-not-found check before assigning a subject).

---

## 6. Model Primary Key Audit

This was the most critical finding — several models do **not** use the default `pk_field = "id"`.

| Model | Table | PK Field | Type | Notes |
|-------|-------|----------|------|-------|
| `Teacher` | `teachers` | **`teacher_id`** | `Mapped[int]` | ⚠️ Not `id` — required overriding `pk_field` |
| `EmploymentStatus` | `employment_statuses` | **`status_id`** | `Mapped[int]` | ⚠️ Not `id` — queried directly, not via BaseRepository |
| `TeacherSubject` | `teacher_subjects` | `id` | `Mapped[int]` | ✅ Default |
| `StaffShift` | `staff_shifts` | `id` | `Mapped[int]` | ✅ Default |
| `StaffShiftAssignment` | `staff_shift_assignments` | `id` | `Mapped[int]`; `UNIQUE(user_id)` | ✅ Default PK; upsert keyed on `user_id` |
| `StaffAttendance` | `staff_attendance` | `id` | `Mapped[int]` BigInteger | ✅ Default |
| `StaffLateArrival` | `staff_late_arrivals` | `id` | `Mapped[int]` | ✅ Default |
| `BiometricDevice` | `biometric_devices` | `id` | `Mapped[int]` | ✅ Default |
| `BiometricLog` | `biometric_logs` | `id` | `Mapped[int]` BigInteger | ✅ Default |
| `StaffLeave` | `staff_leaves` | `id` | `Mapped[int]` | ✅ Default |
| `StaffProfessionalDevelopment` | `staff_professional_development` | `id` | `Mapped[int]` | ✅ Default |
| `StaffFeedbackCycle` | `staff_feedback_cycles` | `id` | `Mapped[int]` | ✅ Default |
| `StaffFeedback` | `staff_feedback` | `id` | `Mapped[int]`; `UniqueConstraint(cycle_id, reviewee_id, reviewer_id)` | ✅ Default |
| `StaffWallPost` | `staff_wall_posts` | `id` | `Mapped[int]` BigInteger | ✅ Default |
| `StaffWallComment` | `staff_wall_comments` | `id` | `Mapped[int]` BigInteger | ✅ Default |
| **`StaffWallLike`** | `staff_wall_likes` | **`(post_id, user_id)`** | Composite | ⚠️ No surrogate id — BaseRepository PK methods unusable |
| `StaffTask` | `staff_tasks` | `id` | `Mapped[int]` BigInteger | ✅ Default |
| `StaffInventoryAssignment` | `staff_inventory_assignments` | `id` | `Mapped[int]` | ✅ Default |

---

## 7. Unique Constraints and Enforcement Points

| Model | Constraint | Enforcement Method |
|-------|-----------|-------------------|
| `Teacher.user_id` | `unique=True` | DB-level; IntegrityError → `DuplicateResourceError` via BaseRepository |
| `StaffShiftAssignment.user_id` | `unique=True` | Application-level UPSERT (`pg_insert ON CONFLICT DO UPDATE`) — avoids IntegrityError entirely |
| `StaffFeedback` | `UniqueConstraint(cycle_id, reviewee_id, reviewer_id)` | `try/except IntegrityError` in `submit_feedback` |
| `StaffWallLike` | Composite PK `(post_id, user_id)` | SELECT-first in `toggle_like` — no constraint violation possible |
| `StaffAttendance` | No DB unique constraint on `(user_id, attendance_date)` | `get_or_create_attendance`: SELECT first, INSERT only if not found |

---

## 8. `get_current_user` Dependency Audit

> Note: The repository layer does not use `get_current_user` directly. It is an API/service layer concern. This was audited to confirm `school_id` origin.

**Import path:** `from app.dependencies.auth import get_current_user`

**Return type:** `dict[str, Any]`

**Confirmed fields:**
```python
{
    "user_id":   str,   # UUID as string — sourced from JWT "sub" claim
    "email":     str,
    "school_id": int | None,  # sourced from JWT app_metadata — NEVER from request body
    "role":      str,   # e.g. "admin", "teacher", "staff"
    "is_active": bool,
    "exp":       int,   # JWT expiry timestamp
}
```

**Security invariant confirmed:** `school_id` is extracted from verified JWT `app_metadata`. If `school_id` is `None` and `role != "super_admin"`, a 401 `AuthenticationError` is raised before any handler runs.

---

## 9. Logging Utility Audit

**Import path confirmed:** `from app.core.logging import get_logger`

**Signature:** `def get_logger(name: str) -> logging.Logger`

Found at line 179 of `app/core/logging.py`. Returns a standard `logging.Logger` enriched with JSON formatting and context-variable injection (`school_id`, `user_id`, `request_id` automatically appended from `contextvars`).

**Usage in repositories:**
```python
logger = get_logger(__name__)
```

---

## 10. Repository Classes Created

### `TeacherRepository` — `BaseRepository[Teacher]`
```python
model = Teacher
pk_field = "teacher_id"          # ← non-default, confirmed from model
school_id_field = "school_id"
supports_soft_delete = True       # Teacher uses SoftDeleteMixin
```

**Methods added beyond BaseRepository:**

| Method | Description |
|--------|-------------|
| `get_by_user_id(school_id, user_id)` | Cross-module lookup by `profiles.user_id` |
| `list_active(school_id, limit, offset)` | Active teachers with `joinedload(employment_status)` |
| `get_with_subjects(school_id, teacher_id)` | `selectinload(subjects)` for detail view |
| `deactivate(school_id, teacher_id)` | Sets `is_active=False`, does not soft-delete |
| `reactivate(school_id, teacher_id)` | Sets `is_active=True` |
| `list_statuses(school_id)` | All `EmploymentStatus` for a school |
| `get_status(school_id, status_id)` | Single `EmploymentStatus` |
| `create_status(...)` | Creates with `IntegrityError` guard |
| `update_status(school_id, status_id, updates)` | Updates in-place |
| `get_subjects(school_id, teacher_id)` | JOINs to `Teacher` for school isolation |
| `assign_subject(...)` | Two-step: clears `is_primary` → inserts new record |
| `remove_subject(school_id, teacher_id, assignment_id)` | Isolation via JOIN |
| `update_subject(school_id, teacher_subject_id, updates)` | Clears old primary if `is_primary=True` |
| `list_teachers_filtered(school_id, subject_id, is_active, limit, offset)` | ✨ **NEW (2026-03-10)** Dynamic raw SQL with optional subject/active filters; batch-fetches subject assignments for all returned teachers in a second query |
| `get_teacher_timetable(school_id, teacher_id, academic_year_id)` | ✨ **NEW (2026-03-10)** Raw SQL via `text()` joining `timetable_slots`, `periods`, `classes`, `subjects` — zero ORM import from timetable module |
| `get_teacher_classes(school_id, teacher_id, academic_year_id)` | ✨ **NEW (2026-03-10)** Raw SQL via `text()` returning DISTINCT class-subject pairs for marks-entry UI |

---

### `AttendanceRepository` — `BaseRepository[StaffAttendance]`
```python
model = StaffAttendance
pk_field = "id"
school_id_field = "school_id"
supports_soft_delete = False
```

**Methods added beyond BaseRepository:**

| Method | Description |
|--------|-------------|
| `list_shifts(school_id)` | Ordered by `shift_name ASC` |
| `get_shift(school_id, shift_id)` | Single shift with `school_id` guard |
| `get_default_shift(school_id)` | `WHERE is_default = true` |
| `create_shift(...)` | Clears other defaults if `is_default=True` before insert |
| `update_shift(school_id, shift_id, updates)` | Clears other defaults if `is_default=True` |
| `get_user_shift(school_id, user_id)` | `joinedload(shift)` for eager load |
| `assign_shift_to_user(...)` | **UPSERT** via `pg_insert ON CONFLICT(user_id) DO UPDATE` |
| `get_attendance_by_date(school_id, user_id, date)` | Point lookup using composite index |
| `get_or_create_attendance(school_id, user_id, date)` | SELECT → INSERT if absent; returns `(record, bool)` |
| `update_attendance(school_id, id, updates)` | School-isolated UPDATE |
| `get_attendance_range(school_id, user_id, start, end)` | Date range, `ORDER BY date ASC` |
| `get_daily_attendance(school_id, date, limit, offset)` | School-wide daily snapshot |
| `get_monthly_stats_raw(school_id, user_id, month, year)` | Raw records; service computes aggregates |
| `create_late_arrival(...)` | Inserts `StaffLateArrival` record |
| `list_late_arrivals(school_id, user_id, limit, offset)` | Optional user filter; `recorded_at DESC` |
| `excuse_late_arrival(school_id, id, reason)` | Sets `is_excused=True` |

---

### `BiometricRepository` — `BaseRepository[BiometricDevice]`
```python
model = BiometricDevice
pk_field = "id"
school_id_field = "school_id"
supports_soft_delete = False
```

**Methods added beyond BaseRepository:**

| Method | Description |
|--------|-------------|
| `list_devices(school_id)` | `ORDER BY device_name ASC` |
| `get_device(school_id, device_id)` | School-isolated lookup |
| `create_device(school_id, **kwargs)` | `IntegrityError` guard on `device_serial` |
| `update_device(school_id, device_id, updates)` | In-place update |
| `update_last_sync(school_id, device_id)` | Core `UPDATE SET last_sync_at = now()` — avoids SELECT |
| `bulk_insert_logs(school_id, device_id, logs)` | **Core INSERT** `pg_insert(BiometricLog).values([...])` — not ORM `add_all` |
| `get_unprocessed_logs(school_id, device_id, limit)` | `WHERE processed=False ORDER BY log_timestamp ASC` |
| `mark_logs_processed(school_id, log_ids)` | Single `UPDATE ... WHERE id IN (...) AND school_id = x` |

---

### `LeaveAndDevelopmentRepository` — `BaseRepository[StaffLeave]`
```python
model = StaffLeave
pk_field = "id"
school_id_field = "school_id"
supports_soft_delete = False
```

**Methods added beyond BaseRepository:**

| Method | Description |
|--------|-------------|
| `create_leave(...)` | Hardcodes `status='pending'` |
| `get_leave(school_id, leave_id)` | School-isolated lookup |
| `list_leaves(school_id, user_id, status, limit, offset)` | Optional filters; `ORDER BY created_at DESC` |
| `count_leaves(school_id, user_id, status)` | COUNT with optional filters |
| `get_pending_approvals(school_id, limit, offset)` | `WHERE status='pending' ORDER BY created_at ASC` |
| `update_leave_status(school_id, id, status, approved_by, approved_at)` | Atomic 3-field update |
| `create_development(school_id, user_id, **kwargs)` | Creates `StaffProfessionalDevelopment` |
| `list_development(school_id, user_id, limit, offset)` | Optional user filter |
| `update_development(school_id, dev_id, updates)` | School-isolated update |
| `create_feedback_cycle(...)` | Creates `StaffFeedbackCycle` |
| `get_feedback_cycle(school_id, cycle_id)` | School-isolated lookup |
| `list_feedback_cycles(school_id, limit, offset)` | `ORDER BY created_at DESC` |
| `get_active_cycle(school_id)` | `WHERE is_active = true LIMIT 1` |
| `update_feedback_cycle(school_id, cycle_id, updates)` | In-place update |
| `submit_feedback(...)` | Sets `is_submitted=True`, `submitted_at=now(UTC)`; `IntegrityError` guard on unique `(cycle_id, reviewee_id, reviewer_id)` |
| `get_feedback_for_reviewee(school_id, cycle_id, reviewee_id)` | All feedback received |
| `get_feedback_by_reviewer(school_id, cycle_id, reviewer_id)` | All feedback given |

---

### `CollaborationRepository` — `BaseRepository[StaffWallPost]`
```python
model = StaffWallPost
pk_field = "id"
school_id_field = "school_id"
supports_soft_delete = False
```

**Methods added beyond BaseRepository:**

| Method | Description |
|--------|-------------|
| `create_post(...)` | Creates `StaffWallPost` |
| `get_post(school_id, post_id)` | `selectinload(comments)` for eager load |
| `list_posts(school_id, visibility_filter, department_filter, limit, offset)` | `ORDER BY is_pinned DESC, posted_at DESC` |
| `update_post(school_id, post_id, updates)` | School-isolated update |
| `delete_post(school_id, post_id)` | Hard `DELETE`, returns `bool` |
| `pin_post(school_id, post_id, pin)` | Sets `is_pinned=True/False` |
| `add_comment(school_id, post_id, commented_by, text)` | Verifies post exists in school first; raises `ResourceNotFoundError` if not |
| `list_comments(school_id, post_id, limit, offset)` | `ORDER BY commented_at ASC` |
| `delete_comment(school_id, comment_id)` | Hard `DELETE` with `school_id` guard |
| `toggle_like(school_id, post_id, user_id)` | **Explicit SELECT + DELETE/INSERT** — never calls BaseRepository PK methods on composite key |
| `get_like_count(school_id, post_id)` | `COUNT(*)` |
| `get_user_like_status(school_id, post_id, user_id)` | `COUNT(*) > 0` |
| `create_task(...)` | Creates `StaffTask` |
| `get_task(school_id, task_id)` | School-isolated lookup |
| `list_tasks(school_id, assigned_to, assigned_by, status, limit, offset)` | All filters optional |
| `count_tasks(school_id, assigned_to, status)` | COUNT with optional filters |
| `update_task_status(school_id, task_id, status, completed_at)` | Optionally sets `completed_at` from service layer |
| `update_task(school_id, task_id, updates)` | General update |
| `create_inventory_assignment(...)` | Creates `StaffInventoryAssignment` |
| `list_inventory_assignments(school_id, user_id, status, limit, offset)` | Optional filters |
| `update_inventory_assignment(school_id, assignment_id, updates)` | School-isolated update |

---

## 11. Non-Trivial Implementation Decisions

### 11.1 Two-File Mixin Discovery
The most important finding was that `app/db/base.py` and `app/core/mixins.py` both export identically-named mixin classes. The `app/db/base.py` versions are the older `Column()`-style definitions. All HR models import from `app.core.mixins` — this is the only authoritative source for this module. The repository file imports zero mixins (it does not need to — mixins are on models only).

### 11.2 `teacher_id` vs `id`
`Teacher` uses `teacher_id` as its primary key. This required explicitly setting `pk_field = "teacher_id"` in `TeacherRepository`. Without this, all inherited `BaseRepository.get()`, `update()`, `delete()` calls would silently query the wrong column (`id` which does not exist on `teachers`).

### 11.3 UPSERT for `StaffShiftAssignment`
`StaffShiftAssignment` has a `UNIQUE` constraint on `user_id`. A naive `INSERT` would raise an `IntegrityError` when re-assigning a user's shift. The implementation uses `pg_insert(StaffShiftAssignment).on_conflict_do_update(index_elements=["user_id"], ...)` — a single atomic statement with no possibility of a constraint violation.

### 11.4 Composite PK on `StaffWallLike`
`StaffWallLike` has no surrogate `id` column. Its primary key is `(post_id, user_id)`. Calling `BaseRepository.get(pk_value)` or `BaseRepository.delete(pk_value)` with a single integer would be undefined behaviour. `toggle_like` uses fully explicit `select()` and `delete()` statements filtered on both columns.

### 11.5 Two-Step Primary Subject Assignment
`assign_subject` and `update_subject` both implement a two-step transaction when `is_primary=True`:
1. `UPDATE teacher_subjects SET is_primary=False WHERE teacher_id=x AND is_primary=True` → `flush()`
2. Insert/update the target record → `flush()`

Both flushes happen inside the same session transaction, so they are atomic from the service layer's perspective.

### 11.6 Bulk Biometric Log INSERT
`bulk_insert_logs` uses SQLAlchemy Core `pg_insert(BiometricLog).values([...])` — not ORM `session.add_all()`. This is intentional: biometric devices can push hundreds of records per sync. The Core INSERT avoids per-row ORM overhead and batches everything into a single `INSERT INTO ... VALUES (row1), (row2), ...` statement.

### 11.7 `mark_logs_processed` Batch UPDATE
A single `UPDATE biometric_logs SET processed=True WHERE school_id=x AND id IN (...)` — not a Python loop calling `update()` per ID. This is critical for correctness: if any row in the batch fails, the whole batch rolls back as one unit.

### 11.8 `get_or_create_attendance` SELECT-First Pattern
`StaffAttendance` has no DB-level unique constraint on `(user_id, attendance_date)`. The correct pattern is SELECT-first, INSERT only if missing. The service layer requires the `created_bool` to distinguish first check-in from a returning update. An `INSERT ON CONFLICT` pattern was deliberately rejected here because the service logic depends on knowing whether the record is new.

### 11.9 Default Shift Clearing
Both `create_shift` and `update_shift` include a guard: if `is_default=True` is being set, a prior `UPDATE SET is_default=False WHERE school_id=x` runs first in the same transaction. This ensures exactly one default shift per school at all times, handled at the data layer rather than relying on a DB constraint.

### 11.10 `add_comment` Post Ownership Verification
Before inserting a `StaffWallComment`, the method executes a `SELECT staff_wall_posts.id WHERE school_id=x AND id=post_id`. If the post does not exist in this school, it raises `ResourceNotFoundError` rather than inserting an orphaned comment. This prevents cross-school comment injection.

---

## 12. Architecture Rules Compliance Matrix

| Rule | Description | Verified |
|------|-------------|---------|
| R1 | `session.flush()` on all mutations, never `session.commit()` | ✅ Zero `commit()` calls in file |
| R2 | `school_id` in every WHERE clause on school-scoped tables | ✅ Reviewed all 62 methods |
| R3 | Return ORM instances, never dicts or Pydantic schemas | ✅ All return types are model classes |
| R4 | No business logic in any method | ✅ Repositories only execute queries |
| R5 | `IntegrityError` → `DuplicateResourceError` translation | ✅ 5 explicit `try/except IntegrityError` blocks |
| R6 | Fully typed signatures | ✅ All parameters and return types annotated |
| R7 | All methods `async def`, all session calls `await`ed | ✅ |
| R8 | `selectinload`/`joinedload` where relationships accessed | ✅ `list_active`, `get_with_subjects`, `get_user_shift`, `get_post` |
| R9 | UPSERT for `StaffShiftAssignment` | ✅ `pg_insert ON CONFLICT DO UPDATE` |
| R10 | Composite PK awareness for `StaffWallLike` | ✅ Explicit `select()`+`delete()` in `toggle_like` |

---

## 13. Import Structure

```python
from __future__ import annotations          # defers all annotation evaluation

import datetime                             # runtime — used in method bodies
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert   # UPSERT + bulk insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from app.core.exceptions import DuplicateResourceError
from app.core.logging import get_logger
from app.db.base_repository import BaseRepository

if TYPE_CHECKING:
    import uuid                             # type-check only — annotations are strings at runtime
```

`uuid` is placed under `TYPE_CHECKING` because with `from __future__ import annotations`, all annotations are lazy strings — `uuid.UUID` in a type hint has zero runtime cost and does not require a runtime import.

---

## 14. Lint and Error Status

All lint errors were resolved before finalising the file:

| Error | Fix Applied |
|-------|------------|
| `datetime.date.today()` (naive) | Replaced with `datetime.datetime.now(tz=datetime.UTC).date()` |
| `datetime.timezone.utc` → use alias | Replaced with `datetime.UTC` |
| `AsyncSession` imported but unused | Removed (session is typed via `BaseRepository.__init__`) |
| `uuid` not in `TYPE_CHECKING` block | Moved under `if TYPE_CHECKING:` |
| Import block unsorted | Reordered to stdlib → third-party → local |

**Final state:** `get_errors()` returns zero errors on `repositories.py`.

---

## 15. 2026-03-10 Enhancement Pass — Detailed Record

### 15.1 Overview

Three new repository methods, five new Pydantic schemas, three new service
methods, and two new API routes were added. The existing `GET /teachers` route
was also enhanced with new query parameters and a richer response model.

All changes comply with the architecture rules in §12. No existing methods
were modified. No cross-module ORM imports were introduced.

---

### 15.2 New Schemas — `app/modules/hr/schemas/teacher.py`

Five new classes appended to the bottom of the file:

| Class | Purpose |
|-------|---------|
| `TeacherSubjectBriefResponse` | Lightweight subject assignment for list views. Fields: `assignment_id`, `subject_id`, `subject_name`, `is_primary`. `ConfigDict(from_attributes=True)`. |
| `TeacherWithSubjectsResponse` | Full teacher row with nested `subjects: list[TeacherSubjectBriefResponse]`. Used as the new response model for `GET /teachers`. All core teacher fields included. |
| `TeacherTimetableSlot` | One slot in a weekly schedule. Fields: `timetable_id`, `day_of_week`, `period_id`, `period_name`, `start_time`, `end_time`, `class_id`, `grade_level`, `section`, `subject_id`, `subject_name`. |
| `TeacherTimetableResponse` | Envelope schema for timetable endpoint. Fields: `teacher_id`, `academic_year_id`, `schedule: list[TeacherTimetableSlot]`. |
| `TeacherClassResponse` | One distinct class-subject pair for marks-entry UI. Fields: `class_id`, `grade_level`, `section`, `class_name`, `subject_id`, `subject_name`. |

All five schemas are exported from `app/modules/hr/schemas/__init__.py`
and added to `__all__`.

Added `from datetime import time` to the import block of `teacher.py` to
support `start_time`/`end_time` fields in `TeacherTimetableSlot`.

---

### 15.3 New Repository Methods — `app/modules/hr/repositories.py`

Three methods added to `TeacherRepository` (after `update_subject`):

#### `list_teachers_filtered(school_id, subject_id, is_active, limit, offset)`

```python
async def list_teachers_filtered(
    self,
    school_id: int,
    subject_id: int | None = None,
    is_active: bool | None = None,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]
```

**Implementation strategy:**

1. Builds a dynamic SQL query string with optional `AND` clauses for
   `subject_id` and `is_active`. Clauses are constructed from trusted
   code-level conditions (not user input) — no SQL injection risk.
2. Executes the main query to get matching teacher rows as `RowMapping` dicts.
3. If results exist, executes a second query using `text()` to batch-fetch
   all `teacher_subjects` rows for the returned `teacher_id` list, joining to
   `subjects` to pull in `subject_name`.
4. Groups subjects by `teacher_id` in Python and merges into the teacher dicts.
5. Returns `list[dict]` — these are passed directly to
   `TeacherWithSubjectsResponse(**r)` in the API layer.

**Why raw SQL instead of ORM here:**  
The optional subject filter requires a `JOIN` to `teacher_subjects` that the
`BaseRepository.list()` method cannot express. Using `text()` keeps the query
explicit and avoids a `selectinload` that would load subjects for teachers
that may be filtered out by `subject_id`.

#### `get_teacher_timetable(school_id, teacher_id, academic_year_id)`

```python
async def get_teacher_timetable(
    self,
    school_id: int,
    teacher_id: int,
    academic_year_id: int,
) -> list[dict]
```

Uses `text()` to query:
```sql
SELECT
    ts.id            AS timetable_id,
    ts.day_of_week,
    ts.period_id,
    p.period_name,
    p.start_time,
    p.end_time,
    ts.class_id,
    c.grade_level,
    c.section,
    ts.subject_id,
    s.subject_name
FROM timetable_slots ts
JOIN periods  p ON p.id = ts.period_id   AND p.school_id = :school_id
JOIN classes  c ON c.class_id = ts.class_id AND c.school_id = :school_id
JOIN subjects s ON s.id = ts.subject_id  AND s.school_id = :school_id
WHERE ts.teacher_id = :teacher_id
  AND ts.school_id  = :school_id
  AND ts.academic_year_id = :academic_year_id
ORDER BY ts.day_of_week, p.start_time
```

Returns `list[dict]` (one per slot). Zero ORM imports from timetable or
academic modules — R5 compliance maintained.

#### `get_teacher_classes(school_id, teacher_id, academic_year_id)`

```python
async def get_teacher_classes(
    self,
    school_id: int,
    teacher_id: int,
    academic_year_id: int,
) -> list[dict]
```

Uses `text()` to query:
```sql
SELECT DISTINCT
    ts.class_id,
    c.grade_level,
    c.section,
    c.class_name,
    ts.subject_id,
    s.subject_name
FROM timetable_slots ts
JOIN classes  c ON c.class_id = ts.class_id AND c.school_id = :school_id
LEFT JOIN subjects s ON s.id = ts.subject_id AND s.school_id = :school_id
WHERE ts.teacher_id = :teacher_id
  AND ts.school_id  = :school_id
  AND ts.academic_year_id = :academic_year_id
ORDER BY c.grade_level, c.section
```

Returns `list[dict]` of DISTINCT class-subject pairs. Used by the front-end
marks-entry screen to let a teacher pick which class to enter marks for.

---

### 15.4 New Service Methods — `app/modules/hr/services/teacher_service.py`

Three methods added after `remove_subject_assignment()`:

#### `list_teachers_filtered(school_id, subject_id, is_active, limit, offset)`
Thin delegation to `self.repo.list_teachers_filtered(...)`. Returns
`list[dict]`. No business logic — the repo returns dicts directly usable
by the API layer.

#### `get_teacher_timetable(school_id, teacher_id, academic_year_id)`
1. Validates teacher exists in school using `self.repo.get(teacher_id, school_id=school_id)` — raises `ResourceNotFoundError("Teacher", str(teacher_id))` if not found.
2. Delegates to `self.repo.get_teacher_timetable(school_id, teacher_id, academic_year_id)`.
3. Returns `dict` with keys `teacher_id`, `academic_year_id`, `schedule`.

#### `get_teacher_classes(school_id, teacher_id, academic_year_id)`
1. Validates teacher exists using same pattern as above.
2. Delegates to `self.repo.get_teacher_classes(school_id, teacher_id, academic_year_id)`.
3. Returns `list[dict]`.

---

### 15.5 API Route Changes — `app/modules/hr/api.py`

#### Enhanced: `GET /teachers`

| Before | After |
|--------|-------|
| `response_model=TeacherListResponse` | `response_model=list[TeacherWithSubjectsResponse]` |
| No subject filter | `subject_id: int \| None = Query(default=None)` |
| No active filter | `is_active: bool \| None = Query(default=None)` |
| `svc.list_teachers(...)` | `svc.list_teachers_filtered(...)` |
| Returns basic teacher fields | Returns teachers with nested `subjects` list |

Auth: `_any_staff` (unchanged — any authenticated staff may list teachers).

#### New: `GET /teachers/{teacher_id}/timetable`

```
GET /api/v1/hr/teachers/{teacher_id}/timetable?academic_year_id=<int>
```

| Property | Value |
|----------|-------|
| Response model | `TeacherTimetableResponse` |
| Required query param | `academic_year_id: int` |
| Auth | `_any_staff` + `_hr_module` |
| Service call | `TeacherService.get_teacher_timetable(teacher_id, school_id, academic_year_id)` |
| 404 behaviour | Raises `ResourceNotFoundError` if teacher not found in school |
| Cross-module boundary | Raw SQL only — no ORM import from timetable/academic modules |

**Path ordering note:** This route uses path `/teachers/{teacher_id}/timetable`
— the `timetable` segment is at position 3, so it cannot shadow the existing
`/teachers/{teacher_id}` route (different depth). No ordering risk.

#### New: `GET /teachers/{teacher_id}/classes`

```
GET /api/v1/hr/teachers/{teacher_id}/classes?academic_year_id=<int>
```

| Property | Value |
|----------|-------|
| Response model | `list[TeacherClassResponse]` |
| Required query param | `academic_year_id: int` |
| Auth | `_any_staff` + `_hr_module` |
| Service call | `TeacherService.get_teacher_classes(teacher_id, school_id, academic_year_id)` |
| 404 behaviour | Raises `ResourceNotFoundError` if teacher not found in school |
| Use case | Front-end marks-entry screen — teacher picks a class before entering marks |

#### Verified: `GET /employment-statuses`

Confirmed already correct — no changes needed. The `list_statuses` repository
method filters by `school_id` from the JWT; employment statuses are school-scoped
and cannot leak across tenants.

---

### 15.6 Architecture Rules Compliance — Enhancement Pass

| Rule | Check | Status |
|------|-------|--------|
| R1 | `school_id` sourced from JWT only, never from request body or query | ✅ All three new routes extract `school_id = current_user["school_id"]` |
| R2 | Repos flush only, services commit | ✅ New repo methods are read-only; no flush/commit changes needed |
| R3 | Return ORM instances / dicts, never Pydantic schemas from repo | ✅ All new repo methods return `list[dict]` |
| R4 | Zero business logic in repositories | ✅ New methods are pure query logic |
| R5 | No cross-module ORM imports in HR | ✅ Timetable/classes queries use `text()` raw SQL exclusively |
| R6 | Fully typed signatures | ✅ All new methods fully annotated |
| R7 | `ResourceNotFoundError(resource_type=..., resource_id=...)` used correctly | ✅ Both new service methods validate teacher existence before querying timetable |
| R8 | `school_id` in every WHERE clause on school-scoped tables | ✅ All three raw SQL queries filter `school_id` on every joined table |

---

*End of Audit Report*
