-- =====================================================
-- STEP 1: Drop existing constraints if exist
-- =====================================================

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_school_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_student_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_exam_id_fkey;

ALTER TABLE student_objective_answers
DROP CONSTRAINT IF EXISTS student_objective_answers_question_id_fkey;


-- =====================================================
-- STEP 2: Add Foreign Keys
-- =====================================================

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


-- =====================================================
-- STEP 3: Add performance indexes
-- =====================================================

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_student_exam
ON student_objective_answers(student_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_exam
ON student_objective_answers(exam_id);

CREATE INDEX IF NOT EXISTS idx_student_objective_answers_student
ON student_objective_answers(student_id);