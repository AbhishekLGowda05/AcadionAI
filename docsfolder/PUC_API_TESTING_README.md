# PUC Module — API Testing Reference
## AcadionAI Backend | Thunder Client (JetBrains Fleet)

**Base URL:** `http://localhost:8000/api/v1/puc`  
**Server must be running on:** `http://localhost:8000`  
**Module requirement:** PUC module must be enabled for the school being tested

---

## Table of Contents

- [Section 0 — Setup & Prerequisites](#section-0--setup--prerequisites)
- [Section 1 — Combination Flow](#section-1--combination-flow)
- [Section 2 — Enrollment Flow](#section-2--enrollment-flow)
- [Section 3 — Schedule + Session Flow](#section-3--schedule--session-flow)
- [Section 4 — Attendance Flow](#section-4--attendance-flow)
- [Section 5 — Internal Assessment (IA)](#section-5--internal-assessment-ia)
- [Section 6 — Board Exams](#section-6--board-exams)
- [Section 7 — Reports](#section-7--reports)
- [Section 8 — End-to-End Test Story](#section-8--end-to-end-test-story)
- [Section 9 — Calendar Events](#section-9--calendar-events)
- [Section 10 — Eligibility Override](#section-10--eligibility-override)
- [Section 11 — Bulk Session Cancellation](#section-11--bulk-session-cancellation)

---

## Reference IDs Used Throughout This Document

These IDs are used consistently across all examples. Adjust to match your local DB seed.

| Resource | ID |
|---|---|
| `school_id` | 1 |
| `academic_year_id` | 1 |
| `stream_id` | 1 |
| `student_id` | 101 |
| `teacher_id` | 42 |
| `subject_id` (Language 1 — Kannada) | 1 |
| `subject_id` (Language 2 — English) | 2 |
| `subject_id` (Optional 1 — Physics) | 3 |
| `subject_id` (Optional 2 — Chemistry) | 4 |
| `subject_id` (Optional 3 — Mathematics) | 5 |
| `subject_id` (Optional 4 — Biology) | 6 |
| `combination_id` (after create) | 1 |
| `offering_id` (after create) | 1 |
| `session_id` (after generate) | 1 |
| `config_id` (IA config, after create) | 1 |
| `attempt_id` (exam attempt, after create) | 1 |
| `schedule_id` (after create) | 1 |
| `event_id` (calendar event, after create) | 1 |
| `snapshot_id` (eligibility snapshot, after compute) | 1 |

---

## Section 0 — Setup & Prerequisites

### 0.1 — Obtain Bearer Token (Admin)

Before testing any endpoint, you must authenticate and obtain a JWT.

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/auth/login`  
**Headers:**
```
Content-Type: application/json
```
**Body:**
```json
{
  "email": "admin@school1.com",
  "password": "AdminSecret123!"
}
```

**Success Response (200):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzY2hvb2xfaWQiOjEsInVzZXJfaWQiOiJhYmMxMjMiLCJyb2xlIjoiYWRtaW4ifQ.SIGNATURE",
  "token_type": "bearer"
}
```

**Action:** Copy the `access_token` value. Paste it as the `Bearer` token in the `Authorization` header for every request below.

---

### 0.2 — Verify PUC Module is Enabled

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/schools/modules`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```

**What to check:** The response must include `"puc"` in the enabled modules list. If not, enable it before proceeding.

---

### 0.3 — Roles and Their Access

| Role | Can access PUC endpoints? | Notes |
|---|---|---|
| `admin` | Yes — full access | Use for setup and writes |
| `teacher` | Partial | Read-only on most; attendance marking allowed |
| `student` | No | Returns 403 |
| `parent` | No | Returns 403 |

**Use the ADMIN token for all write operations in this guide.**

---

### 0.4 — Common Headers Block

Every request below must include these headers unless specified otherwise:

```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```

Replace the token value with the actual JWT obtained in 0.1.

---

## Section 1 — Combination Flow

A **Combination** defines a fixed set of 6 subjects (2 language + 4 optional) that PUC students enroll into. You must create at least one combination before enrolling students.

### Validation Rules for Combinations

- Exactly **6 subjects** are required in the `subjects` array.
- Exactly **2 language subjects**: roles `language_1` and `language_2`, both with `part: "part_i"`.
- Exactly **4 optional subjects**: roles `optional_1` through `optional_4`, all with `part: "part_ii"`.
- All 6 `subject_role` values must be unique.
- Marks are stored as decimals, quantized to 2 decimal places.

---

### 1.1 — Create Combination

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/combinations`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "academic_year_id": 1,
  "stream_id": 1,
  "code": "PCMB",
  "name": "Physics Chemistry Mathematics Biology",
  "is_sanctioned": true,
  "max_students": 60,
  "subjects": [
    {
      "subject_id": 1,
      "part": "part_i",
      "subject_role": "language_1",
      "has_practical": false,
      "theory_max_marks": "70.00",
      "practical_max_marks": null,
      "ia_max_marks": "20.00",
      "periods_per_week": 5
    },
    {
      "subject_id": 2,
      "part": "part_i",
      "subject_role": "language_2",
      "has_practical": false,
      "theory_max_marks": "70.00",
      "practical_max_marks": null,
      "ia_max_marks": "20.00",
      "periods_per_week": 5
    },
    {
      "subject_id": 3,
      "part": "part_ii",
      "subject_role": "optional_1",
      "has_practical": true,
      "theory_max_marks": "70.00",
      "practical_max_marks": "30.00",
      "ia_max_marks": "20.00",
      "periods_per_week": 6
    },
    {
      "subject_id": 4,
      "part": "part_ii",
      "subject_role": "optional_2",
      "has_practical": true,
      "theory_max_marks": "70.00",
      "practical_max_marks": "30.00",
      "ia_max_marks": "20.00",
      "periods_per_week": 6
    },
    {
      "subject_id": 5,
      "part": "part_ii",
      "subject_role": "optional_3",
      "has_practical": false,
      "theory_max_marks": "70.00",
      "practical_max_marks": null,
      "ia_max_marks": "20.00",
      "periods_per_week": 6
    },
    {
      "subject_id": 6,
      "part": "part_ii",
      "subject_role": "optional_4",
      "has_practical": true,
      "theory_max_marks": "70.00",
      "practical_max_marks": "30.00",
      "ia_max_marks": "20.00",
      "periods_per_week": 6
    }
  ]
}
```

**Success Response (201 Created):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "stream_id": 1,
  "code": "PCMB",
  "name": "Physics Chemistry Mathematics Biology",
  "is_sanctioned": true,
  "max_students": 60,
  "is_active": true,
  "created_at": "2026-05-07T10:00:00.000Z",
  "updated_at": "2026-05-07T10:00:00.000Z",
  "combination_subjects": [
    {
      "id": 1,
      "combination_id": 1,
      "subject_id": 1,
      "part": "part_i",
      "subject_role": "language_1",
      "has_practical": false,
      "theory_max_marks": "70.00",
      "practical_max_marks": null,
      "ia_max_marks": "20.00",
      "periods_per_week": 5,
      "created_at": "2026-05-07T10:00:00.000Z"
    }
  ]
}
```

**Success Meaning:** Combination "PCMB" with 6 subjects is registered for academic year 1, stream 1. The `id: 1` returned is the `combination_id` used in enrollment.

**Success Criteria:**
- HTTP status is exactly `201`
- Response contains `"id"` (integer, non-null)
- `"combination_subjects"` array has exactly 6 items
- `"is_active": true`
- `"school_id"` matches your JWT's school claim

**Failure Cases:**

| Code | Trigger | Response Pattern |
|---|---|---|
| 401 | Missing or expired token | `{"detail": "Not authenticated"}` |
| 403 | PUC module not enabled for this school | `{"detail": "Module puc not enabled"}` |
| 409 | A combination with code "PCMB" already exists for this `academic_year_id` + `stream_id` | `{"detail": "Duplicate resource"}` |
| 422 | `subjects` array has fewer than 6 items, or wrong role/part mapping | Pydantic validation error body |
| 422 | `language_1` subject assigned `part: "part_ii"` | `{"detail": "language roles must be part_i"}` |
| 500 | DB constraint violation or unhandled exception | `{"detail": "Internal server error"}` |

**Debug Notes:**
- The most common cause of 422 is miscounting subjects (e.g., sending 5 instead of 6).
- `part` must exactly match role family: language roles → `part_i`, optional roles → `part_ii`.
- `code` is unique per `academic_year_id + stream_id + school_id`. Rerunning the same POST will 409.
- `theory_max_marks` and `ia_max_marks` must be strings in decimal form (`"70.00"`) or plain integers.

---

### 1.2 — List Combinations

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/combinations?academic_year_id=1&stream_id=1&limit=50&offset=0`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "academic_year_id": 1,
    "stream_id": 1,
    "code": "PCMB",
    "name": "Physics Chemistry Mathematics Biology",
    "is_sanctioned": true,
    "max_students": 60,
    "is_active": true,
    "created_at": "2026-05-07T10:00:00.000Z",
    "updated_at": "2026-05-07T10:00:00.000Z",
    "combination_subjects": []
  }
]
```

**Success Meaning:** Returns all active combinations for the school + academic year. Confirms the combination created in 1.1 is visible.

**Success Criteria:**
- HTTP status is `200`
- Returns an array (may be empty if no combinations exist yet)
- Each item has `"id"`, `"code"`, `"is_active"`

**Failure Cases:**

| Code | Trigger | Response Pattern |
|---|---|---|
| 401 | No token | `{"detail": "Not authenticated"}` |
| 403 | Module not enabled | `{"detail": "Module puc not enabled"}` |
| 422 | `academic_year_id` query param missing | `{"detail": [{"loc": ["query", "academic_year_id"], "msg": "field required"}]}` |

**Debug Notes:**
- `academic_year_id` is required. Omitting it returns 422.
- `stream_id` is optional. Without it, returns combinations for all streams.
- `limit` max is 200. Requesting more will be capped by the backend.

---

### 1.3 — Get Combination by ID

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/combinations/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "stream_id": 1,
  "code": "PCMB",
  "name": "Physics Chemistry Mathematics Biology",
  "is_sanctioned": true,
  "max_students": 60,
  "is_active": true,
  "created_at": "2026-05-07T10:00:00.000Z",
  "updated_at": "2026-05-07T10:00:00.000Z",
  "combination_subjects": [
    {
      "id": 1,
      "combination_id": 1,
      "subject_id": 1,
      "part": "part_i",
      "subject_role": "language_1",
      "has_practical": false,
      "theory_max_marks": "70.00",
      "practical_max_marks": null,
      "ia_max_marks": "20.00",
      "periods_per_week": 5,
      "created_at": "2026-05-07T10:00:00.000Z"
    }
  ]
}
```

**Success Meaning:** Fetches complete combination definition including all 6 subjects with their mark structures.

**Success Criteria:**
- HTTP status is `200`
- `"id"` matches the path parameter `1`
- `"combination_subjects"` is populated (should have 6 items if created correctly)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Combination ID 1 does not exist for this school |
| 401 | Invalid token |

---

### 1.4 — Update Combination

**Method:** PATCH  
**URL:** `http://localhost:8000/api/v1/puc/combinations/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "name": "Physics Chemistry Mathematics Biology — Revised",
  "max_students": 72,
  "is_sanctioned": true
}
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "stream_id": 1,
  "code": "PCMB",
  "name": "Physics Chemistry Mathematics Biology — Revised",
  "is_sanctioned": true,
  "max_students": 72,
  "is_active": true,
  "created_at": "2026-05-07T10:00:00.000Z",
  "updated_at": "2026-05-07T10:05:00.000Z",
  "combination_subjects": []
}
```

**Success Meaning:** Combination metadata (name, max_students) updated. Subject definitions are not modified by PATCH — only metadata fields.

**Success Criteria:**
- HTTP status is `200`
- `"name"` reflects the new value
- `"updated_at"` is newer than `"created_at"`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Combination ID 1 not found |
| 422 | Sending `"name": ""` (empty string — min length 1) |
| 422 | Sending `"max_students": 0` (minimum is 1) |

**Debug Notes:**
- Only send fields you want to change. All fields are optional in PATCH.
- Subjects cannot be changed via PATCH. To modify subjects, delete and recreate the combination.

---

### 1.5 — Delete (Deactivate) Combination

**Method:** DELETE  
**URL:** `http://localhost:8000/api/v1/puc/combinations/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response:** `204 No Content` (empty body)

**Success Meaning:** The combination is soft-deleted (`is_active: false`). Existing enrollments are not automatically withdrawn. GET by ID will 404 after this.

**Success Criteria:**
- HTTP status is `204`
- No response body
- Subsequent GET `/combinations/1` returns 404 or the record with `is_active: false`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Combination ID 1 does not exist |
| 422 | Students are still actively enrolled (depending on service-level guard) |

**Debug Notes:**
- This is a soft delete. The row remains in the DB but is marked inactive.
- If you need to re-test creation, you can create a new combination with a different `code`.

---

## Section 2 — Enrollment Flow

Enrollment links a student to a combination for an academic year. This creates one `StudentSubject` row per subject in the combination (6 rows total).

### Prerequisites
- Combination exists (Section 1.1 completed)
- Student with `student_id: 101` exists in the DB

---

### 2.1 — Enroll Student

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/enrollments`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "combination_id": 1
}
```

**Success Response (201 Created):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "combination_id": 1,
    "subject_id": 1,
    "subject_role": "language_1",
    "is_active": true,
    "enrolled_at": "2026-05-07T10:10:00.000Z",
    "withdrawn_at": null
  },
  {
    "id": 2,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "combination_id": 1,
    "subject_id": 2,
    "subject_role": "language_2",
    "is_active": true,
    "enrolled_at": "2026-05-07T10:10:00.000Z",
    "withdrawn_at": null
  }
]
```

**Note:** Response array will contain 6 items — one per subject in the combination. Truncated above for brevity.

**Success Meaning:** Student 101 is now formally enrolled in the PCMB combination for academic year 1. Six subject-level enrollment records are created atomically.

**Success Criteria:**
- HTTP status is `201`
- Response is an array with exactly 6 items
- Each item has `"is_active": true` and `"withdrawn_at": null`
- All items share the same `student_id`, `academic_year_id`, `combination_id`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 409 | Student 101 is already enrolled in a combination for academic year 1 |
| 404 | `combination_id: 1` does not exist or is inactive |
| 404 | `student_id: 101` does not exist in the school |
| 422 | Any field missing or wrong type |
| 422 | `combination_id` refers to a combination with 0 active subjects |

**Debug Notes:**
- Enrollment is atomic: all 6 subjects are inserted or none are (transaction rollback on failure).
- A student can only have one active combination per `academic_year_id`. Re-enrolling the same student produces 409.
- To change combination, use the "Change Combination" endpoint (2.3), not re-enrolling.

---

### 2.2 — Get Student Enrollment

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/enrollments/101?academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "combination_id": 1,
    "subject_id": 1,
    "subject_role": "language_1",
    "is_active": true,
    "enrolled_at": "2026-05-07T10:10:00.000Z",
    "withdrawn_at": null
  }
]
```

**Success Meaning:** Returns all subject-level enrollment records for student 101 in academic year 1. 6 rows expected if fully enrolled.

**Success Criteria:**
- HTTP status is `200`
- Array has 6 items (one per combination subject)
- All items have `"student_id": 101`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | `academic_year_id` query param missing |
| 200 + empty array | Student exists but has no enrollment for this academic year |

---

### 2.3 — Change Combination

**Method:** PUT  
**URL:** `http://localhost:8000/api/v1/puc/enrollments/change`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "new_combination_id": 2
}
```

**Success Response (200):**
```json
[
  {
    "id": 7,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "combination_id": 2,
    "subject_id": 1,
    "subject_role": "language_1",
    "is_active": true,
    "enrolled_at": "2026-05-07T11:00:00.000Z",
    "withdrawn_at": null
  }
]
```

**Success Meaning:** Previous combination enrollment is withdrawn (`withdrawn_at` set, `is_active: false`). New combination subjects are enrolled. Prior attendance, IA, and exam data is not deleted.

**Success Criteria:**
- HTTP status is `200`
- Returned array references `new_combination_id`
- Calling GET `/enrollments/101?academic_year_id=1` now returns subjects from the new combination

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Student 101 has no active enrollment for academic year 1 |
| 404 | `new_combination_id: 2` does not exist |
| 422 | `new_combination_id` same as current combination |

---

### 2.4 — Withdraw Student

**Method:** DELETE  
**URL:** `http://localhost:8000/api/v1/puc/enrollments?student_id=101&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response:** `204 No Content`

**Success Meaning:** All 6 subject enrollment records for student 101 in academic year 1 are soft-withdrawn. `withdrawn_at` is set on each record. Attendance and marks data is preserved.

**Success Criteria:**
- HTTP status is `204`
- No response body
- GET `/enrollments/101?academic_year_id=1` returns an empty array or all items with `"is_active": false`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Student 101 has no active enrollment for academic year 1 |
| 422 | Either query param missing |

---

## Section 3 — Schedule + Session Flow

A **Schedule** defines a weekly recurring slot (day + time + offering). **Sessions** are concrete instances generated from the schedule for a date range.

### Key Behaviors (Phase 1 hardening)

- **Holiday awareness:** `generate-sessions` automatically skips any date that has a full-day `holiday` entry in `puc_calendar_events` for the school. Dates with `event_type = 'partial'` or `'special'` are NOT skipped — only `'holiday'` type.
- **Daily automation:** A background worker (`generate_puc_sessions_daily`) runs every day at 01:00 UTC and auto-generates sessions 7 days ahead for every PUC-enabled school. The manual API endpoint is kept as a fallback for on-demand generation.
- **Idempotency:** Both the API endpoint and the worker skip already-generated sessions (`skipped_count` increments instead of inserting duplicates).

### Prerequisites
- A `SubjectOffering` must exist (`offering_id: 1`). Create one via the offerings endpoint if not already seeded.
- Combination and enrollment should be complete before generating sessions.

---

### 3.1 — Create Schedule Slot

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/schedule`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "academic_year_id": 1,
  "offering_id": 1,
  "day_of_week": 1,
  "period_number": 2,
  "start_time": "09:00:00",
  "end_time": "09:55:00",
  "room_number": "Lab-A",
  "is_active": true
}
```

**Note on `day_of_week`:** `0 = Monday`, `1 = Tuesday`, ..., `6 = Sunday`.

**Note on time fields:** Either provide `period_number` alone, or provide both `start_time` AND `end_time`. The example above provides all three — this is valid.

**Success Response (201 Created):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "offering_id": 1,
  "day_of_week": 1,
  "period_number": 2,
  "start_time": "09:00:00",
  "end_time": "09:55:00",
  "room_number": "Lab-A",
  "is_active": true,
  "created_at": "2026-05-07T10:15:00.000Z",
  "updated_at": "2026-05-07T10:15:00.000Z"
}
```

**Success Meaning:** A Tuesday Period-2 slot for offering 1 is registered. This slot will be used to generate actual sessions during the "Generate Sessions" step.

**Success Criteria:**
- HTTP status is `201`
- `"id"` is non-null integer
- `"day_of_week": 1` matches input
- `"is_active": true`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | `offering_id: 1` does not exist for this school |
| 422 | `day_of_week` out of range (must be 0–6) |
| 422 | `end_time` is before or equal to `start_time` |
| 422 | Neither `period_number` nor `start_time`/`end_time` pair provided |

**Debug Notes:**
- Create one schedule slot per day the subject is taught. For a subject taught 6 days/week, you need 6 POST calls.
- `period_number` must be `>= 1` if provided.

---

### 3.2 — List Schedule Slots

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/schedule?academic_year_id=1&offering_id=1&limit=200&offset=0`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "academic_year_id": 1,
    "offering_id": 1,
    "day_of_week": 1,
    "period_number": 2,
    "start_time": "09:00:00",
    "end_time": "09:55:00",
    "room_number": "Lab-A",
    "is_active": true,
    "created_at": "2026-05-07T10:15:00.000Z",
    "updated_at": "2026-05-07T10:15:00.000Z"
  }
]
```

**Success Criteria:**
- HTTP status is `200`
- Returns all slots for the given `offering_id`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | `academic_year_id` missing |
| 422 | `day_of_week` filter value outside 0–6 |

---

### 3.3 — Update Schedule Slot

**Method:** PATCH  
**URL:** `http://localhost:8000/api/v1/puc/schedule/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "room_number": "Lab-B",
  "is_active": true
}
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "offering_id": 1,
  "day_of_week": 1,
  "period_number": 2,
  "start_time": "09:00:00",
  "end_time": "09:55:00",
  "room_number": "Lab-B",
  "is_active": true,
  "created_at": "2026-05-07T10:15:00.000Z",
  "updated_at": "2026-05-07T10:20:00.000Z"
}
```

**Success Criteria:**
- HTTP status is `200`
- `"room_number"` reflects the new value
- `"updated_at"` is newer

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Schedule slot 1 not found |
| 422 | `end_time` before `start_time` if both are updated |

---

### 3.4 — Delete Schedule Slot

**Method:** DELETE  
**URL:** `http://localhost:8000/api/v1/puc/schedule/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response:** `204 No Content`

