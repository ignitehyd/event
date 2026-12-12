# Security & Production Readiness

This application handles guest contact details, ticket access tokens, payments,
and event-entry operations. The defaults are for local development; production
sales must not be enabled until the actual event details and deployment
configuration have been reviewed.

## Production configuration

Set `APP_ENV=production` and configure the backend environment outside source
control. Startup rejects SQLite, missing payment/email/Supabase configuration,
non-HTTPS app or Supabase URLs, non-PostgreSQL database URLs, wildcard or
non-HTTPS CORS origins, debug mode, weak signing keys, and reused signing keys.

Provide three independent random secrets of at least 32 characters:

- `SECRET_KEY` for application signing
- `TICKET_SECRET_KEY` for ticket QR signatures
- `OTP_SECRET_KEY` for OTP and guest-token hashing

Do not use the example values in `.env.example` in a deployed environment.
Keep Razorpay and Supabase service-role credentials on the backend only. Set
`APP_URL` to the canonical HTTPS origin, set `ALLOWED_ORIGINS` to the exact
frontend origins, and configure production SMTP. Enable TLS for the database
connection and restrict database/network access to the application.

The public event starts unconfirmed. Verify the event date, venue, ticket
tiers/prices, payment and refund terms, support contacts, staffing, and
deployment configuration before a Super Admin confirms the event. An event
details edit clears confirmation and pauses new online and offline sales until
it is confirmed again.

## Implemented safeguards

- Guest email OTPs have resend throttling and attempt limits; OTP values and
  guest tokens are stored as keyed hashes, not plaintext.
- Payment verification checks the guest capability token, booking ownership,
  associated Razorpay order, and payment signature. Verified-payment retries
  are idempotent. Razorpay webhooks verify signatures, captured amount, and
  currency; webhook-only payments receive a separate guest ticket-link token.
- Booking inventory is reserved transactionally for a limited pending-order
  period. The ticket unique constraint and atomic gate/food claims prevent
  duplicate issuance or concurrent over-redemption.
- Gate entry and meal entitlement are separate operations. Staff access is
  role- and event-assignment-scoped; manager data and exports are limited to
  assigned events.
- CSV downloads require staff authentication. Cash registrations record the
  staff actor and an audit entry.
- Email templates escape attendee and event values. Ticket links sent from
  payment verification use only an allowlisted request origin; an untrusted
  `Origin`/`Referer` falls back to `APP_URL`.
- Frontend and API responses set frame, MIME-sniffing, referrer, and browser
  permissions policies. API responses are not cacheable; production responses
  add HSTS.

## Operations checklist

1. Apply PostgreSQL migrations `001`–`006` in order. Review existing production
   ticket rows for duplicate `booking_id` values before applying migration
   `004`, which adds a unique ticket-per-booking index.
2. Create and assign staff accounts from the Super Admin dashboard before the
   event. Relevant endpoints are `POST /api/v1/admin/staff`,
   `PUT /api/v1/admin/events/{event_id}/staff`, and
   `PUT /api/v1/admin/events/{event_id}/managers`. An assignment replaces the
   current assignment set for that event, so submit the complete desired set.
3. Configure and test Razorpay webhooks, SMTP delivery, backup/restore, access
   logging, alerting, and production payment reconciliation before opening
   sales. Never log guest tokens, OTPs, full payment credentials, or database
   secrets.
   Staff reconciliation must query Razorpay and match captured amount, currency,
   order, and payment identifiers; it must not manually mark a booking paid.
   Settlement records cannot be deleted; reversals require an audited reason.
4. Treat ticket guest tokens and QR payloads as bearer credentials. Avoid
   sharing them in support tickets or screenshots. Restrict access to server,
   proxy, and email-delivery logs that may contain personal data.
5. After event operations, revoke temporary staff access and follow the
   organization's retention and deletion policy for attendee data.

## Deployment-specific review still required

This document describes application controls, not a complete security
certification. Before launch, review the hosting provider's TLS, secret storage,
database networking and backups, Supabase policies, payment webhook retries
and reconciliation, email delivery, rate limits at the edge, privacy notice,
refund policy, and incident-response process. Conduct a deployment-specific
security assessment and test the full booking, payment, refund, and gate flows
with production-like configuration before accepting public payments. A
captured payment that cannot be fulfilled because capacity was resold is
recorded as `PAYMENT_REVIEW` / `PAID_REVIEW` and needs an explicit refund or
organizer resolution; it is not issued a ticket automatically.
