-- ============================================================
-- Migration: 20260404100000_communication_module_enhancement
-- Description: Enhance announcements table + add message_reactions
--              + add tickets system (tickets, ticket_messages,
--              ticket_participants)
-- Author: AcadionAI Backend
-- Date: 2026-04-04
-- Safe: NO destructive operations. All ALTER TABLE adds only.
-- ============================================================


-- ============================================================
-- SECTION 1: ENHANCE announcements TABLE
-- ============================================================
-- The announcements table already has:
--   target_audience CHECK('all','students','parents','teachers','staff')
--   attachment_urls TEXT[]
--   is_active, requires_approval, approval_status, etc.
--
-- We ADD:
--   class_id         — hard FK to classes(class_id), nullable
--                      used when target_audience = 'students' and
--                      the admin/teacher wants class-specific targeting
--   priority         — already exists as VARCHAR, but we add it if
--                      not present (idempotent guard via DO block)
-- ============================================================

-- 1.1 Add class_id for class-level targeting
-- Nullable: not all announcements are class-specific
ALTER TABLE public.announcements
    ADD COLUMN IF NOT EXISTS class_id INTEGER
        REFERENCES public.classes(class_id)
        ON DELETE SET NULL;

COMMENT ON COLUMN public.announcements.class_id IS
    'When set, restricts this announcement to a specific class. '
    'Populated when target_audience = ''students'' and sender is a teacher. '
    'FK to classes(class_id). ON DELETE SET NULL preserves the announcement '
    'record even if the class is later archived.';

-- 1.2 Add subject_id for subject-level announcements (teacher use case)
-- e.g. "Math assignment due Friday" targeted at class + subject
ALTER TABLE public.announcements
    ADD COLUMN IF NOT EXISTS subject_id INTEGER
        REFERENCES public.subjects(subject_id)
        ON DELETE SET NULL;

COMMENT ON COLUMN public.announcements.subject_id IS
    'Optional subject context for the announcement. '
    'When set alongside class_id, scopes the announcement '
    'to students enrolled in that subject within the class.';

-- 1.3 Add academic_year_id so announcements are year-scoped
-- Critical for multi-year data isolation in reports
ALTER TABLE public.announcements
    ADD COLUMN IF NOT EXISTS academic_year_id INTEGER
        REFERENCES public.academic_years(id)
        ON DELETE SET NULL;

COMMENT ON COLUMN public.announcements.academic_year_id IS
    'Ties the announcement to an academic year. '
    'Enables filtering archived announcements from prior years '
    'without deleting records (legal audit trail).';

-- 1.4 Add reaction_count as a denormalised counter
-- Updated via trigger when message_reactions rows are inserted/deleted.
-- Avoids expensive COUNT(*) queries on every list fetch.
ALTER TABLE public.announcements
    ADD COLUMN IF NOT EXISTS reaction_count INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.announcements.reaction_count IS
    'Denormalised count of total reactions on this announcement. '
    'Maintained by trigger on message_reactions INSERT/DELETE. '
    'Never set this directly from application code.';

-- 1.5 Add view_count — approximate engagement signal, NOT a unique-view counter
-- Incremented by the API layer on every authenticated GET of this announcement.
-- Multiple opens by the same user will inflate this number — this is intentional.
-- Do NOT use this for billing, compliance, or accurate analytics.
-- It is a lightweight engagement proxy only (e.g. "this post got a lot of opens").
-- If accurate unique-view tracking is ever needed, a separate
-- announcement_views table with (announcement_id, user_id, viewed_at) is required.
ALTER TABLE public.announcements
    ADD COLUMN IF NOT EXISTS view_count INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.announcements.view_count IS
    'APPROXIMATE open count. Incremented on every authenticated API fetch — '
    'NOT deduplicated per user. The same user opening the announcement '
    '10 times increments this by 10. Treat as a rough engagement signal only. '
    'Do not use for accurate analytics, billing, or compliance reporting.';


-- ============================================================
-- SECTION 2: INDEXES ON announcements (NEW COLUMNS)
-- ============================================================

-- Index: school_id already has one from base schema, skip.

-- Index on class_id — teachers will frequently query
-- "all announcements for my class"
CREATE INDEX IF NOT EXISTS ix_announcements_class_id
    ON public.announcements(class_id);

COMMENT ON INDEX public.ix_announcements_class_id IS
    'Supports GET /communications/announcements?class_id=X queries. '
    'Used by teacher dashboard to fetch class-specific announcements.';

