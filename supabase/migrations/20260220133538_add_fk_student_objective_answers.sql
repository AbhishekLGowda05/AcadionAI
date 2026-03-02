-- =====================================================
-- Add FK constraints and indexes to student_objective_answers.
-- Uses DROP + ADD pattern for each constraint (replay-safe).
-- =====================================================

BEGIN;

-- ── STEP 1: Drop existing constraints ────────────────────────

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_school_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_student_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_exam_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_question_id_fkey;

-- ── STEP 2: Add Foreign Keys ─────────────────────────────────

ALTER TABLE student_objective_answers
ADD CONSTRAINT student_objective_answers_school_id_fkey
FOREIGN KEY (school_id)
REFERENCES schools(school_id)
ON DELETE CASCADE;

ALTER TABLE student_objective_answers
ADD CONSTRAINT student_objective_answers_student_id_fkey
FOREIGN KEY (student_id)
REFERENCES students(student_id)
ON DELETE CASCADE;

ALTER TABLE student_objective_answers
ADD CONSTRAINT student_objective_answers_exam_id_fkey
FOREIGN KEY (exam_id)
REFERENCES objective_exams(exam_id)
ON DELETE CASCADE;

ALTER TABLE student_objective_answers
ADD CONSTRAINT student_objective_answers_question_id_fkey
FOREIGN KEY (question_id)
REFERENCES question_bank(question_id)
ON DELETE CASCADE;

-- ── STEP 3: Performance indexes ──────────────────────────────

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_student_exam
ON student_objective_answers(student_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_exam
ON student_objective_answers(exam_id);

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_student
ON student_objective_answers(student_id);

-- VERIFICATION
DO $$
DECLARE
  v_fk_school BOOLEAN;
  v_fk_student BOOLEAN;
  v_fk_exam BOOLEAN;
  v_fk_question BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'student_objective_answers_school_id_fkey') INTO v_fk_school;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'student_objective_answers_student_id_fkey') INTO v_fk_student;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'student_objective_answers_exam_id_fkey') INTO v_fk_exam;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'student_objective_answers_question_id_fkey') INTO v_fk_question;

  RAISE NOTICE '===== VERIFY: 20260220133538_add_fk_student_objective_answers.sql =====';
  RAISE NOTICE 'FK school_id exists   : % (expected true)', v_fk_school;
  RAISE NOTICE 'FK student_id exists  : % (expected true)', v_fk_student;
  RAISE NOTICE 'FK exam_id exists     : % (expected true)', v_fk_exam;
  RAISE NOTICE 'FK question_id exists : % (expected true)', v_fk_question;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;