**Success Criteria:**
- HTTP status is `204`
- No response body

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Schedule slot 1 not found |

---

### 3.5 — Generate Sessions from Schedule

This endpoint creates concrete session records for each matching schedule slot within the given date range.

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/schedule/generate-sessions`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "academic_year_id": 1,
  "start_date": "2026-06-01",
  "end_date": "2026-06-30",
  "offering_id": 1
}
```

**Success Response (200):**
```json
{
  "created_count": 4,
  "skipped_count": 0,
  "errors": []
}
```

**Success Meaning:** 4 sessions were generated for offering 1 across the month of June (4 Tuesdays, given the Tuesday slot in 3.1). These sessions are now available for attendance marking.

**Success Criteria:**
- HTTP status is `200`
- `"created_count"` is a non-negative integer
- `"errors"` is an empty array on clean execution
- `"skipped_count"` may be non-zero if sessions already exist for those dates (idempotent safety)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | `academic_year_id: 1` not found |
| 422 | `end_date` is before `start_date` |
| 422 | Date format not ISO-8601 (`YYYY-MM-DD`) |
| 200 + errors array non-empty | Some sessions failed to create (partial success) — check `errors` field |

**Debug Notes:**
- If you call this endpoint twice with the same range, `skipped_count` will be non-zero and `created_count` will be 0 (already exists guard).
- `offering_id` is optional. If omitted, sessions are generated for ALL active offerings.
- Date range must be within the academic year bounds.
- Any date with a `holiday`-type calendar event in `puc_calendar_events` is automatically skipped. Create test holidays via Section 9 to verify this behavior.
- The daily worker (`puc_session_generation_daily`) runs at 01:00 UTC and calls the same underlying logic. You do not need to call this endpoint unless generating sessions outside the 7-day lookahead window.

