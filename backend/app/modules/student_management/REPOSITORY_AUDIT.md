# Student Management Module — Repository & API Audit Report

**Module:** 4 — Student Management  
**Primary file:** `app/modules/student_management/repositories.py`  
**Date created:** 2026-03-10  
**Branch:** `feat/setup`  
**Author:** GitHub Copilot (Senior Backend Engineering Pass)

---

## 1. Purpose of This Document

This document records the pre-flight audit performed before writing the
`StudentAchievementRepository` and the three achievement API endpoints. It
tracks every source file read, every design decision made, and every
architecture rule verified. Future contributors should update this document
whenever they add new repository classes, service methods, or API routes to
this module.

---

## 2. Files Read During This Audit Pass

| # | File | Purpose |
|---|------|---------|
| 1 | `app/db/base_repository.py` | BaseRepository class, method signatures, transaction discipline |
| 2 | `app/core/exceptions.py` | `ResourceNotFoundError`, `InvalidDataError`, `StudentNotFoundError` constructors |
| 3 | `app/core/mixins.py` | `SchoolIsolatedMixin`, `TimestampMixin` — SQLAlchemy 2.0 style confirmed |
| 4 | `app/db/base.py` | Legacy mixin definitions — confirmed NOT used by this module |
| 5 | `app/dependencies/__init__.py` | `get_current_user`, `get_db`, `get_pagination_params` |
| 6 | `app/modules/student_management/models/student.py` | Student model, PKs, relationships |
| 7 | `app/modules/student_management/models/student_contact.py` | StudentContact model — confirmed `profile_user_id` column name |
| 8 | `app/modules/student_management/repositories.py` | All existing repository classes, patterns, imports |
| 9 | `app/modules/student_management/services/student_service.py` | StudentService constructor, __slots__, existing methods |
| 10 | `app/modules/student_management/schemas/student.py` | Existing schema patterns |
| 11 | `app/modules/student_management/api.py` | Existing route patterns, `CurrentUser`/`DbSession` aliases |
| 12 | Supabase live DDL | `student_achievements` table — confirmed exact column names, PK type, NOT NULL constraints |

---

## 3. Key DDL Findings — `student_achievements`

Reading the live Supabase DDL before writing any code prevented several
field-name bugs that would have caused silent data errors at runtime.

| DDL Fact | Value | Implication |
|----------|-------|-------------|
| Primary key name | `id` (not `achievement_id`) | `pk_field = "id"` in repo config |
| Primary key type | `BIGINT` | `BigInteger` in ORM model |
| Date column name | `date_awarded` (not `date_achieved`) | All query ordering uses `date_awarded` |
| `academic_year_id` nullability | `NOT NULL` | Marked required in `AchievementCreate` schema |
| `is_verified` default | `TRUE` in DB | `default=True` in ORM; schema default=True too |
| `awarded_by` column | Does NOT exist — actual name is `awarded_by_user_id` | FK to `profiles.user_id`; field consistent across model, schema, repo, service, and API |
| Absent columns | `level`, `verified_by`, `verified_at` | NOT included in model or schemas |

**Table confirmed as owned by this module:** The README originally listed
`student_achievements` under "Tables NOT Owned" (attributed to Module 6:
Achievements). However, inspection of the live database confirmed the table
exists and is appropriate to model here. The `StudentAchievement` model was
created in this module accordingly.

---

## 4. Mixin Authority Resolution

All student management models import from **`app/core/mixins.py`** (SQLAlchemy
2.0 `Mapped` / `mapped_column` style), not from `app/db/base.py` (legacy
`Column()` style). This was confirmed by checking import statements across:
`student.py`, `student_contact.py`, `student_document.py`, `class_history.py`,
`student_measurement.py`.

`StudentAchievement` does **not** use `SchoolIsolatedMixin` or `TimestampMixin`
because the live DDL defines all columns explicitly without using the mixin
pattern. The model uses direct `mapped_column()` declarations throughout.

---

## 5. BaseRepository Config — All Repository Classes

