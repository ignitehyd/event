# Architecture Overview — IGNITE.HYD

**Built by Rudvay Tech** (*Powering Intelligent Security*)

## System Topology

1. **Client Layer (`frontend/`)**:
   - Next.js 16 App Router + React 19 + Tailwind CSS 4 + Motion.
   - Public buyer routes (`/`, `/tickets/[ticketId]`, `/privacy`, `/terms`, `/refund-policy`, `/cookies`) require **no login**.
   - Staff routes (`/auth/login`, `/admin`, `/scanner/gate`, `/scanner/food`, `/offline/sales`) authenticate via Supabase Auth and send `Authorization: Bearer <jwt>` to `/api/v1/*`.
   - All API calls use relative `/api/v1` paths so both `ignitehyd.in` and `ignitehyd.com` operate without cross-origin friction.

2. **API Layer (`backend/`)**:
   - Python FastAPI monolith with Pydantic v2 validation and strict CORS allowlisting.
   - **OTP Service**: Issues 6-digit email OTPs before checkout and binds a signed verification token to the exact verified email.
   - **Pricing Service**: Evaluates `EARLY_BIRD` vs `FIXED` phases dynamically using global toggles, per-tier flags, quotas, schedules, and optional access codes.
   - **Payment Service**: Creates Razorpay orders, verifies HMAC-SHA256 payment signatures, handles Razorpay webhooks, and supports admin reconciliation.
   - **Ticketing & Validation Service**: Issues 1 HMAC-SHA256 signed Master QR + 6-digit gate code per booking and executes atomic headcount-aware gate/food check-ins.

3. **Database Layer (`migrations/`)**:
   - Normalized 3NF Supabase PostgreSQL schema with Row-Level Security (RLS) enabled across all tables.
