# AcadionAI — Academic Engine: Complete Implementation Roadmap

**Document Purpose:** All-comprehensive technical and domain reference for implementing the Academic Engine of AcadionAI ERP. Written for a solo backend developer. Every design decision is grounded in real Karnataka/CBSE school practice, not assumption.

**Current Date of Writing:** April 2026  
**Database:** PostgreSQL (Supabase)  
**Stack:** FastAPI, SQLAlchemy 2.0 (async), Pydantic v2  
**Target:** Production-grade, 100,000+ user multi-tenant SaaS ERP

---

## Table of Contents

1. How Schools Really Work — The Domain Foundation
2. What the ERP Must Facilitate
3. Current State of the Academic Module
4. The Complete Ideal System: Architecture and Flow
5. Addressing Every Design Concern
6. Phase-by-Phase Implementation Roadmap
   - Phase 0: Database Migrations
   - Phase 1: SQLAlchemy Models
   - Phase 2: Pydantic Schemas
   - Phase 3: Repositories
   - Phase 4: Services
   - Phase 5: API Endpoints
7. The Assessment Presets System
8. The Report Card Engine
9. Teacher Marks Entry Authorization
10. Final Integrated Flow

---

## Part 1: How Schools Really Work — The Domain Foundation

### The Two Worlds Inside a School

Every CBSE-affiliated school in Karnataka operates two parallel tracks of evaluation that must both appear on a student's report card:

**Track 1 — Scholastic (Academic)**
This is the marks and grades track. Every subject a child studies has a defined assessment structure. The final score a child gets in, say, Science is not just one exam. It is a combination of multiple assessments taken at different points in the year, each carrying a defined percentage of the final score.

**Track 2 — Co-Scholastic (Non-Academic)**
This is the graded observation track. Art Education, Work Education, Health and Physical Education, and Discipline are assessed using A/B/C grades. These never contribute numerically to the academic total. They appear separately on the report card as a reflection of the child's holistic development.

### The Real Exam Calendar (CBSE CCE Format)

The most widely followed format in Bangalore private CBSE schools, backed by official CBSE circular (CCE framework):

```
Academic Year (June → March)

TERM 1 (June → September)
  ├── FA1 — Formative Assessment 1        (10% of annual total)
  ├── FA2 — Formative Assessment 2        (10% of annual total)
  └── SA1 — Half Yearly / Summative 1     (30% of annual total)

TERM 2 (October → March)
  ├── FA3 — Formative Assessment 3        (10% of annual total)
  ├── FA4 — Formative Assessment 4        (10% of annual total)
  └── SA2 — Annual / Summative 2          (30% of annual total)

TOTAL = 10 + 10 + 30 + 10 + 10 + 30 = 100%
```

**Research basis:** This is confirmed by Bhagat Public School's published CCE structure, CBSE Academic circular, and is the standard CCE (Continuous and Comprehensive Evaluation) framework that was mandated for CBSE schools. While CBSE officially moved away from mandatory CCE for Class 10 boards in 2017, the vast majority of private schools in Bangalore and Karnataka continue using this FA/SA internal structure for Classes 1–9 because it is pedagogically sound and parents are familiar with it.

### What Each Assessment Contains

**Formative Assessment (FA1, FA2, FA3, FA4)**
A formative assessment is not a single written test. It is a bundle of activities assessed by the teacher:
- Written Class Test (small, conducted in class)
- Oral/Viva questions
- Assignments or projects
- Activities (debate, quiz, model making, etc.)
- Notebooks/Portfolio

The teacher assesses these across a few weeks, combines them, and arrives at a score out of 10 (since FA is 10% of 100%).

**Summative Assessment (SA1/Half Yearly, SA2/Annual)**
This is a formal written examination:
- 3-hour written paper
- 80 marks typically for Classes 6–10
- 20 marks internal (sometimes bundled into the Periodic Assessment components)
- For Classes 6–8: Term-wise syllabus; Class 6 tests only Term 2 syllabus in Annual, Class 7 tests 20% Term 1 + 80% Term 2, Class 8 tests 30% Term 1 + 70% Term 2

### Subject Component Breakdown (Classes 6–12)

This is where most ERPs fail. A subject is NOT just a single number. Here is what actually exists per subject:

**For Classes 6–8 (per CBSE International School's published structure):**
```
Subject Total = 100 marks
  ├── Internal Assessment (20 marks)
  │     ├── Pen Paper Test: 5 marks
  │     ├── Portfolio Submission: 5 marks
  │     ├── Subject Enrichment Activity: 5 marks
  │     └── Multiple Assessment: 5 marks
  └── Half Yearly / Annual Written Exam: 80 marks
```

**For Classes 9–10 (CBSE standard):**
```
Subject Total = 100 marks
  ├── Internal Assessment (20 marks)
  │     ├── Periodic Test (best 2 of 3): 5 marks
  │     ├── Multiple Assessment: 5 marks
  │     ├── Portfolio: 5 marks
  │     └── Subject Enrichment Activity: 5 marks
  └── Board Theory Exam: 80 marks
```

**For Class 11–12 Science stream (CBSE):**
```
Physics / Chemistry / Biology = 100 marks
  ├── Theory Exam: 70 marks
  └── Practical (with external examiner for Class 12): 30 marks

Mathematics / Computer Science = 100 marks
  ├── Theory Exam: 80 marks
  └── Internal Assessment: 20 marks
```

**For Languages (all classes):**
```
Language Subject = 100 marks
  ├── Written Exam: 80 marks
  └── Oral / Listening / Speaking Assessment: 20 marks
```

### Grade Scales in Use

Schools in Karnataka use different grade scales depending on the grade level:

| Class Group | Scale | What Appears on Report Card |
|---|---|---|
| Nursery–UKG | Skill ratings (Achieved / In Progress / Not Yet) or E/G/S/NI | No marks, no percentages |
| Class 1–2 | 5-point (A/B/C/D/E) or E/VG/G/S/NI | Grades only, marks hidden from parents |
| Class 3–5 | 5-point (A+/A/B/C/D) | Both marks and grades shown |
| Class 6–8 | 8-point (A1/A2/B1/B2/C1/C2/D/E per CBSE 2024) | Both marks and grades |
| Class 9–10 | 9-point CBSE scale (A1/A2/B1/B2/C1/C2/D/E1/E2) | Grades and grade points; marks hidden from parent copy |
| Class 11–12 | Marks + percentage + grades | All shown |

### The Report Card Cycle

Here is a key real-world fact: **a report card is generated after EVERY significant exam, not just at year-end.**

- After FA1: FA1 Report (shows only FA1 marks per subject)
- After FA2: FA2 Report (shows FA1 + FA2 + running IA total)
- After SA1: Half Yearly Report (shows IA total + SA1 marks + Term 1 aggregate)
- After FA3: FA3 Report
- After FA4: FA4 Report
- After SA2: Annual Report (shows full year: all FAs + SA1 + SA2 + final aggregate + grade)

Each report has a different template and different columns. The Annual Report is the most complex because it must show the entire year's journey.

### How Pre-Primary Works (Nursery, LKG, UKG)

Completely different world. NEP 2020 and CBSE mandate NO formal examinations, NO marks, NO rank for Nursery through Class 2.

What exists instead:
- **Skill domains**: Physical Development, Cognitive Development, Language and Literacy, Socio-Emotional and Ethical Development, Aesthetic and Cultural Development
- **Skill entries per domain**: "Can hold pencil correctly", "Recognizes numbers 1–10", "Shares toys with peers"
- **Rating per skill**: Achieved / In Progress / Not Yet (or Excellent / Good / Satisfactory)
- **Teacher observation remarks**: Free-text per term
- **Parent observation**: Optional supplement

The report card is a printed checklist with remarks. No numbers appear anywhere.

---

## Part 2: What the ERP Must Facilitate

### Ability 1: Assessment Plan Configuration
An admin should be able to choose or define the exam calendar for the school year. The ERP must know: which exams exist, in what order, in which term, with what percentage weightage toward the annual total.

### Ability 2: Subject Component Definition
For each subject, the admin must be able to say: "Science for Grade 9 consists of Theory (80 marks) + Internal Assessment (20 marks)." This is different for different subjects and grade levels.

### Ability 3: Class Group Mode Assignment
The system must know that Nursery students get skill rubrics, Grade 1–2 students get grades only, Grade 3–8 get marks and grades, and Grade 9–10 get grade points. This must be configurable because some schools define primary as 1–5 and middle as 6–8, while others define primary as 1–6 and middle as 7–8.

### Ability 4: Exam Creation with Auto-Population
When an admin announces "FA1 exam for Grades 3–8," the system must automatically look up which subjects each class teaches and create the expected mark-entry slots. Teachers should see a pre-populated list, not a blank form.

### Ability 5: Role-Based Marks Entry
A teacher assigned to teach Math for Grade 6A should only be able to enter marks for Math in Grade 6A. Not for Science. Not for Grade 7A. The existing `class_subjects` mapping (which already stores which teacher teaches which subject for which class) must be the authorization gate.

### Ability 6: Report Card Data API
The backend must be able to return, for a given student and a given exam, a complete structured data object containing: all marks (with component breakdown), grades, attendance, co-scholastic grades, remarks, and aggregated scores. The frontend injects this into the HTML template the school has provided.

### Ability 7: Weighted Annual Score Computation
The system must be able to compute a student's final annual score in a subject by applying the weightages: FA1 marks × 10% + FA2 marks × 10% + SA1 marks × 30% + FA3 marks × 10% + FA4 marks × 10% + SA2 marks × 30%.

### Ability 8: Pre-Primary Skill Assessment
The system must handle Nursery/LKG/UKG students completely separately using skill checklists and teacher observations, with no marks or grades involved.

---

## Part 3: Current State of the Academic Module

### What Is Fully Built and Working

The following are built, tested, and can be kept as-is:

- **Multi-tenant isolation**: `school_id` on every table, JWT extraction — solid
- **Academic year + class structure**: `academic_years`, `classes`, `class_subjects` — good foundation
- **Stream management**: For Grades 11–12 — complete
- **Subject master data**: `subjects` table with `language_level` — good
- **Basic ExamType + Exam + ExamClassMapping**: Exists. Partially usable
- **Mark model**: `(student_id, exam_id, subject_id) → marks_obtained` — works for simple cases
- **GradingScale + GradeDefinition + auto_assign_grade()**: Well built and working
- **CoScholasticArea + CoScholasticGrade**: Complete and correct
- **ReportCardTemplate + StudentReportCard**: Exists as a shell — no engine behind it
- **Teaching Plans, Syllabus Coverage, Curriculum Structure**: Complete for teacher workflow
- **ObjectiveExam (MCQ)**: Complete
- **BaselineAssessment**: Complete

### What Is Missing or Broken

| Gap | Impact |
|---|---|
| `ExamType` has no term, sequence, or category | Cannot order FA1 → FA2 → SA1; cannot identify "summative" vs "formative" |
| No `subject_exam_components` table | Cannot store Theory + Practical breakdown per subject |
| `Mark` has no component reference | Cannot distinguish Theory marks from Practical marks |
| No `exam_subject_scope` table | Teachers have no pre-populated subject list when entering marks |
| No `class_assessment_config` table | All grades treated identically; Nursery cannot have rubric-only mode |
| No `foundational_skill_entries` table | Pre-primary assessment impossible |
| No GradingScale binding to class group | Cannot assign different scales to different grade groups |
| `ReportCardTemplate.layout_config` is empty | No rules for what to show; no renderer service exists |
| Weightage on `ExamType` stored but never used computationally | Final annual score cannot be calculated |
| No marks entry authorization for teachers | Any teacher could theoretically enter marks for any subject |
| Presets exist only as Python dicts in hypothetical code | Not persisted; not accessible via API |
| `assessment_category`, `assessment_mode` are VARCHAR | Unconstrained string fields; no enum protection |

### The Grade Level Issue

The current migration (`20260306120000_fix_grade_level_constraint.sql`) already fixes this. The `classes.grade_level` CHECK constraint now allows values from −2 to 12:
- `−2` = Nursery / Playgroup
- `−1` = LKG (Lower Kindergarten)
- `0` = UKG (Upper Kindergarten)
- `1` to `12` = Class 1 through Class 12

All new tables using grade ranges must follow this same convention. Grade group configs like "primary" should be expressed as `grade_level_min = 1, grade_level_max = 5`, and pre-primary as `grade_level_min = -2, grade_level_max = 0`.

---

## Part 4: The Complete Ideal System — Architecture and Flow

Think of the academic engine as three distinct engines that work together:

### Engine 1: Assessment Plan Engine
Answers the question: "What exams does this school run, in what order, with what weightage, for which class groups?"

This is configured once at the start of the year by the admin (or by the onboarding team). After configuration, every subsequent action in the system — exam creation, marks entry, report card generation — draws from this configuration.

### Engine 2: Marks Engine
Answers the question: "For a given student, in a given exam, for a given subject, what is the breakdown of marks across components, and what is the resulting grade?"

This is the daily operational layer. Teachers use this. Marks are stored at the component level (Theory, Practical, Internal) and the system automatically computes totals and grades.

### Engine 3: Report Card Engine
Answers the question: "For a given student and a given exam, what structured data object should be returned to the frontend so it can render the report card?"

This is a read-only aggregation service. It fetches data from Engines 1 and 2, applies the weightage rules, and returns a clean, complete data object. The frontend template does the visual rendering.

### How the Three Engines Connect: The Complete Admin Flow

Here is the exact sequence of operations from year-start to report card generation:

**Step A — Apply Assessment Plan Preset (once per year)**
Admin picks "CBSE Two-Term" or "CBSE CCE" from available presets. The system creates `ExamType` rows for the school with the correct weightages, term numbers, sequences, and categories.

**Step B — Configure Class Group Modes (once per year)**
Admin (or onboarding team) specifies:
- Grade −2 to 0 (Nursery–UKG): Rubric Only mode
- Grade 1–2: Grades Only mode  
- Grade 3–8: Marks and Grades mode
- Grade 9–10: Grade Points mode
These are stored in `class_assessment_config` with the appropriate grading scale linked.

**Step C — Define Subject Components (once per year, per subject per grade group)**
For Science in Grades 6–8, admin picks "Theory 80 + Internal 20" preset.
For Science in Grades 9–10, admin picks "Theory 80 + Internal 20" or "Theory 70 + Practical 30".
For Math in all grades, admin picks "Theory 80 + Internal 20."
For Kannada, "Written 80 + Oral 20."
These are stored in `subject_exam_components`.

**Step D — Create an Exam**
Admin clicks "Create FA1" → selects exam type "FA1" from the school's configured types → selects grade range 3–8 (or individual classes) → sets dates.
System automatically:
- Creates one `Exam` row
- Creates `ExamClassMapping` rows for each selected class
- For each class, fetches its `class_subjects` and creates `exam_subject_scope` rows (one per subject per class)
Result: Every teacher can see their pre-populated marks entry sheet.

**Step E — Teacher Enters Marks**
Teacher logs in → sees "FA1 — Grade 6A — Math" → sees all students in Grade 6A listed.
If Math has components (Internal 20 + Theory 80), teacher sees two input columns per student.
If Math is simple (100 marks total), teacher sees one input column.
System validates: teacher can only enter marks for subjects they are assigned to in that class (checked against `class_subjects.primary_teacher_id`).
On save: `Mark` rows are created with `component_id` set.

**Step F — Generate Report Card Data**
Admin or parent triggers "Generate Report Card for Rahul, FA1."
System calls `ReportCardRendererService.generate(student_id, exam_id)`:
1. Looks up the student's grade level
2. Fetches `class_assessment_config` for that grade
3. Fetches the appropriate `ReportCardTemplate`
4. Fetches all `Mark` rows for student + exam, grouped by subject + component
5. Fetches `CoScholasticGrade` rows for student + exam
6. Fetches attendance data
7. For Annual Report only: applies weightage computation across all exam types
8. Returns structured JSON object to frontend
Frontend injects this into the HTML template.

---

## Part 5: Addressing Every Design Concern

### On Using Enums Instead of VARCHAR

**Decision: YES, use PostgreSQL native enums for all fixed-domain values.**

The following must be enums, not VARCHAR:

`assessment_category_type` — Values:
- `formative` (FA1, FA2, FA3, FA4, class tests)
- `summative` (SA1, SA2, Half Yearly, Annual)
- `unit_test` (Periodic Test, Unit Test — shorter, chapter-based)
- `practical` (Lab exam, Viva — separate evaluation event)
- `other` (for anything school-specific that doesn't fit)

`assessment_mode_type` — Values:
- `rubric_only` (Nursery–UKG: no marks, skill checklists)
- `grades_only` (Class 1–2: grades shown, marks hidden from parents)
- `marks_and_grades` (Class 3–8: both marks and grades on card)
- `grade_points` (Class 9–10 CBSE: grade + grade point shown, marks internal only)
- `marks_only` (some state board schools that show only numbers)

`skill_rating_type` — Values:
- `achieved`
- `in_progress`
- `not_yet`
- `excellent` (alternate scale some schools use)
- `good`
- `satisfactory`
- `needs_improvement`

Using PostgreSQL enums means the database itself will reject any invalid value. No need for application-level CHECK constraints for these. The enum also self-documents the allowed domain.

**How to create a PostgreSQL enum:**
```sql
CREATE TYPE assessment_category_type AS ENUM (
  'formative', 'summative', 'unit_test', 'practical', 'other'
);
```
Then use it as a column type: `assessment_category assessment_category_type NOT NULL DEFAULT 'formative'`

In SQLAlchemy, map it with `SAEnum(AssessmentCategoryType, name='assessment_category_type')`.

### On Component Names Being Flexible

Component names like "Theory", "Practical", "Internal Assessment", "Oral" should be stored as free text (VARCHAR), not an enum. Schools invent their own names ("Lab Work", "Speaking Test", "Portfolio"). The structure (max_marks, whether external examiner, etc.) is what matters, not the name.

### On Grade Levels Starting from −2

All new tables that reference grade ranges must use `smallint` with the convention:
- `−2` = Nursery/Playgroup
- `−1` = LKG
- `0` = UKG
- `1–12` = Class 1–12

The existing `classes.grade_level` constraint already enforces `>= -2 AND <= 12`.

### On Where Presets Are Stored

**Decision: Presets are stored as constants in the application code (Python module), not in the database.**

Here is why: Presets are seed data for configuration, not operational data. They don't need to be queried or joined. They are read once during onboarding to populate school-specific `ExamType` rows. After that, the school's configuration lives in the database. The presets in code are just templates from which the school's configuration is derived.

**Location:** A new file `app/modules/academic/presets.py` (or within `services.py`) containing the preset definitions as Python dictionaries.

**How they are exposed to the frontend:** A `GET /academic/assessment-plan-presets` endpoint that returns the list of available presets with their names and descriptions. The frontend displays these as options during onboarding. When admin picks one, a `POST /academic/assessment-plan/apply-preset` endpoint is called with the chosen preset code, and the service creates the `ExamType` rows for the school.

The presets never touch the database as preset records. They produce database records (ExamTypes, class configs) when applied. This keeps the database clean and the presets easy to update in code without migrations.

### On Report Card Templates Being Backend-Set

**Decision: Templates are configured by the backend team during onboarding, not self-served by the school.**

This is correct because:
1. The JSON config inside `ReportCardTemplate.layout_config` requires careful construction
2. Schools do not understand JSON config — they understand Word documents they've used for 10 years
3. The backend team creates the template once per year at onboarding
4. Schools get a stable, working report card for the year

What the backend team does for each school during onboarding:
1. Collect the school's existing report card format (physical copy or PDF)
2. Create `ReportCardTemplate` rows for each exam type (FA1 template, SA1 template, Annual template)
3. Populate the `layout_config` JSONB according to the defined schema
4. Link each template to the school and the appropriate grade group

What the frontend does: Receives the structured data object from the renderer API, and injects values into an HTML template that matches the school's report card design.

### On Teacher Marks Entry Authorization

The mapping `class_subjects.primary_teacher_id` already exists. It says: "Teacher T teaches Subject S in Class C."

The authorization check:
1. Teacher logs in → JWT carries `teacher_id` and `school_id`
2. Teacher calls `POST /academic/marks` with `exam_id`, `subject_id`, `class_id`, `student_id`
3. Service first verifies: does a `class_subjects` row exist where `class_id = X AND subject_id = Y AND primary_teacher_id = teacher.teacher_id`?
4. If YES → allow mark entry
5. If NO → 403 Forbidden

This is a single DB query added to the marks entry service. It uses infrastructure that already exists. No new tables needed.

### On Weightage Computation Differing by School and Grade

**The real-world basis:**
- CBSE CCE (Classes 1–10): FA1+FA2+FA3+FA4 = 40%, SA1+SA2 = 60%
- CBSE Two-Term (currently popular): Periodic Tests = 20%, Written Exams = 80%
- CBSE Class 9–10 (current format): Internal Assessment = 20%, Board Exam = 80%
- Classes 1–5 (many Karnataka schools): SA1 and SA2 are entirely independent — SA1 is a standalone mid-year result with no carryover to SA2. The annual result is SA2 only.
- Classes 6–10: SA2 includes cumulative evaluation — SA1 performance may contribute to the annual aggregate

This means the weightage system must accommodate two scenarios:
1. **Cumulative**: All exams in the year contribute to a weighted annual total
2. **Independent**: Each exam stands alone; no cross-exam aggregation

The `ExamType.weightage` field handles scenario 1. For scenario 2, weightage is simply not set (or set to 100%), and the report card for that exam shows only that exam's results with no aggregation.

---

## Part 6: Phase-by-Phase Implementation Roadmap

---

### PHASE 0: Database Migrations

**Goal:** Add all new tables and enum types to the PostgreSQL database. All migrations are idempotent (safe to re-run). Each migration is a separate `.sql` file stored in the `migrations/` folder and run on the Supabase SQL Editor.

---

#### Migration 0.1 — Create PostgreSQL Enum Types

**File:** `20260412_000_create_academic_enums.sql`

**What it does:** Creates the four PostgreSQL enum types needed by the new tables.

```sql
BEGIN;

-- Assessment category: classifies what kind of exam an ExamType represents
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'assessment_category_type') THEN
    CREATE TYPE assessment_category_type AS ENUM (
      'formative',   -- FA1, FA2, FA3, FA4, class tests
      'summative',   -- SA1, SA2, Half Yearly, Annual
      'unit_test',   -- Periodic Test, Unit Test (shorter, chapter-based)
      'practical',   -- Lab exam, Viva — a separate evaluation event
      'other'        -- School-specific types that don't fit the above
    );
  END IF;
END $$;

-- Assessment mode: how a class group is evaluated and what appears on their report card
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'assessment_mode_type') THEN
    CREATE TYPE assessment_mode_type AS ENUM (
      'rubric_only',       -- Nursery–UKG: skill checklists, no marks, no grades
      'grades_only',       -- Class 1–2: letter grades shown, raw marks hidden from parents
      'marks_and_grades',  -- Class 3–8: both marks and grade letter shown
      'grade_points',      -- Class 9–10 CBSE: grade + grade point shown, marks internal
      'marks_only'         -- Some state-board schools that show only numbers
    );
  END IF;
END $$;

-- Skill rating: for foundational (pre-primary) assessment entries
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'skill_rating_type') THEN
    CREATE TYPE skill_rating_type AS ENUM (
      'achieved',
      'in_progress',
      'not_yet',
      'excellent',
      'good',
      'satisfactory',
      'needs_improvement'
    );
  END IF;
END $$;

-- Report card scope: what a report card covers
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'report_card_scope_type') THEN
    CREATE TYPE report_card_scope_type AS ENUM (
      'single_exam',   -- Report for one exam only (FA1 card, FA2 card, etc.)
      'term',          -- Report for one full term (Term 1 card: FA1+FA2+SA1 combined)
      'annual'         -- Full year report (all exams aggregated)
    );
  END IF;
END $$;

COMMIT;
```

---

#### Migration 0.2 — Enhance exam_types Table

**File:** `20260412_001_enhance_exam_types.sql`

**What it does:** Adds three new columns to the existing `exam_types` table: term grouping, sequence ordering, and a typed assessment category. All nullable so existing rows are not broken.

```sql
BEGIN;

ALTER TABLE exam_types
  ADD COLUMN IF NOT EXISTS term_number      smallint DEFAULT NULL
    CHECK (term_number IS NULL OR term_number IN (1, 2)),
  ADD COLUMN IF NOT EXISTS sequence_order   smallint DEFAULT NULL
    CHECK (sequence_order IS NULL OR sequence_order BETWEEN 1 AND 20),
  ADD COLUMN IF NOT EXISTS assessment_category assessment_category_type NOT NULL DEFAULT 'formative';

COMMENT ON COLUMN exam_types.term_number IS
  'Which academic term this exam type belongs to. 1 = first half of year, 2 = second half. NULL = not term-specific.';

COMMENT ON COLUMN exam_types.sequence_order IS
  'Order in which this exam type occurs within the academic year. 1 = first. Used to sequence FA1 < FA2 < SA1 < FA3 < FA4 < SA2.';

COMMENT ON COLUMN exam_types.assessment_category IS
  'Classifies the type of assessment. Enum: formative | summative | unit_test | practical | other.';

-- Verify
DO $$
BEGIN
  RAISE NOTICE 'Migration 0.2 complete: exam_types enhanced.';
END $$;

COMMIT;
```

---

#### Migration 0.3 — Create class_assessment_config Table

**File:** `20260412_002_create_class_assessment_config.sql`

**What it does:** Defines how each grade group within a school is assessed and what appears on their report card.

**Real-world basis:** Different grade groups in the same school genuinely use different assessment modes. Nursery uses rubric-only. Class 1–2 uses grades-only. Class 3–8 uses marks-and-grades. Class 9–10 uses grade-points. This table makes that configurable without changing any code.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS class_assessment_config (
  id                    serial PRIMARY KEY,
  school_id             integer NOT NULL REFERENCES schools(school_id) ON DELETE CASCADE,
  academic_year_id      integer NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,

  -- Grade range (inclusive). Uses the -2 to 12 convention:
  -- -2=Nursery, -1=LKG, 0=UKG, 1=Class1 ... 12=Class12
  grade_level_min       smallint NOT NULL CHECK (grade_level_min >= -2 AND grade_level_min <= 12),
  grade_level_max       smallint NOT NULL CHECK (grade_level_max >= -2 AND grade_level_max <= 12),

  -- Human-readable name for this group (e.g., "Pre-Primary", "Primary", "Middle School")
  group_label           varchar(100) NOT NULL,

  -- How this group is evaluated
  assessment_mode       assessment_mode_type NOT NULL DEFAULT 'marks_and_grades',

  -- Which grading scale to use for this group (FK to existing grading_scales table)
  grading_scale_id      integer REFERENCES grading_scales(id),

  -- Display preferences for report cards
  show_marks_to_parent  boolean NOT NULL DEFAULT true,
  show_rank             boolean NOT NULL DEFAULT true,
  cgpa_enabled          boolean NOT NULL DEFAULT false,    -- Only relevant for Grade 9-10 CBSE

  -- Whether this class group uses independent per-exam results (no cross-exam aggregation)
  -- TRUE for Class 1-5 SA1/SA2 in many schools; FALSE for Class 6-10 annual aggregation
  independent_exams     boolean NOT NULL DEFAULT false,

  created_at            timestamptz DEFAULT now(),
  updated_at            timestamptz DEFAULT now(),

  CONSTRAINT chk_grade_range CHECK (grade_level_min <= grade_level_max),
  UNIQUE (school_id, academic_year_id, grade_level_min, grade_level_max)
);

CREATE INDEX IF NOT EXISTS idx_class_assessment_config_school_year
  ON class_assessment_config(school_id, academic_year_id);

COMMENT ON TABLE class_assessment_config IS
  'Defines assessment mode and display preferences for each grade group within a school.
   Grade ranges use the -2 (Nursery) to 12 (Class 12) convention.
   One row per grade group per academic year per school.';

COMMIT;
```

---

#### Migration 0.4 — Create subject_exam_components Table

**File:** `20260412_003_create_subject_exam_components.sql`

**What it does:** Defines the sub-components of a subject within a specific exam type. For example, "For Grade 9 Science in the Annual Exam, there is a Theory component worth 80 marks and an Internal Assessment component worth 20 marks."

**Real-world basis:** Every CBSE school from Grade 6 onwards breaks subject marks into Theory and Internal/Practical components. The specific breakdown varies by subject and grade. This table stores that configuration.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS subject_exam_components (
  id                    serial PRIMARY KEY,
  school_id             integer NOT NULL REFERENCES schools(school_id) ON DELETE CASCADE,

  -- The subject this component definition applies to
  subject_id            integer NOT NULL REFERENCES subjects(subject_id) ON DELETE CASCADE,

  -- Which exam type this component definition applies to.
  -- NULL means this component applies to ALL exam types for this subject.
  exam_type_id          bigint REFERENCES exam_types(exam_type_id) ON DELETE CASCADE,

  -- Which grade range this component definition applies to.
  -- Allows different structures for the same subject at different grade levels.
  grade_level_min       smallint NOT NULL DEFAULT 1 CHECK (grade_level_min >= -2 AND grade_level_min <= 12),
  grade_level_max       smallint NOT NULL DEFAULT 12 CHECK (grade_level_max >= -2 AND grade_level_max <= 12),

  -- The name of this component (free text — schools use varied names)
  -- Examples: 'Theory', 'Practical', 'Internal Assessment', 'Oral', 'Portfolio', 'Lab Work'
  component_name        varchar(100) NOT NULL,

  -- Maximum marks for this component
  max_marks             numeric(6,2) NOT NULL CHECK (max_marks > 0),

  -- Minimum marks required to pass this component independently
  -- NULL means no separate passing requirement for this component
  min_passing_marks     numeric(6,2) DEFAULT NULL,

  -- Whether an external CBSE examiner is involved (relevant for Class 12 practicals)
  is_external_examiner  boolean NOT NULL DEFAULT false,

  -- Display order within the subject row on a report card
  display_order         smallint NOT NULL DEFAULT 0,

  is_active             boolean NOT NULL DEFAULT true,
  created_at            timestamptz DEFAULT now(),

  CONSTRAINT chk_component_grade_range CHECK (grade_level_min <= grade_level_max),
  UNIQUE (school_id, subject_id, exam_type_id, grade_level_min, grade_level_max, component_name)
);

CREATE INDEX IF NOT EXISTS idx_sec_school_subject
  ON subject_exam_components(school_id, subject_id);

CREATE INDEX IF NOT EXISTS idx_sec_exam_type
  ON subject_exam_components(exam_type_id);

COMMENT ON TABLE subject_exam_components IS
  'Defines the sub-components (Theory, Practical, Internal, etc.) that make up a subject
   for a given exam type and grade range. When a teacher enters marks, they enter marks
   per component. The total is computed from the sum of components.';

COMMIT;
```

---

#### Migration 0.5 — Add component_id to marks Table

**File:** `20260412_004_add_component_id_to_marks.sql`

**What it does:** Adds a nullable `component_id` foreign key to the existing `marks` table. Existing rows are unaffected (NULL = no component breakdown, treating the mark as a simple total). New marks with component-based subjects will have this set.

```sql
BEGIN;

ALTER TABLE marks
  ADD COLUMN IF NOT EXISTS component_id integer
    REFERENCES subject_exam_components(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_marks_component_id
  ON marks(component_id) WHERE component_id IS NOT NULL;

COMMENT ON COLUMN marks.component_id IS
  'Links this mark to a specific component of the subject (e.g., Theory, Practical).
   NULL = simple total mark with no component breakdown (backward-compatible with existing data).
   When set, marks for the same student+exam+subject but different components represent
   the Theory mark and the Practical mark respectively.';

COMMIT;
```

---

#### Migration 0.6 — Create exam_subject_scope Table

**File:** `20260412_005_create_exam_subject_scope.sql`

**What it does:** Records which subjects are expected for marks entry in a given exam for a given class. Auto-populated when an exam is created. Teachers see this as their marks entry checklist.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS exam_subject_scope (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  exam_id         bigint NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
  class_id        integer NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
  subject_id      integer NOT NULL REFERENCES subjects(subject_id) ON DELETE CASCADE,

  -- Optional override of max_marks for this specific exam+class+subject combination
  -- NULL means use the value from subject_exam_components (or exam.total_marks as fallback)
  max_marks_override numeric(6,2) DEFAULT NULL,

  -- Whether this subject+class combination is included in this exam
  -- Allows admin to exclude a subject from an exam for a specific class if needed
  is_active       boolean NOT NULL DEFAULT true,

  created_at      timestamptz DEFAULT now(),

  UNIQUE(exam_id, class_id, subject_id)
);

CREATE INDEX IF NOT EXISTS idx_exam_subject_scope_exam_class
  ON exam_subject_scope(exam_id, class_id);

COMMENT ON TABLE exam_subject_scope IS
  'Records exactly which subjects need marks entry for each class in each exam.
   Auto-populated from class_subjects when an exam is created for a set of classes.
   Serves as the definitive list of "expected marks" — teachers see this as their entry checklist.';

COMMIT;
```

---

#### Migration 0.7 — Create foundational_skill_entries Table

**File:** `20260412_006_create_foundational_skill_entries.sql`

**What it does:** Stores skill-based assessment entries for pre-primary students (Nursery–UKG and optionally Class 1–2). Uses the `skill_rating_type` enum for ratings.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS foundational_skill_entries (
  id                serial PRIMARY KEY,
  school_id         integer NOT NULL REFERENCES schools(school_id) ON DELETE CASCADE,
  student_id        integer NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
  academic_year_id  integer NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,

  -- The exam/term period this assessment belongs to (e.g., "Term 1 Assessment")
  -- Linked to an exam_id to align with the school's exam calendar
  exam_id           bigint REFERENCES exams(id) ON DELETE SET NULL,

  -- Domain of development being assessed
  -- Examples: 'Physical Development', 'Cognitive Development', 'Language & Literacy',
  --           'Socio-Emotional & Ethical', 'Aesthetic & Cultural'
  skill_domain      varchar(150) NOT NULL,

  -- Specific skill being assessed within the domain
  -- Examples: 'Can hold pencil correctly', 'Recognizes numbers 1-10', 'Shares with peers'
  skill_name        varchar(255) NOT NULL,

  -- Rating for this skill entry
  rating            skill_rating_type NOT NULL,

  -- Optional teacher remarks specific to this skill
  teacher_remarks   text DEFAULT NULL,

  created_at        timestamptz DEFAULT now(),
  updated_at        timestamptz DEFAULT now(),

  UNIQUE(student_id, exam_id, skill_domain, skill_name)
);

CREATE INDEX IF NOT EXISTS idx_fse_student_exam
  ON foundational_skill_entries(student_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_fse_school_year
  ON foundational_skill_entries(school_id, academic_year_id);

COMMENT ON TABLE foundational_skill_entries IS
  'Skill-based assessment for pre-primary students (Nursery through UKG, and optionally Class 1-2).
   NEP 2020 and CBSE mandate no marks or grades for these grade levels.
   Each row represents one teacher rating of one specific skill for one student in one assessment period.';

COMMIT;
```

---

#### Migration 0.8 — Create assessment_plan_assignments Table

**File:** `20260412_007_create_assessment_plan_assignments.sql`

**What it does:** Records which preset was applied to a school and its current configuration. This is the single source of truth for "which assessment structure does this school use this year." Also stores the preset definitions that were used, so the school's configuration is self-contained even if presets change in code.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS assessment_plan_assignments (
  id                serial PRIMARY KEY,
  school_id         integer NOT NULL REFERENCES schools(school_id) ON DELETE CASCADE,
  academic_year_id  integer NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,

  -- The preset code that was applied (e.g., 'cbse_cce', 'cbse_two_term', 'custom')
  preset_code       varchar(100) NOT NULL,

  -- Human-readable name for the applied plan
  plan_name         varchar(255) NOT NULL,

  -- Whether weightage aggregation is enabled for annual score computation
  -- TRUE: all exam types contribute weighted marks to the annual total
  -- FALSE: each exam is standalone (SA1 and SA2 are independent)
  aggregation_enabled boolean NOT NULL DEFAULT true,

  -- The exact exam type configuration at the time of assignment
  -- Stored as JSONB so we have a snapshot even if exam_types rows change
  snapshot_config   jsonb NOT NULL DEFAULT '{}',

  applied_by        uuid REFERENCES profiles(user_id),
  applied_at        timestamptz DEFAULT now(),

  UNIQUE(school_id, academic_year_id)
);

COMMENT ON TABLE assessment_plan_assignments IS
  'Records which assessment plan (preset) a school uses for a given academic year.
   The snapshot_config stores the exam type configuration as it was when applied,
   providing an immutable record of what the school agreed to at the start of the year.';

COMMIT;
```

---

### Summary of All New Database Objects

| Object | Type | Purpose |
|---|---|---|
| `assessment_category_type` | ENUM | Classifies exam types as formative/summative/unit_test/practical/other |
| `assessment_mode_type` | ENUM | Classifies how a grade group is evaluated |
| `skill_rating_type` | ENUM | Rating options for foundational skill entries |
| `report_card_scope_type` | ENUM | Classifies what a report card covers |
| `exam_types.term_number` | smallint column | Which term the exam type belongs to |
| `exam_types.sequence_order` | smallint column | Order within the year |
| `exam_types.assessment_category` | enum column | What kind of assessment this is |
| `class_assessment_config` | TABLE | Grade group → assessment mode + grading scale mapping |
| `subject_exam_components` | TABLE | Subject → component breakdown (Theory, Practical, etc.) |
| `marks.component_id` | FK column | Links a mark to its subject component |
| `exam_subject_scope` | TABLE | Which subjects need marks for each class in each exam |
| `foundational_skill_entries` | TABLE | Skill-based assessment for pre-primary students |
| `assessment_plan_assignments` | TABLE | Which preset is applied to each school per year |

---

### PHASE 1: SQLAlchemy Models

**Goal:** Create Python ORM model classes for all new tables, and update existing models to include new columns.

**Key principles for this phase:**
- Every new model lives in the appropriate file under `app/modules/academic/models/`
- Use `Mapped[T]` type annotations (SQLAlchemy 2.0 style)
- New enum types in Python must use `enum.Enum` and be mapped with `SAEnum(..., name='...')` using the exact PostgreSQL enum type name
- New models must be imported and exported from `models/__init__.py`

#### Model: AssessmentCategoryType (Python Enum)

```python
import enum

class AssessmentCategoryType(str, enum.Enum):
    FORMATIVE = "formative"
    SUMMATIVE = "summative"
    UNIT_TEST = "unit_test"
    PRACTICAL = "practical"
    OTHER = "other"
```

Map in SQLAlchemy column as: `SAEnum(AssessmentCategoryType, name='assessment_category_type')`

#### Model: AssessmentModeType (Python Enum)

```python
class AssessmentModeType(str, enum.Enum):
    RUBRIC_ONLY = "rubric_only"
    GRADES_ONLY = "grades_only"
    MARKS_AND_GRADES = "marks_and_grades"
    GRADE_POINTS = "grade_points"
    MARKS_ONLY = "marks_only"
```

#### Model: SkillRatingType (Python Enum)

```python
class SkillRatingType(str, enum.Enum):
    ACHIEVED = "achieved"
    IN_PROGRESS = "in_progress"
    NOT_YET = "not_yet"
    EXCELLENT = "excellent"
    GOOD = "good"
    SATISFACTORY = "satisfactory"
    NEEDS_IMPROVEMENT = "needs_improvement"
```

#### Updates to ExamType Model

Add three new `Mapped` columns:
- `term_number: Mapped[int | None]`
- `sequence_order: Mapped[int | None]`
- `assessment_category: Mapped[AssessmentCategoryType]` with default `AssessmentCategoryType.FORMATIVE`

#### New Model: ClassAssessmentConfig

Fields: `id`, `school_id`, `academic_year_id`, `grade_level_min`, `grade_level_max`, `group_label`, `assessment_mode` (mapped to `AssessmentModeType` enum), `grading_scale_id`, `show_marks_to_parent`, `show_rank`, `cgpa_enabled`, `independent_exams`, `created_at`, `updated_at`

Relationships: `→ GradingScale`

#### New Model: SubjectExamComponent

Fields: `id`, `school_id`, `subject_id`, `exam_type_id`, `grade_level_min`, `grade_level_max`, `component_name`, `max_marks`, `min_passing_marks`, `is_external_examiner`, `display_order`, `is_active`, `created_at`

Relationships: `→ Subject`, `→ ExamType`

#### Update to Mark Model

Add: `component_id: Mapped[int | None]` with FK to `subject_exam_components.id`

Relationship: `→ SubjectExamComponent`

#### New Model: ExamSubjectScope

Fields: `id`, `exam_id`, `class_id`, `subject_id`, `max_marks_override`, `is_active`, `created_at`

Relationships: `→ Exam`, `→ Class`, `→ Subject`

#### New Model: FoundationalSkillEntry

Fields: `id`, `school_id`, `student_id`, `academic_year_id`, `exam_id`, `skill_domain`, `skill_name`, `rating` (mapped to `SkillRatingType` enum), `teacher_remarks`, `created_at`, `updated_at`

#### New Model: AssessmentPlanAssignment

Fields: `id`, `school_id`, `academic_year_id`, `preset_code`, `plan_name`, `aggregation_enabled`, `snapshot_config`, `applied_by`, `applied_at`

---

### PHASE 2: Pydantic Schemas

**Goal:** Create request/response schemas for all new models and update schemas for modified models.

**Key principles:**
- All schemas use Pydantic v2 with `model_config = ConfigDict(from_attributes=True)`
- Python enums (defined in Phase 1) are used directly as field types in schemas — Pydantic automatically validates enum values and gives clear error messages when an invalid string is passed
- No raw string fields for fields that should be enums
- Schemas follow the Create / Update / Response pattern

#### ExamType Schema Updates

`ExamTypeCreate` gains: `term_number: int | None`, `sequence_order: int | None`, `assessment_category: AssessmentCategoryType = AssessmentCategoryType.FORMATIVE`

`ExamTypeResponse` gains the same fields for output.

#### New Schemas to Create

- `ClassAssessmentConfigCreate` / `Update` / `Response`
- `SubjectExamComponentCreate` / `Update` / `Response`
- `SubjectExamComponentPresetApply` (for applying named presets like "theory_80_internal_20")
- `ExamSubjectScopeResponse` (read-only, auto-generated — no Create schema needed for direct API use)
- `FoundationalSkillEntryCreate` / `Update` / `Response`
- `FoundationalSkillBulkCreate` (list of entries for one student/exam)
- `AssessmentPlanPresetResponse` (for listing available presets to the frontend)
- `AssessmentPlanApplyRequest` (for applying a preset: `preset_code`, `academic_year_id`)
- `AssessmentPlanAssignmentResponse`
- `MarkCreate` / `Update` — add optional `component_id: int | None`

---

### PHASE 3: Repositories

**Goal:** Create repository classes for all new models using the `BaseRepository` pattern already established.

**Key principles:**
- Every repository extends `BaseRepository[ModelT]`
- Flush, never commit (commit is the service layer's job)
- Multi-tenant safety: pass `school_id` on every query
- No business logic in repositories

#### New Repositories to Create

**ClassAssessmentConfigRepository**
- `get_for_grade(school_id, academic_year_id, grade_level) → ClassAssessmentConfig | None`
  This is the key lookup: find which config row contains the given grade level in its range.
  SQL: `WHERE school_id=? AND academic_year_id=? AND grade_level_min <= ? AND grade_level_max >= ?`
- Standard CRUD methods
- `list_by_school_year(school_id, academic_year_id) → list[ClassAssessmentConfig]`

**SubjectExamComponentRepository**
- `list_for_subject_grade(school_id, subject_id, grade_level, exam_type_id=None) → list[SubjectExamComponent]`
  Key lookup: fetch all components for a subject at a given grade level, optionally filtered by exam type.
- `list_by_school(school_id) → list[SubjectExamComponent]`
- Standard CRUD methods
- `bulk_create_components(school_id, components_data) → list[SubjectExamComponent]`

**ExamSubjectScopeRepository**
- `list_by_exam_class(exam_id, class_id) → list[ExamSubjectScope]`
- `bulk_create_scope(scope_data_list) → list[ExamSubjectScope]` (called during exam creation)
- `exists(exam_id, class_id, subject_id) → bool`

**FoundationalSkillEntryRepository**
- `list_by_student_exam(student_id, exam_id, school_id) → list[FoundationalSkillEntry]`
- `list_by_student_year(student_id, academic_year_id, school_id) → list[FoundationalSkillEntry]`
- `bulk_create_entries(school_id, entries_data) → list[FoundationalSkillEntry]`
- `bulk_upsert_entries(school_id, entries_data) → int` (teacher updates ratings)
- Standard CRUD methods

**AssessmentPlanAssignmentRepository**
- `get_for_school_year(school_id, academic_year_id) → AssessmentPlanAssignment | None`
- `create_assignment(school_id, data) → AssessmentPlanAssignment`
- `update_assignment(id, school_id, updates) → AssessmentPlanAssignment | None`

#### Existing Repository Updates

**ExamRepository:**
No structural changes needed, but add:
- `list_exams_by_term(school_id, academic_year_id, term_number) → list[Exam]`
- `list_exams_ordered(school_id, academic_year_id) → list[Exam]` (ordered by `exam_types.sequence_order`)

**MarkRepository:**
No structural changes. The existing `get_by_student_exam_subject` naturally supports component marks since component_id is just another field on the mark row.
Add:
- `list_by_student_exam_with_components(student_id, exam_id, school_id) → list[Mark]` (with joined component data)

---

### PHASE 4: Services

**Goal:** Create service classes implementing business logic for all new capabilities, and update existing services.

**Key principles:**
- Services own `session.commit()`
- Cross-entity validation lives here
- Business rules are enforced here, not in repositories or APIs

#### New Services to Create

**ClassAssessmentConfigService**
Business logic:
- Validate grade range doesn't overlap with existing configs for the same school+year
- Validate `grading_scale_id` belongs to the school when provided
- `get_config_for_grade(school_id, academic_year_id, grade_level)`: looks up which config applies to this grade level

**SubjectExamComponentService**
Business logic:
- Validate `subject_id` belongs to school
- Validate `exam_type_id` belongs to school when provided
- `apply_component_preset(school_id, subject_id, exam_type_id, grade_level_min, grade_level_max, preset_name)`: creates component rows from a named preset
- `get_components_for_context(school_id, subject_id, grade_level, exam_type_id)`: fetches the right components for a given context, falling back gracefully (exam_type_id specific → all exam types → none)
- `total_max_marks(components)`: sums max_marks of all components for a subject context

**ExamSubjectScopeService**
Business logic:
- `auto_populate_scope_for_exam(exam_id, class_ids, school_id)`: called automatically from ExamService. Fetches `class_subjects` for each class and creates scope rows.
- `get_entry_sheet_for_teacher(exam_id, class_id, teacher_id, school_id)`: returns only the subjects in this exam+class that are assigned to this teacher (authorization-aware read)

**FoundationalSkillEntryService**
Business logic:
- Validate student is in a pre-primary grade before accepting entries (check `class_assessment_config.assessment_mode == rubric_only`)
- `bulk_upsert_for_student_exam(school_id, student_id, exam_id, entries)`: creates or updates skill entries
- `get_assessment_card_data(student_id, exam_id, school_id)`: returns grouped skill entries by domain for report card use

**AssessmentPlanService**
Business logic:
- `list_available_presets()`: returns the preset definitions from `app/modules/academic/presets.py`
- `apply_preset(school_id, academic_year_id, preset_code, applied_by_user_id)`: creates ExamType rows + AssessmentPlanAssignment row in a single transaction
- `get_assignment(school_id, academic_year_id)`: returns the current plan assignment

**ReportCardRendererService** (new, critical)
This service has no repository of its own. It is a pure aggregation service that reads from many other repositories and produces a structured data object.

Core method: `generate_report_card_data(student_id, exam_id, school_id) → dict`

Logic:
1. Fetch student's current class and grade level
2. Fetch `ClassAssessmentConfig` for this grade level (determines mode, grading scale)
3. Fetch the `ReportCardTemplate` linked to this school + grade group + exam type
4. Branch on `assessment_mode`:
   - `rubric_only` → fetch `FoundationalSkillEntry` records; return skill groups
   - All others → fetch `Mark` records, group by subject+component
5. Fetch `CoScholasticGrade` records for student + exam
6. Fetch attendance data from `student_attendance`
7. For exams where `assessment_plan.aggregation_enabled = true` and exam type is `summative` (SA1/SA2): compute weighted annual score
8. Apply `show_marks_to_parent` and `show_rank` flags from the config
9. Return the assembled data dict

**Weighted Score Computation (within ReportCardRendererService):**

```
For Annual report:
  Subject Annual Score = Σ (exam_marks_percentage × exam_type_weightage/100)
  
Example:
  FA1: student got 8/10 = 80% → 80% × 10% = 8.0
  FA2: student got 7/10 = 70% → 70% × 10% = 7.0
  SA1: student got 68/80 = 85% → 85% × 30% = 25.5
  FA3: student got 9/10 = 90% → 90% × 10% = 9.0
  FA4: student got 8/10 = 80% → 80% × 10% = 8.0
  SA2: student got 72/80 = 90% → 90% × 30% = 27.0
  
  Annual Percentage for this subject = 8.0 + 7.0 + 25.5 + 9.0 + 8.0 + 27.0 = 84.5%
  Grade from GradeDefinition lookup: 84.5% falls in 81-90 range = A2
```

For `independent_exams = true` (Class 1–5 in many schools), skip aggregation. Report each exam independently.

#### Existing Service Updates

**ExamService.create_exam:**
After creating the exam and its class mappings, call `ExamSubjectScopeService.auto_populate_scope_for_exam(exam_id, class_ids, school_id)`. This is the critical automation piece.

**MarkService.create_mark and bulk_upsert_marks:**
Add teacher authorization check:
```
1. Fetch the teacher_id from the JWT (passed through from the API layer)
2. Check if a ClassSubject row exists: class_id=X, subject_id=Y, primary_teacher_id=teacher_id
3. If no match → raise 403 Forbidden with message "You are not assigned to teach this subject in this class"
4. If admin role → skip this check (admins can enter marks for any subject)
```

---

### PHASE 5: API Endpoints

**Goal:** Expose all new functionality through FastAPI endpoints. Update existing endpoints. Maintain role-based access.

#### New Endpoints to Add

**Assessment Presets**
- `GET /academic/assessment-plan/presets` — List all available presets (admin + teacher read)
- `POST /academic/assessment-plan/apply` — Apply a preset to a school/year (admin only)
  Body: `{ preset_code, academic_year_id }`
  Response: List of created ExamType rows + AssessmentPlanAssignment
- `GET /academic/assessment-plan/current` — Get the current plan for school + year (query param: `academic_year_id`)

**Class Assessment Config**
- `POST /academic/class-assessment-configs` — Create (admin)
- `GET /academic/class-assessment-configs` — List for school + year (admin)
- `GET /academic/class-assessment-configs/{id}` — Get one (admin)
- `PATCH /academic/class-assessment-configs/{id}` — Update (admin)
- `DELETE /academic/class-assessment-configs/{id}` — Delete (admin)
- `GET /academic/class-assessment-configs/for-grade` — Query: `?grade_level=6&academic_year_id=1` (returns config for that grade level)

**Subject Exam Components**
- `POST /academic/subject-exam-components` — Create one component (admin)
- `POST /academic/subject-exam-components/bulk` — Bulk create (admin)
- `POST /academic/subject-exam-components/apply-preset` — Apply named component preset (admin)
  Body: `{ subject_id, exam_type_id (optional), grade_level_min, grade_level_max, preset_name }`
- `GET /academic/subject-exam-components` — List by school (admin)
  Query params: `subject_id`, `exam_type_id`, `grade_level`
- `PATCH /academic/subject-exam-components/{id}` — Update (admin)
- `DELETE /academic/subject-exam-components/{id}` — Delete (admin)

**Exam Subject Scope**
- `GET /academic/exams/{exam_id}/classes/{class_id}/scope` — List expected subjects for marks entry
  Response includes subject names + component definitions (what fields teacher needs to fill)
  Accessible by: admin + teacher assigned to this class

**Teacher Marks Entry (teacher-role specific)**
The existing `POST /academic/marks` and `POST /academic/marks/bulk` endpoints need to be updated to:
1. Accept teacher JWT (currently might only accept admin)
2. Run the authorization check (teacher assigned to this subject+class)
3. Validate against `exam_subject_scope` (subject is expected for this exam)

Add dedicated teacher-friendly endpoint:
- `GET /academic/teacher/my-subjects` — List all class+subject assignments for the calling teacher
- `GET /academic/teacher/my-exams` — List active exams for the classes the teacher is assigned to
- `GET /academic/teacher/marks-entry/{exam_id}/{class_id}/{subject_id}` — Get pre-populated marks entry sheet (list of students with existing marks if any)
- `POST /academic/teacher/marks-entry/{exam_id}/{class_id}/{subject_id}` — Bulk submit marks for all students in this subject+class

**Foundational Skill Entries**
- `GET /academic/foundational/skills/domains` — List common skill domains (pre-seeded, read-only)
- `POST /academic/foundational/entries/bulk` — Bulk create/update entries for one student+exam (teacher)
- `GET /academic/foundational/entries` — Query by student + exam or student + year (admin + teacher)

**Report Card Data API**
- `GET /academic/report-cards/{student_id}/data` — Get complete structured data for report card
  Query params: `exam_id`, `school_id` (from JWT)
  Response: Complete data object for frontend template injection
  This is NOT a PDF endpoint — it returns JSON. The PDF is generated by the frontend or a separate PDF service.
- `GET /academic/report-cards/class/{class_id}/exam/{exam_id}` — Bulk data for all students in a class (for admin batch generation)

---

## Part 7: The Assessment Presets System

**Location in code:** `app/modules/academic/presets.py`

**What it contains:** Python dictionaries defining the three main preset assessment plans and component presets.

### Assessment Plan Presets (Research-Backed)

**Preset 1: cbse_cce**
Based on: CBSE Continuous and Comprehensive Evaluation framework, widely used by private CBSE schools in Bangalore (confirmed by Bhagat Public School's published structure and CBSE circulars).
```
FA1 (term 1, seq 1, formative, 10%)
FA2 (term 1, seq 2, formative, 10%)
SA1 (term 1, seq 3, summative, 30%)
FA3 (term 2, seq 4, formative, 10%)
FA4 (term 2, seq 5, formative, 10%)
SA2 (term 2, seq 6, summative, 30%)
Total: 100% | Aggregation: enabled
```

**Preset 2: cbse_two_term**
Based on: The current CBSE assessment structure (post-2017) that replaced mandatory CCE for formal exams while keeping the two-term structure. Now the dominant format in Bangalore private schools for internal assessment.
```
PT1 — Periodic Test 1    (term 1, seq 1, unit_test, 10%)
HY  — Half Yearly Exam   (term 1, seq 2, summative, 40%)
PT2 — Periodic Test 2    (term 2, seq 3, unit_test, 10%)
AE  — Annual Exam        (term 2, seq 4, summative, 40%)
Total: 100% | Aggregation: enabled
```

**Preset 3: cbse_secondary_ia**
Based on: CBSE Class 9–10 current structure where Internal Assessment = 20 marks and Board/Written Exam = 80 marks per subject.
```
IA  — Internal Assessment (term 1+2, seq 1, formative, 20%)
     [Comprises: PT best-of-2, Multiple Assessment, Portfolio, Subject Enrichment]
BE  — Board / Written Exam (term 2, seq 2, summative, 80%)
Total: 100% | Aggregation: enabled
```

**Preset 4: independent_sa**
Based on: Many Karnataka primary schools (Class 1–5) where SA1 and SA2 are standalone assessments and there is no annual aggregate. The Annual Result = SA2 only.
```
SA1 — Half Yearly Exam  (term 1, seq 1, summative, 100% — standalone)
SA2 — Annual Exam       (term 2, seq 2, summative, 100% — standalone)
Total: N/A | Aggregation: disabled (independent_exams = true in class config)
```

### Subject Component Presets

```python
COMPONENT_PRESETS = {
    "simple_100": [
        {"component_name": "Total", "max_marks": 100, "display_order": 1}
    ],
    "theory_80_internal_20": [
        {"component_name": "Theory",              "max_marks": 80, "display_order": 1},
        {"component_name": "Internal Assessment", "max_marks": 20, "display_order": 2}
    ],
    "theory_70_practical_30": [
        {"component_name": "Theory",    "max_marks": 70, "display_order": 1},
        {"component_name": "Practical", "max_marks": 30, "display_order": 2,
         "is_external_examiner": False}
    ],
    "theory_70_practical_30_external": [
        {"component_name": "Theory",    "max_marks": 70, "display_order": 1},
        {"component_name": "Practical", "max_marks": 30, "display_order": 2,
         "is_external_examiner": True}
    ],
    "written_80_oral_20": [
        {"component_name": "Written Exam", "max_marks": 80, "display_order": 1},
        {"component_name": "Oral / Speaking", "max_marks": 20, "display_order": 2}
    ],
    "theory_80_project_20": [
        {"component_name": "Theory",  "max_marks": 80, "display_order": 1},
        {"component_name": "Project", "max_marks": 20, "display_order": 2}
    ],
}
```

### Class Assessment Configuration Presets

These are suggested starting points. Schools confirm or adjust during onboarding.

```python
CLASS_CONFIG_PRESETS = {
    "cbse_standard": [
        {"group_label": "Pre-Primary", "min": -2, "max": 0,
         "mode": "rubric_only",    "show_marks": False, "show_rank": False},
        {"group_label": "Primary 1-2", "min": 1, "max": 2,
         "mode": "grades_only",   "show_marks": False, "show_rank": False},
        {"group_label": "Primary 3-5", "min": 3, "max": 5,
         "mode": "marks_and_grades", "show_marks": True, "show_rank": True},
        {"group_label": "Middle 6-8",  "min": 6, "max": 8,
         "mode": "marks_and_grades", "show_marks": True, "show_rank": True},
        {"group_label": "Secondary 9-10", "min": 9, "max": 10,
         "mode": "grade_points",  "show_marks": False, "cgpa_enabled": True},
        {"group_label": "Senior Secondary 11-12", "min": 11, "max": 12,
         "mode": "marks_and_grades", "show_marks": True, "show_rank": True},
    ]
}
```

---

## Part 8: The Report Card Engine

### The Core Concept

The report card engine is not a PDF generator. It is a **data aggregation service** that returns a complete, clean JSON object for a given student and exam. The frontend takes this JSON and injects it into the school's HTML template.

This separation is important:
- The backend knows the data
- The frontend knows the visual layout
- Neither invades the other's domain

### The Data Contract (What the API Returns)

For a Class 9 student, SA1 report card, the response looks like:

```json
{
  "student": {
    "name": "Rahul Kumar", "roll_number": "9A-15",
    "class": "Grade 9A", "admission_number": "ADM2021-009"
  },
  "exam": {
    "name": "Half Yearly Examination 2024-25",
    "scope": "single_exam", "term": 1
  },
  "assessment_mode": "grade_points",
  "show_marks_to_parent": false,
  "show_rank": true,
  "academic": {
    "subjects": [
      {
        "name": "Science",
        "components": [
          {"name": "Theory", "obtained": 68, "max": 80},
          {"name": "Internal Assessment", "obtained": 18, "max": 20}
        ],
        "total_obtained": 86,
        "total_max": 100,
        "percentage": 86.0,
        "grade": "A2",
        "grade_point": 9
      }
    ],
    "total_obtained": 420,
    "total_max": 500,
    "percentage": 84.0,
    "cgpa": 8.8,
    "rank_in_class": 3
  },
  "co_scholastic": [
    {"area": "Art Education", "grade": "A"},
    {"area": "Physical Education", "grade": "B"},
    {"area": "Discipline", "grade": "A"}
  ],
  "attendance": {
    "working_days": 90, "days_present": 85, "percentage": 94.4
  },
  "remarks": {
    "class_teacher": "Rahul is a dedicated and hardworking student.",
    "principal": null
  }
}
```

For a Nursery student, Term 1 assessment:

```json
{
  "student": {"name": "Ananya Sharma", "class": "Nursery A"},
  "exam": {"name": "Term 1 Assessment"},
  "assessment_mode": "rubric_only",
  "skill_domains": [
    {
      "domain": "Physical Development",
      "skills": [
        {"skill": "Can hold pencil correctly", "rating": "achieved", "remarks": null},
        {"skill": "Runs without falling", "rating": "achieved", "remarks": null},
        {"skill": "Uses scissors safely", "rating": "in_progress", "remarks": "Improving steadily"}
      ]
    },
    {
      "domain": "Language & Literacy",
      "skills": [
        {"skill": "Recognizes letters A-Z", "rating": "in_progress", "remarks": null},
        {"skill": "Can write own name", "rating": "not_yet", "remarks": "Needs more practice"}
      ]
    }
  ],
  "teacher_remarks": "Ananya is a cheerful child who participates actively in all activities.",
  "attendance": {"working_days": 85, "days_present": 80, "percentage": 94.1}
}
```

### The Report Card Template (`layout_config` Schema)

The `ReportCardTemplate.layout_config` JSONB should follow this schema:

```json
{
  "version": "1.0",
  "exam_scope": "single_exam",
  "applicable_grades": {"min": 6, "max": 8},
  "sections_order": ["academic", "co_scholastic", "attendance", "remarks"],
  "academic": {
    "show_components": true,
    "show_marks": true,
    "show_grade": true,
    "show_grade_point": false,
    "show_max_marks": true,
    "show_percentage": true,
    "show_rank": true
  },
  "co_scholastic": {
    "enabled": true,
    "show_remarks": false
  },
  "attendance": {"enabled": true},
  "health": {"enabled": false},
  "remarks": {
    "teacher_remarks": true,
    "principal_remarks": false
  },
  "aggregation_note": "Marks shown are for this examination only."
}
```

The renderer reads this config to decide what fields to include in the response. The frontend reads the same config to decide which columns to display.

---

## Part 9: Teacher Marks Entry Authorization

### The Authorization Model

The `class_subjects` table already stores:
- `class_id` — which class
- `subject_id` — which subject
- `primary_teacher_id` — which teacher

This is the authorization source. When a teacher submits marks:

**The check:**
```
Is there a ClassSubject row where:
  class_id = (class of the student being marked)
  subject_id = (subject being marked)
  primary_teacher_id = (the calling teacher's teacher_id from JWT)
?
```

**Where this check lives:** In `MarkService.create_mark()` and `MarkService.bulk_upsert_marks()`, as a guard before any DB write.

**Admin bypass:** If the calling user has `role = 'admin'`, skip this check. Admins can enter marks for any subject.

**Edge case — co-teacher or substitute:** The `class_subjects` table only has `primary_teacher_id`. For substitute teachers, the admin can temporarily update `primary_teacher_id` for that `class_subjects` row, or the admin enters marks directly.

### Teacher-Specific Endpoints

The `GET /academic/teacher/my-subjects` endpoint returns:
```json
[
  {
    "class_id": 12, "class_name": "Grade 6A",
    "subject_id": 5, "subject_name": "Science",
    "active_exams": [{"exam_id": 45, "exam_name": "FA1 2024-25", "marks_entry_open": true}]
  }
]
```

This gives teachers a dashboard view of exactly what they need to do without having to navigate through admin-level exam management screens.

---

## Part 10: Final Integrated Flow

### Complete Sequence Diagram (Text Form)

```
SCHOOL ONBOARDING (one-time setup by backend team + admin)
│
├── Backend applies class_assessment_config preset for school
│   [Creates rows: Pre-Primary=rubric_only, Primary=marks_and_grades, etc.]
│
├── Admin applies assessment plan preset
│   POST /academic/assessment-plan/apply { preset_code: "cbse_two_term" }
│   [Creates ExamType rows: PT1(10%), HY(40%), PT2(10%), AE(40%)]
│   [Creates AssessmentPlanAssignment record]
│
├── Backend + Admin configure subject components per subject per grade
│   POST /academic/subject-exam-components/apply-preset
│   [Science Grade 6-8: Theory 80 + Internal 20]
│   [Science Grade 9-10: Theory 70 + Practical 30]
│   [Math all grades: Theory 80 + Internal 20]
│   [Languages: Written 80 + Oral 20]
│
└── Backend creates ReportCardTemplate rows for each exam type × grade group
    [FA1 template for Grade 3-8, SA1 template for Grade 3-8, etc.]

═══════════════════════════════════════════

DURING ACADEMIC YEAR (repeated for each exam)
│
├── Admin creates exam
│   POST /academic/exams { exam_type_id: "PT1", class_ids: [all Grade 3-8 classes] }
│   
│   System auto-runs:
│   ├── Creates Exam row
│   ├── Creates ExamClassMapping for each class
│   └── Creates ExamSubjectScope for each class × subject (from class_subjects)
│
├── Teachers enter marks
│   Teacher logs in → sees "my exams" dashboard
│   GET /academic/teacher/marks-entry/{exam_id}/{class_id}/{subject_id}
│   [Returns: all students + existing marks if any + component fields]
│   
│   POST /academic/teacher/marks-entry/{exam_id}/{class_id}/{subject_id}
│   [System validates: teacher assigned to this subject+class → checks class_subjects]
│   [System validates: subject in scope for this exam → checks exam_subject_scope]
│   [Creates/updates Mark rows with component_id set]
│   [auto_assign_grade() runs → grade and grade_point stored]
│
├── Nursery teachers enter skill assessments
│   POST /academic/foundational/entries/bulk
│   [Creates FoundationalSkillEntry rows per skill per student]
│
└── Report cards generated
    GET /academic/report-cards/{student_id}/data?exam_id=45
    
    ReportCardRendererService:
    ├── Looks up grade level → ClassAssessmentConfig → mode = marks_and_grades
    ├── Fetches ReportCardTemplate for this exam type + grade group
    ├── Fetches Mark rows → groups by subject → groups by component
    ├── Fetches CoScholasticGrade rows
    ├── Fetches attendance
    ├── Applies show_marks_to_parent, show_rank from config
    └── Returns complete structured JSON
    
    Frontend injects JSON into school's HTML template → PDF rendered
```

---

## Appendix A: Enum Reference

| Enum Name (PostgreSQL) | Python Class | Values |
|---|---|---|
| `assessment_category_type` | `AssessmentCategoryType` | formative, summative, unit_test, practical, other |
| `assessment_mode_type` | `AssessmentModeType` | rubric_only, grades_only, marks_and_grades, grade_points, marks_only |
| `skill_rating_type` | `SkillRatingType` | achieved, in_progress, not_yet, excellent, good, satisfactory, needs_improvement |
| `report_card_scope_type` | `ReportCardScopeType` | single_exam, term, annual |

## Appendix B: Grade Level Convention

| Value | Represents |
|---|---|
| -2 | Nursery / Playgroup / Pre-Nursery |
| -1 | LKG (Lower Kindergarten / Junior KG) |
| 0 | UKG (Upper Kindergarten / Senior KG) |
| 1–12 | Class 1 through Class 12 |

## Appendix C: Files to Create / Modify

| File Path | Action | Phase |
|---|---|---|
| `migrations/20260412_000_create_academic_enums.sql` | CREATE | 0 |
| `migrations/20260412_001_enhance_exam_types.sql` | CREATE | 0 |
| `migrations/20260412_002_create_class_assessment_config.sql` | CREATE | 0 |
| `migrations/20260412_003_create_subject_exam_components.sql` | CREATE | 0 |
| `migrations/20260412_004_add_component_id_to_marks.sql` | CREATE | 0 |
| `migrations/20260412_005_create_exam_subject_scope.sql` | CREATE | 0 |
| `migrations/20260412_006_create_foundational_skill_entries.sql` | CREATE | 0 |
| `migrations/20260412_007_create_assessment_plan_assignments.sql` | CREATE | 0 |
| `app/modules/academic/models/enums.py` | CREATE | 1 |
| `app/modules/academic/models/class_assessment_config.py` | CREATE | 1 |
| `app/modules/academic/models/subject_exam_components.py` | CREATE | 1 |
| `app/modules/academic/models/exam_subject_scope.py` | CREATE | 1 |
| `app/modules/academic/models/foundational_skill_entries.py` | CREATE | 1 |
| `app/modules/academic/models/assessment_plan_assignments.py` | CREATE | 1 |
| `app/modules/academic/models/exams.py` | MODIFY (add 3 columns to ExamType) | 1 |
| `app/modules/academic/models/marks.py` | MODIFY (add component_id) | 1 |
| `app/modules/academic/models/__init__.py` | MODIFY (export all new models) | 1 |
| `app/modules/academic/schemas/class_assessment_config.py` | CREATE | 2 |
| `app/modules/academic/schemas/subject_exam_components.py` | CREATE | 2 |
| `app/modules/academic/schemas/exam_subject_scope.py` | CREATE | 2 |
| `app/modules/academic/schemas/foundational_skill_entries.py` | CREATE | 2 |
| `app/modules/academic/schemas/assessment_plan.py` | CREATE | 2 |
| `app/modules/academic/schemas/exam_types.py` | MODIFY | 2 |
| `app/modules/academic/schemas/marks.py` | MODIFY | 2 |
| `app/modules/academic/schemas/__init__.py` | MODIFY (export all new schemas) | 2 |
| `app/modules/academic/repositories.py` | MODIFY (add new repo classes) | 3 |
| `app/modules/academic/presets.py` | CREATE | 4 |
| `app/modules/academic/services.py` | MODIFY (add new services, update existing) | 4 |
| `app/api/v1/academic.py` | MODIFY (add new endpoints, update existing) | 5 |

---

*Document version: 1.0 — April 2026. Grounded in CBSE CCE framework, Karnataka private school practice, and current AcadionAI codebase state.*