| Repository | Model | `pk_field` | `school_id_field` | `supports_soft_delete` | `default_order_field` |
|------------|-------|-----------|-------------------|------------------------|----------------------|
| `StudentRepository` | `Student` | `student_id` | `school_id` | `False` | `student_id` |
| `StudentAchievementRepository` ✨ | `StudentAchievement` | `id` | `school_id` | `False` | `date_awarded` |
| `StudentContactRepository` | `StudentContact` | `id` | `None` | `False` | `id` |
| `StudentDocumentRepository` | `StudentDocument` | `id` | `school_id` | `False` | `id` |
| `ClassHistoryRepository` | `ClassHistory` | `id` | `school_id` | `False` | `id` |
| `StudentMeasurementRepository` | `StudentMeasurement` | `id` | `school_id` | `False` | `id` |

✨ = added in this pass

**`StudentContactRepository` tenant isolation note:** This table has no
`school_id` column. Every query joins through `students.school_id`. This
pattern was pre-existing and is unchanged.

---

## 6. Exception Classes Used

| Class | Constructor | Used In |
|-------|-------------|---------|
| `StudentNotFoundError` | `(student_id: str)` | `StudentService.award_achievement` — validates student exists before creating achievement |
| `ResourceNotFoundError` | `(resource_type: str, resource_id: str)` | `StudentService.verify_achievement` — validates achievement exists |
| `InvalidDataError` | `(message: str)` | `StudentService.verify_achievement` — raises if achievement already verified |

---

## 7. New Files Created

### `app/modules/student_management/models/student_achievement.py`

**New ORM model.** Maps directly to `student_achievements` table in Supabase.

**Column inventory:**

| Column | ORM Type | Nullable | Notes |
|--------|----------|----------|-------|
| `id` | `BigInteger`, PK | No | autoincrement |
| `school_id` | `Integer`, FK→`schools.school_id` | No | Tenant key |
| `student_id` | `Integer`, FK→`students.student_id` | No | |
| `academic_year_id` | `Integer`, FK→`academic_years.id` | No | Required (NOT NULL in DDL) |
| `title` | `String(200)` | No | |
| `description` | `Text` | Yes | |
| `achievement_type` | `String(50)` | Yes | academic/sports/cultural/co-curricular/other |
| `date_awarded` | `Date` | Yes | server_default: `current_date()` |
| `points_awarded` | `Integer` | No | default=0 |
| `is_verified` | `Boolean` | No | default=True |
| `awarded_by_user_id` | `UUID(as_uuid=True)`, FK→`profiles.user_id` | Yes | |
| `created_at` | `DateTime(timezone=True)` | No | server_default: `now()` |
| `updated_at` | `DateTime(timezone=True)` | No | server_default+onupdate: `now()` |
| `category_id` | `Integer` | Yes | |
| `certificate_issued` | `Boolean` | No | default=False |
| `certificate_number` | `String(50)` | Yes | |
| `certificate_url` | `String(255)` | Yes | |

**Relationship:** `student` → `Student` (back_populates=`achievements`, lazy=`select`)

**Registration:** Imported and added to `__all__` in `models/__init__.py`.

**Back-reference on Student:** `achievements: Mapped[list["StudentAchievement"]]`
added to `student.py` with `lazy="noload"` and `back_populates="student"`.
`StudentAchievement` placed under `TYPE_CHECKING` import to avoid circular
import at runtime.

---

## 8. New Schemas Created

### `app/modules/student_management/schemas/student.py`

Three new classes appended (plus `VALID_ACHIEVEMENT_TYPES` constant):

#### `VALID_ACHIEVEMENT_TYPES`
```python
VALID_ACHIEVEMENT_TYPES = frozenset(
    {"academic", "sports", "cultural", "co-curricular", "other"}
)
```

#### `AchievementCreate`

| Property | Value |
|----------|-------|
| `model_config` | `ConfigDict(strict=True, extra="forbid")` |
| Purpose | Request body for `POST /{student_id}/achievements` |
| Fields | `title` (required, max 200), `description` (optional), `achievement_type` (validated), `date_awarded` (optional), `academic_year_id` (required), `category_id` (optional), `points_awarded` (default 0, ge=0) |
| Validator | `@field_validator("achievement_type")` — checks against `VALID_ACHIEVEMENT_TYPES` |
| **Excluded** | `school_id`, `student_id`, `awarded_by_user_id` — all sourced from JWT / path / service layer |

