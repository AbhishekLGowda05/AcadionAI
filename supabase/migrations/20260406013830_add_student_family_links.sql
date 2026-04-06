-- ============================================================================
-- Migration: Gap 13 — Sibling Discount Automation
-- File:      20260328_002_add_student_family_links.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration creates
-- ----------------------------
-- student_family_links
--   Links multiple students to a shared family_id (UUID).
--   Multiple students from the same family share the same family_id.
--   One row per student. UNIQUE (school_id, student_id).
--
-- Purpose
-- -------
-- Schools give 10% off tuition to the second child and 20% off to the third
-- child of the same family. Currently discounts must be manually assigned
-- per student. SiblingDiscountService automates this using family links.
--
-- Design decisions
-- ----------------
-- 1. family_id is a UUID — chosen by admin at link time (or auto-generated).
--    Multiple students can share the same family_id.
--
-- 2. UNIQUE (school_id, student_id) — each student can belong to only ONE
--    family group per school. You cannot split a child across two families.
--
-- 3. sibling_rank — set by SiblingDiscountService based on admission_date
--    order within the family. Rank 1 = first/eldest enrolled student.
--    Rank 2 = second, Rank 3 = third, etc.
--    Updated atomically when a new sibling is linked.
--
-- 4. Finance records are never hard-deleted.
--    is_active = FALSE for removing a student from a family group.
--
-- Auto-discount assignment flow (SiblingDiscountService):
--   1. Admin calls POST /students/{id}/family-link {family_id}
--   2. Service counts active siblings in same family+school
--   3. Assigns sibling_rank based on earliest admission_date
--   4. Looks up school's sibling discount config
--      (school_sibling_discount_settings table or uses passed discount_ids)
--   5. Assigns StudentFeeDiscount to new student for their rank
--   6. Re-evaluates and possibly updates ALL siblings' ranks
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. student_family_links
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.student_family_links (
    id                  BIGSERIAL       PRIMARY KEY,

    school_id           INTEGER         NOT NULL
                                        REFERENCES public.schools(school_id)
                                        ON DELETE CASCADE,
    student_id          INTEGER         NOT NULL
                                        REFERENCES public.students(student_id)
                                        ON DELETE CASCADE,

    -- UUID shared by all students in the same family
    -- Admin supplies this or the service generates it
    family_id           UUID            NOT NULL,

    -- Sibling rank within this school (1=first enrolled, 2=second, etc.)
    -- Updated atomically when any sibling is added/removed
    sibling_rank        SMALLINT        NOT NULL DEFAULT 1,

    -- Family-level metadata (optional)
    family_name         VARCHAR(100)    NULL,

    -- Soft-delete (never hard-delete)
    is_active           BOOLEAN         NOT NULL DEFAULT TRUE,

    -- Audit
    created_by          UUID            NULL
                                        REFERENCES public.profiles(user_id)
                                        ON DELETE SET NULL,
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- One student per family per school (no duplicate family memberships)
    CONSTRAINT uq_student_family_school
        UNIQUE (school_id, student_id),

    -- Rank must be positive
    CONSTRAINT ck_sibling_rank
        CHECK (sibling_rank >= 1 AND sibling_rank <= 20)
);

COMMENT ON TABLE public.student_family_links IS
    'Links students to a shared family_id for sibling discount automation. '
    'sibling_rank = 1 for first enrolled child, 2 for second, etc. '
    'SiblingDiscountService auto-assigns fee discounts based on rank.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. school_sibling_discount_config
-- ─────────────────────────────────────────────────────────────────────────────
-- Per-school configuration: which discount applies at each sibling rank
CREATE TABLE IF NOT EXISTS public.school_sibling_discount_config (
    id                  BIGSERIAL       PRIMARY KEY,

    school_id           INTEGER         NOT NULL
                                        REFERENCES public.schools(school_id)
                                        ON DELETE CASCADE,

    -- Sibling rank this row applies to (2 = second child, 3 = third, etc.)
    -- Rank 1 never gets a sibling discount (first child pays full)
    sibling_rank        SMALLINT        NOT NULL,

    -- The discount to apply (references existing discounts table)
    discount_id         INTEGER         NOT NULL
                                        REFERENCES public.discounts(id)
                                        ON DELETE RESTRICT,

    is_active           BOOLEAN         NOT NULL DEFAULT TRUE,
    created_by          UUID            NULL
                                        REFERENCES public.profiles(user_id)
                                        ON DELETE SET NULL,
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_sibling_rank_per_school
        UNIQUE (school_id, sibling_rank),
    CONSTRAINT ck_sibling_rank_config
        CHECK (sibling_rank >= 2)   -- Only rank 2+ get sibling discounts
);

COMMENT ON TABLE public.school_sibling_discount_config IS
    'Maps sibling rank → discount_id for each school. '
    'Rank 1 never gets a sibling discount. '
    'Rank 2 → e.g. 10% off tuition, Rank 3 → 20% off tuition.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Look up all active siblings in a family
CREATE INDEX IF NOT EXISTS ix_family_links_family_id
    ON public.student_family_links (family_id, school_id)
    WHERE is_active = TRUE;

-- Look up a student's family membership
CREATE INDEX IF NOT EXISTS ix_family_links_student
    ON public.student_family_links (student_id, school_id);

-- Discount config lookup
CREATE INDEX IF NOT EXISTS ix_sibling_config_school
    ON public.school_sibling_discount_config (school_id, sibling_rank)
    WHERE is_active = TRUE;

COMMIT;