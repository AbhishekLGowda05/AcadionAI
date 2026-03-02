-- ============================================
-- Rename topic_tag → topic_tags (singular TEXT → TEXT[])
-- Wrapped in DO $$ with IF EXISTS on topic_tag so this is
-- safe on both fresh databases and previously-migrated ones.
-- ============================================

BEGIN;

-- Always ensure topic_tags column exists (idempotent)
ALTER TABLE question_bank
ADD COLUMN IF NOT EXISTS topic_tags TEXT[];

-- Migrate data and drop old column only if topic_tag still exists
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name  = 'question_bank'
      AND column_name = 'topic_tag'
  ) THEN
    -- Copy old scalar values into array format
    UPDATE question_bank
    SET topic_tags = ARRAY[topic_tag]
    WHERE topic_tag IS NOT NULL
      AND (topic_tags IS NULL OR topic_tags = '{}');

    -- Drop old column
    ALTER TABLE question_bank DROP COLUMN topic_tag;
  END IF;
END $$;

-- VERIFICATION
DO $$
DECLARE
  v_topic_tags BOOLEAN;
  v_topic_tag_gone BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='question_bank' AND column_name='topic_tags') INTO v_topic_tags;
  SELECT NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='question_bank' AND column_name='topic_tag') INTO v_topic_tag_gone;

  RAISE NOTICE '===== VERIFY: 20260220124044_change_topic_tag_to_topic_tags.sql =====';
  RAISE NOTICE 'question_bank.topic_tags exists  : % (expected true)', v_topic_tags;
  RAISE NOTICE 'question_bank.topic_tag removed  : % (expected true)', v_topic_tag_gone;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;