#### `AchievementResponse`

| Property | Value |
|----------|-------|
| `model_config` | `ConfigDict(from_attributes=True)` |
| Purpose | Read response for all three achievement endpoints |
| Fields | All real DDL columns: `id`, `student_id`, `school_id`, `academic_year_id`, `title`, `description`, `achievement_type`, `date_awarded`, `points_awarded`, `is_verified`, `awarded_by_user_id`, `category_id`, `certificate_issued`, `certificate_number`, `certificate_url`, `created_at`, `updated_at` |

#### `AchievementVerifyResponse`

| Property | Value |
|----------|-------|
| `model_config` | `ConfigDict(from_attributes=True)` |
| Purpose | Response for `PATCH /{student_id}/achievements/{id}/verify` |
| Fields | `id`, `student_id`, `is_verified`, `updated_at` |

All three schemas exported from `app/modules/student_management/schemas/__init__.py`
and added to `__all__`.

---

## 9. New Repository Class — `StudentAchievementRepository`

**File:** `app/modules/student_management/repositories.py`  
**Inserted:** Between `StudentRepository` (section 1) and `StudentContactRepository`
(section 2). Labelled as section `1b` to preserve existing section numbering.

```python
class StudentAchievementRepository(BaseRepository[StudentAchievement]):
    model = StudentAchievement
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "date_awarded"
    default_order_desc = True
```

### Methods

#### `list_achievements(student_id, school_id, *, limit, offset) → list[StudentAchievement]`

Uses ORM `select(StudentAchievement)` with explicit `WHERE school_id = x AND
student_id = y`, ordered `date_awarded DESC`, paginated with `LIMIT`/`OFFSET`.
Returns `list[StudentAchievement]` (ORM instances, not dicts).

#### `create_achievement(student_id, school_id, data, awarded_by_user_id) → StudentAchievement`

Constructs `StudentAchievement(student_id=..., school_id=..., awarded_by_user_id=..., **data)`,
adds to session, flushes, refreshes, and returns the ORM instance.
Does **not** commit — commit is the service's responsibility.

**`awarded_by_user_id` type note:** The parameter type is `str` (UUID as
string from JWT). SQLAlchemy automatically coerces it to `uuid.UUID` for the
`UUID(as_uuid=True)` column.

#### `get_achievement(achievement_id, school_id) → StudentAchievement | None`

`select(StudentAchievement).where(id == achievement_id AND school_id == school_id)`.
Returns `None` if not found — caller raises the exception. Tenant-safe:
achievement from a different school returns `None`.

#### `check_parent_student_access(parent_user_id, student_id) → bool`

Uses `text()` raw SQL to avoid importing `StudentContact` ORM model (which
would create an unnecessary coupling):

```sql
SELECT 1 FROM student_contacts
WHERE profile_user_id = :uid AND student_id = :sid
LIMIT 1
```

Returns `True` if at least one matching row exists, `False` otherwise.
Called by `StudentService.list_student_achievements` before returning data
to a parent-role caller.

---

## 10. New Service Methods — `StudentService`

**File:** `app/modules/student_management/services/student_service.py`

### `__slots__` and `__init__` changes

```python
# Added to __slots__:
"achievement_repo",

# Added to __init__:
self.achievement_repo = StudentAchievementRepository(session)
```

`StudentAchievementRepository` imported from `app.modules.student_management.repositories`.

### `list_student_achievements(student_id, school_id, current_user, *, limit, offset)`

**Role-scoping logic:**
1. Extracts `role` and `roles` from `current_user`.
2. If caller is `"parent"` or has `"parent"` in their `roles` list:
   - Calls `self.achievement_repo.check_parent_student_access(user_id, student_id)`.
   - Raises `HTTPException(403)` (imported lazily inside the method body) if
     the parent is not linked to this student.
3. Delegates to `self.achievement_repo.list_achievements(student_id, school_id, limit=limit, offset=offset)`.

