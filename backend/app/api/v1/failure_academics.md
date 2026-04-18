Based on my full analysis, here's the complete summary of all failing endpoints:

---

## Section 17 — Objective Exam Answers

| Endpoint | Status | Error | Cause |
|---|---|---|---|
| `POST /students/101/objective-exams/1/answers/bulk` | **405** | Method Not Allowed | Route ordering: `GET .../answers` is registered before `POST .../answers/bulk`. FastAPI matches the more-specific `/answers/bulk` path against the `/answers` GET route and rejects the method. |
| `GET /students/101/objective-exams/1/summary` | **500** | Internal Server Error | `StudentObjectiveAnswerService.get_student_summary()` calls `self.repo.get_correctness_summary()` which does not exist on `StudentObjectiveAnswerRepository`. The repo only has separate `count_correct()`, `count_attempted()`, `count_by_student_exam()` methods — the aggregated summary method was never implemented. |

---

## Section 18 — Objective Exam Results

| Endpoint | Status | Error | Cause |
|---|---|---|---|
| `POST /objective-exams/1/students/101/evaluate` | **500** | Internal Server Error | Same root cause as 17.4 — `ObjectiveExamResultService.evaluate_student()` also calls `self._answer_repo.get_correctness_summary()` which doesn't exist. |
| `GET /objective-exams/1/students/101/result` | **404** (implied) | Resource Not Found | Downstream dependency on 18.1. No result row exists because 18.1 is broken — `evaluate_student()` never completes successfully so there's nothing to fetch. |

---

## Section 19 — Baseline Scores

| Endpoint | Status | Error | Cause |
|---|---|---|---|
| `POST /baseline-assessments/1/scores/bulk` | **404** | Not Found | Pre-condition failure. `baseline_id=1` doesn't exist for this school in the DB. `bulk_create_scores()` validates baseline ownership before inserting and raises `ResourceNotFoundError`. Section 19.1 (create baseline assessment) was not run first. |
| `GET /baseline-assessments/1/scores` | **404** | Not Found | Same cause — `list_by_baseline()` also validates baseline existence before querying. |

---

## Sections 21, 23, 24, 25, 27 — All Engine Endpoints (ALL 404)

| Section | Endpoints | Status | Cause |
|---|---|---|---|
| **21** | `GET /presets`, `POST /presets/apply`, `GET /presets/current`, `DELETE /presets/current` | **404** | `app/modules/academic/domain_services` package does not exist. The import at line 3383 of `academic.py` fails at module load, preventing all routes from line 3383 onwards from registering. |
| **23** | All `/subjects/{id}/components` and `/components/{id}` routes | **404** | Same — unregistered due to failed `domain_services` import. |
| **24** | `GET /exams/1/classes/201/scope`, `GET .../scope/teacher/201` | **404** | Same. |
| **25** | `POST /skills/bulk`, `GET /skills/students/...` routes | **404** | Same. |
| **27** | `GET /report-cards/generate` | **404** | Same import failure. Additionally, even if fixed, this route is defined after `GET /report-cards/{report_id}` — FastAPI would match `generate` as the `report_id` path param, requiring a route order fix too. |

---

## Root Cause Summary

| # | Root Cause | Sections Affected |
|---|---|---|
| 1 | `app/modules/academic/domain_services` package doesn't exist | 21, 23, 24, 25, 27 (all 404) |
| 2 | `get_correctness_summary()` missing from `StudentObjectiveAnswerRepository` | 17.4, 18.1 (500) |
| 3 | Route ordering: `GET /answers` registered before `POST /answers/bulk` | 17.2 (405) |
| 4 | Pre-condition: `baseline_id=1` doesn't exist in DB | 19.4, 19.5 (404) |