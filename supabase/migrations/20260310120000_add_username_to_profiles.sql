-- Add username column to profiles for direct login handle storage.
-- Combined with school_id, this gives multi-tenant uniqueness without
-- needing to reverse-engineer the Supabase dummy email.

ALTER TABLE "public"."profiles"
    ADD COLUMN IF NOT EXISTS "username" character varying(50);

-- Partial unique index: username must be unique within a school,
-- but NULL usernames (legacy rows) are allowed without conflict.
CREATE UNIQUE INDEX IF NOT EXISTS "uq_profiles_username_school"
    ON "public"."profiles" ("username", "school_id")
    WHERE "username" IS NOT NULL;

-- Plain index for fast lookups by username within a school
CREATE INDEX IF NOT EXISTS "ix_profiles_username"
    ON "public"."profiles" ("username");

COMMENT ON COLUMN "public"."profiles"."username"
    IS 'Login handle — unique per school; NULL for legacy rows created before this column existed';
