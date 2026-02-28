# HR Module — Schemas Layer

**Location:** `app/modules/hr/schemas/`
**Framework:** FastAPI + Pydantic v2
**Python:** 3.11+

This folder contains all Pydantic v2 API contracts for the HR module. It is a **pure schema layer** — no SQLAlchemy models, no repositories, no service logic, no endpoints.

---

## File Overview

| File | Schemas Defined | Purpose |
|---|---|---|
| `teacher.py` | 11 | Employment status, teacher profile, teacher-subject assignments |
| `attendance.py` | 12 | Shift templates, shift assignments, check-in/out, attendance records, late arrivals |
| `biometric.py` | 8 | Biometric device registry, raw log ingest, processing triggers |
| `leaves.py` | 5 | Leave applications and approval workflow |
| `development.py` | 8 | Professional development activities, feedback cycles, 360° feedback |
| `collaboration.py` | 17 | Staff wall posts/comments/likes, task management, inventory assignments |
| `__init__.py` | — | Re-exports all 61 schemas via `__all__` |

---

## Universal Design Decisions

### Pydantic v2 Only
All schemas use `model_config = ConfigDict(...)` — **no `class Config:`**, no `Optional[]`, no v1 syntax.

### Two ConfigDict patterns — applied consistently:

```python
# Mutation inputs (Create, Update, action Requests)
model_config = ConfigDict(strict=True, extra="forbid")

# API outputs (Response, Summary)
model_config = ConfigDict(from_attributes=True)
```

### Python 3.11+ union syntax
```python
# Correct
reason: str | None = None

# Never used
reason: Optional[str] = None
```

### Multi-tenant isolation
`school_id` is **never** accepted from any client. It is injected server-side from the JWT. It appears only on Response schemas as a read-only field.

### Server-managed fields — never in Create/Update
The following are excluded from all writable schemas:

| Field | Why excluded |
|---|---|
| `school_id` | JWT-injected |
| `approved_by`, `approved_at` | Set on state transition |
| `modified_by` | Audit field, set by server |
| `posted_by`, `commented_by`, `assigned_by` | Set from JWT current_user |
| `completed_at`, `submitted_at`, `recorded_at` | Server-set timestamps |
| `work_duration_minutes` | DB-computed from check-in/out diff |
| `is_deleted`, `deleted_at` | Internal soft-delete |
| `processed` | Internal biometric tracking flag |

---

## File-by-File Changes

---

### `teacher.py` — 11 schemas

#### `EmploymentStatusCreate` / `EmploymentStatusUpdate`
- Input schemas for the `employment_statuses` lookup table.
- `status_name` has `min_length=1` guard.

#### `EmploymentStatusResponse`
- Read-only output with `status_id` and `school_id`.

#### `TeacherCreate`
- Links a teacher to an existing `user_id` (UUID — cross-module FK to `profiles`).
- `user_id` is required and immutable once set.
- `qualifications` and `certifications` are `list[dict]` (JSONB arrays), default `[]`.
- **Validator:** `years_of_experience` must be `>= 0`.

#### `TeacherUpdate`
- All fields from `TeacherCreate` made optional, **except `user_id`** — the user a teacher maps to cannot be changed.
- Adds `is_active: bool | None` for soft-activating/deactivating.

#### `TeacherSummary` / `TeacherResponse`
- `TeacherSummary` is the lightweight list-view projection.
- `TeacherResponse` is the full detail view with all fields plus a nested `EmploymentStatusResponse`.

#### `TeacherSubjectCreate` / `TeacherSubjectUpdate`
- **Validator:** `proficiency_level` must be one of `beginner`, `intermediate`, `advanced`, `expert`.
- **Validator:** `years_teaching_subject` must be `>= 0`.

#### `TeacherSubjectResponse`
- Includes `teacher_id`, `subject_id`, `proficiency_level`, and `created_at`.

#### `TeacherListResponse`
- Paginated wrapper: `total`, `limit`, `offset`, `items: list[TeacherSummary]`.

---

### `attendance.py` — 12 schemas

#### `StaffShiftCreate`
- **Validator:** `grace_period_minutes` must be `0–120`.
- **Validator:** `half_day_late_minutes` must be `30–480`.
- **Cross-field `@model_validator`:** `end_time` must be strictly after `start_time`.

#### `StaffShiftUpdate`
- All fields optional; same individual validators applied conditionally.

