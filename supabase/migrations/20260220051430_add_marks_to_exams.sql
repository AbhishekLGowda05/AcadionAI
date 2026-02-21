-- Add total_marks and passing_marks to exams table

ALTER TABLE exams
ADD COLUMN total_marks NUMERIC(6,2),

ADD COLUMN passing_marks NUMERIC(6,2);

-- Optional constraint (RECOMMENDED)

ALTER TABLE exams
ADD CONSTRAINT exams_marks_check
CHECK (
    passing_marks IS NULL
    OR total_marks IS NULL
    OR passing_marks <= total_marks
);