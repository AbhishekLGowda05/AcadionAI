-- ============================================================================
-- Migration: Update Report Card Templates and Student Report Cards
-- ============================================================================

BEGIN;

DELETE FROM supabase_migrations.schema_migrations
WHERE version = '20260220194154';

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

-- Add new unique constraint with academic_year_id (DROP+ADD for replay safety)
ALTER TABLE report_card_templates
DROP CONSTRAINT IF EXISTS unique_template_name_year_school;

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

-- VERIFICATION
DO $$
DECLARE
  v_ay_col BOOLEAN;
  v_header BOOLEAN;
  v_footer BOOLEAN;
  v_con BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates' AND column_name='academic_year_id') INTO v_ay_col;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates' AND column_name='header_content') INTO v_header;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates' AND column_name='footer_content') INTO v_footer;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'unique_template_name_year_school') INTO v_con;

  RAISE NOTICE '===== VERIFY: 20260220194154_update_report_card_templates.sql =====';
  RAISE NOTICE 'report_card_templates.academic_year_id exists   : % (expected true)', v_ay_col;
  RAISE NOTICE 'report_card_templates.header_content exists     : % (expected true)', v_header;
  RAISE NOTICE 'report_card_templates.footer_content exists     : % (expected true)', v_footer;
  RAISE NOTICE 'unique_template_name_year_school exists         : % (expected true)', v_con;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;