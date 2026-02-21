ALTER TABLE grade_definitions
ADD CONSTRAINT unique_grade_per_scale
UNIQUE (school_id, scale_id, grade_name);