---

## Section 4 — Attendance Flow

Attendance is recorded per student, per session, per subject. Both single-record and bulk operations are supported.

### Prerequisites
- Session exists (Section 3.5 completed — `session_id: 1`)
- Student enrolled in combination (Section 2.1 completed — `student_id: 101`)
- Offering exists (`offering_id: 1`)

---

### 4.1 — Mark Single Attendance

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/attendance/mark`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "session_id": 1,
  "subject_id": 3,
  "offering_id": 1,
  "attendance_date": "2026-06-03",
  "status": "present",
  "session_type": "theory",
  "is_cascade": false,
  "cascade_source": null,
  "recorded_by": null
}
```

**Valid values for `status`:** `"present"`, `"absent"`, `"late"`, `"excused"`  
**Valid values for `session_type`:** `"theory"`, `"practical"`, `"tutorial"`

**Success Response (201 Created):**
```json
{
  "id": 1,
  "attendance_date": "2026-06-03",
  "school_id": 1,
  "student_id": 101,
  "session_id": 1,
  "subject_id": 3,
  "offering_id": 1,
  "status": "present",
  "session_type": "theory",
  "is_cascade": false,
  "cascade_source": null,
  "recorded_by": null,
  "created_at": "2026-05-07T10:30:00.000Z",
  "updated_at": "2026-05-07T10:30:00.000Z"
}
```

**Success Meaning:** One attendance record created for student 101 in session 1, subject 3, on 2026-06-03, marked present.

**Success Criteria:**
- HTTP status is `201`
- `"status": "present"` matches input
- `"school_id"` matches the authenticated user's school

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | `session_id: 1` does not exist |
| 404 | `subject_id: 3` not enrolled for student 101 |
| 422 | `status` is not one of the valid enum values |
| 422 | `cascade_source` set but `is_cascade` is `false` |
| 422 | `attendance_date` format invalid |

**Debug Notes:**
- `cascade_source` can ONLY be set when `is_cascade: true`. Sending `cascade_source: "general_holiday"` with `is_cascade: false` returns 422.
- `recorded_by` is a UUID string (the teacher's user ID). Set to `null` if auto-recording.

---

### 4.2 — Bulk Mark Attendance

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/attendance/bulk`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "session_id": 1,
  "offering_id": 1,
  "subject_id": 3,
  "attendance_date": "2026-06-03",
  "records": [
    {
      "student_id": 101,
      "session_id": 1,
      "subject_id": 3,
      "offering_id": 1,
      "attendance_date": "2026-06-03",
      "status": "present",
      "session_type": "theory",
      "is_cascade": false,
      "cascade_source": null,
      "recorded_by": null
    },
    {
      "student_id": 102,
      "session_id": 1,
      "subject_id": 3,
      "offering_id": 1,
      "attendance_date": "2026-06-03",
      "status": "absent",
      "session_type": "theory",
      "is_cascade": false,
      "cascade_source": null,
      "recorded_by": null
    },
    {
      "student_id": 103,
      "session_id": 1,
      "subject_id": 3,
      "offering_id": 1,
      "attendance_date": "2026-06-03",
      "status": "late",
      "session_type": "theory",
      "is_cascade": false,
      "cascade_source": null,
      "recorded_by": null
    }
  ]
}
```

**Success Response (200):**
```json
{
  "created_count": 2,
  "updated_count": 1,
  "errors": []
}
```

**Success Meaning:** 3 attendance records processed for session 1. 2 were new inserts; 1 was an update (student 101 was already marked and got updated). No errors.

**Success Criteria:**
- HTTP status is `200`
- `"created_count" + "updated_count"` equals the length of the `records` array
- `"errors"` is empty

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | `session_id: 1` not found |
| 422 | `records` array is empty (min 1 required) |
| 200 + non-empty errors | Some records failed individually — inspect the `errors` array items |

**Debug Notes:**
- Bulk is idempotent per student-session-subject combination. Re-sending the same payload updates existing records rather than duplicating.
- Errors in individual records do not abort the entire batch. Check `errors` field after each bulk call.

---

### 4.3 — Get Session Attendance

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/attendance/session/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "attendance_date": "2026-06-03",
    "school_id": 1,
    "student_id": 101,
    "session_id": 1,
    "subject_id": 3,
    "offering_id": 1,
    "status": "present",
    "session_type": "theory",
    "is_cascade": false,
    "cascade_source": null,
    "recorded_by": null,
    "created_at": "2026-05-07T10:30:00.000Z",
    "updated_at": "2026-05-07T10:30:00.000Z"
  }
]
```

**Success Meaning:** Returns all attendance records for session 1. Used to verify the complete class attendance for a specific period.

**Success Criteria:**
- HTTP status is `200`
- All records have `"session_id": 1`
- Length matches the number of students who had attendance marked for that session

---

### 4.4 — Get Student Attendance Summary

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/attendance/student-summary?student_id=101&subject_id=3&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
{
  "total_sessions": 8,
  "present_count": 6,
  "absent_count": 1,
  "late_count": 1,
  "excused_count": 0
}
```