-- Index on academic_year_id — filter current year announcements
CREATE INDEX IF NOT EXISTS ix_announcements_academic_year_id
    ON public.announcements(academic_year_id);

-- Index on subject_id
CREATE INDEX IF NOT EXISTS ix_announcements_subject_id
    ON public.announcements(subject_id);

-- Composite index: the most common query pattern —
-- "all active announcements for school X in current year, newest first"
CREATE INDEX IF NOT EXISTS ix_announcements_school_year_active
    ON public.announcements(school_id, academic_year_id, is_active, created_at DESC);

COMMENT ON INDEX public.ix_announcements_school_year_active IS
    'Primary list query index. Covers the WHERE school_id=X AND '
    'academic_year_id=Y AND is_active=true ORDER BY created_at DESC pattern '
    'used on every announcement list endpoint.';

-- Partial index: only published announcements (most reads hit published)
CREATE INDEX IF NOT EXISTS ix_announcements_published
    ON public.announcements(school_id, created_at DESC)
    WHERE approval_status = 'published' AND is_active = true;

COMMENT ON INDEX public.ix_announcements_published IS
    'Partial index covering only live/published announcements. '
    'Dramatically smaller than full index — most API reads filter '
    'to published=true anyway.';


-- ============================================================
-- SECTION 3: CREATE message_reactions TABLE
-- ============================================================
-- One row per (user, announcement) reaction.
-- UNIQUE(message_id, user_id) enforces one reaction type per user.
-- To change reaction: UPDATE, not INSERT again.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.message_reactions (
    id              BIGSERIAL PRIMARY KEY,

    -- The announcement being reacted to
    message_id      INTEGER NOT NULL
                        REFERENCES public.announcements(id)
                        ON DELETE CASCADE,

    -- The user who reacted (UUID from auth.users via profiles)
    user_id         UUID NOT NULL
                        REFERENCES public.profiles(user_id)
                        ON DELETE CASCADE,

    -- Multi-tenant isolation key — always from JWT, never user input
    school_id       INTEGER NOT NULL
                        REFERENCES public.schools(school_id)
                        ON DELETE CASCADE,

    -- Free-text reaction field. No CHECK constraint here.
    -- Validation of allowed values ('👍', '❤️', '😮', '😢', '🎉')
    -- is enforced exclusively at the application layer (Pydantic schema).
    -- Reason: a CHECK constraint requires a migration every time a new
    -- reaction type is introduced. The application layer can be updated
    -- and deployed without touching the database.
    -- Max length guard prevents abuse (no emoji is longer than 10 chars).
    reaction        TEXT NOT NULL
                        CHECK (char_length(reaction) BETWEEN 1 AND 10),

    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    -- One reaction type per user per announcement
    CONSTRAINT uq_message_reactions_user_message
        UNIQUE (message_id, user_id)
);

COMMENT ON TABLE public.message_reactions IS
    'Stores emoji reactions to announcements. One row per user per announcement. '
    'Reaction type can be changed via UPDATE (not INSERT). '
    'ON DELETE CASCADE ensures reactions are purged when the announcement is deleted.';

COMMENT ON COLUMN public.message_reactions.reaction IS
    'Free-text emoji reaction. No CHECK constraint — allowed values are '
    'validated at the application layer (Pydantic schema) so new reaction '
    'types can be added via code deployment, not a DB migration. '
    'Max 10 chars enforced via CHECK to prevent abuse. '
    'Current allowed set: 👍 ❤️ 😮 😢 🎉';


-- ============================================================
-- SECTION 4: INDEXES ON message_reactions
-- ============================================================

-- Lookup all reactions for a specific announcement (reaction bar UI)
CREATE INDEX IF NOT EXISTS ix_message_reactions_message_id
    ON public.message_reactions(message_id);

-- Lookup all reactions by a specific user (profile/activity feed)
CREATE INDEX IF NOT EXISTS ix_message_reactions_user_id
    ON public.message_reactions(user_id);

-- Multi-tenant safety index
CREATE INDEX IF NOT EXISTS ix_message_reactions_school_id
    ON public.message_reactions(school_id);


-- ============================================================
-- SECTION 5: TRIGGER — maintain reaction_count on announcements
-- ============================================================
-- After every INSERT or DELETE on message_reactions, atomically
-- update announcements.reaction_count. This avoids COUNT(*) joins
-- on every list query.
-- ============================================================

