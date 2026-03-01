-- Add 'cancelled' to the staff_leaves status CHECK constraint
-- Required for the cancel leave endpoint (POST /api/v1/hr/leaves/:id/cancel)

ALTER TABLE public.staff_leaves DROP CONSTRAINT staff_leaves_status_check;

ALTER TABLE public.staff_leaves ADD CONSTRAINT staff_leaves_status_check
  CHECK (status::text = ANY (ARRAY['pending', 'approved', 'rejected', 'cancelled']::text[]));
