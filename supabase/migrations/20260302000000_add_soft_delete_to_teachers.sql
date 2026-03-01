-- Add soft-delete columns to the teachers table.
-- The SQLAlchemy Teacher model inherits SoftDeleteMixin which declares
-- is_deleted and deleted_at, but the original CREATE TABLE never included them.
-- This caused: sqlalchemy.exc.ProgrammingError: column teachers.is_deleted does not exist

ALTER TABLE "public"."teachers"
    ADD COLUMN "is_deleted" boolean NOT NULL DEFAULT false;

ALTER TABLE "public"."teachers"
    ADD COLUMN "deleted_at" timestamp with time zone;

-- Optional: index for efficient filtering of non-deleted teachers
CREATE INDEX IF NOT EXISTS "idx_teachers_is_deleted"
    ON "public"."teachers" ("is_deleted");

COMMENT ON COLUMN "public"."teachers"."is_deleted" IS 'Soft-delete flag — true means the record is logically deleted';
COMMENT ON COLUMN "public"."teachers"."deleted_at" IS 'Timestamp when the record was soft-deleted';