CREATE OR REPLACE FUNCTION public.fn_update_announcement_reaction_count()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        UPDATE public.announcements
           SET reaction_count = reaction_count + 1
         WHERE id = NEW.message_id;
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        UPDATE public.announcements
           SET reaction_count = GREATEST(reaction_count - 1, 0)
         WHERE id = OLD.message_id;
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION public.fn_update_announcement_reaction_count() IS
    'Trigger function: keeps announcements.reaction_count in sync '
    'with actual row count in message_reactions. GREATEST(..., 0) '
    'prevents negative counts from any edge-case double-delete.';

-- Drop trigger first (idempotent re-run safety)
DROP TRIGGER IF EXISTS trg_announcement_reaction_count
    ON public.message_reactions;

CREATE TRIGGER trg_announcement_reaction_count
    AFTER INSERT OR DELETE ON public.message_reactions
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_update_announcement_reaction_count();

COMMENT ON TRIGGER trg_announcement_reaction_count
    ON public.message_reactions IS
    'Fires after each reaction INSERT or DELETE to keep '
    'announcements.reaction_count accurate without application-level '
    'counters.';


-- ============================================================
-- SECTION 5.5: ticket_number_sequences TABLE + GENERATOR FUNCTION
-- ============================================================
-- ticket_number depends on an atomic counter to prevent race conditions.
-- This mirrors the exact pattern already used for:
--   invoice_number_sequences + generate_invoice_number()
--   voucher_number_sequences  + generate_voucher_number()
--
-- Format: TCK/{academic_year.name}/{LPAD(seq, 6, '0')}
-- Example: TCK/2025-26/000042
--
-- MUST be called within the same transaction as the tickets INSERT.
-- If the outer transaction rolls back, the increment rolls back too.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.ticket_number_sequences (
    id                  SERIAL PRIMARY KEY,

    school_id           INTEGER NOT NULL
                            REFERENCES public.schools(school_id)
                            ON DELETE CASCADE,

    academic_year_id    INTEGER NOT NULL
                            REFERENCES public.academic_years(id)
                            ON DELETE CASCADE,

    -- Customisable prefix. Default 'TCK'. Some schools may prefer 'REQ' or 'QRY'.
    prefix              VARCHAR(10) NOT NULL DEFAULT 'TCK',

    last_sequence       INTEGER NOT NULL DEFAULT 0,

    created_at          TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    -- One sequence row per school per year
    CONSTRAINT uq_ticket_number_sequences
        UNIQUE (school_id, academic_year_id)
);

COMMENT ON TABLE public.ticket_number_sequences IS
    'Running counter for ticket numbers per school per academic year. '
    'Mirrors invoice_number_sequences and voucher_number_sequences patterns. '
    'Incremented atomically by generate_ticket_number() inside a transaction. '
    'Must be initialised (one row inserted) when an academic year is created.';

COMMENT ON COLUMN public.ticket_number_sequences.last_sequence IS
    'Last issued sequence number. Always increment via generate_ticket_number(). '
    'Never update this column directly from application code.';

-- Index for fast sequence row lookup at ticket creation time
CREATE INDEX IF NOT EXISTS ix_ticket_number_sequences_school_year
    ON public.ticket_number_sequences(school_id, academic_year_id);

GRANT ALL ON public.ticket_number_sequences TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.ticket_number_sequences_id_seq TO service_role;
GRANT SELECT ON public.ticket_number_sequences TO authenticated;


-- Atomic ticket number generator function
-- Mirrors generate_invoice_number() already in the database.
-- Call: SELECT generate_ticket_number(:school_id, :academic_year_id)
-- Returns: 'TCK/2025-26/000042'
CREATE OR REPLACE FUNCTION public.generate_ticket_number(
    p_school_id      INTEGER,
    p_academic_year_id INTEGER
)
RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_prefix        TEXT;
    v_last_seq      INTEGER;
    v_new_seq       INTEGER;
    v_year_label    TEXT;
    v_ticket_number TEXT;
