-- IGNITE.HYD — Offline sales and food redemption operations
ALTER TABLE roles DROP CONSTRAINT IF EXISTS roles_name_check;
ALTER TABLE roles ADD CONSTRAINT roles_name_check
    CHECK (name IN ('SUPER_ADMIN', 'ADMIN', 'EVENT_MANAGER', 'OFFLINE_COLLECTOR', 'GATE_STAFF', 'FOOD_STAFF'));

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS food_validation_enabled BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS food_claimed INTEGER NOT NULL DEFAULT 0;

INSERT INTO system_settings (key, value)
VALUES ('event_setup_confirmed', '{"confirmed": false}'::jsonb)
ON CONFLICT (key) DO NOTHING;

CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_booking_unique ON tickets(booking_id);

CREATE TABLE IF NOT EXISTS event_staff_assignments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
    role_name VARCHAR(50) NOT NULL CHECK (role_name IN ('EVENT_MANAGER', 'OFFLINE_COLLECTOR', 'GATE_STAFF', 'FOOD_STAFF')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (event_id, user_id, role_name)
);

CREATE TABLE IF NOT EXISTS food_checkins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ticket_id UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    validated_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    method VARCHAR(20) NOT NULL CHECK (method IN ('QR', 'MANUAL')),
    counter VARCHAR(100),
    notes TEXT,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_food_checkins_ticket ON food_checkins(ticket_id);