**Success Meaning:** Student 101 attended 6 out of 8 sessions for subject 3 (Physics) in academic year 1. Attendance percentage = 75%.

**Success Criteria:**
- HTTP status is `200`
- `present_count + absent_count + late_count + excused_count == total_sessions`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | Any of the three required query params missing |
| 200 + all zeros | No attendance records exist yet for this student-subject-year |

---

## Section 5 — Internal Assessment (IA)

IA covers continuous evaluation components (unit tests, assignments, projects, etc.). Configuration defines valid components; marks recording assigns scores.

### Prerequisites
- Student enrolled (Section 2.1)
- Combination and subjects exist

---

### 5.1 — Create IA Configuration

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/ia/config`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body (Global IA config — applies to all subjects):**
```json
{
  "academic_year_id": 1,
  "subject_id": null,
  "component_key": "unit_test_1",
  "display_name": "Unit Test 1",
  "max_marks": "10.00",
  "weightage": "5.00",
  "display_order": 1,
  "is_active": true
}
```

**Body (Subject-specific IA config — only for Physics):**
```json
{
  "academic_year_id": 1,
  "subject_id": 3,
  "component_key": "lab_record",
  "display_name": "Lab Record",
  "max_marks": "5.00",
  "weightage": "2.50",
  "display_order": 2,
  "is_active": true
}
```

**Note on `component_key`:** Must match regex `^[a-z0-9_]+$`. No spaces, no uppercase, no special characters.  
**Note on `subject_id: null`:** Creates a global config that applies to all subjects in the year.

**Success Response (201 Created):**
```json
{
  "id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "subject_id": null,
  "component_key": "unit_test_1",
  "display_name": "Unit Test 1",
  "max_marks": "10.00",
  "weightage": "5.00",
  "display_order": 1,
  "is_active": true,
  "created_at": "2026-05-07T10:40:00.000Z",
  "updated_at": "2026-05-07T10:40:00.000Z"
}
```

**Success Meaning:** A global IA component "Unit Test 1" (max 10 marks) is registered for academic year 1. When recording marks, use `component_key: "unit_test_1"`.

**Success Criteria:**
- HTTP status is `201`
- `"component_key"` matches input exactly
- `"id"` is non-null (save this as `config_id: 1`)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 409 | A config with the same `component_key` + `academic_year_id` + `subject_id` + `school_id` already exists |
| 422 | `component_key` contains uppercase letters or spaces (regex mismatch) |
| 422 | `max_marks` is 0 or negative |

---

### 5.2 — List IA Configurations

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/ia/config?academic_year_id=1&subject_id=3&include_global=true&limit=50&offset=0`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "academic_year_id": 1,
    "subject_id": null,
    "component_key": "unit_test_1",
    "display_name": "Unit Test 1",
    "max_marks": "10.00",
    "weightage": "5.00",
    "display_order": 1,
    "is_active": true,
    "created_at": "2026-05-07T10:40:00.000Z",
    "updated_at": "2026-05-07T10:40:00.000Z"
  },
  {
    "id": 2,
    "school_id": 1,
    "academic_year_id": 1,
    "subject_id": 3,
    "component_key": "lab_record",
    "display_name": "Lab Record",
    "max_marks": "5.00",
    "weightage": "2.50",
    "display_order": 2,
    "is_active": true,
    "created_at": "2026-05-07T10:41:00.000Z",
    "updated_at": "2026-05-07T10:41:00.000Z"
  }
]
```

**Success Meaning:** Returns both the global config and the Physics-specific config. `include_global=true` ensures global configs are merged into subject-specific queries.

**Success Criteria:**
- HTTP status is `200`
- `include_global=true` should return items where `subject_id` is `null` alongside the subject-specific ones

---

### 5.3 — Delete IA Configuration

**Method:** DELETE  
**URL:** `http://localhost:8000/api/v1/puc/ia/config/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response:** `204 No Content`

**Success Criteria:**
- HTTP status is `204`
- No response body

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Config ID 1 not found |
| 422 | Existing marks reference this config and deletion is blocked |

---

### 5.4 — Record IA Marks

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/ia/marks`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "component_key": "unit_test_1",
  "max_marks": "10.00",
  "marks_obtained": "8.50",
  "assessment_date": "2026-06-15",
  "assessed_by": null,
  "remarks": "Good performance in optics chapter"
}
```

**Success Response (201 Created):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "component_key": "unit_test_1",
  "max_marks": "10.00",
  "marks_obtained": "8.50",
  "assessment_date": "2026-06-15",
  "assessed_by": null,
  "remarks": "Good performance in optics chapter",
  "is_locked": false,
  "last_modified_by": null,
  "change_log": null,
  "created_at": "2026-05-07T10:50:00.000Z",
  "updated_at": "2026-05-07T10:50:00.000Z"
}
```

**Success Meaning:** 8.50/10 recorded for student 101 in Unit Test 1 for Physics, academic year 1.

**Success Criteria:**
- HTTP status is `201`
- `"marks_obtained": "8.50"` matches input
- `"is_locked": false` (marks can still be edited)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 409 | Marks for this `student_id + subject_id + component_key + academic_year_id` already exist (use update flow) |
| 422 | `marks_obtained` exceeds `max_marks` |
| 422 | `marks_obtained` is negative |
| 404 | No IA config exists for this `component_key` |
| 422 | `component_key` regex mismatch |

**Debug Notes:**
- If marks already exist, this endpoint returns 409. The service upserts based on the unique combination. Sending the same payload again is safe — it will update the existing record if a 409 is caught.
- `marks_obtained: null` is allowed (marks recorded but score not yet entered).

---

### 5.5 — Get Student IA Summary

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/ia/student?student_id=101&subject_id=3&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "subject_id": 3,
    "component_key": "unit_test_1",
    "max_marks": "10.00",
    "marks_obtained": "8.50",
    "assessment_date": "2026-06-15",
    "assessed_by": null,
    "remarks": "Good performance in optics chapter",
    "is_locked": false,
    "last_modified_by": null,
    "change_log": null,
    "created_at": "2026-05-07T10:50:00.000Z",
    "updated_at": "2026-05-07T10:50:00.000Z"
  }
]
```

**Success Meaning:** All IA components recorded for student 101 in Physics for academic year 1.

**Success Criteria:**
- HTTP status is `200`
- All items have `"student_id": 101` and `"subject_id": 3`
- Empty array if no marks recorded yet

---

## Section 6 — Board Exams

Board exam attempts record the actual Karnataka PUC examination results (theory, practical, IA components). A student can have up to 3 attempts per subject.

### Prerequisites
- Student enrolled in combination (Section 2.1)
- Subject exists in the combination

---

### 6.1 — Create Board Exam Attempt

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/exams/attempt`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body (Physics — subject with practical):**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "58.00",
  "theory_max": "70.00",
  "practical_marks": "27.00",
  "practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-03",
  "is_best_attempt": true
}
```

**Body (Mathematics — theory only, no practical):**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 5,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "65.00",
  "theory_max": "70.00",
  "practical_marks": null,
  "practical_max": null,
  "ia_marks": "19.00",
  "ia_max": "20.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-05",
  "is_best_attempt": true
}
```

**Valid values for `puc_year`:** `1` or `2`  
**Valid values for `attempt_number`:** `1`, `2`, or `3`

**Success Response (201 Created):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "58.00",
  "theory_max": "70.00",
  "practical_marks": "27.00",
  "practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "total_marks": "103.50",
  "total_max": "120.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-03",
  "is_best_attempt": true,
  "created_at": "2026-05-07T11:00:00.000Z",
  "updated_at": "2026-05-07T11:00:00.000Z"
}
```