BEGIN
    -- Lock the sequence row for this school+year to prevent concurrent
    -- increments generating the same number. The lock is held until
    -- the calling transaction commits or rolls back.
    SELECT prefix, last_sequence
      INTO v_prefix, v_last_seq
      FROM public.ticket_number_sequences
     WHERE school_id        = p_school_id
       AND academic_year_id = p_academic_year_id
       FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'No ticket_number_sequence configured for school_id=% academic_year_id=%. '
            'Ensure academic year setup creates a sequence row.',
            p_school_id, p_academic_year_id;
    END IF;

    -- Increment atomically
    v_new_seq := v_last_seq + 1;

    UPDATE public.ticket_number_sequences
       SET last_sequence = v_new_seq,
           updated_at    = NOW()
     WHERE school_id        = p_school_id
       AND academic_year_id = p_academic_year_id;

    -- Fetch academic year label (e.g. '2025-26') for the formatted number
    SELECT name
      INTO v_year_label
      FROM public.academic_years
     WHERE id = p_academic_year_id;

    -- Format: TCK/2025-26/000042
    v_ticket_number := v_prefix || '/' || v_year_label || '/' || LPAD(v_new_seq::TEXT, 6, '0');

    RETURN v_ticket_number;
END;
$$;

COMMENT ON FUNCTION public.generate_ticket_number(INTEGER, INTEGER) IS
    'Atomically reserves the next ticket number for a school+academic year. '
    'Uses SELECT FOR UPDATE on ticket_number_sequences to prevent race conditions '
    'when concurrent tickets are created simultaneously. '
    'MUST be called within the same transaction as the tickets INSERT — '
    'if the transaction rolls back, the sequence increment rolls back too, '
    'preventing gaps. Returns formatted string: TCK/2025-26/000042.';


-- Structured two-way communication between parents/students
-- and school staff. Separate from announcements (which is one-way
-- broadcast). Modelled after the existing issues table but
-- purpose-built for parent↔school communication.
-- ============================================================

-- ENUM for ticket status lifecycle
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type WHERE typname = 'ticket_status'
    ) THEN
        CREATE TYPE public.ticket_status AS ENUM (
            'open',
            'in_progress',
            'waiting_on_parent',
            'waiting_on_school',
            'resolved',
            'closed'
        );
    END IF;
END
$$;

COMMENT ON TYPE public.ticket_status IS
    'Lifecycle states for parent↔school communication tickets. '
    'waiting_on_parent / waiting_on_school makes it clear whose '
    'turn it is to respond — critical for SLA tracking.';

-- ENUM for ticket priority
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type WHERE typname = 'ticket_priority'
    ) THEN
        CREATE TYPE public.ticket_priority AS ENUM (
            'low',
            'medium',
            'high',
            'urgent'
        );
    END IF;
END
$$;

-- ENUM for ticket category type
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type WHERE typname = 'ticket_category_type'
    ) THEN
        CREATE TYPE public.ticket_category_type AS ENUM (
            'academic',         -- marks, homework, syllabus
            'fees',             -- payment queries, receipts
            'attendance',       -- absence explanations
            'transport',        -- bus/route queries
            'behaviour',        -- disciplinary concerns
            'health',           -- medical/nurse queries
            'general'           -- catch-all
        );
    END IF;
END
$$;


CREATE TABLE IF NOT EXISTS public.tickets (
    id                  BIGSERIAL PRIMARY KEY,

    -- Multi-tenant isolation — always sourced from JWT
    school_id           INTEGER NOT NULL
                            REFERENCES public.schools(school_id)
                            ON DELETE CASCADE,

    -- Human-readable ticket number: TCK/2025-26/000042
    -- Generated by application layer (same pattern as invoice numbers)
    ticket_number       VARCHAR(50) NOT NULL,

    -- Subject line of the ticket
    title               TEXT NOT NULL
                            CHECK (char_length(title) BETWEEN 5 AND 255),

    -- Category for routing and reporting
    category            public.ticket_category_type NOT NULL DEFAULT 'general',

    -- Who raised the ticket (parent, student, or teacher)
    created_by          UUID NOT NULL
                            REFERENCES public.profiles(user_id)
                            ON DELETE RESTRICT,

    -- Who the ticket is assigned to (teacher, admin, accountant, etc.)
    -- NULL = unassigned (sits in school inbox)
    assigned_to         UUID
                            REFERENCES public.profiles(user_id)
                            ON DELETE SET NULL,

    -- Student this ticket is about (optional — for parent tickets)
    student_id          INTEGER
                            REFERENCES public.students(student_id)
                            ON DELETE SET NULL,

    -- Academic year context
    academic_year_id    INTEGER
                            REFERENCES public.academic_years(id)
                            ON DELETE SET NULL,

    priority            public.ticket_priority NOT NULL DEFAULT 'medium',

    status              public.ticket_status NOT NULL DEFAULT 'open',

    -- SLA deadline — set by backend based on category + priority
    -- e.g. fees/urgent = 4h, general/low = 5 days
    sla_due_at          TIMESTAMP WITH TIME ZONE,

    -- When the ticket was first responded to by school staff
    first_response_at   TIMESTAMP WITH TIME ZONE,

    -- When status moved to 'resolved'
    resolved_at         TIMESTAMP WITH TIME ZONE,

    -- Who resolved it
    resolved_by         UUID
                            REFERENCES public.profiles(user_id)
                            ON DELETE SET NULL,

    -- Internal note from resolver
    resolution_summary  TEXT,

    -- Parent/creator satisfaction rating after resolution (1-5)
    rating              SMALLINT CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5)),

    -- Soft close: ticket cannot be reopened after this
    is_locked           BOOLEAN NOT NULL DEFAULT FALSE,

    created_at          TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    -- Ticket numbers unique per school (not globally)
    CONSTRAINT uq_tickets_number_per_school
        UNIQUE (school_id, ticket_number)
);

