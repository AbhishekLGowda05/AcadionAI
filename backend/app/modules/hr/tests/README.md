# HR Module — Unit Tests

> **Last updated:** 11 Mar 2026  
> **Final results:** **234 passed**, 1 pre-existing failure  
> **Framework:** pytest · asyncio_mode=auto · fully mocked (no real DB)

---

## Overview

This directory contains the complete unit-test suite for the **HR module** of the AcadionAI School ERP platform. Every test is **async**, uses a mocked `AsyncSession`, and never touches a real database. Tests cover both the **repository** layer and the **service** layer.

### Run the suite

```bash
cd backend
python -m pytest app/modules/hr/tests/ -v --tb=short -q
```

---

## Test Files

| File | Classes | Tests | Purpose |
|---|---|---|---|
| `test_repositories.py` | 5 | 70 | Repository-layer unit tests |
| `test_services.py` | 6 | 164 | Service-layer unit tests |
| `conftest.py` | — | — | Shared fixtures & factories (`school_id=42`) |

---

## `test_repositories.py` — Repository Layer (70 tests)

### `TestTeacherRepository` (20 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_by_user_id_returns_teacher_when_found` | Returns teacher row by user_id |
| 2 | `test_get_by_user_id_returns_none_when_not_found` | Returns `None` on miss |
| 3 | `test_list_active_returns_list_of_teachers` | Lists active teachers |
| 4 | `test_list_active_filters_by_school_id` | Tenant isolation on list |
| 5 | `test_get_with_subjects_returns_teacher` | Eager-loads subjects |
| 6 | `test_get_with_subjects_returns_none` | Returns `None` when not found |
| 7 | `test_deactivate_sets_is_active_false` | Sets `is_active = False` |
| 8 | `test_deactivate_returns_none_when_not_found` | Handles missing teacher |
| 9 | `test_reactivate_sets_is_active_true` | Sets `is_active = True` |
| 10 | `test_reactivate_returns_none_when_not_found` | Handles missing teacher |
| 11 | `test_list_statuses_returns_employment_statuses` | Lists employment statuses |
| 12 | `test_create_status_calls_session_add_and_flush` | Adds and flushes status |
| 13 | `test_create_status_duplicate_raises` | `DuplicateResourceError` on conflict |
| 14 | `test_assign_subject_clears_primary_when_is_primary_true` | Clears previous primary |
| 15 | `test_assign_subject_does_not_clear_primary_when_false` | Preserves existing primary |
| 16 | `test_remove_subject_returns_false_when_not_found` | Returns `False` on miss |
| 17 | `test_remove_subject_deletes_and_returns_true` | Deletes and returns `True` |
| 18 | `test_get_subjects_returns_list` | Gets subject list |
| 19 | `test_get_by_user_id_calls_execute_with_session` | Verifies execute call |

### `TestAttendanceRepository` (16 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_shifts_returns_all_school_shifts` | Lists shifts for school |
| 2 | `test_create_shift_clears_defaults_when_is_default_true` | Clears other defaults |
| 3 | `test_create_shift_no_clear_when_is_default_false` | Preserves defaults |
| 4 | `test_create_shift_duplicate_raises` | `DuplicateResourceError` |
| 5 | `test_get_or_create_returns_existing_with_false` | Returns existing record |
| 6 | `test_get_or_create_creates_new_with_true` | Creates new record |
| 7 | `test_assign_shift_upsert_returns_assignment` | Upserts shift assignment |
| 8 | `test_get_attendance_range_returns_list` | Retrieves date-ranged records |
| 9 | `test_excuse_late_arrival_sets_is_excused_true` | Excuses a late arrival |
| 10 | `test_excuse_late_arrival_returns_none_when_not_found` | Handles missing arrival |
| 11 | `test_get_daily_attendance_returns_records` | Daily attendance lookup |
| 12 | `test_update_attendance_sets_fields` | Updates attendance fields |
| 13 | `test_update_attendance_returns_none_when_not_found` | Handles missing record |
| 14 | `test_list_shifts_calls_execute` | Verifies execute call |

