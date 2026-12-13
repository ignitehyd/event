# Deployment Guide (Vercel + Dual-Domain)

**Built by Rudvay Tech**

## 1. Supabase Setup
1. Create a Supabase project and apply `migrations/001_schema.sql` through `migrations/006_staff_operations.sql` in order.
2. Obtain the **IPv4 Transaction Pooler** `DATABASE_URL` (`aws-0/1-<region>.pooler.supabase.com:6543`) for serverless and pooled concurrency (port `5432` session mode caps total connections at 15 on free/micro plans).
3. Create staff users in Supabase Auth and assign their roles in `staff_profiles` / `user_roles`.

## 2. Vercel Monorepo Configuration
The root `vercel.json` deploys both services in one project:
- `backend` (`root: "backend"`, `framework: "fastapi"`) handles `/api/*`.
- `frontend` (`root: "frontend"`, `framework: "nextjs"`) handles `/*`.

### Required Environment Variables (Vercel)
- **Backend**: `APP_ENV=production`, `DEBUG=false`, `USE_SQLITE=false`, `DATABASE_URL`, `SECRET_KEY`, `TICKET_SECRET_KEY`, `OTP_SECRET_KEY`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWKS_URL`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `APP_URL`, `PRIMARY_DOMAINS`, `ALLOWED_ORIGINS`.
- **Frontend**: `NEXT_PUBLIC_API_URL=/api/v1`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_RAZORPAY_KEY_ID`, `NEXT_PUBLIC_SITE_NAME=IGNITE.HYD`.

## 3. Dual Domains (`ignitehyd.in` & `ignitehyd.com`)
1. Add `ignitehyd.in`, `www.ignitehyd.in`, `ignitehyd.com`, and `www.ignitehyd.com` in **Vercel → Project Settings → Domains**.
2. Point DNS `A` / `CNAME` records as instructed by Vercel.
3. Configure Razorpay Webhook URL to `https://ignitehyd.in/api/v1/webhooks/razorpay`.