COMMENT ON TABLE public.tickets IS
    'Structured two-way communication tickets between parents/students '
    'and school staff. Separate from announcements (one-way broadcast). '
    'Each ticket has a thread of messages in ticket_messages. '
    'Participants (who can view/reply) tracked in ticket_participants.';

COMMENT ON COLUMN public.tickets.ticket_number IS
    'Human-readable number: TCK/2025-26/000042. '
    'Generated by application layer using same atomic sequence pattern '
    'as invoice_number_sequences. Unique per school.';

COMMENT ON COLUMN public.tickets.sla_due_at IS
    'SLA deadline set at ticket creation based on category + priority matrix. '
    'Backend scheduler checks overdue tickets and escalates. '
    'NULL = no SLA configured for this category/priority combo.';

COMMENT ON COLUMN public.tickets.first_response_at IS
    'Timestamp of first reply by a school staff member. '
    'NULL until staff responds. Used to compute first-response-time KPI.';

COMMENT ON COLUMN public.tickets.is_locked IS
    'When TRUE, ticket is permanently closed and cannot be reopened. '
    'Set automatically 7 days after status=resolved if no reopen request.';


-- ============================================================
-- SECTION 7: INDEXES ON tickets
-- ============================================================

-- Primary list query: all open tickets for a school
CREATE INDEX IF NOT EXISTS ix_tickets_school_status
    ON public.tickets(school_id, status, created_at DESC);

COMMENT ON INDEX public.ix_tickets_school_status IS
    'Covers the admin inbox query: all tickets for school X '
    'filtered by status, newest first.';

-- Assigned staff inbox: what tickets are assigned to me
CREATE INDEX IF NOT EXISTS ix_tickets_assigned_to
    ON public.tickets(assigned_to, status)
    WHERE assigned_to IS NOT NULL;

-- Parent/student: all my tickets
CREATE INDEX IF NOT EXISTS ix_tickets_created_by
    ON public.tickets(created_by, created_at DESC);

-- SLA monitoring: find tickets approaching SLA breach
CREATE INDEX IF NOT EXISTS ix_tickets_sla_due_at
    ON public.tickets(school_id, sla_due_at)
    WHERE status NOT IN ('resolved', 'closed');

COMMENT ON INDEX public.ix_tickets_sla_due_at IS
    'Partial index for SLA breach monitoring job. '
    'Only indexes open/in-progress tickets — resolved tickets '
    'are excluded to keep the index small.';

-- Category + school for reporting
CREATE INDEX IF NOT EXISTS ix_tickets_school_category
    ON public.tickets(school_id, category);

-- Student context lookup
CREATE INDEX IF NOT EXISTS ix_tickets_student_id
    ON public.tickets(student_id)
    WHERE student_id IS NOT NULL;

-- Academic year scoping
CREATE INDEX IF NOT EXISTS ix_tickets_academic_year_id
    ON public.tickets(school_id, academic_year_id);


-- ============================================================
-- SECTION 8: CREATE ticket_messages TABLE
-- ============================================================
-- Threaded messages within a ticket.
-- Each row is one message in the conversation.
-- Supports attachments (R2 URLs), internal staff notes,
-- and system-generated messages (status changes).
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type WHERE typname = 'ticket_message_type'
    ) THEN
        CREATE TYPE public.ticket_message_type AS ENUM (
            'user_message',     -- normal reply from parent or staff
            'internal_note',    -- staff-only note, not visible to parent
            'system_event'      -- auto-generated: "Ticket assigned to X"
        );
    END IF;
