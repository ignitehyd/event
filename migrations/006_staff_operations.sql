-- Event-scoped sales confirmation and staff finance/reporting operations.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'events'
          AND column_name = 'setup_confirmed'
    ) THEN
        ALTER TABLE events ADD COLUMN setup_confirmed BOOLEAN NOT NULL DEFAULT FALSE;
        UPDATE events e
        SET setup_confirmed = COALESCE((s.value ->> 'confirmed')::BOOLEAN, FALSE)
        FROM system_settings s
        WHERE s.key = 'event_setup_confirmed';
    END IF;
END;
$$;

ALTER TABLE bookings DROP CONSTRAINT IF EXISTS bookings_status_check;
ALTER TABLE bookings ADD CONSTRAINT bookings_status_check
    CHECK (status IN ('PENDING_PAYMENT', 'PAID', 'OFFLINE_PAID', 'CANCELLED', 'REFUNDED', 'PAYMENT_REVIEW'));

ALTER TABLE payments DROP CONSTRAINT IF EXISTS payments_status_check;
ALTER TABLE payments ADD CONSTRAINT payments_status_check
    CHECK (status IN ('CREATED', 'PAID', 'FAILED', 'REFUNDED', 'SUPERSEDED', 'PAID_REVIEW'));

CREATE TABLE IF NOT EXISTS finance_settlements (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount > 0),
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    settlement_date DATE NOT NULL,
    reference VARCHAR(120) NOT NULL,
    notes TEXT,
    created_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reversed_at TIMESTAMPTZ,
    reversed_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    reversal_reason TEXT,
    UNIQUE (event_id, reference),
    CHECK (
        (reversed_at IS NULL AND reversed_by IS NULL AND reversal_reason IS NULL)
        OR (reversed_at IS NOT NULL AND reversed_by IS NOT NULL AND reversal_reason IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_bookings_event_created ON bookings(event_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_gate_checkins_event_scanned ON gate_checkins(event_id, scanned_at DESC);
CREATE INDEX IF NOT EXISTS idx_food_checkins_event_claimed ON food_checkins(event_id, claimed_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_booking_status ON payments(booking_id, status);
CREATE INDEX IF NOT EXISTS idx_finance_settlements_event_date
    ON finance_settlements(event_id, settlement_date DESC, created_at DESC);

ALTER TABLE finance_settlements ENABLE ROW LEVEL SECURITY;
