# School Data Ingestion Pipeline

**Standalone, autonomous, idempotent** CLI tool for bulk-loading a school's data into AcadionAI's Supabase-backed PostgreSQL database.

> **Completely independent of the backend server.**  
> No API endpoint. No deployment. Runs entirely on your local machine.  
> Point it at Excel files → it provisions everything in Supabase.

---

## Table of Contents

1. [File Structure](#file-structure)
2. [How It Works — Architecture Overview](#how-it-works--architecture-overview)
3. [Internal Flow — Step by Step](#internal-flow--step-by-step)
4. [The 11 Phases Explained](#the-11-phases-explained)
5. [Data Transformation Rules](#data-transformation-rules)
6. [Idempotency & Safety Guarantees](#idempotency--safety-guarantees)
7. [Setup & Installation](#setup--installation)
8. [Commands Reference](#commands-reference)
9. [Excel Template Format](#excel-template-format)
10. [Environment Variables](#environment-variables)
11. [Output — Reading the Report](#output--reading-the-report)
12. [Troubleshooting](#troubleshooting)

---

## File Structure

```
school_ingestion/               ← entire tool lives here, nothing outside
│
├── run.py                      ← CLI entry point (start here)
├── pipeline.py                 ← 11-phase ingestion engine (core logic)
├── excel_parser.py             ← reads .xlsx → Pydantic models
│
├── auth_service.py             ← Supabase GoTrue Admin API wrapper
├── db.py                       ← SQLAlchemy AsyncSession factory
├── config.py                   ← .env loader
│
├── models.py                   ← 14 Pydantic models (intermediate data shapes)
├── validators.py               ← phone, email, gender, name, date normalisation
├── grade_map.py                ← class label → grade_level integer
├── fuzzy_matcher.py            ← teacher / subject fuzzy name matching
├── idempotency.py              ← file hash, row-existence checks
├── report.py                   ← IngestionReport accumulator
│
├── requirements.txt            ← Python dependencies (no FastAPI)
├── .env.example                ← credential template
└── README.md                   ← this file
```

### What each file is responsible for

| File | Responsibility |
|------|---------------|
| `run.py` | Parses CLI args, loads config, wires dependencies, calls `pipeline.run()`, prints JSON report |
| `pipeline.py` | Orchestrates all 11 phases; holds all SQL; manages caches; calls auth_service |
| `excel_parser.py` | Reads raw `.xlsx` cells; handles missing/extra columns; returns typed Pydantic rows |
| `auth_service.py` | POSTs to `/auth/v1/admin/users`; handles 422 (already exists) gracefully |
| `db.py` | Creates `AsyncEngine` + `sessionmaker`; pool size 5, max overflow 10 |
| `config.py` | Calls `python-dotenv`, validates all 4 required vars, exits if any missing |
| `models.py` | 14 `pydantic.BaseModel` classes — the contract between `excel_parser` and `pipeline` |
| `validators.py` | Pure functions: `normalize_phone`, `map_gender`, `split_name`, `generate_username`, `build_dummy_email`, `parse_date`, `clean_string` |
| `grade_map.py` | `GRADE_LEVEL_MAP` dict + `map_grade_level()` + `parse_class_section()` |
| `fuzzy_matcher.py` | `SequenceMatcher`-based matching with alias table for subjects |
| `idempotency.py` | `compute_file_hash()` (SHA-256), `get_existing_row()`, `upsert_school_setting()` |
| `report.py` | `IngestionReport` — accumulates phase data, warnings, errors; `finalize()` returns JSON dict |

---

## How It Works — Architecture Overview

```
Excel files (.xlsx)
      │
      ▼
┌─────────────────────┐
│   excel_parser.py   │  openpyxl reads cells → normalises headers →
│   ExcelParser       │  returns ParsedAcademicData / ParsedFinancialData
└──────────┬──────────┘   (14 Pydantic models)
           │
           ▼
┌─────────────────────────────────────────────────────────┐
│                    pipeline.py                          │
│               SchoolIngestionPipeline                   │
│                                                         │
│  Phase 0  →  Phase 1  →  Phase 2  →  ...  →  Phase 10  │
│                                                         │
│  Two I/O channels:                                      │
│  ┌───────────────────┐   ┌──────────────────────────┐   │
│  │  auth_service.py  │   │      db.py session       │   │
│  │  Supabase Admin   │   │  SQLAlchemy AsyncSession  │   │
│  │  REST API         │   │  → Supabase PostgreSQL    │   │
│  └───────────────────┘   └──────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
           │
           ▼
┌─────────────────────┐
│     report.py       │  JSON report printed to stdout
│   IngestionReport   │
└─────────────────────┘
```

The pipeline has **two separate I/O paths** running in the same async context:

1. **Supabase Admin REST API** (`auth_service.py` via `httpx`) — creates rows in `auth.users` (Supabase's auth system). You cannot write to `auth.users` via SQL directly; you must use this API.

2. **SQLAlchemy AsyncSession** (`db.py` via `asyncpg`) — reads and writes all public-schema tables (`schools`, `profiles`, `teachers`, `students`, `classes`, etc.) directly via parameterised SQL.

---

## Internal Flow — Step by Step

When you run `python run.py --academic academic.xlsx --financial financial.xlsx`, here is exactly what happens:

```
run.py
  │
  ├─ parse CLI args
  ├─ load_config() → reads .env → {"SUPABASE_URL", "SERVICE_ROLE_KEY", "DATABASE_URL", "ADMIN_UUID"}
  ├─ create_session_factory(DATABASE_URL) → SQLAlchemy sessionmaker
  ├─ SupabaseAdminAuth(SUPABASE_URL, SERVICE_ROLE_KEY) → httpx client
  │
  └─ async with session_factory() as session:
       pipeline = SchoolIngestionPipeline(session, auth, admin_uuid)
       report   = await pipeline.run(academic_path, financial_path, force)

pipeline.run()
  │
  ├─ [duplicate check] SHA-256(academic.xlsx) vs school_settings
  │   └─ if match and not --force → return early
  │
  ├─ excel_parser.parse_academic(academic.xlsx)
  │   ├─ openpyxl.load_workbook()
  │   ├─ _find_sheet() for each of 8 sheets (case-insensitive name match)
  │   ├─ _header_row() → dict[normalised_header → col_index]
  │   ├─ _cell(row, headers, *aliases) → raw value
  │   └─ returns ParsedAcademicData (9 lists of Pydantic rows)
  │
  ├─ excel_parser.parse_financial(financial.xlsx)
  │   └─ returns ParsedFinancialData (fee_components, discounts, settings)
  │
  ├─ Phase 0  → verify seeds
  ├─ Phase 1  → school + academic year          ─┐
  ├─ Phase 2  → subjects                          │
  ├─ Phase 3  → teachers                          │  each phase:
  ├─ Phase 4  → classes                           │  SELECT to check existence
  ├─ Phase 5  → class-subject mapping             │  INSERT or UPDATE
  ├─ Phase 6  → students (batches of 50)          │  session.flush()
  ├─ Phase 7  → exams                             │
  ├─ Phase 8  → fee terms + components           ─┘
  ├─ Phase 9  → discounts
  ├─ Phase 10 → holidays
  │
  ├─ upsert_school_setting("last_ingestion_hash", sha256)
  ├─ session.commit()
  └─ report.finalize() → JSON dict

run.py
  └─ json.dumps(report) → print to stdout
     exit(0) if no errors, exit(1) if errors
```

---

## The 11 Phases Explained

### Phase 0 — Verify Seeds

Checks that the seed tables populated by Supabase migrations are non-empty:
- `public.roles` (student, teacher, parent, admin, etc.)
- `public.feature_flags`
- `public.grading_scales`

Logs a warning if any are empty — the pipeline continues but features that depend on them may break.

---

### Phase 1 — School + Academic Year

**School:**
- Looks up `schools` by `name`.
- If found → `UPDATE` mutable fields (address, principal, UDISE code, etc.).
- If not found → `INSERT` with a new UUID.
- After upsert → copies all rows from `feature_flags` into `school_feature_flags` using `INSERT...SELECT...WHERE NOT EXISTS`.
- Assigns `ADMIN_UUID` to the school via `user_roles` (ON CONFLICT DO NOTHING).

**Academic Year:**
- Looks up `academic_years` by `(school_id, name)`.
- If found → reuses the existing ID.
- If not found → `INSERT` with `is_active = true`.

Both IDs are stored on the pipeline instance (`self._school_id`, `self._academic_year_id`) and reused by all subsequent phases.

---

### Phase 2 — Subjects

For each row in the **Subjects** sheet:
- Look up by `(school_id, name)`.
- If exists → `UPDATE` type flags (`is_language`, `is_elective`, `is_compulsory`, `language_level`).
- If not → `INSERT`.
- Stores `lower(name) → subject_id` in `self._subject_map` cache for Phase 5.

`language_level` is auto-inferred from the subject name if the sheet doesn't supply it (English=1, Kannada=2, Hindi=3).

---

### Phase 3 — Teachers

For each row in the **Teachers / Staff** sheet:

```
TeacherRow
    │
    ├─ split_name()          → first_name, last_name
    ├─ generate_username()   → "firstname.lastname"
    ├─ build_dummy_email()   → "firstname.lastname.{school_id}@acadion.internal"
    ├─ normalize_phone()     → "+91XXXXXXXXXX" or None
    │
    ├─ staff_type check: "Non-Teaching" → auth+profile+user_role ONLY
    │                    "Teaching"     → auth+profile+user_role+teachers row
    │
    ├─ auth_service.create_user()
    │   POST /auth/v1/admin/users
    │   {email, password, email_confirm:true, app_metadata:{school_id,role}, user_metadata:{...}}
    │   If 422 → _fetch_user_by_email() → returns existing user
    │   Returns user_id (UUID from auth.users)
    │
    ├─ handle_new_user trigger fires in Supabase:
    │   INSERT INTO profiles (id, ...) WHERE id = auth.users.id
    │   (pipeline UPDATES this row — never INSERTs profiles directly)
    │
    ├─ UPDATE profiles SET first_name, last_name, phone, gender WHERE id = user_id
    │
    ├─ INSERT user_roles (user_id, role_id, school_id)  ON CONFLICT DO NOTHING
    │
    └─ [Teaching only] INSERT/UPDATE teachers
           employee_code = "T-{padded_sequence}"
           qualification, specialization, joining_date, department
```

Password formula: `{username}{join_date_ddmmyyyy}{school_id_first_8_chars}`

If no join date: `{username}01012000{school_id_first_8_chars}`

Populates `self._teacher_map` (`lower(name) → teacher_id`) for Phases 4 + 5.

---

### Phase 4 — Classes

For each row in the **Classes & Sections** sheet:
- `map_grade_level(class_name)` converts "Class VI" / "6" / "Nursery" → integer 1–12.
- Class teacher resolved via `fuzzy_match_teacher()` against `self._teacher_map`.
- Look up by `(school_id, academic_year_id, name, section)`.
- INSERT or UPDATE with `grade_level`, `class_teacher_id`, `max_students`, `room_number`.
- Populates `self._class_map` (`"ClassName|Section" → class_id`).

---

### Phase 5 — Class-Subject Mapping

For each row in the **Class Subjects** sheet:
- Parse `"Class & Section"` column via `parse_class_section()` → `(class_name, section)`.
- Resolve `class_id` from `self._class_map`.
- Resolve `subject_id` via `fuzzy_match_subject()` → checks exact → alias table → SequenceMatcher.
- Resolve `teacher_id` via `fuzzy_match_teacher()`.
- `INSERT INTO class_subjects ON CONFLICT (class_id, subject_id) DO UPDATE`.

---

### Phase 6 — Students

Processes students in **batches of 50** with `session.flush()` between batches to keep memory bounded.

For each student:

```
StudentRow
    │
    ├─ Class resolution (3-level fallback):
    │   1. Exact key  "ClassName|Section"  in self._class_map
    │   2. parse_class_section() then retry
    │   3. match by grade_level integer + section letter
    │
    ├─ auth_service.create_user()  (same flow as teachers)
    │
    ├─ UPDATE profiles (first_name, last_name, phone, gender, date_of_birth)
    │
    ├─ INSERT user_roles (student role)  ON CONFLICT DO NOTHING
    │
    ├─ INSERT/UPDATE students
    │   (admission_number, current_class_id, roll_number, dob, gender,
    │    father/mother name+mobile, address, blood_group, academic_status='active')
    │
    ├─ INSERT class_history
    │   (student_id, class_id, academic_year_id, start_date=date_of_admission, is_current=true)
    │   ON CONFLICT DO NOTHING  ← safe re-run
    │
    └─ [If father/mother name present] → create Parent user
        auth → profile → user_roles (parent role)
        INSERT student_parents (relationship='father'/'mother', is_primary=true)
        ON CONFLICT DO NOTHING
```

---

### Phase 7 — Exams

For each row in the **Exams** sheet:
- Look up by `(school_id, academic_year_id, name)`.
- INSERT or UPDATE (description, dates, total_marks, passing_marks).
- After upsert → `INSERT INTO exam_classes` for **every** class in `self._class_map` — ON CONFLICT DO NOTHING.

---

### Phase 8 — Financial

**Fee Terms** (always 4 quarters, computed from academic year start):

| Term | Months | Due date |
|------|--------|----------|
| Q1 - Jun to Aug | Jun 1 → Aug 31 | Jun 15 |
| Q2 - Sep to Nov | Sep 1 → Nov 30 | Sep 15 |
| Q3 - Dec to Jan | Dec 1 → Jan 31 | Dec 15 |
| Q4 - Feb to Mar | Feb 1 → Mar 31 | Feb 15 |

**Fee Components** (from Financial template):
- INSERT or UPDATE per component.
- For each component × each class × each fee term → `INSERT INTO fee_class_amounts ON CONFLICT DO UPDATE`.
- Annual components are divided by 4 to get the per-term amount.

---

### Phase 9 — Discounts

For each row in the **Student Discounts** sheet:
- Try to match student by `admission_number` first (O(1) dict lookup in `self._student_map`).
- If no admission number → fuzzy match by name against all students in the school (`SequenceMatcher`, threshold 0.7).
- Normalise `discount_type`: "percent" / "%" / "PERCENTAGE" → `"percentage"`, everything else → `"flat"` (matches the DB CHECK constraint).
- `INSERT INTO student_discounts ON CONFLICT DO NOTHING`.

---

### Phase 10 — Holidays / Events

For each row in the **School Holidays** sheet:
- `INSERT INTO school_events (event_type='holiday') ON CONFLICT DO NOTHING`.

---

## Data Transformation Rules

### Phone numbers
Input → Output (all normalized to `+91XXXXXXXXXX` to satisfy the `is_valid_phone()` DB constraint):
```
9876543210     → +919876543210
919876543210   → +919876543210
0919876543210  → +919876543210
+919876543210  → +919876543210  (passed through)
1234567890     → None           (rejected — not a valid Indian mobile)
```

### Gender
```
M / Male / Boy / m    → "Male"
F / Female / Girl / f → "Female"
Other                 → "Other"
None / missing        → None
```

### Passwords
```
{username}.{dob_ddmmyyyy}.{school_id_first_8_chars}

e.g. teacher with username "priya.sharma", DOB 15-Mar-1990, school_id starts with "abc12345":
     → "priya.sharma15031990abc12345"

Student with no DOB:
     → "john.doe01012000{school_id_8}"
```

### Dummy emails
```
{clean_username}.{school_id}@acadion.internal

"Mr. Priya Sharma" + school_id "550e8400-e29b-41d4-a716-446655440000"
  → username:  "priya.sharma"
  → email:     "priya.sharma.550e8400-e29b-41d4-a716-446655440000@acadion.internal"
```

### Grade levels
```
Nursery / NUR          → 1
LKG / Junior KG        → 2
UKG / Senior KG        → 3
I / 1 / Class I        → 1
VI / 6 / Class 6       → 6
XII / 12 / Class XII   → 12
```

### Class-section parsing
```
"6A"          → ("6", "A")
"Class 6 A"   → ("6", "A")
"6 A"         → ("6", "A")
"VIII"        → ("VIII", "A")   ← default section A
"Class X B"   → ("X", "B")
```

---

## Idempotency & Safety Guarantees

Every database operation in the pipeline is safe to run multiple times:

| Operation | Strategy |
|-----------|----------|
| School | SELECT by name → UPDATE if found, INSERT if not |
| Academic year | SELECT by (school_id, name) → reuse or INSERT |
| Subjects | SELECT by (school_id, name) → UPDATE or INSERT |
| Teachers | Auth: 422 → fetch existing. SQL: SELECT by (user_id, school_id) → UPDATE or INSERT |
| Classes | SELECT by (school_id, ay_id, name, section) → UPDATE or INSERT |
| Class-subjects | `ON CONFLICT (class_id, subject_id) DO UPDATE` |
| Students | Auth: 422 → fetch existing. SQL: SELECT by (admission_number, school_id) → UPDATE or INSERT |
| class_history | `ON CONFLICT DO NOTHING` |
| student_parents | `ON CONFLICT DO NOTHING` |
| school_feature_flags | `INSERT...SELECT...WHERE NOT EXISTS` |
| user_roles | `ON CONFLICT (user_id, role_id, school_id) DO NOTHING` |
| exam_classes | `ON CONFLICT DO NOTHING` |
| fee_class_amounts | `ON CONFLICT (fee_component_id, class_id, fee_term_id) DO UPDATE` |
| student_discounts | `ON CONFLICT DO NOTHING` |
| school_events | `ON CONFLICT DO NOTHING` |

**File-hash duplicate detection:**
The SHA-256 hash of the academic file is stored in `school_settings` under key `"last_ingestion_hash"`. On the next run, if the hash matches, the pipeline exits immediately without touching the database. Override with `--force`.

---

## Setup & Installation

### Prerequisites
- Python 3.11+
- Access to the AcadionAI Supabase project (service role key)

### Step 1 — Create a virtual environment

```bash
cd school_ingestion
python3 -m venv .venv
source .venv/bin/activate      # macOS / Linux
# .venv\Scripts\activate       # Windows
```

### Step 2 — Install dependencies

```bash
pip install -r requirements.txt
```

This installs:
```
sqlalchemy[asyncio]  — async ORM / query layer
asyncpg              — async PostgreSQL driver
httpx                — async HTTP client (Supabase Auth API)
openpyxl             — read .xlsx files
pydantic             — data validation models
python-dotenv        — .env file loading
```

### Step 3 — Configure credentials

```bash
cp .env.example .env
```

Edit `.env`:

```bash
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...  # from Supabase Dashboard → Settings → API
DATABASE_URL=postgresql+asyncpg://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
ADMIN_UUID=00000000-0000-0000-0000-000000000000  # UUID of an existing super_admin user
```

> **Where to find these in Supabase Dashboard:**
> - `SUPABASE_URL` → Settings → API → Project URL
> - `SUPABASE_SERVICE_ROLE_KEY` → Settings → API → `service_role` (secret key — not the anon key)
> - `DATABASE_URL` → Settings → Database → Connection string → Transaction pooler → URI (replace `[YOUR-PASSWORD]`)
> - `ADMIN_UUID` → Authentication → Users → find your admin user's UUID

---

## Commands Reference

### Full ingestion (academic + financial)
```bash
python run.py --academic data/academic.xlsx --financial data/financial.xlsx
```

### Academic only (no fee structure)
```bash
python run.py --academic data/academic.xlsx
```

### Financial only (school + AY must already exist)
```bash
python run.py --financial data/financial.xlsx
```

### Force re-run (ignore duplicate hash check)
```bash
python run.py --academic data/academic.xlsx --financial data/financial.xlsx --force
```

### Custom .env location
```bash
python run.py --academic data/academic.xlsx --env /path/to/production.env
```

### Debug logging (see every SQL and HTTP call)
```bash
python run.py --academic data/academic.xlsx --verbose
```

### All flags
```
usage: school-ingestion [-h] [--academic ACADEMIC] [--financial FINANCIAL]
                        [--env ENV] [--force] [--verbose]

options:
  --academic  / -a    Path to academic Excel template (.xlsx)
  --financial / -f    Path to financial Excel template (.xlsx)
  --env       / -e    Path to .env file (default: ./school_ingestion/.env)
  --force             Skip duplicate-hash check, re-ingest unconditionally
  --verbose   / -v    Enable DEBUG-level logging
```

### Exit codes
| Code | Meaning |
|------|---------|
| `0` | All phases completed, no errors (warnings are OK) |
| `1` | One or more phases failed with an error |

---

## Excel Template Format

The parser does **case-insensitive sheet name matching** and **normalised header matching** (strips punctuation, lowercases, collapses spaces). You don't need exact column names — aliases are tried in order.

### Academic Template

#### Sheet: `School Information`
Key-value layout (Column A = key, Column B = value):
```
school_name           | Greenwood High School
address               | 12 MG Road
city                  | Bengaluru
state                 | Karnataka
pin_code              | 560001
email                 | info@greenwood.edu
phone                 | 9876543210
board                 | CBSE
affiliation_number    | 730123
udise_code            | 29210012345
principal_name        | Dr. Anita Rao
academic_year         | 2025-2026
academic_year_start   | 2025-06-01
academic_year_end     | 2026-03-31
```

#### Sheet: `Subjects`
| Subject Name | Subject Type | Is Language Subject | Is Elective | Is Compulsory | Language Level |
|---|---|---|---|---|---|
| Mathematics | Core | No | No | Yes | |
| English | Language | Yes | No | Yes | 1 |
| Hindi | Language | Yes | No | Yes | 3 |

#### Sheet: `Teachers` / `Staff`
| Teacher Name | Mobile | Qualification | Specialization | Subjects Taught | Join Date | Staff Type | Department |
|---|---|---|---|---|---|---|---|
| Mrs. Priya Sharma | 9876543210 | B.Ed | Mathematics | Mathematics, Science | 2020-06-01 | Teaching | Science |
| Mr. Ravi Kumar | 9123456789 | M.Com | Accounts | | 2019-07-15 | Non-Teaching | Accounts |

> `Staff Type` = `"Teaching"` or `"Non-Teaching"`. Non-Teaching staff get auth+profile+user_role but **no** entry in the `teachers` table.

#### Sheet: `Classes & Sections`
| Class Name | Section | Class Teacher Name | Maximum Students | Room Number |
|---|---|---|---|---|
| 1 | A | Mrs. Priya Sharma | 40 | 101 |
| 6 | B | Mr. Ajay Verma | 35 | 201 |

#### Sheet: `Class Subjects`
| Class & Section | Subject Name | Teacher Name | Periods Per Week |
|---|---|---|---|
| 6A | Mathematics | Mrs. Priya Sharma | 6 |
| 6A | English | Mr. John David | 5 |

#### Sheet: `Students`
| Student Name | Admission Number | Class | Section | Roll Number | Date of Birth | Gender | Date of Admission | Father Name | Father Mobile | Mother Name | Mother Mobile | Address | Blood Group |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Arjun Mehta | 2025001 | 6 | A | 1 | 2014-03-15 | Male | 2025-06-01 | Raj Mehta | 9876501234 | Sunita Mehta | | 12 Park St | B+ |

#### Sheet: `Exams`
| Exam Name | Description | Total Marks | Passing Marks | Start Date | End Date |
|---|---|---|---|---|---|
| Unit Test 1 | First unit assessment | 25 | 10 | 2025-07-15 | 2025-07-20 |
| Mid Term | Half-yearly exam | 100 | 35 | 2025-09-10 | 2025-09-18 |

#### Sheet: `School Holidays`
| Holiday Name | Start Date | End Date | Description |
|---|---|---|---|
| Diwali | 2025-10-20 | 2025-10-22 | Festival break |

---

### Financial Template

#### Sheet: `Fee Components`
| Fee Component Name | Category | Recurrence Type | Default Amount | Refundable | Description |
|---|---|---|---|---|---|
| Tuition Fee | Academic | Annual | 48000 | No | Core tuition |
| Lab Fee | Academic | Annual | 5000 | No | Science lab |
| Admission Fee | One-time | Annual | 10000 | No | New admissions |

> `Recurrence Type`: `"Annual"` → amount is divided by 4 for quarterly billing.

#### Sheet: `Student Discounts`
| Student Name | Admission Number | Discount Type | Amount | Applicable Components |
|---|---|---|---|---|
| Arjun Mehta | 2025001 | flat | 5000 | ALL |
| Meera Patel | | percentage | 10 | Tuition Fee |

---

## Output — Reading the Report

The pipeline prints a JSON report to stdout on completion:

```json
{
  "school_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "duration_seconds": 42.7,
  "completed_at": "2026-03-05T14:23:11.456789+00:00",
  "phases": {
    "verify_seeds": {},
    "school_and_ay": {},
    "subjects": {},
    "teachers": {
      "warnings": ["Skipping teacher 'Unknown Name': auth creation failed"]
    },
    "classes": {},
    "class_subjects": {
      "warnings": ["Subject not found: EVS"]
    },
    "students": {},
    "exams": {},
    "financial": {},
    "discounts": {},
    "holidays": {}
  },
  "warnings": [],
  "errors": []
}
```

| Field | Meaning |
|-------|---------|
| `status` | `"completed"` = all OK; `"completed_with_errors"` = at least one error |
| `duration_seconds` | Wall-clock time from start to finish |
| `phases[name].warnings` | Non-fatal issues for that phase (data was skipped, not failed) |
| `warnings` | Global warnings (e.g. duplicate file detected) |
| `errors` | Fatal errors that caused the pipeline to abort or rollback |

---

## Troubleshooting

| Error / Symptom | Cause | Fix |
|---|---|---|
| `ERROR: Missing required env var: SUPABASE_URL` | `.env` not found or incomplete | Run `cp .env.example .env` and fill in values |
| `Auth creation failed` for all users | Wrong key — using `anon` key instead of `service_role` | Get the `service_role` secret from Supabase → Settings → API |
| `Connection refused` / `asyncpg` errors | Wrong `DATABASE_URL` | Use the **Transaction pooler** URL (port 6543), not the direct connection (port 5432) |
| `Duplicate file detected — skipping` | Same Excel file was ingested before | Use `--force` to re-ingest |
| `Class not found for student 'X'` | Student sheet class name doesn't match Classes sheet | Ensure class names are consistent (e.g. both use "6" not "VI") |
| `Subject not found: EVS` | Subject not in Subjects sheet, and not in alias table | Add to Subjects sheet, or add alias to `fuzzy_matcher.py → SUBJECT_ALIASES` |
| `ValueError: Unknown grade level: 'KG1'` | Non-standard class label | Add mapping to `grade_map.py → GRADE_LEVEL_MAP` |
| Phone `None` in profiles | Mobile number not in Indian format | Provide 10-digit number starting with 6-9, or with `+91` prefix |
| `sqlalchemy.exc.IntegrityError` on `discount_type` | Discount type string not `"flat"` or `"percentage"` | Pipeline auto-normalises, but check source data for unusual values |
