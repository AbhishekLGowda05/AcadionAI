# Student Management Module — Unit Tests

> **Last updated:** 11 Mar 2026  
> **Final results:** **105 passed**, 0 failures  
> **Framework:** pytest · asyncio_mode=auto · fully mocked (no real DB)

---

## Overview

This directory contains the complete unit-test suite for the **Student Management module** of the AcadionAI School ERP platform. Every test is **async**, uses a mocked `AsyncSession`, and never touches a real database. Tests cover both the **repository** layer and the **service** layer.

### Run the suite

```bash
cd backend
python -m pytest app/modules/student_management/tests/ -v --tb=short -q
```

---

## Test Files

| File | Classes | Tests | Purpose |
|---|---|---|---|
| `test_repositories.py` | 6 | 52 | Repository-layer unit tests |
| `test_services.py` | 7 | 53 | Service-layer unit tests |
| `conftest.py` | — | — | Shared fixtures & factories (`school_id=1`) |

---

## `test_repositories.py` — Repository Layer (52 tests)

### `TestStudentRepository` (14 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_by_user_id_returns_student` | Returns student by user_id |
| 2 | `test_get_by_user_id_not_found_returns_none` | Returns `None` on miss |
| 3 | `test_get_by_admission_number_returns_student` | Returns student by admission number |
| 4 | `test_get_by_admission_number_not_found_returns_none` | Returns `None` on miss |
| 5 | `test_list_by_class_returns_list` | Lists students for a class |
| 6 | `test_list_by_class_empty_returns_empty_list` | Returns empty list |
| 7 | `test_list_active_returns_active_students` | Lists only active students |
| 8 | `test_count_by_class_returns_integer` | Returns class student count |
| 9 | `test_count_active_returns_integer` | Returns active student count |
| 10 | `test_exists_by_user_id_returns_true_when_found` | Existence check — found |
| 11 | `test_exists_by_user_id_returns_false_when_not_found` | Existence check — not found |
| 12 | `test_search_executes_query` | Search runs correct query |
| 13 | `test_list_with_profile_executes_query` | Profile query runs correctly |

### `TestStudentContactRepository` (8 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_contacts_for_student_returns_list` | Lists contacts for student |
| 2 | `test_get_contacts_for_student_excludes_inactive_by_default` | Filters inactive contacts |
| 3 | `test_get_contacts_for_student_include_inactive` | Includes inactive when flag set |
| 4 | `test_get_primary_contact_returns_contact` | Returns primary contact |
| 5 | `test_get_primary_contact_returns_none_when_not_set` | Returns `None` when no primary |
| 6 | `test_get_by_id_for_student_returns_contact` | Returns specific contact |
| 7 | `test_get_by_id_for_student_wrong_student_returns_none` | Returns `None` for wrong student |
| 8 | `test_unset_primary_for_student_calls_execute_then_flush` | Clears primary flag |
| 9 | `test_count_active_contacts_returns_integer` | Returns active contact count |

### `TestStudentDocumentRepository` (8 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_by_student_returns_documents` | Lists student documents |
| 2 | `test_list_by_student_with_type_filter` | Filters by document type |
| 3 | `test_get_by_id_for_student_returns_document` | Returns specific document |
| 4 | `test_get_by_id_for_student_not_found` | Returns `None` on miss |
| 5 | `test_get_by_storage_path_found` | Finds by storage path |
| 6 | `test_get_by_storage_path_not_found` | Returns `None` on miss |
| 7 | `test_mark_verified_calls_execute_and_flush` | Marks document as verified |
| 8 | `test_count_by_document_type_returns_dict` | Returns type → count mapping |

### `TestClassHistoryRepository` (7 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_current_assignment_found` | Returns current class assignment |
| 2 | `test_get_current_assignment_not_found` | Returns `None` on miss |
| 3 | `test_get_history_for_student_returns_list` | Lists class history |
| 4 | `test_get_by_academic_year_returns_record` | Finds by academic year |
| 5 | `test_deactivate_all_for_student_calls_execute_and_flush` | Deactivates all assignments |
| 6 | `test_list_current_by_class_returns_list` | Lists current students for class |
| 7 | `test_count_history_for_student_returns_integer` | Returns history count |

### `TestStudentMeasurementRepository` (5 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_get_by_student_found` | Returns measurement record |
| 2 | `test_get_by_student_not_found` | Returns `None` on miss |
| 3 | `test_upsert_inserts_when_no_record_exists` | Creates new measurement |
| 4 | `test_upsert_updates_when_record_exists` | Updates existing measurement |
| 5 | `test_exists_for_student_returns_true` | Existence check — found |
| 6 | `test_exists_for_student_returns_false` | Existence check — not found |

### 🆕 `TestStudentAchievementRepository` (9 tests)

> **Entirely new** — added to cover the previously untested `StudentAchievementRepository`.

| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_achievements_returns_list` | Lists achievements for a student |
| 2 | `test_list_achievements_returns_empty_list` | Returns empty list when no achievements |
| 3 | `test_list_achievements_respects_pagination` | Applies `offset` / `limit` correctly |
| 4 | `test_create_achievement_flushes_and_refreshes` | Calls `session.flush()` + `session.refresh()` |
| 5 | `test_create_achievement_does_not_commit` | Verifies `session.commit()` is NOT called (leave to service) |
| 6 | `test_get_achievement_returns_when_found` | Returns achievement by ID |
| 7 | `test_get_achievement_returns_none_when_not_found` | Returns `None` on miss |
| 8 | `test_check_parent_student_access_returns_true` | Parent has guardian link → access granted |
| 9 | `test_check_parent_student_access_returns_false` | No guardian link → access denied |

---

## `test_services.py` — Service Layer (53 tests)

### `TestStudentService` (9 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_enroll_student_happy_path` | Enrolls student, commits |
| 2 | `test_enroll_student_duplicate_user_id_raises` | `DuplicateResourceError` |
| 3 | `test_enroll_student_duplicate_admission_number_raises` | `DuplicateResourceError` |
| 4 | `test_get_student_returns_response` | Returns student response |
| 5 | `test_get_student_not_found_raises` | `StudentNotFoundError` |
| 6 | `test_update_student_applies_changes` | Applies update, commits |
| 7 | `test_update_student_not_found_raises` | `StudentNotFoundError` |
| 8 | `test_change_status_active_to_inactive` | Transitions active → inactive |
| 9 | `test_change_status_terminal_to_active_raises` | Terminal status cannot revert |
| 10 | `test_reactivate_terminal_status_raises` | `InvalidDataError` for terminal |
| 11 | `test_reactivate_inactive_student_succeeds` | Reactivates inactive student |

### `TestStudentClassService` (5 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_assign_to_class_happy_path` | Assigns student to class |
| 2 | `test_assign_same_class_returns_existing` | Idempotent — returns existing |
| 3 | `test_assign_to_class_student_not_found_raises` | `StudentNotFoundError` |
| 4 | `test_graduate_student_happy_path` | Graduates student |
| 5 | `test_graduate_non_active_raises` | Non-active cannot graduate |
| 6 | `test_get_class_history_returns_list` | Lists class history |

### `TestStudentGuardianService` (8 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_add_guardian_happy_path` | Adds guardian contact |
| 2 | `test_add_guardian_custody_violation_raises` | Custody validation error |
| 3 | `test_add_guardian_sets_primary` | Sets as primary contact |
| 4 | `test_add_guardian_student_not_found_raises` | `StudentNotFoundError` |
| 5 | `test_set_primary_guardian_happy_path` | Changes primary guardian |
| 6 | `test_set_primary_guardian_contact_not_found_raises` | `ResourceNotFoundError` |
| 7 | `test_remove_guardian_happy_path` | Removes guardian |
| 8 | `test_remove_sole_guardian_raises` | Cannot remove last guardian |
| 9 | `test_pickup_authorized` | Pickup authorization granted |
| 10 | `test_pickup_denied_no_custody` | Pickup denied — no custody |

### `TestStudentDocumentService` (6 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_register_document_happy_path` | Registers a new document |
| 2 | `test_register_document_duplicate_storage_path_raises` | `DuplicateResourceError` |
| 3 | `test_register_document_student_not_found_raises` | `StudentNotFoundError` |
| 4 | `test_verify_document_happy_path` | Verifies a document |
| 5 | `test_verify_already_verified_raises` | `InvalidDataError` for re-verification |
| 6 | `test_check_compliance_all_present` | All required docs present |
| 7 | `test_check_compliance_missing_types` | Missing docs flagged |

### `TestStudentMeasurementService` (4 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_upsert_create_path` | Creates new measurement |
| 2 | `test_upsert_update_path` | Updates existing measurement |
| 3 | `test_upsert_student_not_found_raises` | `StudentNotFoundError` |
| 4 | `test_get_measurements_not_found` | Returns `None` when no record |

### `TestStudentBulkService` (5 tests)
| # | Test | What it verifies |
|---|---|---|
| 1 | `test_bulk_enroll_happy_path` | Enrolls multiple students |
| 2 | `test_bulk_enroll_empty_batch_raises` | `InvalidDataError` for empty list |
| 3 | `test_bulk_enroll_duplicate_in_batch_raises` | `DuplicateResourceError` for dupes within batch |
| 4 | `test_bulk_enroll_existing_user_raises` | `DuplicateResourceError` for existing user |
| 5 | `test_preview_promotion_read_only` | Preview doesn't write |
| 6 | `test_bulk_deactivate_skips_inactive` | Skips already-inactive students |

### 🆕 `TestStudentAchievementService` (9 tests)

> **Entirely new** — added to cover the previously untested `StudentAchievementService`.

| # | Test | What it verifies |
|---|---|---|
| 1 | `test_list_achievements_admin_returns_list` | Admin can list any student's achievements |
| 2 | `test_list_achievements_parent_with_access` | Parent with guardian link can view |
| 3 | `test_list_achievements_parent_without_access_raises_403` | Parent without link raises `InsufficientPermissionsError` |
| 4 | `test_award_achievement_success` | Awards achievement, commits |
| 5 | `test_award_achievement_student_not_found_raises` | `StudentNotFoundError` when student missing |
| 6 | `test_award_achievement_rolls_back_on_generic_error` | `session.rollback()` called on unexpected error |
| 7 | `test_verify_achievement_success` | Verifies achievement, sets `is_verified = True` |
| 8 | `test_verify_achievement_not_found_raises` | `ResourceNotFoundError` when achievement missing |
| 9 | `test_verify_achievement_already_verified_raises` | `InvalidDataError` when already verified |

---

## Conventions

- **school_id:** `1` for all SM tests
- **Mocking:** `AsyncMock` for session, `MagicMock` for query results, `_Attr` class as ORM stand-in
- **Helpers:** `mock_execute_result()` to simulate `session.execute()` returns
- **Factories:** `make_student()`, `make_contact()`, `make_document()`, `make_class_history()`, `make_measurement()`, `make_achievement()` in `conftest.py`
- **Pydantic patching:** `unittest.mock.patch` on `model_validate` where services call it
- **Markers:** `@pytest.mark.unit` (all tests), `@pytest.mark.asyncio` (implicit via `asyncio_mode=auto`)
