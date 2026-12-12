-- =============================================================================
-- IGNITE.HYD — Seed Roles, Default System Settings, and Dec 31st Event Catalog
-- Migration 003: Idempotent Seed Data
-- =============================================================================

INSERT INTO roles (name, description) VALUES
    ('SUPER_ADMIN', 'Full platform owner: live ticket pricing, Early Bird access control, staff & system settings'),
    ('ADMIN', 'Event & operations administrator: bookings, reports, ticket reissues, settlements'),
    ('EVENT_MANAGER', 'Scoped event manager: live sales and attendee monitoring for assigned events'),
    ('GATE_STAFF', 'Gate scanner operator: QR & 6-digit ticket validation with group headcount selection')
ON CONFLICT (name) DO NOTHING;

INSERT INTO system_settings (key, value) VALUES
    ('convenience_fee', '{"enabled": true, "type": "PERCENTAGE", "value": 2.5}'::jsonb),
    ('early_bird_global', '{"enabled": true, "require_access_code": false}'::jsonb),
    ('event_setup_confirmed', '{"confirmed": false}'::jsonb),
    ('branding', '{"site_name": "IGNITE.HYD", "tagline": "ENHANCE THE EXTRAORDINARY .", "tech_partner": "Rudvay Tech"}'::jsonb)
ON CONFLICT (key) DO NOTHING;

-- Seed flagship Dec 31st New Year Event
INSERT INTO events (
    id, title, slug, subtitle, description, venue, venue_address,
    start_time, end_time, booking_open_at, booking_close_at,
    total_capacity, logo_url, banner_url, status
) VALUES (
    '11111111-1111-4111-8111-111111111111',
    'IGNITE.HYD 2027',
    'ignite-hyd-nye',
    'Dec 31st • Hyderabad''s Biggest New Year''s Eve Experience',
    'Ring in the New Year with electrifying live DJ sets, immersive stage production, curated VIP lounges, and midnight pyrotechnics. Enhance The Extraordinary.',
    'Hyderabad Grand Arena, HITEC City',
    'HITEC City Main Road, Madhapur, Hyderabad, Telangana 500081',
    '2026-12-31T19:00:00+05:30',
    '2027-01-01T01:30:00+05:30',
    '2026-12-01T00:00:00+05:30',
    '2026-12-31T23:30:00+05:30',
    5000,
    '/images/ignite-hyd-logo.jpg',
    '/images/ignite-hyd-logo.jpg',
    'PUBLISHED'
) ON CONFLICT (slug) DO NOTHING;

-- Seed Categories: VIP & STANDARD
INSERT INTO ticket_categories (id, event_id, code, name, description, perks, display_order) VALUES
    (
        '22222222-2222-4222-8222-222222222201',
        '11111111-1111-4111-8111-111111111111',
        'VIP',
        'VIP Experience',
        'Elevated front-of-stage lounge access, priority express entry lane, and dedicated hospitality.',
        '["Priority Express Gate Entry", "Elevated Front-Stage VIP Zone", "Dedicated Bar & Lounge Access"]'::jsonb,
        1
    ),
    (
        '22222222-2222-4222-8222-222222222202',
        '11111111-1111-4111-8111-111111111111',
        'STANDARD',
        'Standard Arena',
        'Full access to the main festival arena, live DJ stage, food court, and midnight countdown.',
        '["Main Arena & Stage Access", "Midnight Countdown & Visual Show", "Food & Beverage Arena Access"]'::jsonb,
        2
    )
ON CONFLICT (event_id, code) DO NOTHING;

-- Seed Tiers: Single (1), Couple (2), Group of 5 (5) for both VIP & STANDARD
INSERT INTO ticket_tiers (id, category_id, code, name, description, admits_count, max_per_order, display_order) VALUES
    ('33333333-3333-4333-8333-333333333101', '22222222-2222-4222-8222-222222222201', 'SINGLE', 'VIP Single Pass', 'Admits 1 guest to VIP Zone', 1, 10, 1),
    ('33333333-3333-4333-8333-333333333102', '22222222-2222-4222-8222-222222222201', 'COUPLE', 'VIP Couple Pass', 'Admits 2 guests (1 Master QR)', 2, 5, 2),
    ('33333333-3333-4333-8333-333333333103', '22222222-2222-4222-8222-222222222201', 'GROUP_5', 'VIP Group of 5', 'Admits 5 guests (1 Master QR)', 5, 3, 3),
    ('33333333-3333-4333-8333-333333333201', '22222222-2222-4222-8222-222222222202', 'SINGLE', 'Standard Single Pass', 'Admits 1 guest to Main Arena', 1, 10, 1),
    ('33333333-3333-4333-8333-333333333202', '22222222-2222-4222-8222-222222222202', 'COUPLE', 'Standard Couple Pass', 'Admits 2 guests (1 Master QR)', 2, 5, 2),
    ('33333333-3333-4333-8333-333333333203', '22222222-2222-4222-8222-222222222202', 'GROUP_5', 'Standard Group of 5', 'Admits 5 guests (1 Master QR)', 5, 3, 3)
ON CONFLICT (category_id, code) DO NOTHING;

-- Seed Pricing Phases: EARLY_BIRD & FIXED for each tier (Super Admin can change anytime)
INSERT INTO tier_pricing_phases (tier_id, phase_type, price, is_enabled, quota_limit) VALUES
    ('33333333-3333-4333-8333-333333333101', 'EARLY_BIRD', 2499.00, TRUE, 200),
    ('33333333-3333-4333-8333-333333333101', 'FIXED',      3499.00, TRUE, NULL),
    ('33333333-3333-4333-8333-333333333102', 'EARLY_BIRD', 4499.00, TRUE, 150),
    ('33333333-3333-4333-8333-333333333102', 'FIXED',      5999.00, TRUE, NULL),
    ('33333333-3333-4333-8333-333333333103', 'EARLY_BIRD', 10999.00, TRUE, 50),
    ('33333333-3333-4333-8333-333333333103', 'FIXED',      14999.00, TRUE, NULL),
    ('33333333-3333-4333-8333-333333333201', 'EARLY_BIRD', 999.00, TRUE, 500),
    ('33333333-3333-4333-8333-333333333201', 'FIXED',      1499.00, TRUE, NULL),
    ('33333333-3333-4333-8333-333333333202', 'EARLY_BIRD', 1799.00, TRUE, 300),
    ('33333333-3333-4333-8333-333333333202', 'FIXED',      2699.00, TRUE, NULL),
    ('33333333-3333-4333-8333-333333333203', 'EARLY_BIRD', 4299.00, TRUE, 100),
    ('33333333-3333-4333-8333-333333333203', 'FIXED',      6499.00, TRUE, NULL)
ON CONFLICT (tier_id, phase_type) DO NOTHING;
