-- Add scale_id column

ALTER TABLE grade_definitions
ADD COLUMN scale_id BIGINT;

-- Add foreign key constraint

ALTER TABLE grade_definitions
ADD CONSTRAINT grade_definitions_scale_id_fkey
FOREIGN KEY (scale_id)
REFERENCES grading_scales(id)
ON DELETE CASCADE;

-- Optional but HIGHLY recommended for performance

CREATE INDEX idx_grade_definitions_scale_id
ON grade_definitions(scale_id);