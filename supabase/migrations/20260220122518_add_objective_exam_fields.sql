-- ============================================
-- QUESTION BANK FIX + OBJECTIVE EXAMS FIX
-- Idempotent: safe to replay.
-- ============================================

BEGIN;

-- ── QUESTION BANK ────────────────────────────────────────────────

ALTER TABLE question_bank
ADD COLUMN IF NOT EXISTS correct_answer TEXT;

-- ── OBJECTIVE EXAMS ──────────────────────────────────────────────

ALTER TABLE objective_exams
ADD COLUMN IF NOT EXISTS subject_id INTEGER,
ADD COLUMN IF NOT EXISTS class_id INTEGER,
ADD COLUMN IF NOT EXISTS exam_date DATE,
ADD COLUMN IF NOT EXISTS passing_marks NUMERIC,
ADD COLUMN IF NOT EXISTS instructions TEXT;

-- ── FOREIGN KEY CONSTRAINTS (DROP + ADD) ─────────────────────────

ALTER TABLE objective_exams DROP CONSTRAINT IF EXISTS fk_objective_exam_subject;
ALTER TABLE objective_exams
ADD CONSTRAINT fk_objective_exam_subject
FOREIGN KEY (subject_id)
REFERENCES subjects(subject_id)
ON DELETE RESTRICT;

ALTER TABLE objective_exams DROP CONSTRAINT IF EXISTS fk_objective_exam_class;
ALTER TABLE objective_exams
ADD CONSTRAINT fk_objective_exam_class
FOREIGN KEY (class_id)
REFERENCES classes(class_id)
ON DELETE RESTRICT;

-- ── INDEXES ──────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_objective_exam_subject
ON objective_exams(subject_id);

CREATE INDEX IF NOT EXISTS idx_objective_exam_class
ON objective_exams(class_id);

-- ── SET NOT NULL (idempotent — no-op if already NOT NULL) ────────

ALTER TABLE objective_exams
ALTER COLUMN subject_id SET NOT NULL;

ALTER TABLE objective_exams
ALTER COLUMN class_id SET NOT NULL;

ALTER TABLE objective_exams
ALTER COLUMN exam_date SET NOT NULL;

-- VERIFICATION
DO $$
DECLARE
  v_correct_answer BOOLEAN;
  v_subject_id BOOLEAN;
  v_class_id BOOLEAN;
  v_fk_subject BOOLEAN;
  v_fk_class BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='question_bank' AND column_name='correct_answer') INTO v_correct_answer;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='objective_exams' AND column_name='subject_id') INTO v_subject_id;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='objective_exams' AND column_name='class_id') INTO v_class_id;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_objective_exam_subject') INTO v_fk_subject;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_objective_exam_class') INTO v_fk_class;

  RAISE NOTICE '===== VERIFY: 20260220122518_add_objective_exam_fields.sql =====';
  RAISE NOTICE 'question_bank.correct_answer exists  : % (expected true)', v_correct_answer;
  RAISE NOTICE 'objective_exams.subject_id exists     : % (expected true)', v_subject_id;
  RAISE NOTICE 'objective_exams.class_id exists       : % (expected true)', v_class_id;
  RAISE NOTICE 'fk_objective_exam_subject exists      : % (expected true)', v_fk_subject;
  RAISE NOTICE 'fk_objective_exam_class exists        : % (expected true)', v_fk_class;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;