### `TestBiometricRepository` (7 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_bulk_insert_logs_returns_zero_for_empty_list` | Empty list returns 0 |
| 2 | `test_bulk_insert_logs_returns_rowcount` | Returns correct row count |
| 3 | `test_bulk_insert_logs_stamps_school_id` | Stamps school_id on all rows |
| 4 | `test_get_unprocessed_logs_returns_list` | Lists unprocessed logs |
| 5 | `test_mark_logs_processed_returns_zero_for_empty_list` | Empty list returns 0 |
| 6 | `test_mark_logs_processed_returns_rowcount` | Returns correct row count |
| 7 | `test_list_devices_returns_list` | Lists biometric devices |
| 8 | `test_create_device_calls_add_and_flush` | Adds and flushes device |

### `TestLeaveAndDevelopmentRepository` (9 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_create_leave_sets_status_pending` | Leave created as `pending` |
| 2 | `test_update_leave_status_sets_approved_fields` | Sets approved_by / approved_at |
| 3 | `test_update_leave_status_returns_none_when_not_found` | Handles missing leave |
| 4 | `test_get_active_cycle_returns_cycle` | Finds active feedback cycle |
| 5 | `test_submit_feedback_calls_add_and_flush` | Adds and flushes feedback |
| 6 | `test_submit_feedback_catches_integrity_error` | `DuplicateResourceError` |
| 7 | `test_get_feedback_for_reviewee_returns_list` | Lists feedback for reviewee |
| 8 | `test_list_leaves_returns_list` | Lists leaves with filters |
| 9 | `test_count_leaves_returns_integer` | Returns leave count |

### `TestCollaborationRepository` (12 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_posts_returns_posts` | Lists wall posts |
| 2 | `test_toggle_like_returns_false_when_removing_existing` | Removes existing like |
| 3 | `test_toggle_like_returns_true_when_adding_new` | Adds new like |
| 4 | `test_toggle_like_delete_includes_school_id` | Tenant isolation on delete |
| 5 | `test_add_comment_raises_when_post_not_found` | `ResourceNotFoundError` |
| 6 | `test_add_comment_adds_when_post_found` | Adds comment |
| 7 | `test_get_like_count_returns_integer` | Returns like count |
| 8 | `test_create_task_calls_add_and_flush` | Adds and flushes task |
| 9 | `test_update_task_status_sets_status` | Updates task status |
| 10 | `test_update_task_status_returns_none_when_not_found` | Handles missing task |
| 11 | `test_delete_post_returns_true_on_success` | Deletes post |
| 12 | `test_delete_post_returns_false_when_not_found` | Returns `False` on miss |
| 13 | `test_pin_post_sets_is_pinned` | Sets pinned flag |
| 14 | `test_create_inventory_assignment_calls_add` | Adds inventory assignment |
| 15 | `test_count_tasks_returns_integer` | Returns task count |

---

## `test_services.py` — Service Layer (164 tests)

### `TestTeacherService` (30 tests)

**Pre-existing tests:**
- CRUD: `list_teachers_returns_paginated_response`, `get_teacher_returns_response_when_found`, `get_teacher_raises_not_found_when_none`, `create_teacher_raises_duplicate_when_user_id_exists`, `create_teacher_calls_commit_on_success`, `create_teacher_school_id_from_current_user`
- Lifecycle: `deactivate_teacher_raises_permission_denied_for_non_admin`, `deactivate_teacher_raises_invalid_data_when_already_inactive`, `deactivate_teacher_success`, `deactivate_teacher_raises_not_found`, `reactivate_teacher_raises_invalid_data_when_already_active`, `reactivate_teacher_success`, `delete_teacher_raises_permission_denied_for_non_admin`, `delete_teacher_success`
- Subjects: `assign_subject_raises_when_teacher_not_found`, `assign_subject_raises_duplicate`, `assign_subject_success`, `remove_subject_raises_when_last_primary`, `remove_subject_succeeds_when_not_last`, `remove_subject_raises_not_found`, `list_teacher_subjects_raises_when_not_found`, `list_teacher_subjects_returns_list`

