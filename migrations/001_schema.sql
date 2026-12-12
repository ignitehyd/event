-- =============================================================================
-- IGNITE.HYD — Normalized 3NF PostgreSQL Schema (Supabase)
-- Migration 001: Core Tables, Constraints, and Indexes
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. STAFF PROFILES (linked to auth.users in Supabase; buyers have NO accounts)
CREATE TABLE IF NOT EXISTS staff_profiles (
    id UUID PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    phone VARCHAR(20),
    pin_hash TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. ROLES & USER_ROLES (M:N RBAC)
CREATE TABLE IF NOT EXISTS roles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(50) UNIQUE NOT NULL CHECK (name IN ('SUPER_ADMIN', 'ADMIN', 'EVENT_MANAGER', 'GATE_STAFF')),
    description TEXT
);

CREATE TABLE IF NOT EXISTS user_roles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, role_id)
);

-- 3. EVENTS & EVENT_MANAGERS
CREATE TABLE IF NOT EXISTS events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(255) UNIQUE NOT NULL,
    subtitle VARCHAR(255),
    description TEXT,
    venue VARCHAR(255) NOT NULL,
    venue_address TEXT,
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    booking_open_at TIMESTAMPTZ NOT NULL,
    booking_close_at TIMESTAMPTZ NOT NULL,
    total_capacity INTEGER NOT NULL CHECK (total_capacity >= 0),
    logo_url TEXT,
    banner_url TEXT,
    allow_online BOOLEAN NOT NULL DEFAULT TRUE,
    allow_offline BOOLEAN NOT NULL DEFAULT TRUE,
    gate_validation_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(50) NOT NULL DEFAULT 'PUBLISHED' CHECK (
        status IN ('DRAFT', 'PUBLISHED', 'REGISTRATION_CLOSED', 'LIVE', 'COMPLETED', 'CANCELLED', 'ARCHIVED')
    ),
    created_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS event_managers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(event_id, user_id)
);

-- 4. NORMALIZED TICKET CATALOG (Categories -> Tiers -> Pricing Phases)
CREATE TABLE IF NOT EXISTS ticket_categories (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    code VARCHAR(30) NOT NULL CHECK (code IN ('VIP', 'STANDARD')),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    perks JSONB NOT NULL DEFAULT '[]'::jsonb,
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(event_id, code)
);

CREATE TABLE IF NOT EXISTS ticket_tiers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    category_id UUID NOT NULL REFERENCES ticket_categories(id) ON DELETE CASCADE,
    code VARCHAR(30) NOT NULL CHECK (code IN ('SINGLE', 'COUPLE', 'GROUP_5')),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    admits_count INTEGER NOT NULL CHECK (admits_count > 0),
    max_per_order INTEGER NOT NULL DEFAULT 10 CHECK (max_per_order > 0),
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(category_id, code)
);

CREATE TABLE IF NOT EXISTS tier_pricing_phases (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tier_id UUID NOT NULL REFERENCES ticket_tiers(id) ON DELETE CASCADE,
    phase_type VARCHAR(30) NOT NULL CHECK (phase_type IN ('EARLY_BIRD', 'FIXED')),
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    quota_limit INTEGER CHECK (quota_limit IS NULL OR quota_limit >= 0),
    sold_count INTEGER NOT NULL DEFAULT 0 CHECK (sold_count >= 0),
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ,
    access_code_hash TEXT,
    updated_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(tier_id, phase_type)
);

