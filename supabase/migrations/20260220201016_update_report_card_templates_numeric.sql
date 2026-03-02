-- Update student_report_cards column types to NUMERIC with precision.
-- ALTER COLUMN TYPE is idempotent (no-op if type already matches).

BEGIN;

ALTER TABLE student_report_cards
  ALTER COLUMN percentage TYPE NUMERIC(5,2),
  ALTER COLUMN attendance_percentage TYPE NUMERIC(5,2),
  ALTER COLUMN grade_point TYPE NUMERIC(4,2);

-- VERIFICATION
DO $$
DECLARE
  v_pct TEXT;
  v_att TEXT;
  v_gp TEXT;
BEGIN
  SELECT data_type || '(' || numeric_precision || ',' || numeric_scale || ')' INTO v_pct
  FROM information_schema.columns WHERE table_schema='public' AND table_name='student_report_cards' AND column_name='percentage';
  SELECT data_type || '(' || numeric_precision || ',' || numeric_scale || ')' INTO v_att
  FROM information_schema.columns WHERE table_schema='public' AND table_name='student_report_cards' AND column_name='attendance_percentage';
  SELECT data_type || '(' || numeric_precision || ',' || numeric_scale || ')' INTO v_gp
  FROM information_schema.columns WHERE table_schema='public' AND table_name='student_report_cards' AND column_name='grade_point';

  RAISE NOTICE '===== VERIFY: 20260220201016_update_report_card_templates_numeric.sql =====';
  RAISE NOTICE 'percentage type           : % (expected numeric(5,2))', v_pct;
  RAISE NOTICE 'attendance_percentage type : % (expected numeric(5,2))', v_att;
  RAISE NOTICE 'grade_point type          : % (expected numeric(4,2))', v_gp;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;