**Success Meaning:** First board exam attempt recorded for student 101 in Physics (subject 3), PUC Year 2. Total: 103.50/120.00. Marked as best attempt.

**Success Criteria:**
- HTTP status is `201`
- `"total_marks"` = sum of theory + practical + ia provided
- `"total_max"` = sum of respective max values
- `"id"` is non-null (save as `attempt_id: 1`)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 409 | Attempt with same `student_id + subject_id + academic_year_id + attempt_number` already exists |
| 404 | `subject_id: 3` not enrolled for student 101 |
| 422 | All marks fields (`theory_marks`, `practical_marks`, `ia_marks`) are null (at least one required) |
| 422 | `theory_marks` exceeds `theory_max` |
| 422 | `puc_year` is not 1 or 2 |
| 422 | `attempt_number` is not 1, 2, or 3 |

**Debug Notes:**
- At least ONE of `theory_marks`, `practical_marks`, or `ia_marks` must be non-null.
- For subjects without practicals, set `practical_marks: null` and `practical_max: null`.
- `total_marks` and `total_max` are computed server-side. Do not send them in the request.

---

### 6.2 — Update Board Exam Attempt

**Method:** PATCH  
**URL:** `http://localhost:8000/api/v1/puc/exams/attempt/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "theory_marks": "60.00",
  "is_pass": true,
  "hall_ticket_no": "PUC2026-101-03-REV"
}
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "60.00",
  "theory_max": "70.00",
  "practical_marks": "27.00",
  "practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "total_marks": "105.50",
  "total_max": "120.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-03-REV",
  "is_best_attempt": true,
  "created_at": "2026-05-07T11:00:00.000Z",
  "updated_at": "2026-05-07T11:05:00.000Z"
}
```

**Success Meaning:** Theory marks corrected from 58 to 60. `total_marks` automatically recomputed to 105.50.

**Success Criteria:**
- HTTP status is `200`
- `"theory_marks": "60.00"` reflects the updated value
- `"total_marks"` is recalculated server-side
- `"updated_at"` is newer than `"created_at"`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Attempt ID 1 not found |
| 422 | Updated `theory_marks` exceeds `theory_max` |

---

### 6.3 — List Board Exam Attempts

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/exams/attempts?student_id=101&subject_id=3&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "subject_id": 3,
    "puc_year": 2,
    "attempt_number": 1,
    "theory_marks": "60.00",
    "theory_max": "70.00",
    "practical_marks": "27.00",
    "practical_max": "30.00",
    "ia_marks": "18.50",
    "ia_max": "20.00",
    "total_marks": "105.50",
    "total_max": "120.00",
    "is_pass": true,
    "result_date": "2026-04-15",
    "hall_ticket_no": "PUC2026-101-03-REV",
    "is_best_attempt": true,
    "created_at": "2026-05-07T11:00:00.000Z",
    "updated_at": "2026-05-07T11:05:00.000Z"
  }
]
```

**Success Meaning:** All attempts for student 101 in Physics for academic year 1. Expected 1–3 records.

**Success Criteria:**
- HTTP status is `200`
- Array max length is 3 (AttemptNumber is limited to 1, 2, 3)
- Exactly one item should have `"is_best_attempt": true`

---

### 6.4 — Get Best Attempt

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/exams/best?student_id=101&subject_id=3&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "60.00",
  "theory_max": "70.00",
  "practical_marks": "27.00",
  "practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "total_marks": "105.50",
  "total_max": "120.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-03-REV",
  "is_best_attempt": true,
  "created_at": "2026-05-07T11:00:00.000Z",
  "updated_at": "2026-05-07T11:05:00.000Z"
}
```

**Success Meaning:** Returns the single best attempt record for this student-subject. Used by the report engine to generate final results.

**Success Criteria:**
- HTTP status is `200`
- `"is_best_attempt": true` on the returned record

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | No attempts exist for this student-subject-year, or none is flagged as best |

---

### 6.5 — Recompute Best Attempt

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/exams/recompute-best`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "subject_id": 3,
  "academic_year_id": 1
}
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "puc_year": 2,
  "attempt_number": 1,
  "theory_marks": "60.00",
  "theory_max": "70.00",
  "practical_marks": "27.00",
  "practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "total_marks": "105.50",
  "total_max": "120.00",
  "is_pass": true,
  "result_date": "2026-04-15",
  "hall_ticket_no": "PUC2026-101-03-REV",
  "is_best_attempt": true,
  "created_at": "2026-05-07T11:00:00.000Z",
  "updated_at": "2026-05-07T11:10:00.000Z"
}
```

**Success Meaning:** The system re-evaluates all attempts for this student-subject, selects the one with the highest `total_marks`, sets it as `is_best_attempt: true`, and clears the flag from all others.

**Use case:** Run this after adding a second or third attempt to ensure the best is correctly identified.

**Success Criteria:**
- HTTP status is `200`
- The returned record is the one with the highest `total_marks`
- Only one record across all attempts will have `is_best_attempt: true`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | No attempts found for this student-subject-year |
| 422 | Any required field missing |

---

## Section 7 — Reports

Reports are computed on-demand. No data is persisted — results are generated from the current state of exams, IA, and attendance.

### Prerequisites
- At least one board exam attempt exists (Section 6.1)
- IA marks recorded (Section 5.4)
- Student enrolled (Section 2.1)

---

### 7.1 — Subject-Level Report

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/report/subject?student_id=101&subject_id=3&academic_year_id=1&pass_threshold=35`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
{
  "subject_id": 3,
  "subject_name": "Physics",
  "has_exam_attempt": true,
  "theory_marks": "60.00",
  "theory_max": "70.00",
  "board_practical_marks": "27.00",
  "board_practical_max": "30.00",
  "ia_marks": "18.50",
  "ia_max": "20.00",
  "total_marks": "105.50",
  "total_max": "120.00",
  "percentage": "87.92",
  "is_pass": true,
  "is_eligible": true,
  "eligibility_reason": null,
  "pass_details": {
    "has_exam_attempt": true,
    "theory_pass": true,
    "practical_pass": true,
    "overall_percentage_pass": true,
    "fail_reasons": []
  }
}
```

**Success Meaning:** Physics result computed for student 101. 87.92% — passed with no fail reasons.

**Success Criteria:**
- HTTP status is `200`
- `"has_exam_attempt": true` (if attempt was created)
- `"is_pass"` matches expected outcome based on marks
- `"pass_details.fail_reasons"` is empty for a passing student
- `"percentage"` = `(total_marks / total_max) * 100`, rounded to 2 decimal places

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | No enrollment found for student 101 / subject 3 / year 1 |
| 422 | `pass_threshold` outside valid range |
| 200 + `has_exam_attempt: false` | No board exam attempt recorded yet — marks will all be 0 |

**Debug Notes:**
- `pass_threshold` defaults to `35`. This is the Karnataka PUC minimum pass percentage.
- If `is_eligible: false`, check `eligibility_reason` — this could indicate low attendance (<75%) blocking eligibility.

---

### 7.2 — Full Student Report Card

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/report/student?student_id=101&academic_year_id=1&puc_year=2&pass_threshold=35`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
{
  "student_id": 101,
  "academic_year_id": 1,
  "puc_year": 2,
  "subjects": [
    {
      "subject_id": 1,
      "subject_name": "Kannada",
      "has_exam_attempt": true,
      "theory_marks": "55.00",
      "theory_max": "70.00",
      "board_practical_marks": null,
      "board_practical_max": null,
      "ia_marks": "17.00",
      "ia_max": "20.00",
      "total_marks": "72.00",
      "total_max": "90.00",
      "percentage": "80.00",
      "is_pass": true,
      "is_eligible": true,
      "eligibility_reason": null,
      "pass_details": {
        "has_exam_attempt": true,
        "theory_pass": true,
        "practical_pass": null,
        "overall_percentage_pass": true,
        "fail_reasons": []
      }
    },
    {
      "subject_id": 3,
      "subject_name": "Physics",
      "has_exam_attempt": true,
      "theory_marks": "60.00",
      "theory_max": "70.00",
      "board_practical_marks": "27.00",
      "board_practical_max": "30.00",
      "ia_marks": "18.50",
      "ia_max": "20.00",
      "total_marks": "105.50",
      "total_max": "120.00",
      "percentage": "87.92",
      "is_pass": true,
      "is_eligible": true,
      "eligibility_reason": null,
      "pass_details": {
        "has_exam_attempt": true,
        "theory_pass": true,
        "practical_pass": true,
        "overall_percentage_pass": true,
        "fail_reasons": []
      }
    }
  ],
  "aggregate_total": "177.50",
  "aggregate_max": "210.00",
  "aggregate_percentage": "84.52",
  "overall_pass": true,
  "overall_eligible": true,
  "subjects_passed": 6,
  "subjects_failed": 0,
  "generated_at": "2026-05-07T11:20:00.000Z"
}
```

**Success Meaning:** Full report card for student 101, PUC Year 2. All 6 subjects listed. Aggregate 84.52%, overall pass.

