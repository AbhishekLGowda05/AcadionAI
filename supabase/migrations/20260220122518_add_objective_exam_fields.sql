-- ============================================
-- QUESTION BANK FIX
-- ============================================

ALTER TABLE question_bank

ADD COLUMN correct_answer TEXT;



-- ============================================
-- OBJECTIVE EXAMS FIX
-- ============================================

ALTER TABLE objective_exams

ADD COLUMN subject_id INTEGER,

ADD COLUMN class_id INTEGER,

ADD COLUMN exam_date DATE,

ADD COLUMN passing_marks NUMERIC,

ADD COLUMN instructions TEXT;



-- ============================================
-- ADD FOREIGN KEY CONSTRAINTS
-- ============================================

ALTER TABLE objective_exams

ADD CONSTRAINT fk_objective_exam_subject

FOREIGN KEY (subject_id)

REFERENCES subjects(subject_id)

ON DELETE RESTRICT;



ALTER TABLE objective_exams

ADD CONSTRAINT fk_objective_exam_class

FOREIGN KEY (class_id)

REFERENCES classes(class_id)

ON DELETE RESTRICT;



-- ============================================
-- ADD INDEXES (performance)
-- ============================================

CREATE INDEX idx_objective_exam_subject

ON objective_exams(subject_id);



CREATE INDEX idx_objective_exam_class

ON objective_exams(class_id);



-- ============================================
-- OPTIONAL: MAKE NOT NULL (after verifying no null data)
-- ============================================

 ALTER TABLE objective_exams
 ALTER COLUMN subject_id SET NOT NULL;

 ALTER TABLE objective_exams
 ALTER COLUMN class_id SET NOT NULL;

 ALTER TABLE objective_exams
 ALTER COLUMN exam_date SET NOT NULL;