#### `StaffShiftResponse`
- Full shift detail including `school_id` and `created_at`.

#### `ShiftAssignRequest`
- Action schema to assign a shift to a staff member.
- `user_id` (UUID) + `shift_id` required. `effective_from` defaults to today in service.

#### `ShiftAssignmentResponse`
- Includes nested `StaffShiftResponse`.

#### `CheckInRequest`
- Staff self-service check-in.
- `check_in_time` optional — service defaults to `now()`.
- **Validator:** `attendance_mode` must be `manual`, `app`, or `web`. **`biometric` is explicitly excluded** — biometric is server-side only.

#### `CheckOutRequest`
- Mirrors `CheckInRequest` — `check_out_time` optional.

#### `ManualAttendanceRequest`
- Admin override schema.
- **Validator:** `status` must be one of `present`, `absent`, `half_day`, `on_leave`, `holiday`.

#### `StaffAttendanceResponse`
- Includes `work_duration_minutes` as a **read-only** field (DB-computed, never writable).

#### `DailySummaryResponse` / `MonthlyStatsResponse`
- Aggregate query results — plain `BaseModel` (no `from_attributes`).
- `MonthlyStatsResponse.total_work_hours` is a `float` (sum of minutes / 60).

#### `StaffLateArrivalResponse`
- Exposes `recorded_at` (server-set) as a read-only field.

#### `ExcuseLateRequest`
- Action schema: admin optionally provides a reason to excuse a late arrival.

---

### `biometric.py` — 8 schemas

#### `BiometricDeviceCreate` / `BiometricDeviceUpdate`
- **Validator:** `status` must be `active`, `offline`, or `maintenance`.
- `device_serial` has `min_length=1`.

#### `BiometricDeviceResponse`
- Includes `last_sync_at` (nullable — populated by sync jobs).

#### `BiometricLogEntry`
- Single punch event in a bulk ingest.
- **Validator:** `direction` (optional) must be `in`, `out`, or `auto`.

#### `BiometricLogIngestRequest`
- Bulk ingest wrapper: `device_id` + `logs: list[BiometricLogEntry]` with `min_length=1`.
- **Not a standard Create** — designed for device-push payloads.

#### `BiometricLogResponse`
- `processed` is **response-only** (internal tracking flag — never in Create).

#### `BiometricProcessTriggerRequest`
- Admin action to manually trigger log reconciliation for a specific device.

#### `BiometricProcessResult`
- Structured result summary with counts for `logs_processed`, `attendance_records_created`, `attendance_records_updated`, and `errors: list[str]`.

---

### `leaves.py` — 5 schemas

#### `LeaveApplyRequest`
- Staff-facing leave application.
- **Cross-field `@model_validator`:** `end_date >= start_date` — raises `"end_date must be on or after start_date"`.

#### `LeaveDecisionRequest`
- Admin approval/rejection action schema — only an optional `remarks` field.
- `approved_by` and `approved_at` are **excluded** (server-set on the state transition endpoint).

#### `StaffLeaveResponse`
- Full detail including `approved_by` and `approved_at` (read-only).

#### `StaffLeaveSummary`
- Lightweight list-view projection: no `reason`, `approved_by`, or `approved_at`.

#### `LeaveListResponse`
- Paginated wrapper: `total`, `limit`, `offset`, `items: list[StaffLeaveSummary]`.

---

### `development.py` — 8 schemas

#### `ProfessionalDevelopmentCreate` / `ProfessionalDevelopmentUpdate`
- **Validator:** `activity_type` (optional) must be `workshop`, `seminar`, `certification`, or `course`.
- **Validator:** `duration_hours` must be `> 0` if provided.
- **Validator:** `status` must be `planned`, `ongoing`, or `completed`.
- **Cross-field `@model_validator`:** `end_date >= start_date` when both are provided.

#### `ProfessionalDevelopmentResponse`
- Includes `user_id` (who attended), `school_id`, and `created_at`.

#### `FeedbackCycleCreate`
- **Cross-field `@model_validator`:** `end_date` must be strictly **after** `start_date` (not equal — a cycle must span at least two days).

#### `FeedbackCycleUpdate`
- All fields optional. No cross-field validator (partial updates — service handles consistency).

#### `FeedbackCycleResponse`
- Full cycle detail including `school_id` and `created_at`.

