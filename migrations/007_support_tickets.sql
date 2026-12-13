-- IGNITE.HYD — Public Support Requests & Admin Resolution Tracking
CREATE TABLE IF NOT EXISTS support_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ticket_number VARCHAR(32) UNIQUE NOT NULL,
    requester_name VARCHAR(255) NOT NULL,
    requester_email VARCHAR(255) NOT NULL,
    requester_phone VARCHAR(20),
    booking_ref VARCHAR(32),
    category VARCHAR(60) NOT NULL DEFAULT 'OTHER',
    subject VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'UNDER_PROCESS', 'RESOLVED')),
    admin_response TEXT,
    resolved_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE support_requests ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_support_requests_status ON support_requests(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_support_requests_email ON support_requests(requester_email);