END
$$;

COMMENT ON TYPE public.ticket_message_type IS
    'Distinguishes visible messages from internal staff notes and '
    'system-generated audit events within a ticket thread.';


CREATE TABLE IF NOT EXISTS public.ticket_messages (
    id                  BIGSERIAL PRIMARY KEY,

    -- The ticket this message belongs to
    ticket_id           BIGINT NOT NULL
                            REFERENCES public.tickets(id)
                            ON DELETE CASCADE,

    -- Multi-tenant key (denormalised for RLS and fast queries)
    school_id           INTEGER NOT NULL
                            REFERENCES public.schools(school_id)
                            ON DELETE CASCADE,

    -- Who sent this message (NULL for system_event type)
    sender_id           UUID
                            REFERENCES public.profiles(user_id)
                            ON DELETE SET NULL,

    message_type        public.ticket_message_type NOT NULL DEFAULT 'user_message',

    -- The actual message body
    message             TEXT NOT NULL
                            CHECK (char_length(message) BETWEEN 1 AND 5000),

    -- Cloudflare R2 URLs for attachments (images, PDFs, etc.)
    -- Max 5 attachments per message enforced at application layer
    attachment_urls     TEXT[],

    -- TRUE when message has been read by the other party
    -- For parent messages: read by school staff
    -- For staff messages: read by parent
    is_read             BOOLEAN NOT NULL DEFAULT FALSE,
    read_at             TIMESTAMP WITH TIME ZONE,

    -- For system_event messages: machine-readable event type
    -- e.g. 'ticket_assigned', 'status_changed_to_resolved'
    event_type          VARCHAR(100),

    -- Metadata for system events (JSON blob)
    -- e.g. {"old_status": "open", "new_status": "in_progress", "assigned_to": "uuid"}
    event_metadata      JSONB,

    created_at          TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()

    -- No updated_at: messages are immutable after creation
    -- (edit is a new message; audit trail must be preserved)
);

COMMENT ON TABLE public.ticket_messages IS
    'Threaded messages within a ticket. Immutable after creation — '
    'no UPDATE on message body (legal audit trail). '
    'internal_note type is only visible to school staff (enforced at API layer). '
    'system_event type is auto-generated by backend on status changes.';

COMMENT ON COLUMN public.ticket_messages.attachment_urls IS
    'Array of Cloudflare R2 presigned URLs. Max 5 per message. '
    'Enforcement at application layer. R2 keys stored here as full URLs '
    'for simplicity; presigning happens at read time if needed.';

COMMENT ON COLUMN public.ticket_messages.event_metadata IS
    'JSON metadata for system_event messages. '
    'e.g. {"old_status": "open", "new_status": "in_progress"}. '
    'NULL for user_message and internal_note types.';


-- ============================================================
-- SECTION 9: INDEXES ON ticket_messages
-- ============================================================

-- Primary: fetch all messages for a ticket in order
CREATE INDEX IF NOT EXISTS ix_ticket_messages_ticket_id
    ON public.ticket_messages(ticket_id, created_at ASC);

COMMENT ON INDEX public.ix_ticket_messages_ticket_id IS
    'Primary access pattern: load full thread for a ticket. '
    'ASC order matches chronological display in UI.';

-- Unread count badge: how many unread messages per ticket
CREATE INDEX IF NOT EXISTS ix_ticket_messages_unread
    ON public.ticket_messages(ticket_id, is_read)
    WHERE is_read = FALSE;

COMMENT ON INDEX public.ix_ticket_messages_unread IS
    'Partial index for unread message count queries. '
    'Only indexes unread messages — drastically smaller than full index.';

-- School-level audit: all messages for a school
CREATE INDEX IF NOT EXISTS ix_ticket_messages_school_id
    ON public.ticket_messages(school_id, created_at DESC);

-- Sender lookup (parent activity history)
CREATE INDEX IF NOT EXISTS ix_ticket_messages_sender_id
    ON public.ticket_messages(sender_id)
    WHERE sender_id IS NOT NULL;