**Success Criteria:**
- HTTP status is `200`
- `"subjects"` array has 6 items (matching combination)
- `subjects_passed + subjects_failed` == `len(subjects)`
- `"generated_at"` is present (confirms live computation, not cached)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Student 101 not enrolled or no combination found for `puc_year: 2` |
| 422 | `puc_year` not 1 or 2 |
| 200 + all `has_exam_attempt: false` | No exam attempts recorded yet — report generated with zeroed marks |

---

### 7.3 — Aggregate Statistics Report

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/report/aggregate?academic_year_id=1&puc_year=2&pass_threshold=35`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**With subject filter (Physics only):**  
`http://localhost:8000/api/v1/puc/report/aggregate?academic_year_id=1&puc_year=2&subject_id=3&pass_threshold=35`

**Success Response (200):**
```json
{
  "academic_year_id": 1,
  "puc_year": 2,
  "total_students": 58,
  "pass_count": 52,
  "fail_count": 4,
  "ineligible_count": 2,
  "highest_percentage": "97.33",
  "lowest_percentage": "41.67",
  "average_percentage": "74.18"
}
```

**Success Meaning:** School-wide PUC Year 2 results for academic year 1. 52 out of 58 students passed (89.65% pass rate). 2 students ineligible (attendance/other).

**Success Criteria:**
- HTTP status is `200`
- `pass_count + fail_count + ineligible_count == total_students`
- `highest_percentage >= average_percentage >= lowest_percentage`

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | No students enrolled for this academic year + puc_year |
| 422 | `puc_year` not 1 or 2 |

---

## Section 8 — End-to-End Test Story

This section documents the complete test flow from first setup through final reporting. Run these steps **in order** to validate the entire PUC module lifecycle.

### System Under Test
- School ID: 1  
- Academic Year: 2026–27 (ID: 1)  
- Student: Roll No. 101  
- Combination: PCMB (Physics, Chemistry, Mathematics, Biology + 2 languages)

---

### Step 1 — Create Combination

**Endpoint:** `POST /api/v1/puc/combinations`

Create the PCMB combination with all 6 subjects as shown in Section 1.1.

**What this validates:**
- Combination schema validation (exactly 6 subjects, correct role/part assignments)
- Uniqueness constraint per school + academic year + stream
- Subject-level mark structure is stored correctly

**Expected outcome:**
- `HTTP 201` with `"id": 1` and `"combination_subjects"` of length 6

---

### Step 2 — Enroll Student

**Endpoint:** `POST /api/v1/puc/enrollments`

Enroll student 101 into combination 1 for academic year 1 as shown in Section 2.1.

**What this validates:**
- Combination lookup is functional
- 6 atomic `StudentSubject` records are created
- Student-combination uniqueness per academic year is enforced

**Expected outcome:**
- `HTTP 201` with array of 6 enrollment records
- All records: `"is_active": true`, `"withdrawn_at": null`

**Data flow:** Combination ID 1 → Service reads 6 subjects → Creates 6 `StudentSubject` rows in one transaction.

---

### Step 3 — Create Schedule Slot

**Endpoint:** `POST /api/v1/puc/schedule`

Create a Tuesday Period 2 slot for offering 1 (Physics theory) as shown in Section 3.1.

**What this validates:**
- Schedule slot creation
- Day-of-week range validation (0–6)
- Time consistency (end > start)

**Expected outcome:**
- `HTTP 201` with `"id": 1`

---

### Step 3b — Create a Calendar Holiday (Optional — tests holiday skip)

**Endpoint:** `POST /api/v1/puc/calendar`

Create a holiday event on one of the Tuesdays in June 2026 (e.g., `2026-06-10`). See Section 9.1 for full payload.

**What this validates:**
- Calendar event creation
- That `generate-sessions` will skip this date

**Expected outcome:**
- `HTTP 201` with `"event_type": "holiday"` and `"event_id": 1`

---

### Step 4 — Generate Sessions

**Endpoint:** `POST /api/v1/puc/schedule/generate-sessions`

Generate sessions for June 2026 from the weekly schedule as shown in Section 3.5.

**What this validates:**
- Session generation from weekly template
- Date range boundary enforcement
- Idempotency (re-running same range does not duplicate)
- Holiday skip (if Step 3b was run, `2026-06-10` session should NOT be created)

**Expected outcome (without holiday):**
- `HTTP 200` with `"created_count": 4` (4 Tuesdays in June), `"errors": []`

**Expected outcome (with holiday on 2026-06-10):**
- `HTTP 200` with `"created_count": 3` (3 Tuesdays + 1 skipped as holiday), `"errors": []`

**Data flow:** Schedule slot (day=1) + date range → Service fetches holiday dates → Expands to individual sessions (skipping holidays) → Sessions stored in DB → Session IDs available for attendance.

---

### Step 5 — Mark Attendance

**Endpoint:** `POST /api/v1/puc/attendance/bulk`

Mark attendance for all students in session 1 as shown in Section 4.2.

**What this validates:**
- Attendance status enum validation
- Cascade logic (cascade_source only valid when is_cascade=true)
- Bulk idempotency

**Expected outcome:**
- `HTTP 200` with `"created_count": 3`, `"updated_count": 0`, `"errors": []`

**Data flow:** Session 1 + student IDs + statuses → `SubjectAttendance` rows created → Visible in student-summary query.

---

### Step 5b — Compute and Override Eligibility (Optional — tests override flow)

**Step 5b-i — Compute eligibility**  
`POST /api/v1/puc/eligibility/compute` with `{ "student_id": 101, "academic_year_id": 1 }`

This saves eligibility snapshots based on attendance. `computed_eligible` will reflect whether the student meets the 75% threshold. `is_eligible` (the effective value) equals `computed_eligible` until an override is applied.

**Step 5b-ii — Override eligibility for a subject**  
`PATCH /api/v1/puc/eligibility/{snapshot_id}/override` (admin/principal only, see Section 10.3)

Apply `overridden_eligible: true` with a `override_reason` if the student has a medical exemption.

**What this validates:**
- `overridden_eligible` takes precedence over `computed_eligible` in the `is_eligible` response field
- Requires admin/principal role (403 for teacher token)
- `override_reason` is mandatory (min 1 char)

**Expected outcome:**
- After override: `"is_eligible": true`, `"overridden_eligible": true`, `"computed_eligible": false` (if attendance was low)

---

### Step 6 — Add IA Configuration and Record Marks

**Step 6a — Create IA Config**  
`POST /api/v1/puc/ia/config` (Section 5.1 — global config for "unit_test_1")

**What this validates:**
- `component_key` regex enforcement
- Global vs subject-specific config scoping

**Step 6b — Record IA Marks**  
`POST /api/v1/puc/ia/marks` (Section 5.4 — 8.50/10 for student 101, Physics)

**What this validates:**
- Marks do not exceed max
- Upsert behavior on re-submission
- Lock flag starts as `false`

**Expected outcome:**
- Config: `HTTP 201` with `"id": 1`
- Marks: `HTTP 201` with `"marks_obtained": "8.50"`

**Data flow:** IA config defines valid `component_key` → Mark record references the key → Report engine reads this during report generation.

---

### Step 7 — Record Board Exam Attempt

**Endpoint:** `POST /api/v1/puc/exams/attempt`

Record first board exam attempt for student 101, Physics, PUC Year 2 as shown in Section 6.1.

**What this validates:**
- Marks boundary validation (none exceeds respective max)
- Minimum one marks field required
- `total_marks` is computed server-side
- `is_best_attempt` flag

**Expected outcome:**
- `HTTP 201` with `"total_marks": "103.50"`, `"is_best_attempt": true`

**Data flow:** Attempt saved → `total_marks = theory + practical + ia` computed → `is_best_attempt: true` makes this the candidate for report generation.

---

### Step 8 — Generate Report

**Step 8a — Subject Report**  
`GET /api/v1/puc/report/subject?student_id=101&subject_id=3&academic_year_id=1` (Section 7.1)

**What this validates:**
- Report reads best attempt (not all attempts)
- Percentage calculation correctness
- Pass/fail logic against threshold
- Eligibility check integration

**Expected outcome:**
- `"has_exam_attempt": true`
- `"is_pass": true`
- `"percentage": "87.92"` (or close, depending on marks entered)

**Step 8b — Full Report Card**  
`GET /api/v1/puc/report/student?student_id=101&academic_year_id=1&puc_year=2` (Section 7.2)

**What this validates:**
- All 6 subjects aggregated
- `aggregate_percentage` computed across all subjects
- `overall_pass` logic (all 6 subjects must pass)

**Expected outcome:**
- 6 subjects in `"subjects"` array
- `"overall_pass": true`
- `"subjects_passed": 6`

**Data flow summary:**  
Enrollment (Section 2) → Exam Attempts (Section 6) → IA Marks (Section 5) → Report engine reads best attempt + IA → Computes per-subject percentage → Aggregates all subjects → Returns `StudentReportCard`.

---

