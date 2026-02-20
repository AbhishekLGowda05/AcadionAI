-- ============================================================================
-- Migration: Update Report Card Templates and Student Report Cards
-- ============================================================================

BEGIN;

-- ----------------------------------------------------------------------------
-- 1. Add new columns to report_card_templates
-- ----------------------------------------------------------------------------

-- Add academic_year_id for year-scoping
ALTER TABLE report_card_templates 
ADD COLUMN IF NOT EXISTS academic_year_id INTEGER 
REFERENCES academic_years(id);

-- Add index for performance
CREATE INDEX IF NOT EXISTS idx_templates_academic_year 
ON report_card_templates(academic_year_id);

-- Add new semantic fields
ALTER TABLE report_card_templates 
ADD COLUMN IF NOT EXISTS header_content JSONB DEFAULT '{}'::jsonb;

ALTER TABLE report_card_templates 
ADD COLUMN IF NOT EXISTS footer_content JSONB DEFAULT '{}'::jsonb;

-- ----------------------------------------------------------------------------
-- 2. Update constraints on report_card_templates
-- ----------------------------------------------------------------------------

-- Drop old unique constraint
ALTER TABLE report_card_templates 
DROP CONSTRAINT IF EXISTS unique_template_name_school;

-- Add new unique constraint with academic_year_id
ALTER TABLE report_card_templates 
ADD CONSTRAINT unique_template_name_year_school 
UNIQUE (school_id, academic_year_id, name);

-- Add partial unique index for default templates per year
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_default_per_year 
ON report_card_templates (school_id, academic_year_id) 
WHERE is_default = true;

-- Add composite index for common queries
CREATE INDEX IF NOT EXISTS idx_templates_school_year 
ON report_card_templates (school_id, academic_year_id, is_active);

-- ----------------------------------------------------------------------------
-- 3. Rename column in student_report_cards
-- ----------------------------------------------------------------------------

-- ----------------------------------------------------------------------------
-- 4. Data Migration (if needed)
-- ----------------------------------------------------------------------------

-- Migrate existing templates - set academic_year_id to NULL (global templates)
-- No action needed as new column defaults to NULL

-- If you want to migrate existing layout_config to new structure:
-- (Only run if you have existing data that needs restructuring)

/*
UPDATE report_card_templates
SET 
  template_config = COALESCE(template_config, '{}'::jsonb),
  header_content = COALESCE(
    template_config->'header_content', 
    '{}'::jsonb
  ),
  footer_content = COALESCE(
    template_config->'footer_content', 
    '{}'::jsonb
  )
WHERE template_config IS NOT NULL 
  AND (
    template_config ? 'header_content' OR 
    template_config ? 'footer_content'
  );

-- Remove migrated keys from template_config
UPDATE report_card_templates
SET template_config = template_config - 'header_content' - 'footer_content'
WHERE template_config ? 'header_content' 
   OR template_config ? 'footer_content';
*/

-- ----------------------------------------------------------------------------
-- 5. Add comments for documentation
-- ----------------------------------------------------------------------------

COMMENT ON COLUMN report_card_templates.academic_year_id IS 
'Academic year this template applies to. NULL = applies to all years (global template)';

COMMENT ON COLUMN report_card_templates.header_content IS 
'Header configuration (logo_url, school_motto, etc.)';

COMMENT ON COLUMN report_card_templates.footer_content IS 
'Footer configuration (signatures, disclaimers, etc.)';

COMMIT;