-- ============================================================
-- SECTION 10: CREATE ticket_participants TABLE
-- ============================================================
-- Defines who can view and reply to a ticket.
-- Controls visibility and notification targeting.
-- A ticket creator is always a participant (added on creation).
-- Staff can be added as participants when assigned or CC'd.
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type WHERE typname = 'ticket_participant_role'
    ) THEN
        CREATE TYPE public.ticket_participant_role AS ENUM (
            'creator',      -- parent/student who opened the ticket
            'assignee',     -- primary school staff handling it
            'observer',     -- CC'd; can view but not reply
            'collaborator'  -- school staff who can also reply
        );
    END IF;
END
$$;


CREATE TABLE IF NOT EXISTS public.ticket_participants (
    id              BIGSERIAL PRIMARY KEY,

    ticket_id       BIGINT NOT NULL
                        REFERENCES public.tickets(id)
                        ON DELETE CASCADE,

    user_id         UUID NOT NULL
                        REFERENCES public.profiles(user_id)
                        ON DELETE CASCADE,

    school_id       INTEGER NOT NULL
                        REFERENCES public.schools(school_id)
                        ON DELETE CASCADE,

    participant_role public.ticket_participant_role NOT NULL DEFAULT 'observer',

    -- When the participant was added (could be after ticket creation)
    added_at        TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    -- Who added this participant (NULL = system on ticket creation)
    added_by        UUID
                        REFERENCES public.profiles(user_id)
                        ON DELETE SET NULL,

    -- Soft remove: participant removed but row kept for audit trail
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    removed_at      TIMESTAMP WITH TIME ZONE,

    -- One row per participant per ticket (active constraint)
    CONSTRAINT uq_ticket_participants_user_ticket
        UNIQUE (ticket_id, user_id)
);

COMMENT ON TABLE public.ticket_participants IS
    'Controls who can see and reply to a ticket. '
    'creator = parent/student who opened it. '
    'assignee = primary staff handler. '
    'collaborator = additional staff who can reply. '
    'observer = CC''d users (view only). '
    'is_active = FALSE used instead of DELETE to preserve audit trail.';

COMMENT ON COLUMN public.ticket_participants.is_active IS
    'Soft remove flag. When FALSE, participant can no longer view/reply '
    'but the row is kept for audit (who was involved). '
    'Never hard-delete ticket_participants.';


-- ============================================================
-- SECTION 11: INDEXES ON ticket_participants
-- ============================================================

-- Primary: all participants for a ticket (notification fanout)
CREATE INDEX IF NOT EXISTS ix_ticket_participants_ticket_id
    ON public.ticket_participants(ticket_id)
    WHERE is_active = TRUE;

COMMENT ON INDEX public.ix_ticket_participants_ticket_id IS
    'Used when sending notifications to all active ticket participants. '
    'Partial index on is_active=TRUE keeps it lean.';

-- Reverse lookup: all tickets a user is part of (inbox view)
CREATE INDEX IF NOT EXISTS ix_ticket_participants_user_id
    ON public.ticket_participants(user_id, ticket_id)
    WHERE is_active = TRUE;

COMMENT ON INDEX public.ix_ticket_participants_user_id IS
    'Supports "my tickets" inbox query: all active tickets '
    'where user_id = current user.';

-- School-level
CREATE INDEX IF NOT EXISTS ix_ticket_participants_school_id
    ON public.ticket_participants(school_id);


-- ============================================================
-- SECTION 12: updated_at TRIGGER FOR tickets
-- ============================================================
-- tickets.updated_at must be refreshed whenever a ticket_message
-- is added, or the ticket itself is updated. This allows the inbox
-- to sort by "last activity" correctly.
-- ============================================================

CREATE OR REPLACE FUNCTION public.fn_update_ticket_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    -- When a new message is added, bump the parent ticket's updated_at
    IF TG_TABLE_NAME = 'ticket_messages' THEN
        UPDATE public.tickets
           SET updated_at = NOW()
         WHERE id = NEW.ticket_id;
    END IF;

    -- When the ticket row itself changes
    IF TG_TABLE_NAME = 'tickets' THEN
        NEW.updated_at = NOW();
    END IF;

    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION public.fn_update_ticket_updated_at() IS
    'Keeps tickets.updated_at current whenever a message is added '
    'or the ticket itself is modified. Enables correct "last activity" '
    'sorting in inbox views.';

-- Trigger on tickets table itself (standard updated_at pattern)
DROP TRIGGER IF EXISTS trg_tickets_updated_at ON public.tickets;
CREATE TRIGGER trg_tickets_updated_at
    BEFORE UPDATE ON public.tickets
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_update_ticket_updated_at();