### Complete Flow Dependency Graph

```
[COMBINATION CREATED]
        |
        v
[STUDENT ENROLLED] ────────────────────────────────────┐
        |                                               |
        v                                               |
[CALENDAR HOLIDAY CREATED (optional)]                   |
        |                                               |
        v                                               |
[SCHEDULE CREATED]                                      |
        |                                               |
        v                                               |
[SESSIONS GENERATED] ── holiday dates skipped ──────────|
        |                                               |
        v                                               |
[ATTENDANCE MARKED] ──> [STUDENT SUMMARY QUERY]         |
        |                                               |
        v                                               |
[ELIGIBILITY COMPUTED]                                  |
        |                                               |
        v                                               |
[ELIGIBILITY OVERRIDE (if needed, admin only)]          |
                                                        |
[IA CONFIG CREATED]                                     |
        |                                               |
        v                                               |
[IA MARKS RECORDED] ──> [STUDENT IA QUERY]              |
                                                        |
[BOARD EXAM ATTEMPT CREATED]                            |
        |                                               |
        v                                               |
[RECOMPUTE BEST ATTEMPT]                                |
        |                                               v
        └──────────────────────> [SUBJECT REPORT]
                                        |
                                        v
                                 [STUDENT REPORT CARD]
                                        |
                                        v
                                 [AGGREGATE STATS]
```

---

### Post-Test Cleanup Order

To reset the test environment, run deletions in reverse dependency order:

1. Delete board exam attempts (no DELETE endpoint — truncate DB directly or use a separate cleanup script)
2. DELETE IA marks (no DELETE endpoint — truncate DB directly)
3. DELETE IA config: `DELETE /api/v1/puc/ia/config/1`
4. DELETE attendance (no DELETE endpoint — truncate DB directly)
5. DELETE schedule slot: `DELETE /api/v1/puc/schedule/1`
6. DELETE enrollment: `DELETE /api/v1/puc/enrollments?student_id=101&academic_year_id=1`
7. DELETE combination: `DELETE /api/v1/puc/combinations/1`

---

---

## Section 9 — Calendar Events

Calendar events mark dates that affect session generation. A `holiday`-type event on a date causes `generate-sessions` (and the daily worker) to skip that date. `partial` and `special` events are informational only — sessions are still generated.

### Prerequisites
- Admin or principal JWT (mutations require `admin`/`principal` role)
- PUC module enabled for the school

---

### 9.1 — Create Calendar Event

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/calendar`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "academic_year_id": 1,
  "event_date": "2026-06-10",
  "event_type": "holiday",
  "description": "Rajyotsava Day — school closed",
  "is_active": true
}
```

**Valid values for `event_type`:** `"holiday"`, `"partial"`, `"special"`

**Success Response (201 Created):**
```json
{
  "event_id": 1,
  "school_id": 1,
  "academic_year_id": 1,
  "event_date": "2026-06-10",
  "event_type": "holiday",
  "description": "Rajyotsava Day — school closed",
  "is_active": true,
  "created_at": "2026-05-08T09:00:00.000Z",
  "updated_at": "2026-05-08T09:00:00.000Z"
}
```

**Success Meaning:** `2026-06-10` is marked as a full-day holiday. Any call to `generate-sessions` covering this date will skip it and increment `skipped_count`.

**Success Criteria:**
- HTTP status is `201`
- `"event_id"` is non-null integer (save as `event_id: 1`)
- `"event_type": "holiday"`
- `"school_id"` matches JWT school claim

**Failure Cases:**

| Code | Trigger |
|---|---|
| 401 | Missing or expired token |
| 403 | Token role is `teacher` or `staff` (not admin/principal) |
| 403 | PUC module not enabled |
| 409 | An event of the same `event_type` already exists for this school + date |
| 422 | `event_type` is not one of `holiday`, `partial`, `special` |
| 422 | `event_date` format invalid (must be `YYYY-MM-DD`) |

**Debug Notes:**
- The unique constraint is `(school_id, event_date, event_type)`. You can have a `holiday` and a `special` event on the same date.
- Only `holiday` type is checked by the session generation logic. Other types are stored for informational display.

---

### 9.2 — List Calendar Events

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/calendar?academic_year_id=1&start_date=2026-06-01&end_date=2026-06-30`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Optional filters:** `event_type=holiday`, `is_active=true`

**Success Response (200):**
```json
[
  {
    "event_id": 1,
    "school_id": 1,
    "academic_year_id": 1,
    "event_date": "2026-06-10",
    "event_type": "holiday",
    "description": "Rajyotsava Day — school closed",
    "is_active": true,
    "created_at": "2026-05-08T09:00:00.000Z",
    "updated_at": "2026-05-08T09:00:00.000Z"
  }
]
```

**Success Criteria:**
- HTTP status is `200`
- Returns only events for the authenticated school
- Empty array if no events in range

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | `academic_year_id` missing |
| 422 | `start_date` after `end_date` |

---

### 9.3 — Get Calendar Event by ID

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/calendar/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):** Same shape as 9.1 response.

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Event ID 1 not found for this school |

---

### 9.4 — Update Calendar Event

**Method:** PATCH  
**URL:** `http://localhost:8000/api/v1/puc/calendar/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "description": "Rajyotsava Day — updated description",
  "is_active": true
}
```

**Success Response (200):** Updated event object.

**Success Criteria:**
- HTTP status is `200`
- `"updated_at"` newer than `"created_at"`
- `"description"` reflects new value

**Failure Cases:**

| Code | Trigger |
|---|---|
| 403 | Non-admin/principal token |
| 404 | Event not found |

**Debug Notes:**
- All PATCH fields are optional. Send only the fields you wish to change.
- Changing `is_active: false` deactivates the event — sessions will no longer skip this date on future generation runs.

---

### 9.5 — Delete Calendar Event

**Method:** DELETE  
**URL:** `http://localhost:8000/api/v1/puc/calendar/1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response:** `204 No Content`

**Success Criteria:**
- HTTP status is `204`
- No response body
- Subsequent GET `/calendar/1` returns 404

**Failure Cases:**

| Code | Trigger |
|---|---|
| 403 | Non-admin/principal token |
| 404 | Event ID 1 not found |

---

## Section 10 — Eligibility Override

Eligibility snapshots are computed from attendance data. The system supports an admin override path for edge cases (medical leave, transfer students, etc.).

### How eligibility works

- `computed_eligible` — derived from attendance (75% threshold by default)
- `overridden_eligible` — set by admin/principal; overrides the computed value
- `is_eligible` — the **effective** value used by the report engine: `COALESCE(overridden_eligible, computed_eligible)`
  - If `overridden_eligible` is `null`: `is_eligible = computed_eligible`
  - If `overridden_eligible` is set: `is_eligible = overridden_eligible` (regardless of attendance)

**Note:** Eligibility does NOT block board exam attempt creation. The `is_eligible` field is informational for reports.

### Prerequisites
- Student enrolled (Section 2.1)
- Attendance marked (Section 4.x)

---

