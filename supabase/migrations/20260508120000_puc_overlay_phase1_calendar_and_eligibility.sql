-- -- =============================================================================
-- -- PUC Overlay Phase 1: Calendar System + Eligibility Override
-- -- Migration: 20260508120000_puc_overlay_phase1_calendar_and_eligibility.sql
-- -- =============================================================================
-- --
-- -- Changes:
-- --   1. Create puc_calendar_event_type enum
-- --   2. Create puc_calendar_events table
-- --   3. Add updated_at trigger for puc_calendar_events
-- --   4. Enable RLS on puc_calendar_events
-- --   5. Rename puc_eligibility_snapshots.is_eligible → computed_eligible
-- --   6. Add override columns: overridden_eligible, override_reason, override_by
-- --   7. Add generated stored column is_eligible = COALESCE(overridden_eligible, computed_eligible)
-- --
-- -- Backward compatibility:
-- --   The generated column is_eligible ensures all existing queries, filters,
-- --   and response schemas continue to work without modification.
-- -- =============================================================================

-- BEGIN;

-- -- =============================================================================
-- -- SECTION 1: Calendar Event Type Enum
-- -- =============================================================================

-- DO $$ BEGIN
--     CREATE TYPE puc_calendar_event_type AS ENUM ('holiday', 'partial', 'special');
-- EXCEPTION WHEN duplicate_object THEN
--     RAISE NOTICE 'Type puc_calendar_event_type already exists, skipping.';
-- END $$;


-- -- =============================================================================
-- -- SECTION 2: puc_calendar_events Table
-- -- =============================================================================

-- CREATE TABLE IF NOT EXISTS puc_calendar_events (
--     event_id         BIGSERIAL                  PRIMARY KEY,
--     school_id        INTEGER                    NOT NULL
--                          REFERENCES schools(school_id) ON DELETE CASCADE,
--     academic_year_id INTEGER                    NOT NULL
--                          REFERENCES academic_years(id) ON DELETE CASCADE,
--     event_date       DATE                       NOT NULL,
--     event_type       puc_calendar_event_type    NOT NULL DEFAULT 'holiday',
--     description      TEXT,
--     is_active        BOOLEAN                    NOT NULL DEFAULT TRUE,
--     created_at       TIMESTAMPTZ                NOT NULL DEFAULT NOW(),
--     updated_at       TIMESTAMPTZ                NOT NULL DEFAULT NOW()
-- );

-- -- Indexes
-- CREATE INDEX IF NOT EXISTS idx_puc_cal_school_year
--     ON puc_calendar_events(school_id, academic_year_id);

-- CREATE INDEX IF NOT EXISTS idx_puc_cal_school_date
--     ON puc_calendar_events(school_id, event_date);

-- -- One event type per school per date (e.g. two HOLIDAYs on same date is invalid)
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_puc_cal_school_date_type
--     ON puc_calendar_events(school_id, event_date, event_type);


-- -- =============================================================================
-- -- SECTION 3: updated_at Trigger for puc_calendar_events
-- -- =============================================================================

-- CREATE OR REPLACE FUNCTION set_updated_at_puc_calendar_events()
-- RETURNS TRIGGER AS $$
-- BEGIN
--     NEW.updated_at = NOW();
--     RETURN NEW;
-- END;
-- $$ LANGUAGE plpgsql;

-- DROP TRIGGER IF EXISTS trg_updated_at_puc_calendar_events ON puc_calendar_events;
-- CREATE TRIGGER trg_updated_at_puc_calendar_events
--     BEFORE UPDATE ON puc_calendar_events
--     FOR EACH ROW EXECUTE FUNCTION set_updated_at_puc_calendar_events();


-- -- =============================================================================
-- -- SECTION 4: Row Level Security for puc_calendar_events
-- -- =============================================================================

-- ALTER TABLE puc_calendar_events ENABLE ROW LEVEL SECURITY;

-- DO $$ BEGIN
--     IF NOT EXISTS (
--         SELECT 1 FROM pg_policies
--         WHERE tablename = 'puc_calendar_events'
--           AND policyname = 'puc_calendar_events_school_isolation'
--     ) THEN
--         CREATE POLICY puc_calendar_events_school_isolation ON puc_calendar_events
--             USING (school_id = (current_setting('app.current_school_id', true))::int);
--     END IF;
-- END $$;

-- GRANT ALL ON puc_calendar_events TO anon, authenticated, service_role;
-- GRANT USAGE, SELECT ON SEQUENCE puc_calendar_events_event_id_seq TO anon, authenticated, service_role;


-- -- =============================================================================
-- -- SECTION 5: Eligibility Override Columns
-- -- =============================================================================

-- -- 5a. Rename is_eligible → computed_eligible
-- --     Only rename if the column is still called 'is_eligible' (idempotent).
-- DO $$ BEGIN
--     IF EXISTS (
--         SELECT 1 FROM information_schema.columns
--         WHERE table_name = 'puc_eligibility_snapshots'
--           AND column_name = 'is_eligible'
--           AND column_default IS DISTINCT FROM NULL   -- not a generated col
--     ) THEN
--         -- Check that the column is not already generated
--         IF NOT EXISTS (
--             SELECT 1 FROM information_schema.columns
--             WHERE table_name = 'puc_eligibility_snapshots'
--               AND column_name = 'is_eligible'
--               AND is_generated = 'ALWAYS'
--         ) THEN
--             ALTER TABLE puc_eligibility_snapshots
--                 RENAME COLUMN is_eligible TO computed_eligible;
--             RAISE NOTICE 'Renamed is_eligible to computed_eligible.';
--         END IF;
--     ELSE
--         RAISE NOTICE 'Column is_eligible not found (possibly already renamed), skipping.';
--     END IF;
-- END $$;

-- -- 5b. Add overridden_eligible (nullable boolean — NULL = no override)
-- ALTER TABLE puc_eligibility_snapshots
--     ADD COLUMN IF NOT EXISTS overridden_eligible BOOLEAN;

-- -- 5c. Add override_reason (free-text explanation required when overriding)
-- ALTER TABLE puc_eligibility_snapshots
--     ADD COLUMN IF NOT EXISTS override_reason TEXT;

-- -- 5d. Add override_by (UUID FK to profiles — who performed the override)
-- ALTER TABLE puc_eligibility_snapshots
--     ADD COLUMN IF NOT EXISTS override_by UUID
--         REFERENCES profiles(user_id) ON DELETE SET NULL;

-- -- 5e. Add is_eligible as a generated stored column (backward compatibility)
-- --     = COALESCE(overridden_eligible, computed_eligible)
-- --     Existing rows: overridden_eligible IS NULL → is_eligible = computed_eligible (unchanged)
-- --     Overridden rows: is_eligible = overridden_eligible
-- DO $$ BEGIN
--     IF NOT EXISTS (
--         SELECT 1 FROM information_schema.columns
--         WHERE table_name = 'puc_eligibility_snapshots'
--           AND column_name = 'is_eligible'
--     ) THEN
--         ALTER TABLE puc_eligibility_snapshots
--             ADD COLUMN is_eligible BOOLEAN
--                 GENERATED ALWAYS AS (COALESCE(overridden_eligible, computed_eligible)) STORED;
--         RAISE NOTICE 'Added generated column is_eligible.';
--     ELSE
--         RAISE NOTICE 'Column is_eligible already exists, skipping.';
--     END IF;
-- END $$;

-- COMMIT;