#### `FeedbackSubmitRequest`
- Action schema for submitting 360° feedback.
- `reviewer_id` is **not in the request body** — derived from JWT in the service layer.
- **Validator:** `feedback_type` must be `self`, `peer`, `supervisor`, or `subordinate`.
- **Validator:** `ratings` dict values must each be an integer between `1` and `5` inclusive.
- The `self` feedback constraint (reviewer == reviewee) is enforced by the service layer, not the schema.

#### `StaffFeedbackResponse`
- Includes both `reviewer_id` and `reviewee_id` as read-only fields.

---

### `collaboration.py` — 17 schemas

#### `StaffWallPostCreate`
- **Validator:** `post_type` (optional) must be `announcement`, `update`, `achievement`, or `question`.
- **Validator:** `visibility` must be `all`, `teachers`, `admins`, or `department`.
- **Cross-field `@model_validator`:** if `visibility == "department"`, `target_department` must not be null/empty — raises `"target_department is required when visibility is 'department'"`.
- `posted_by` is excluded — server-set from JWT.

#### `StaffWallPostUpdate`
- Same validators as Create, including the visibility+department cross-field check.

#### `StaffWallPostSummary`
- `comment_count` and `like_count` default to `0` — populated by the service layer (not ORM-direct).

#### `StaffWallPostResponse`
- Full detail with `image_urls`, `document_urls`, and nested `comments: list[StaffWallCommentResponse]`.

#### `StaffWallCommentCreate`
- Single field: `comment_text` with `min_length=1`.
- `commented_by` is excluded — server-set from JWT.

#### `StaffWallCommentResponse`
- Includes `commented_by` and `commented_at` as read-only fields.

#### `LikeToggleResponse`
- Plain `BaseModel` (no `from_attributes`) — aggregate toggle result with `liked: bool` and `like_count: int`.

#### `StaffTaskCreate`
- **Validator:** `priority` must be `low`, `medium`, `high`, or `urgent`.
- `assigned_by` is excluded — server-set from JWT.

#### `StaffTaskUpdate`
- `assigned_to` is **excluded** — tasks cannot be reassigned via update.
- `status` is **excluded** — use `TaskStatusUpdateRequest` instead.
- `completed_at` is **excluded** — server-set on completion.

#### `TaskStatusUpdateRequest`
- Action schema for status-only transitions.
- **Validator:** `status` must be `in_progress`, `completed`, or `cancelled`. **`assigned` is excluded** — it is the initial state, not a valid transition target.

#### `StaffTaskSummary` / `StaffTaskResponse`
- `StaffTaskSummary` is the list-view projection without `description` or `attachment_urls`.
- `StaffTaskResponse` adds `description`, `attachment_urls`, and `completed_at` (server-set, read-only).

#### `TaskListResponse`
- Paginated wrapper: `total`, `limit`, `offset`, `items: list[StaffTaskSummary]`.

#### `InventoryAssignRequest`
- Assign a school asset to a staff member.
- Both `inventory_item_id` and `inventory_serial_number` are optional for flexibility (cross-module FK to `inventory_items`).

#### `InventoryReturnRequest`
- Action schema: `return_date` optional — defaults to today in service.

#### `StaffInventoryAssignmentResponse`
- Full assignment detail with `status` (e.g. `assigned`, `returned`).

---

## `__init__.py` — Public Exports

All 61 schemas are imported and listed in `__all__`, enabling clean module-level imports:

```python
from app.modules.hr.schemas import (
    TeacherCreate,
    TeacherResponse,
    StaffLeaveResponse,
    FeedbackSubmitRequest,
    StaffWallPostCreate,
    # ...etc
)
```

---

## Validator Coverage Summary

| Validator Type | Locations |
|---|---|
| Enum validators (`@field_validator`) | `proficiency_level`, `attendance_mode`, `attendance status`, `device status`, `biometric direction`, `activity_type`, `dev status`, `feedback_type`, `post_type`, `visibility`, `priority`, `task status` |
| Range validators (`@field_validator`) | `grace_period_minutes`, `half_day_late_minutes`, `years_of_experience`, `years_teaching_subject`, `duration_hours`, `ratings` values |
| Date range validators (`@model_validator`) | `StaffShiftCreate`, `LeaveApplyRequest`, `FeedbackCycleCreate`, `ProfessionalDevelopmentCreate/Update` |
| Cross-field validators (`@model_validator`) | `StaffWallPostCreate/Update` (visibility + department) |
| `extra="forbid"` | All Create/Update schemas |
