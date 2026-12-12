-- =============================================================================
-- IGNITE.HYD — Row-Level Security (RLS) Policies
-- Migration 002: Enforce Staff-Only Table Access via Supabase Auth
-- Note: Public guest booking, OTP, Razorpay, and QR flows are mediated by
-- FastAPI using the backend service role and guest capability tokens.
-- =============================================================================

ALTER TABLE staff_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_managers ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket_tiers ENABLE ROW LEVEL SECURITY;
ALTER TABLE tier_pricing_phases ENABLE ROW LEVEL SECURITY;
ALTER TABLE price_change_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_otp_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE booking_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE gate_checkins ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE system_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Public read-only access for published event catalog & pricing
CREATE POLICY "Public can read published events"
    ON events FOR SELECT
    USING (status IN ('PUBLISHED', 'LIVE', 'REGISTRATION_CLOSED'));

CREATE POLICY "Public can read active categories"
    ON ticket_categories FOR SELECT
    USING (is_active = TRUE);

CREATE POLICY "Public can read active tiers"
    ON ticket_tiers FOR SELECT
    USING (is_active = TRUE);

CREATE POLICY "Public can read enabled pricing phases"
    ON tier_pricing_phases FOR SELECT
    USING (is_enabled = TRUE);

-- Staff can read their own profile and roles
CREATE POLICY "Staff can read own profile"
    ON staff_profiles FOR SELECT
    USING (auth.uid() = id);

CREATE POLICY "Staff can read own roles"
    ON user_roles FOR SELECT
    USING (auth.uid() = user_id);