### 10.1 — Get Student Eligibility

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/eligibility/student?student_id=101&academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "subject_id": 3,
    "computed_eligible": false,
    "overridden_eligible": null,
    "override_reason": null,
    "override_by": null,
    "is_eligible": false,
    "attendance_percentage": "68.75",
    "computed_at": "2026-05-08T10:00:00.000Z"
  }
]
```

**Success Meaning:** Student 101 has a computed eligibility snapshot per subject. Subject 3 (Physics) shows 68.75% attendance → `computed_eligible: false`. No override applied → `is_eligible: false`.

**Success Criteria:**
- HTTP status is `200`
- One item per enrolled subject
- `is_eligible` = `overridden_eligible ?? computed_eligible` (PostgreSQL COALESCE)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | `student_id` or `academic_year_id` missing |
| 200 + empty array | No snapshots computed yet — run `/compute` first |

---

### 10.2 — Get Defaulters List

**Method:** GET  
**URL:** `http://localhost:8000/api/v1/puc/eligibility/defaulters?academic_year_id=1`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Optional filter:** `subject_id=3` to narrow to a specific subject.

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "subject_id": 3,
    "computed_eligible": false,
    "overridden_eligible": null,
    "override_reason": null,
    "override_by": null,
    "is_eligible": false,
    "attendance_percentage": "68.75",
    "computed_at": "2026-05-08T10:00:00.000Z"
  }
]
```

**Success Meaning:** All students who are currently ineligible (`is_eligible = false`) for academic year 1. Filters to subject 3 if `subject_id` is provided.

**Success Criteria:**
- HTTP status is `200`
- All items have `"is_eligible": false`
- After applying an override (10.3), the student no longer appears in this list

**Failure Cases:**

| Code | Trigger |
|---|---|
| 422 | `academic_year_id` missing |

---

### 10.3 — Compute Eligibility Snapshots

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/eligibility/compute`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "student_id": 101,
  "academic_year_id": 1
}
```

**Success Response (200):**
```json
[
  {
    "id": 1,
    "school_id": 1,
    "student_id": 101,
    "academic_year_id": 1,
    "subject_id": 3,
    "computed_eligible": false,
    "overridden_eligible": null,
    "override_reason": null,
    "override_by": null,
    "is_eligible": false,
    "attendance_percentage": "68.75",
    "computed_at": "2026-05-08T10:00:00.000Z"
  }
]
```

**Success Meaning:** Triggers re-computation of eligibility from current attendance data. Upserts snapshots per subject. `snapshot_id` values are now available for override.

**Success Criteria:**
- HTTP status is `200`
- Returns array of snapshots — one per enrolled subject
- `computed_eligible` reflects current attendance percentage vs. threshold

**Failure Cases:**

| Code | Trigger |
|---|---|
| 404 | Student 101 not enrolled in any subject for academic year 1 |
| 422 | `student_id` or `academic_year_id` missing |

---

### 10.4 — Override Eligibility (Admin/Principal Only)

**Method:** PATCH  
**URL:** `http://localhost:8000/api/v1/puc/eligibility/1/override`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "overridden_eligible": true,
  "override_reason": "Medical leave documented — principal approved"
}
```

**Success Response (200):**
```json
{
  "id": 1,
  "school_id": 1,
  "student_id": 101,
  "academic_year_id": 1,
  "subject_id": 3,
  "computed_eligible": false,
  "overridden_eligible": true,
  "override_reason": "Medical leave documented — principal approved",
  "override_by": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "is_eligible": true,
  "attendance_percentage": "68.75",
  "computed_at": "2026-05-08T10:00:00.000Z"
}
```

**Success Meaning:** Despite 68.75% attendance (`computed_eligible: false`), the admin has granted eligibility. `is_eligible` is now `true` via the COALESCE override. The `override_by` field records the admin's UUID automatically from the JWT.

**Success Criteria:**
- HTTP status is `200`
- `"overridden_eligible": true`
- `"is_eligible": true` (effective value updated)
- `"override_reason"` is non-empty
- `"override_by"` is the authenticated user's UUID

**Failure Cases:**

| Code | Trigger |
|---|---|
| 403 | Token role is `teacher` or `staff` (not admin/principal) |
| 404 | Snapshot ID 1 not found for this school |
| 422 | `override_reason` is empty string or missing |
| 422 | `overridden_eligible` field missing |

**Debug Notes:**
- To clear an override (revert to computed value), send `overridden_eligible: null`. The `override_reason` should explain the reversion.
- The `override_by` is set to the authenticated user's UUID automatically — you do not send it in the request body.
- After override, the defaulters list (`GET /eligibility/defaulters`) will no longer include this student for the overridden subject.

---

## Section 11 — Bulk Session Cancellation

Cancels all non-cancelled sessions on a specific date in a single operation. Use this for unplanned closures (strikes, emergencies) where holiday creation is not appropriate (holiday events affect future session generation; bulk cancel affects already-generated sessions).

### Prerequisites
- Admin or principal JWT
- Sessions must already exist for the target date (generated via Section 3.5 or daily worker)

---

### 11.1 — Bulk Cancel Sessions on a Date

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/puc/schedule/bulk-cancel-sessions`  
**Headers:**
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
```
**Body:**
```json
{
  "target_date": "2026-06-03"
}
```

**Success Response (200):**
```json
{
  "cancelled_count": 6,
  "date": "2026-06-03"
}
```

**Success Meaning:** All 6 non-cancelled sessions on `2026-06-03` (across all offerings) are now marked `is_cancelled = true`. Existing attendance records are preserved for audit purposes.

**Success Criteria:**
- HTTP status is `200`
- `"cancelled_count"` is a non-negative integer equal to the number of sessions that were active on that date
- `"date"` matches the request body
- Calling this endpoint again for the same date returns `"cancelled_count": 0` (all already cancelled — idempotent)

**Failure Cases:**

| Code | Trigger |
|---|---|
| 403 | Token role is `teacher` or `staff` (not admin/principal) |
| 403 | PUC module not enabled |
| 422 | `target_date` format invalid |
| 200 + `cancelled_count: 0` | No active (non-cancelled) sessions existed on that date |

**Debug Notes:**
- This operation cancels sessions for ALL offerings on the given date, not just one subject.
- Attendance records already recorded for these sessions are NOT deleted — they remain for audit trails.
- This does NOT affect future session generation. To prevent generation of future sessions on a recurring date, create a `holiday` calendar event instead (Section 9.1).
- To cancel only one offering's session, use a subject-specific cancel endpoint if available, or update the session directly.

---

## Quick Reference — All Endpoints

| Method | URL | Section |
|---|---|---|
| POST | `http://localhost:8000/api/v1/puc/combinations` | 1.1 |
| GET | `http://localhost:8000/api/v1/puc/combinations?academic_year_id=1` | 1.2 |
| GET | `http://localhost:8000/api/v1/puc/combinations/1` | 1.3 |
| PATCH | `http://localhost:8000/api/v1/puc/combinations/1` | 1.4 |
| DELETE | `http://localhost:8000/api/v1/puc/combinations/1` | 1.5 |
| POST | `http://localhost:8000/api/v1/puc/enrollments` | 2.1 |
| GET | `http://localhost:8000/api/v1/puc/enrollments/101?academic_year_id=1` | 2.2 |
| PUT | `http://localhost:8000/api/v1/puc/enrollments/change` | 2.3 |
| DELETE | `http://localhost:8000/api/v1/puc/enrollments?student_id=101&academic_year_id=1` | 2.4 |
| POST | `http://localhost:8000/api/v1/puc/schedule` | 3.1 |
| GET | `http://localhost:8000/api/v1/puc/schedule?academic_year_id=1` | 3.2 |
| PATCH | `http://localhost:8000/api/v1/puc/schedule/1` | 3.3 |
| DELETE | `http://localhost:8000/api/v1/puc/schedule/1` | 3.4 |
| POST | `http://localhost:8000/api/v1/puc/schedule/generate-sessions` | 3.5 |
| POST | `http://localhost:8000/api/v1/puc/attendance/mark` | 4.1 |
| POST | `http://localhost:8000/api/v1/puc/attendance/bulk` | 4.2 |
| GET | `http://localhost:8000/api/v1/puc/attendance/session/1` | 4.3 |
| GET | `http://localhost:8000/api/v1/puc/attendance/student-summary?student_id=101&subject_id=3&academic_year_id=1` | 4.4 |
| POST | `http://localhost:8000/api/v1/puc/ia/config` | 5.1 |
| GET | `http://localhost:8000/api/v1/puc/ia/config?academic_year_id=1` | 5.2 |
| DELETE | `http://localhost:8000/api/v1/puc/ia/config/1` | 5.3 |
| POST | `http://localhost:8000/api/v1/puc/ia/marks` | 5.4 |
| GET | `http://localhost:8000/api/v1/puc/ia/student?student_id=101&subject_id=3&academic_year_id=1` | 5.5 |
| POST | `http://localhost:8000/api/v1/puc/exams/attempt` | 6.1 |
| PATCH | `http://localhost:8000/api/v1/puc/exams/attempt/1` | 6.2 |
| GET | `http://localhost:8000/api/v1/puc/exams/attempts?student_id=101&subject_id=3&academic_year_id=1` | 6.3 |
| GET | `http://localhost:8000/api/v1/puc/exams/best?student_id=101&subject_id=3&academic_year_id=1` | 6.4 |
| POST | `http://localhost:8000/api/v1/puc/exams/recompute-best` | 6.5 |
| GET | `http://localhost:8000/api/v1/puc/report/subject?student_id=101&subject_id=3&academic_year_id=1` | 7.1 |
| GET | `http://localhost:8000/api/v1/puc/report/student?student_id=101&academic_year_id=1&puc_year=2` | 7.2 |
| GET | `http://localhost:8000/api/v1/puc/report/aggregate?academic_year_id=1&puc_year=2` | 7.3 |
| POST | `http://localhost:8000/api/v1/puc/calendar` | 9.1 |
| GET | `http://localhost:8000/api/v1/puc/calendar?academic_year_id=1&start_date=2026-06-01&end_date=2026-06-30` | 9.2 |
| GET | `http://localhost:8000/api/v1/puc/calendar/1` | 9.3 |
| PATCH | `http://localhost:8000/api/v1/puc/calendar/1` | 9.4 |
| DELETE | `http://localhost:8000/api/v1/puc/calendar/1` | 9.5 |
| GET | `http://localhost:8000/api/v1/puc/eligibility/student?student_id=101&academic_year_id=1` | 10.1 |
| GET | `http://localhost:8000/api/v1/puc/eligibility/defaulters?academic_year_id=1` | 10.2 |
| POST | `http://localhost:8000/api/v1/puc/eligibility/compute` | 10.3 |
| PATCH | `http://localhost:8000/api/v1/puc/eligibility/1/override` | 10.4 |
| POST | `http://localhost:8000/api/v1/puc/schedule/bulk-cancel-sessions` | 11.1 |