-- Trigger on ticket_messages: bump parent ticket's updated_at
DROP TRIGGER IF EXISTS trg_ticket_messages_bump_ticket ON public.ticket_messages;
CREATE TRIGGER trg_ticket_messages_bump_ticket
    AFTER INSERT ON public.ticket_messages
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_update_ticket_updated_at();


-- ============================================================
-- SECTION 13: ROW LEVEL SECURITY
-- ============================================================
-- Enable RLS on all new tables. Policies enforce that users
-- can only access records from their own school.
-- Application layer enforces finer-grained role checks.
-- ============================================================

ALTER TABLE public.message_reactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ticket_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ticket_participants ENABLE ROW LEVEL SECURITY;

-- ---- message_reactions RLS ----

DROP POLICY IF EXISTS rls_message_reactions_school_isolation ON public.message_reactions;
CREATE POLICY rls_message_reactions_school_isolation
    ON public.message_reactions
    FOR ALL
    USING (
        school_id = (
            SELECT school_id FROM public.profiles
             WHERE user_id = auth.uid()
        )
    );

-- ---- tickets RLS ----

DROP POLICY IF EXISTS rls_tickets_school_isolation ON public.tickets;
CREATE POLICY rls_tickets_school_isolation
    ON public.tickets
    FOR ALL
    USING (
        school_id = (
            SELECT school_id FROM public.profiles
             WHERE user_id = auth.uid()
        )
    );

-- ---- ticket_messages RLS ----

DROP POLICY IF EXISTS rls_ticket_messages_school_isolation ON public.ticket_messages;
CREATE POLICY rls_ticket_messages_school_isolation
    ON public.ticket_messages
    FOR ALL
    USING (
        school_id = (
            SELECT school_id FROM public.profiles
             WHERE user_id = auth.uid()
        )
    );

-- ---- ticket_participants RLS ----

DROP POLICY IF EXISTS rls_ticket_participants_school_isolation ON public.ticket_participants;
CREATE POLICY rls_ticket_participants_school_isolation
    ON public.ticket_participants
    FOR ALL
    USING (
        school_id = (
            SELECT school_id FROM public.profiles
             WHERE user_id = auth.uid()
        )
    );


-- ============================================================
-- SECTION 14: GRANT SERVICE ROLE ACCESS
-- ============================================================
-- Supabase service role bypasses RLS but still needs table grants.
-- ============================================================

GRANT ALL ON public.message_reactions TO service_role;
GRANT ALL ON public.tickets TO service_role;
GRANT ALL ON public.ticket_messages TO service_role;
GRANT ALL ON public.ticket_participants TO service_role;

GRANT USAGE, SELECT ON SEQUENCE public.message_reactions_id_seq TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.tickets_id_seq TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.ticket_messages_id_seq TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.ticket_participants_id_seq TO service_role;

-- Authenticated role: read + write own data (RLS enforces school isolation)
GRANT SELECT, INSERT, UPDATE ON public.message_reactions TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.tickets TO authenticated;
GRANT SELECT, INSERT ON public.ticket_messages TO authenticated;
GRANT SELECT ON public.ticket_participants TO authenticated;


-- ============================================================
-- VERIFICATION QUERIES (run manually to confirm migration)
-- ============================================================
-- Uncomment to verify after running migration:
--
-- SELECT column_name, data_type, is_nullable, column_default
--   FROM information_schema.columns
--  WHERE table_name = 'announcements'
--    AND column_name IN ('class_id', 'subject_id', 'academic_year_id', 'reaction_count', 'view_count')
--  ORDER BY column_name;
--
-- SELECT table_name FROM information_schema.tables
--  WHERE table_schema = 'public'
--    AND table_name IN ('message_reactions', 'tickets', 'ticket_messages', 'ticket_participants');
--
-- SELECT indexname FROM pg_indexes
--  WHERE schemaname = 'public'
--    AND tablename IN ('announcements', 'message_reactions', 'tickets', 'ticket_messages', 'ticket_participants')
--  ORDER BY tablename, indexname;
--
-- SELECT trigger_name, event_manipulation, event_object_table
--   FROM information_schema.triggers
--  WHERE trigger_schema = 'public'
--  ORDER BY event_object_table;
-- ============================================================

-- End of migration: 20260404100000_communication_module_enhancement