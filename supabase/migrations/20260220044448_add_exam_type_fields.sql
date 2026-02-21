-- Add new columns to exam_types

ALTER TABLE exam_types

ADD COLUMN IF NOT EXISTS code VARCHAR(50),

ADD COLUMN IF NOT EXISTS weightage NUMERIC(5,2),

ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

-- Optional: ensure weightage valid

ALTER TABLE exam_types
ADD CONSTRAINT exam_types_weightage_check
CHECK (weightage IS NULL OR (weightage >= 0 AND weightage <= 100));


-- Backfill existing rows

UPDATE exam_types
SET is_active = TRUE
WHERE is_active IS NULL;