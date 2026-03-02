-- Add soft-delete columns to the teachers table.
-- The SQLAlchemy Teacher model inherits SoftDeleteMixin which declares
-- is_deleted and deleted_at, but the original CREATE TABLE never included them.
-- This caused: sqlalchemy.exc.ProgrammingError: column teachers.is_deleted does not exist

BEGIN;

ALTER TABLE "public"."teachers"
    ADD COLUMN IF NOT EXISTS "is_deleted" boolean NOT NULL DEFAULT false;

ALTER TABLE "public"."teachers"
    ADD COLUMN IF NOT EXISTS "deleted_at" timestamp with time zone;

-- Optional: index for efficient filtering of non-deleted teachers
CREATE INDEX IF NOT EXISTS "idx_teachers_is_deleted"
    ON "public"."teachers" ("is_deleted");

COMMENT ON COLUMN "public"."teachers"."is_deleted" IS 'Soft-delete flag — true means the record is logically deleted';
COMMENT ON COLUMN "public"."teachers"."deleted_at" IS 'Timestamp when the record was soft-deleted';

-- VERIFICATION
DO $$
DECLARE
  v_is_deleted BOOLEAN;
  v_deleted_at BOOLEAN;
  v_idx BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='teachers' AND column_name='is_deleted') INTO v_is_deleted;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='teachers' AND column_name='deleted_at') INTO v_deleted_at;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND indexname='idx_teachers_is_deleted') INTO v_idx;

  RAISE NOTICE '===== VERIFY: 20260302000000_add_soft_delete_to_teachers.sql =====';
  RAISE NOTICE 'teachers.is_deleted exists       : % (expected true)', v_is_deleted;
  RAISE NOTICE 'teachers.deleted_at exists       : % (expected true)', v_deleted_at;
  RAISE NOTICE 'idx_teachers_is_deleted exists   : % (expected true)', v_idx;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
