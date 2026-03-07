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
5. [Database Schema Alignment](#database-schema-alignment)
6. [Data Transformation Rules](#data-transformation-rules)
7. [Idempotency & Safety Guarantees](#idempotency--safety-guarantees)
8. [Setup & Installation](#setup--installation)
9. [Commands Reference](#commands-reference)
10. [Excel Template Format](#excel-template-format)
11. [Output — Reading the Report](#output--reading-the-report)
12. [Troubleshooting](#troubleshooting)
13. [Known Issues & Changelog](#known-issues--changelog)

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
├── config.py                   ← .env loader (4 required vars)
│
├── models.py                   ← 14 Pydantic models (intermediate data shapes)
├── validators.py               ← phone, email, gender, name, date normalisation
├── grade_map.py                ← class label → grade_level integer
├── fuzzy_matcher.py            ← teacher / subject fuzzy name matching
├── idempotency.py              ← file hash, row-existence checks
├── report.py                   ← IngestionReport accumulator
│
├── requirements.txt            ← Python dependencies (no FastAPI)
├── .env                        ← credentials (git-ignored)
├── migrations/                 ← SQL patches for schema fixes
│   └── 20260306120000_fix_grade_level_constraint.sql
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

When you run `python run.py --academic academic.xlsx --financial financial.xlsx`:

```
run.py
  │
  ├─ parse CLI args
  ├─ load_config() → reads .env → {SUPABASE_URL, SERVICE_ROLE_KEY, DATABASE_URL, ADMIN_UUID}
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
  ├─ Phase 1  → school + academic year
  ├─ Phase 2  → subjects
  ├─ Phase 3  → teachers
  ├─ Phase 4  → classes
  ├─ Phase 5  → class-subject mapping
  ├─ Phase 6  → students (batches of 50)
  ├─ Phase 7  → exams
  ├─ Phase 8  → fee terms + components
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
- `public.roles_definition` (student, teacher, parent, admin, etc.)
- `public.grading_scales`

Logs a warning if any are empty — the pipeline continues but dependent features may break.

---

### Phase 1 — School + Academic Year

**School** (`public.schools` — PK: `school_id` INTEGER, auto-increment):
- Looks up by `name` → `SELECT school_id FROM public.schools WHERE name = :n`.
- If found → `UPDATE` mutable fields (address, principal, UDISE code, etc.) using `WHERE school_id = :sid`.
- If not found → `INSERT` **without** specifying `school_id` (the DB auto-generates it via serial sequence) → uses `RETURNING school_id` to capture the assigned integer.
- `self._school_id` is stored as **`int`** (not UUID) and used as FK in all subsequent phases.
- Assigns `ADMIN_UUID` to the school via `user_roles` (ON CONFLICT DO NOTHING).

**Academic Year** (`public.academic_years` — PK: `id` UUID):
- Looks up by `(school_id, name)`.
- If found → reuses the existing ID.
- If not found → `INSERT` with a new `_uuid()` and `is_active = true`.

Both IDs are stored on the pipeline instance (`self._school_id: int`, `self._academic_year_id: str`) and reused by all subsequent phases.

---

### Phase 2 — Subjects

For each row in the **Subjects** sheet (`public.subjects` — PK: `id` UUID):
- Look up by `(school_id, name)`.
- If exists → `UPDATE` type flags (`is_language`, `is_elective`, `is_compulsory`, `language_level`).
- If not → `INSERT` with a new UUID.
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
    │   If 422 → _fetch_user_by_email() → returns existing user_id
    │   Returns user_id (UUID from auth.users)
    │
    ├─ handle_new_user trigger fires in Supabase:
    │   INSERT INTO profiles (user_id, ...)
    │   (pipeline UPDATES this row — never INSERTs profiles directly)
    │
    ├─ UPDATE profiles SET first_name, last_name, phone, gender
    │   WHERE user_id = :uid
    │
    ├─ INSERT user_roles (user_id, role_id, school_id) ON CONFLICT DO NOTHING
    │
    └─ [Teaching only] INSERT/UPDATE teachers (PK: id UUID)
           employee_code = "T-{padded_sequence}"
           qualification, specialization, joining_date, department
```

Password formula: `{username}{join_date_ddmmyyyy}{school_id_str_first8}`

> Since `school_id` is now an integer (e.g. `3`), the school_short portion is `str(school_id)[:8]`.

Populates `self._teacher_map` (`lower(name) → teacher_id`) for Phases 4 + 5.

---

### Phase 4 — Classes

For each row in the **Classes & Sections** sheet (`public.classes` — PK: `id` UUID):
- `map_grade_level(class_name)` converts labels to integer grade levels:
  - Pre-primary: Nursery = −2, LKG = −1, UKG = 0
  - Primary to Senior Secondary: Class 1–12 → integers 1–12
- Class teacher resolved via `fuzzy_match_teacher()` against `self._teacher_map`.
- Look up by `(school_id, academic_year_id, name, section)`.
- INSERT or UPDATE with `grade_level`, `class_teacher_id`, `max_students`, `room_number`.
- Populates `self._class_map` (`"ClassName|Section" → class_id`).

> **Migration required:** The `classes_grade_level_check` constraint must be widened to allow `>= -2` for pre-primary grades. See `migrations/20260306120000_fix_grade_level_constraint.sql`.

---

### Phase 5 — Class-Subject Mapping

For each row in the **Class Subjects** sheet:
- Parse `"Class & Section"` column via `parse_class_section()` → `(class_name, section)`.
- Resolve `class_id` from `self._class_map`.
- Resolve `subject_id` via `fuzzy_match_subject()` → exact match → alias table → SequenceMatcher.
- Resolve `teacher_id` via `fuzzy_match_teacher()`.
- `INSERT INTO class_subjects ON CONFLICT (class_id, subject_id) DO UPDATE`.

---

### Phase 6 — Students

Processes students in **batches of 50** with `session.flush()` between batches.

For each student:

```
StudentRow
    │
    ├─ Class resolution (5-level fallback):
    │   1. Exact key  "ClassName|Section"  in self._class_map
    │   2. Lowercase alias lookup
    │   3. parse_class_section() then retry
    │   4. Lowercase of parsed result
    │   5. Match by grade_level integer + section letter
    │
    ├─ auth_service.create_user()  (same flow as teachers)
    │
    ├─ UPDATE profiles SET ... WHERE user_id = :uid
    │
    ├─ INSERT user_roles (student role) ON CONFLICT DO NOTHING
    │
    ├─ INSERT/UPDATE students (PK: id UUID)
    │   admission_number, current_class_id, roll_number, dob, gender,
    │   father/mother name+mobile, address, blood_group, academic_status='active'
    │
    ├─ INSERT class_history ON CONFLICT DO NOTHING
    │
    └─ [If father/mother name present] → create Parent user
        auth → UPDATE profiles WHERE user_id = :uid → user_roles (parent role)
        INSERT student_parents (relationship, is_primary) ON CONFLICT DO NOTHING
```

---

### Phase 7 — Exams

For each row in the **Exams** sheet (`public.exams` — PK: `id` UUID):
- Look up by `(school_id, academic_year_id, name)`.
- INSERT or UPDATE (description, dates, total_marks, passing_marks).
- After upsert → `INSERT INTO exam_classes` for **every** class — ON CONFLICT DO NOTHING.

---

### Phase 8 — Financial

**Fee Terms** (`public.fee_terms` — PK: `id` UUID, always 4 quarters):

| Term | Months | Due date |
|------|--------|----------|
| Q1 - Jun to Aug | Jun 1 → Aug 31 | Jun 15 |
| Q2 - Sep to Nov | Sep 1 → Nov 30 | Sep 15 |
| Q3 - Dec to Jan | Dec 1 → Jan 31 | Dec 15 |
| Q4 - Feb to Mar | Feb 1 → Mar 31 | Feb 15 |

**Fee Components** (`public.fee_components` — PK: `id` UUID):
- INSERT or UPDATE per component.
- For each component × class × fee term → `INSERT INTO fee_class_amounts ON CONFLICT DO UPDATE`.
- Annual components are divided by 4 for per-term amounts.

---

### Phase 9 — Discounts

For each row in the **Student Discounts** sheet:
- Match student by `admission_number` (O(1) lookup), else fuzzy match by name via:
  `JOIN public.profiles p ON p.user_id = s.user_id`
- Normalise `discount_type`: "percent"/"%" → `"percentage"`, else → `"flat"`.
- `INSERT INTO student_discounts ON CONFLICT DO NOTHING`.

---

### Phase 10 — Holidays / Events

- `INSERT INTO school_events (event_type='holiday') ON CONFLICT DO NOTHING`.

---

## Database Schema Alignment

> **Critical:** The pipeline's SQL must exactly match the production Supabase schema.

### Tables with non-standard primary keys

| Table | PK Column | PK Type | Notes |
|-------|-----------|---------|-------|
| `public.schools` | `school_id` | `INTEGER` (serial) | Auto-increment. Do NOT pass an ID on INSERT; use `RETURNING school_id`. |
| `public.profiles` | `user_id` | `UUID` | FK to `auth.users.id`. Created by the `handle_new_user` trigger. Pipeline only UPDATEs via `WHERE user_id = :uid`. |

### Tables with standard `id` UUID primary key

The pipeline generates UUIDs via `uuid.uuid4()` for INSERTs into these tables:

| Table | PK | Type |
|-------|----|------|
| `public.academic_years` | `id` | UUID |
| `public.subjects` | `id` | UUID |
| `public.teachers` | `id` | UUID |
| `public.classes` | `id` | UUID |
| `public.students` | `id` | UUID |
| `public.exams` | `id` | UUID |
| `public.fee_terms` | `id` | UUID |
| `public.fee_components` | `id` | UUID |
| `public.user_roles` | `id` | UUID |
| `public.class_subjects` | `id` | UUID |
| `public.class_history` | `id` | UUID |
| `public.student_parents` | `id` | UUID |
| `public.exam_classes` | `id` | UUID |
| `public.fee_class_amounts` | `id` | UUID |
| `public.student_discounts` | `id` | UUID |
| `public.school_events` | `id` | UUID |

### Foreign key: `school_id`

All tables referencing `public.schools` use `school_id INTEGER` as the FK column.
`self._school_id` is a Python `int`; SQLAlchemy handles `int → int4` binding automatically.

---

## Data Transformation Rules

### Phone numbers
```
9876543210     → +919876543210
919876543210   → +919876543210
0919876543210  → +919876543210
+919876543210  → +919876543210  (passed through)
1234567890     → None           (rejected)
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
{username}{dob_ddmmyyyy}{school_id_str[:8]}

e.g. teacher "priya.sharma", join date 01-Jun-2020, school_id = 3:
     → "priya.sharma010620203"

Student "arjun.mehta", DOB 15-Mar-2014, school_id = 3:
     → "arjun.mehta150320143"

No DOB → fallback "01012000":
     → "john.doe010120003"
```

### Dummy emails
```
{username}.{school_id}@acadion.internal

"Mrs. Priya Sharma" + school_id 3
  → "priya.sharma.3@acadion.internal"
```

### Grade levels
```
Nursery / NUR / Pre-Nursery  → -2
LKG / Junior KG / Lower KG  → -1
UKG / Senior KG / Upper KG  →  0
I / 1 / Class 1              →  1
VI / 6 / Class 6             →  6
XII / 12 / Class 12           → 12
```

### Class-section parsing
```
"6A"          → ("6", "A")
"Class 6 A"   → ("6", "A")
"VIII"        → ("VIII", "A")    ← default section A
"Class X B"   → ("X", "B")
```

---

## Idempotency & Safety Guarantees

Every database operation in the pipeline is safe to run multiple times:

| Operation | Strategy |
|-----------|----------|
| School | SELECT by name → UPDATE if found, INSERT with `RETURNING school_id` if not |
| Academic year | SELECT by (school_id, name) → reuse or INSERT |
| Subjects | SELECT by (school_id, name) → UPDATE or INSERT |
| Teachers | Auth: 422 → fetch existing. SQL: SELECT by (user_id, school_id) → UPDATE or INSERT |
| Classes | SELECT by (school_id, ay_id, name, section) → UPDATE or INSERT |
| Class-subjects | `ON CONFLICT (class_id, subject_id) DO UPDATE` |
| Students | Auth: 422 → fetch existing. SQL: SELECT by (admission_number, school_id) → UPDATE or INSERT |
| class_history | `ON CONFLICT DO NOTHING` |
| student_parents | `ON CONFLICT DO NOTHING` |
| user_roles | `ON CONFLICT (user_id, role_id, school_id) DO NOTHING` |
| exam_classes | `ON CONFLICT DO NOTHING` |
| fee_class_amounts | `ON CONFLICT (fee_component_id, class_id, fee_term_id) DO UPDATE` |
| student_discounts | `ON CONFLICT DO NOTHING` |
| school_events | `ON CONFLICT DO NOTHING` |

**File-hash duplicate detection:**
SHA-256 of the academic file is stored in `school_settings` under `"last_ingestion_hash"`. On the next run, if the hash matches, the pipeline exits immediately. Override with `--force`.

---

## Setup & Installation

### Prerequisites
- Python 3.11+
- Access to the AcadionAI Supabase project (service role key)

### Step 1 — Virtual environment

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

Installs:
```
sqlalchemy[asyncio]>=2.0.27  — async ORM / query layer
asyncpg>=0.29.0              — async PostgreSQL driver
httpx>=0.27.0                — async HTTP client (Supabase Auth API)
openpyxl>=3.1.2              — read .xlsx files
pydantic>=2.6.0              — data validation models
python-dotenv>=1.0.1         — .env file loading
```

### Step 3 — Configure credentials

Create `.env` in `school_ingestion/`:

```bash
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
DATABASE_URL=postgresql+asyncpg://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
ADMIN_UUID=00000000-0000-0000-0000-000000000000
```

> **Where to find these:**
> - `SUPABASE_URL` → Settings → API → Project URL
> - `SUPABASE_SERVICE_ROLE_KEY` → Settings → API → `service_role` secret key
> - `DATABASE_URL` → Settings → Database → Connection string → Transaction pooler URI (port 6543)
> - `ADMIN_UUID` → Authentication → Users → your admin user's UUID

### Step 4 — Apply schema migrations (if needed)

Before first run, apply any pending SQL in `migrations/` via the Supabase SQL Editor:

```
migrations/20260306120000_fix_grade_level_constraint.sql
```

This widens the `classes.grade_level` constraint to allow pre-primary grades `>= -2`.

---

## Commands Reference

### Full ingestion (academic + financial)
```bash
python run.py --academic data/academic.xlsx --financial data/financial.xlsx
```

### Academic only
```bash
python run.py --academic data/academic.xlsx
```

### Financial only (school + AY must already exist)
```bash
python run.py --financial data/financial.xlsx
```

### Force re-run (skip hash check)
```bash
python run.py --academic data/academic.xlsx --force
```

### Custom .env location
```bash
python run.py --academic data/academic.xlsx --env /path/to/production.env
```

### Verbose debug logging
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

The parser does **case-insensitive sheet name matching** and **normalised header matching** (strips punctuation, lowercases, collapses spaces).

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
| Mrs. Priya Sharma | 9876543210 | B.Ed | Mathematics | Maths, Science | 2020-06-01 | Teaching | Science |
| Mr. Ravi Kumar | 9123456789 | M.Com | Accounts | | 2019-07-15 | Non-Teaching | Accounts |

> `Staff Type` = `"Teaching"` or `"Non-Teaching"`. Non-Teaching staff get auth+profile+user_role but **no** teachers row.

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

### Financial Template

#### Sheet: `Fee Components`
| Fee Component Name | Category | Recurrence Type | Default Amount | Refundable | Description |
|---|---|---|---|---|---|
| Tuition Fee | Academic | Annual | 48000 | No | Core tuition |
| Lab Fee | Academic | Annual | 5000 | No | Science lab |

> `Recurrence Type`: `"Annual"` → divided by 4 for quarterly billing.

#### Sheet: `Student Discounts`
| Student Name | Admission Number | Discount Type | Amount | Applicable Components |
|---|---|---|---|---|
| Arjun Mehta | 2025001 | flat | 5000 | ALL |
| Meera Patel | | percentage | 10 | Tuition Fee |

---

## Output — Reading the Report

The pipeline prints a JSON report to stdout:

```json
{
  "school_id": 3,
  "status": "completed",
  "duration_seconds": 42.7,
  "completed_at": "2026-03-06T14:23:11.456789+00:00",
  "phases": {
    "verify_seeds": {},
    "school_and_ay": {},
    "subjects": {},
    "teachers": {
      "warnings": ["Skipping teacher 'Unknown': auth creation failed"]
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

> `school_id` in the report is an **integer** (e.g. `3`), not a UUID.

| Field | Meaning |
|-------|---------|
| `status` | `"completed"` = all OK; `"completed_with_errors"` = at least one error |
| `duration_seconds` | Wall-clock time |
| `phases[name].warnings` | Non-fatal issues (data was skipped) |
| `warnings` | Global warnings (e.g. duplicate file detected) |
| `errors` | Fatal errors that caused rollback |

---

## Troubleshooting

| Error / Symptom | Cause | Fix |
|---|---|---|
| `Missing required env var: SUPABASE_URL` | `.env` not found or incomplete | Create `.env` with all 4 vars |
| `Auth creation failed` for all users | Using `anon` key instead of `service_role` | Use `service_role` secret from Supabase Settings → API |
| `Connection refused` / `asyncpg` errors | Wrong `DATABASE_URL` | Use Transaction pooler URL (port 6543) |
| `Duplicate file detected — skipping` | Same file ingested before | Use `--force` |
| `column "id" does not exist` on `schools` | Old pipeline bug using `id` instead of `school_id` | **Fixed** in current version — `schools` PK is `school_id` (integer) |
| `column "id" does not exist` on `profiles` | Old pipeline bug using `id` instead of `user_id` | **Fixed** in current version — `profiles` PK is `user_id` (UUID) |
| `violates check constraint "classes_grade_level_check"` | Pre-primary grade blocked by old constraint | Run `migrations/20260306120000_fix_grade_level_constraint.sql` |
| `Class not found for student 'X'` | Class name mismatch between sheets | Ensure consistent naming in Classes and Students sheets |
| `Subject not found: EVS` | Not in Subjects sheet or alias table | Add to Subjects sheet or `fuzzy_matcher.py` SUBJECT_ALIASES |
| `ValueError: Unknown grade level` | Non-standard class label | Add mapping to `grade_map.py` GRADE_LEVEL_MAP |
| Phone shows `None` | Number not in Indian format | Provide 10-digit number starting with 6-9 |
| `IntegrityError` on `discount_type` | Invalid type string | Pipeline auto-normalises; check source data |

---

## Known Issues & Changelog

### 2026-03-06 — Schema Alignment Fix

**Problem:** The pipeline originally assumed all tables use a UUID column named `id` as their primary key. Two production tables diverge:

| Table | Pipeline assumed | Actual PK | Actual type |
|-------|-----------------|-----------|-------------|
| `public.schools` | `id` (UUID) | `school_id` | INTEGER (serial auto-increment) |
| `public.profiles` | `id` (UUID) | `user_id` | UUID (FK to auth.users.id) |

**Fixes applied to `pipeline.py`:**

| Change | Before | After |
|--------|--------|-------|
| `self._school_id` type | `str` | `int` |
| School SELECT | `SELECT id FROM public.schools` | `SELECT school_id FROM public.schools` |
| School UPDATE WHERE | `WHERE id = :id` | `WHERE school_id = :sid` |
| School INSERT | Explicit `id` column with `_uuid()` | No `id`; uses `RETURNING school_id` |
| `build_dummy_email()` calls (x3) | `self._school_id or "default"` | `str(self._school_id) if self._school_id else "default"` |
| `school_short` computation (x3) | `(self._school_id or "")[:8]` | `str(self._school_id or "")[:8]` |
| Profile UPDATEs (x3) | `WHERE id = :uid` | `WHERE user_id = :uid` |
| Discount JOIN | `p.id = s.user_id` | `p.user_id = s.user_id` |

### 2026-03-06 — Grade Level Constraint Migration

**Problem:** `classes.grade_level` CHECK constraint only allowed `>= 1`, blocking pre-primary grades.

**Fix:** `migrations/20260306120000_fix_grade_level_constraint.sql` widens to `>= -2`:

| Value | Grade |
|-------|-------|
| -2 | Nursery / Playgroup |
| -1 | LKG (Lower KG) |
| 0 | UKG (Upper KG) |
| 1-12 | Classes 1-12 |
