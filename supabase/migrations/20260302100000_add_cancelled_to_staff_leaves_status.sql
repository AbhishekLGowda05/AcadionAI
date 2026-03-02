-- Add 'cancelled' to the staff_leaves status CHECK constraint
-- Required for the cancel leave endpoint (POST /api/v1/hr/leaves/:id/cancel)

BEGIN;

ALTER TABLE public.staff_leaves DROP CONSTRAINT IF EXISTS staff_leaves_status_check;

ALTER TABLE public.staff_leaves ADD CONSTRAINT staff_leaves_status_check
  CHECK (status::text = ANY (ARRAY['pending', 'approved', 'rejected', 'cancelled']::text[]));

-- VERIFICATION
DO $$
DECLARE
  v_con BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'staff_leaves_status_check') INTO v_con;

  RAISE NOTICE '===== VERIFY: 20260302100000_add_cancelled_to_staff_leaves_status.sql =====';
  RAISE NOTICE 'staff_leaves_status_check exists: % (expected true)', v_con;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