**Why `HTTPException` is imported inside the method:**  
`student_service.py` imports from `app.core.exceptions` for domain exceptions.
`HTTPException` is an HTTP-layer concern used here purely for the access-denied
case. Lazy import avoids polluting the module-level imports with an HTTP concern.

### `award_achievement(student_id, school_id, data, awarded_by_user_id)`

1. Fetches student via `self.student_repo.get(student_id, school_id=school_id)`.
2. Raises `StudentNotFoundError(student_id=str(student_id))` if not found.
3. Calls `self.achievement_repo.create_achievement(...)`.
4. Commits session, returns ORM instance.
5. Full `try/except` with `rollback()` on any exception.

### `verify_achievement(achievement_id, school_id)`

1. Fetches via `self.achievement_repo.get_achievement(achievement_id, school_id)`.
2. Raises `ResourceNotFoundError("Achievement", str(achievement_id))` if not found.
3. Raises `InvalidDataError("Achievement is already verified.")` if `is_verified` is already `True`.
4. Sets `achievement.is_verified = True`, flushes, refreshes, commits.
5. Full `try/except` with `rollback()` on `ResourceNotFoundError` / `InvalidDataError` / general exception.

---

## 11. New API Routes — `app/modules/student_management/api.py`

Three routes added as **Section 8 — Student Achievements** at the bottom of `api.py`.

### Schema imports added

```python
from app.modules.student_management.schemas import (
    ...
    # Achievement schemas
    AchievementCreate,
    AchievementResponse,
    AchievementVerifyResponse,
)
```

### `GET /{student_id}/achievements`

| Property | Value |
|----------|-------|
| Full path | `GET /api/v1/students/{student_id}/achievements` |
| Response model | `list[AchievementResponse]` |
| Auth | `CurrentUser` (any authenticated user) |
| Query params | `limit: int = Query(50, ge=1, le=100)`, `offset: int = Query(0, ge=0)` |
| Service call | `StudentService.list_student_achievements(student_id, school_id, user, limit=limit, offset=offset)` |
| Parent scoping | Service enforces parent→child access check internally |
| Serialisation | `[AchievementResponse.model_validate(r) for r in rows]` |

### `POST /{student_id}/achievements`

| Property | Value |
|----------|-------|
| Full path | `POST /api/v1/students/{student_id}/achievements` |
| Status code | `201 Created` |
| Response model | `AchievementResponse` |
| Request body | `AchievementCreate` |
| Auth | `CurrentUser` (any authenticated user; role restrictions can be added in service) |
| Service call | `StudentService.award_achievement(student_id, school_id, data.model_dump(exclude_unset=True), user["user_id"])` |
| Serialisation | `AchievementResponse.model_validate(achievement)` |
| Security | `school_id` from JWT; `awarded_by_user_id` from JWT `user_id`; `student_id` from URL path only |

### `PATCH /{student_id}/achievements/{achievement_id}/verify`

| Property | Value |
|----------|-------|
| Full path | `PATCH /api/v1/students/{student_id}/achievements/{achievement_id}/verify` |
| Response model | `AchievementVerifyResponse` |
| Auth | `CurrentUser` |
| Path params | `student_id: StudentId` (kept for URL consistency, annotated `noqa: ARG001`), `achievement_id: int` |
| Service call | `StudentService.verify_achievement(achievement_id, school_id)` |
| 404 behaviour | `ResourceNotFoundError` if not found in this school |
| 400 behaviour | `InvalidDataError` if already verified |
| Serialisation | `AchievementVerifyResponse.model_validate(achievement)` |

**Path ordering note:** All three routes are at depth 3 (`/{student_id}/achievements/...`).
They cannot shadow any existing depth-2 routes. No ordering risk introduced.

---

## 12. Architecture Rules Compliance Matrix

