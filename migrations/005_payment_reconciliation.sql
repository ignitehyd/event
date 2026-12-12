-- Keep the original checkout credential valid while issuing a separate
-- ticket-link credential when payment confirmation arrives only by webhook.
ALTER TABLE bookings
    ADD COLUMN IF NOT EXISTS email_guest_token_hash TEXT;
