-- Make code NOT NULL

ALTER TABLE exam_types
ALTER COLUMN code SET NOT NULL;


-- Add unique constraint per school

ALTER TABLE exam_types
ADD CONSTRAINT exam_types_school_code_unique
UNIQUE (school_id, code);