CREATE TABLE IF NOT EXISTS price_change_audit (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    pricing_phase_id UUID NOT NULL REFERENCES tier_pricing_phases(id) ON DELETE CASCADE,
    changed_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    old_price NUMERIC(10, 2),
    new_price NUMERIC(10, 2),
    old_enabled BOOLEAN,
    new_enabled BOOLEAN,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. EMAIL OTP VERIFICATION (Before Payment, supports Edit Email)
CREATE TABLE IF NOT EXISTS email_otp_verifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL,
    otp_hash TEXT NOT NULL,
    purpose VARCHAR(50) NOT NULL DEFAULT 'BOOKING_CHECKOUT',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    expires_at TIMESTAMPTZ NOT NULL,
    verified_at TIMESTAMPTZ,
    verification_token_hash TEXT UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. BOOKINGS & BOOKING ITEMS (No Buyer Accounts)
CREATE TABLE IF NOT EXISTS bookings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    booking_ref VARCHAR(32) UNIQUE NOT NULL,
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    buyer_name VARCHAR(255) NOT NULL,
    buyer_email VARCHAR(255) NOT NULL,
    buyer_phone VARCHAR(20) NOT NULL,
    email_verified_at TIMESTAMPTZ,
    subtotal_amount NUMERIC(10, 2) NOT NULL CHECK (subtotal_amount >= 0),
    convenience_fee NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (convenience_fee >= 0),
    total_amount NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    status VARCHAR(40) NOT NULL DEFAULT 'PENDING_PAYMENT' CHECK (
        status IN ('PENDING_PAYMENT', 'PAID', 'OFFLINE_PAID', 'CANCELLED', 'REFUNDED')
    ),
    payment_method VARCHAR(30) NOT NULL DEFAULT 'ONLINE' CHECK (
        payment_method IN ('ONLINE', 'OFFLINE_CASH', 'COMPLIMENTARY')
    ),
    guest_token_hash TEXT NOT NULL,
    created_by_staff_id UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS booking_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    booking_id UUID NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    tier_id UUID NOT NULL REFERENCES ticket_tiers(id) ON DELETE RESTRICT,
    pricing_phase_id UUID NOT NULL REFERENCES tier_pricing_phases(id) ON DELETE RESTRICT,
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    line_total NUMERIC(10, 2) NOT NULL CHECK (line_total >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. PAYMENTS (Razorpay Idempotency & Audit)
CREATE TABLE IF NOT EXISTS payments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    booking_id UUID NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    gateway VARCHAR(30) NOT NULL DEFAULT 'RAZORPAY',
    razorpay_order_id VARCHAR(255) UNIQUE,
    razorpay_payment_id VARCHAR(255) UNIQUE,
    razorpay_signature VARCHAR(512),
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 0),
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    status VARCHAR(30) NOT NULL DEFAULT 'CREATED' CHECK (
        status IN ('CREATED', 'PAID', 'FAILED', 'REFUNDED', 'SUPERSEDED')
    ),
    idempotency_key VARCHAR(255) UNIQUE,
    raw_response JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. MASTER QR TICKETS & ATOMIC GROUP CHECK-INS
CREATE TABLE IF NOT EXISTS tickets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    booking_id UUID NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    booking_item_id UUID REFERENCES booking_items(id) ON DELETE SET NULL,
    tier_id UUID NOT NULL REFERENCES ticket_tiers(id) ON DELETE RESTRICT,
    ticket_code VARCHAR(6) NOT NULL,
    qr_token TEXT UNIQUE NOT NULL,
    admits_total INTEGER NOT NULL CHECK (admits_total > 0),
    admits_used INTEGER NOT NULL DEFAULT 0 CHECK (admits_used >= 0 AND admits_used <= admits_total),
    status VARCHAR(30) NOT NULL DEFAULT 'ISSUED' CHECK (
        status IN ('ISSUED', 'PARTIALLY_USED', 'GATE_VALIDATED', 'CANCELLED')
    ),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unique_event_ticket_code UNIQUE (event_id, ticket_code)
);

CREATE TABLE IF NOT EXISTS gate_checkins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ticket_id UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    headcount_entered INTEGER NOT NULL CHECK (headcount_entered > 0),
    validated_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    method VARCHAR(20) NOT NULL CHECK (method IN ('QR', 'MANUAL')),
    gate_location VARCHAR(100),
    notes TEXT,
    scanned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. EMAIL OUTBOX, SYSTEM SETTINGS & AUDIT LOGS
CREATE TABLE IF NOT EXISTS email_outbox (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    booking_id UUID REFERENCES bookings(id) ON DELETE SET NULL,
    recipient_email VARCHAR(255) NOT NULL,
    template_name VARCHAR(100) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(30) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SENT', 'FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS system_settings (
    key VARCHAR(100) PRIMARY KEY,
    value JSONB NOT NULL,
    updated_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    actor_id UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(100),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- PERFORMANCE INDEXES
CREATE INDEX IF NOT EXISTS idx_bookings_event_status ON bookings(event_id, status);
CREATE INDEX IF NOT EXISTS idx_bookings_email ON bookings(buyer_email);
CREATE INDEX IF NOT EXISTS idx_tickets_event_code ON tickets(event_id, ticket_code);
CREATE INDEX IF NOT EXISTS idx_tickets_booking ON tickets(booking_id);
CREATE INDEX IF NOT EXISTS idx_gate_checkins_ticket ON gate_checkins(ticket_id);
CREATE INDEX IF NOT EXISTS idx_email_otp_email_created ON email_otp_verifications(email, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_email_outbox_status ON email_outbox(status, created_at);
