-- KiranAI Calendar and Reminders
-- Target: local ai_document_assistant database
-- Stores events and reminders separately for each authenticated user.

BEGIN;

CREATE TABLE IF NOT EXISTS calendar_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    location VARCHAR(300),
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ,
    is_all_day BOOLEAN NOT NULL DEFAULT FALSE,
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_calendar_events_title_nonempty
        CHECK (length(trim(title)) >= 1),
    CONSTRAINT ck_calendar_events_valid_time
        CHECK (ends_at IS NULL OR ends_at > starts_at)
);

CREATE INDEX IF NOT EXISTS idx_calendar_events_user_start
    ON calendar_events (user_id, starts_at);

CREATE TABLE IF NOT EXISTS user_reminders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_id UUID REFERENCES calendar_events(id) ON DELETE SET NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    remind_at TIMESTAMPTZ NOT NULL,
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    completed_at TIMESTAMPTZ,
    notification_sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_user_reminders_title_nonempty
        CHECK (length(trim(title)) >= 1)
);

CREATE INDEX IF NOT EXISTS idx_user_reminders_user_time
    ON user_reminders (user_id, remind_at);

CREATE INDEX IF NOT EXISTS idx_user_reminders_pending
    ON user_reminders (remind_at)
    WHERE is_completed = FALSE;

COMMIT;