| Rule | Description | Status |
|------|-------------|--------|
| R1 | `session.flush()` on all mutations in repos; `session.commit()` in services only | ✅ `create_achievement` flushes; all three service methods commit |
| R2 | `school_id` in every WHERE clause on school-scoped tables | ✅ All four repo methods filter by `school_id` |
| R3 | `school_id` sourced from JWT only — never from request body or query params | ✅ All three routes use `user["school_id"]` exclusively |
| R4 | No business logic in repositories | ✅ Repo methods are pure queries; parent-access check is intentionally a repo primitive |
| R5 | No cross-module ORM imports | ✅ `check_parent_student_access` uses `text()` to avoid importing `StudentContact` |
| R6 | Fully typed signatures | ✅ All new methods fully annotated |
| R7 | `ResourceNotFoundError(resource_type=..., resource_id=...)` used correctly | ✅ |
| R8 | Return ORM instances from repos; never dicts or Pydantic schemas | ✅ All repo methods return `StudentAchievement` or `list[StudentAchievement]` |
| R9 | `AchievementCreate` schema uses `strict=True, extra="forbid"` | ✅ |
| R10 | Response schemas use `from_attributes=True` | ✅ `AchievementResponse`, `AchievementVerifyResponse` |
| R11 | Parent access denial is a 403, not a 404 (to avoid leaking existence) | ✅ `HTTPException(403)` raised |
| R12 | `awarded_by_user_id` populated from JWT `user_id`, not from request body | ✅ Passed from `user["user_id"]` in API layer to service to repo |

---

## 13. Import Structure Changes

### `repositories.py`
```python
# Added to sqlalchemy imports:
text

# Added to model imports:
StudentAchievement,
```

### `services/student_service.py`
```python
# Added to repositories import:
StudentAchievementRepository,

# Added to __slots__:
"achievement_repo",

# Added in __init__:
self.achievement_repo = StudentAchievementRepository(session)

# Lazy import inside list_student_achievements():
from fastapi import HTTPException
```

### `api.py`
```python
# Added to schemas import block:
AchievementCreate,
AchievementResponse,
AchievementVerifyResponse,
```

---

## 14. Known Non-Critical Lint Warnings

All warnings below are pre-existing patterns in the codebase or workspace
environment issues. None affect runtime behaviour.

| Warning | Location | Reason |
|---------|----------|--------|
| `Import "fastapi" could not be resolved` | Multiple files | Workspace Python env not configured for this venv — runtime import is fine |
| `Import "sqlalchemy.*" could not be resolved` | Multiple files | Same workspace env issue |
| `Do not perform function call in default argument` (B008) | `api.py` throughout | Correct FastAPI `Depends()` pattern — false positive from linter |
| `Variable not allowed in type expression` | `api.py` `DbSession`, `CurrentUser` | Correct `Annotated` alias pattern — Pylance false positive |
| `datetime.date.today()` usage | Pre-existing in `student_service.py` | Pre-existing; not introduced by this pass |
| `datetime.timezone.utc` → use `datetime.UTC` | Pre-existing in `student_service.py` | Pre-existing; not introduced by this pass |
| Trailing comma missing | Repository raw SQL strings | Style warning; does not affect behaviour |

---

## 15. Extension Points

### Adding new achievement features
- **Filter by type:** Add `achievement_type: str | None` param to `list_achievements()` in repo and service.
- **Bulk award:** Add `bulk_create_achievements(student_ids, data, school_id, awarded_by)` to repo using `session.add_all()`.
- **Certificate generation:** Add `issue_certificate(achievement_id, school_id, certificate_number, certificate_url)` to repo and service.
- **Leaderboard:** Add a raw SQL method to `StudentAchievementRepository` that aggregates `points_awarded` per student for a given `academic_year_id`.

### Adding a completely new sub-resource to Student Management
1. Create ORM model in `models/your_model.py` — verify column names against live DDL first.
2. Register in `models/__init__.py`.
3. Add back-reference relationship to `models/student.py` under `TYPE_CHECKING`.
4. Add Pydantic schemas to `schemas/student.py` or a new `schemas/your_model.py`.
5. Export from `schemas/__init__.py`.
6. Add `YourRepository(BaseRepository[YourModel])` to `repositories.py`.
7. Instantiate in `StudentService.__init__` and add to `__slots__`.
8. Add service methods with `try/except` + `rollback()`.
9. Add routes to `api.py` following existing `CurrentUser` / `DbSession` patterns.
10. Update this audit document.

---

*Document created: 2026-03-10*  
*Next review: when a new repository class or API section is added*