**🆕 Newly added tests:**

| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_teacher_by_user_id_returns_response` | Retrieves teacher by `user_id` and returns response via `model_validate` |
| 2 | `test_get_teacher_by_user_id_raises_not_found` | Raises `TeacherNotFoundError` when user_id has no teacher record |
| 3 | `test_list_employment_statuses_returns_list` | Lists all employment statuses for the school |
| 4 | `test_create_employment_status_raises_permission_for_non_admin` | Non-admin users cannot create employment statuses |
| 5 | `test_create_employment_status_success` | Admin can create, session commits |
| 6 | `test_update_employment_status_raises_permission_for_non_admin` | Non-admin users cannot update |
| 7 | `test_update_employment_status_raises_not_found` | Raises `ResourceNotFoundError` when status_id missing |
| 8 | `test_update_employment_status_success` | Admin can update, fields applied, session commits |

### `TestAttendanceService` (17 tests)

All pre-existing — shift CRUD, check-in/check-out, daily summary, monthly stats, late arrivals, excuse late, manual attendance mark.

### `TestLeaveAndDevelopmentService` (30 tests)

**Pre-existing tests:**
- Leave: `apply_leave_raises_on_overlapping_pending/approved`, `apply_leave_succeeds_when_no_overlap`, `apply_leave_school_id_from_current_user`, `approve_leave_raises_permission_for_non_admin`, `approve_leave_raises_when_not_found`, `approve_leave_raises_when_not_pending`, `approve_leave_success`, `reject_leave_raises_when_not_pending`, `reject_leave_success`, `cancel_leave_raises_when_not_owner`, `cancel_leave_raises_when_not_pending`, `cancel_leave_success`
- Feedback submit: `submit_feedback_raises_when_cycle_not_active`, `submit_feedback_injects_reviewer_from_current_user`, `submit_feedback_self_review_enforces_reviewee_is_self`
- Development update: `update_development_raises_permission_for_non_owner`, `update_development_allows_admin`

**🆕 Newly added tests:**

| # | Test | What it verifies |
|---|---|---|
| 1 | `test_log_development_activity_commits` | Logs a development activity and commits |
| 2 | `test_list_development_own_user` | Staff can list own development activities |
| 3 | `test_list_development_admin_can_view_others` | Admin can view any user's activities |
| 4 | `test_list_development_non_admin_cannot_view_others` | Non-admin forced to own user_id |
| 5 | `test_create_feedback_cycle_raises_permission_for_non_admin` | Non-admin cannot create cycles |
| 6 | `test_create_feedback_cycle_success` | Admin creates cycle, commits |
| 7 | `test_list_feedback_cycles_returns_list` | Lists all feedback cycles for school |
| 8 | `test_get_active_feedback_cycle_found` | Retrieves active cycle |
| 9 | `test_get_active_feedback_cycle_raises_not_found` | Raises `ResourceNotFoundError` when no active cycle |
| 10 | `test_update_feedback_cycle_raises_permission_for_non_admin` | Non-admin cannot update cycles |
| 11 | `test_update_feedback_cycle_raises_not_found` | Raises error when cycle missing |
| 12 | `test_update_feedback_cycle_success` | Admin updates cycle, fields applied |
| 13 | `test_get_my_feedback_received_returns_list` | Lists feedback received by current user |
| 14 | `test_get_feedback_given_returns_list` | Lists feedback given by current user |

### `TestCollaborationService` (52 tests)

**Pre-existing tests:**
- Posts: `update_post_raises_permission_when_not_owner_not_admin`, `update_post_allows_admin_to_edit_others_post`, `update_post_allows_owner`, `pin_post_raises_permission_for_non_admin`
- Likes: `toggle_like_raises_when_post_not_found`, `toggle_like_returns_liked_true_when_added`, `toggle_like_returns_liked_false_when_removed`
- Task status: `update_task_status_raises_when_not_assignee_not_admin`, `update_task_status_raises_on_invalid_transition`, all 7 transition tests (`assigned→in_progress`, `assigned→cancelled`, `in_progress→completed`, `in_progress→cancelled`, `assigned→completed ❌`, `completed→cancelled ❌`, `cancelled→anything ❌`)
- Tasks: `update_task_raises_when_not_creator_not_admin`, `update_task_allows_creator`
- Inventory: `assign_inventory_raises_permission_for_non_admin`, `assign_inventory_success`, `return_inventory_raises_when_not_assigned_status`, `return_inventory_success`, `return_inventory_raises_not_found`, `return_inventory_raises_permission_for_non_admin`

**🆕 Newly added tests:**

| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_inventory_assignments_admin_can_filter_any_user` | Admin can filter by any user_id |
| 2 | `test_list_inventory_assignments_non_admin_forced_to_own` | Non-admin forced to own user_id |
| 3 | `test_create_post_commits` | Creates wall post and commits |
| 4 | `test_delete_post_raises_not_found` | `ResourceNotFoundError` when post missing |
| 5 | `test_delete_post_raises_permission_when_not_owner_not_admin` | Permission denied for non-owner |
| 6 | `test_delete_post_allows_admin` | Admin can delete any post |
| 7 | `test_delete_post_allows_author` | Author can delete own post |
| 8 | `test_get_post_returns_response` | Retrieves single post |
| 9 | `test_get_post_raises_not_found` | `ResourceNotFoundError` on miss |
| 10 | `test_list_posts_returns_summaries` | Lists post summaries |
| 11 | `test_add_comment_commits` | Adds comment and commits |
| 12 | `test_delete_comment_raises_not_found` | `ResourceNotFoundError` on miss |
| 13 | `test_delete_comment_raises_permission_when_not_owner_not_admin` | Permission denied for non-owner |
| 14 | `test_delete_comment_allows_admin` | Admin can delete any comment |
| 15 | `test_delete_comment_allows_author` | Author can delete own comment |
| 16 | `test_list_my_tasks_returns_response` | Lists tasks created by current user |
| 17 | `test_list_assigned_tasks_returns_response` | Lists tasks assigned to current user |
| 18 | `test_list_all_tasks_raises_permission_for_non_admin` | Non-admin denied access to all tasks |
| 19 | `test_list_all_tasks_success_for_admin` | Admin can list all tasks |
| 20 | `test_get_task_raises_not_found` | `ResourceNotFoundError` on miss |
| 21 | `test_get_task_raises_permission_when_not_involved` | Denied if not creator/assignee/admin |
| 22 | `test_get_task_allows_admin` | Admin can view any task |
| 23 | `test_get_task_allows_assignee` | Assignee can view own task |
| 24 | `test_create_task_commits_and_returns` | Creates task and commits |

### `TestBiometricService` (6 tests)

All pre-existing — list devices, create device, ingest logs, permission checks.

### `TestMultiTenantIsolation` (5 tests)

All pre-existing — verifies `school_id` is always sourced from `current_user`, never accepted as a parameter.

### `TestTransactionContract` (20 tests)

All pre-existing — verifies `session.commit()` is called for writes and NOT called for reads.

---

## Known Issue

`TestMultiTenantIsolation::test_service_never_accepts_raw_school_id_param` — **1 pre-existing failure**. `TeacherService.list_teachers_filtered()` accepts `school_id` as a direct parameter in the source code. This is a design issue in the service layer, not in the tests.

---

## Conventions

- **school_id:** `42` for all HR tests
- **Mocking:** `AsyncMock` for session, `MagicMock` for query results, `_Attr` class as ORM stand-in
- **Helpers:** `mock_execute_result()` to simulate `session.execute()` returns
- **Pydantic patching:** `unittest.mock.patch` on `model_validate` where services call it
- **Markers:** `@pytest.mark.unit` (all tests), `@pytest.mark.asyncio` (implicit via `asyncio_mode=auto`)
