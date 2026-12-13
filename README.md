<div align="center">

<img src="frontend/public/images/ignite-hyd-logo.jpg" alt="IGNITE.HYD Logo" width="160" />

# IGNITE.HYD — Event Ticketing, Payments & Gate Operations Platform

**Enhance The Extraordinary.**  
*Public New Year's Eve (Dec 31st) ticketing, OTP-verified guest checkout, dynamic pricing, and atomic gate validation portal — engineered for **`ignitehyd.in`** and **`ignitehyd.com`**.*

[![Next.js](https://img.shields.io/badge/Frontend-Next.js%2016%20%7C%20React%2019-black?style=for-the-badge&logo=next.js)](frontend)
[![FastAPI](https://img.shields.io/badge/Backend-Python%20FastAPI-009688?style=for-the-badge&logo=fastapi)](backend)
[![Supabase](https://img.shields.io/badge/Database%20%26%20Auth-Supabase%20PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase)](migrations)
[![Razorpay](https://img.shields.io/badge/Payments-Razorpay-0C2451?style=for-the-badge&logo=razorpay)](backend/app/services/payment_service.py)
[![Built by Rudvay Tech](https://img.shields.io/badge/Built%20by-Rudvay%20Tech-0d9488?style=for-the-badge)](frontend/public/images/rudvay-tech-logo.png)

</div>

---

## Overview

**IGNITE.HYD** is a high-throughput event booking and venue operations platform designed for **zero-friction public ticket sales** (no buyer accounts required) paired with **role-based staff operations** and **cryptographically signed QR gate validation**.

- **Unified Dual-Domain Deployment**: Serves both **`https://ignitehyd.in`** and **`https://ignitehyd.com`** from a single Vercel monorepo deployment.
- **Built by Rudvay Tech** (*Powering Intelligent Security*) — end-to-end architecture, security hardening, payment reconciliation, and gate validation infrastructure.

---

## Key Capabilities

### 1. BookMyShow-Style Motion Buyer Experience (Zero Buyer Accounts)
- **Motion-Animated Landing Page**: Live Dec 31st countdown, event highlights, and interactive **VIP** & **Standard** category tabs with live cart badges.
- **Flexible Tier & Quantity Selection**: `Single` (1 admit), `Couple` (2 admits), and `Group of 5` (5 admits) with `+` / `-` quantity steppers.
- **Pre-Payment Email OTP + Edit Email**: Buyers verify their email via a 6-digit OTP before Razorpay checkout (with a one-click **Edit Email** reset to prevent typos), enforced booking time windows, and idempotent order reuse to prevent duplicate pending bookings on modal dismiss.
- **1 Master QR Pass per Booking**: Generates an HMAC-SHA256 signed QR token and a unique 6-digit gate code, with instant on-screen pass viewing, PDF download, and transactional email delivery.
- **High-Throughput Backend**: `ThreadedConnectionPool` PostgreSQL pooling with TCP keepalives, joined catalog/auth/dashboard queries, short-TTL event catalog caching with mutation invalidation, and non-blocking `BackgroundTasks` validation email delivery.

### 2. Staff Operations & RBAC (Supabase Auth)
- **Super Admin (`SUPER_ADMIN`)**: Live ticket price updates at any time (with `price_change_audit`), global & per-tier **Early Bird** access toggles/quotas/access codes, convenience fee settings, staff account & role management, and full analytics.
- **Admin (`ADMIN`)**: Event setup confirmation, live revenue & entry dashboards, CSV/Excel exports, ticket resend/reissue, Razorpay payment reconciliation, and settlements.
- **Event Manager (`EVENT_MANAGER`)**: Scoped access to assigned events, attendee operations, and sales monitoring.
- **Gate & Food Scanners (`GATE_STAFF`, `FOOD_STAFF`)**: Mobile-first camera QR (`html5-qrcode`) + 6-digit manual code lookup with **group headcount selection** (e.g., admit 2 of 5 or all 5), audio/haptic scan feedback, `gate_validation_enabled` / `food_validation_enabled` enforcement, and atomic concurrency-safe validation.
- **Offline Box Office (`OFFLINE_COLLECTOR`)**: Cash/complimentary pass issuance and collector settlement tracking.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Motion (`motion/react`), Lucide Icons, `qrcode.react`, `html5-qrcode`, `jspdf` |
| **Backend** | Python 3.13, FastAPI, Pydantic v2, PyJWT, Razorpay SDK, `qrcode[pil]`, `openpyxl`, Pytest |
| **Database & Auth** | Supabase PostgreSQL (3NF normalized schema + Row-Level Security) & Supabase Auth (JWKS / JWT verification) |
| **Payments** | Razorpay Orders API + server-side HMAC-SHA256 verification + Webhook reconciliation |
| **Email** | SMTP (Brevo / Google Workspace) with DKIM/DMARC & `email_outbox` tracking |
| **Deployment** | Vercel Monorepo (`vercel.json`) with dual custom domains (`ignitehyd.in` & `ignitehyd.com`) |

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI routers (auth, events, otp, bookings, payments, tickets, validation, offline, admin)
│   │   ├── middleware/          # Supabase JWT & RBAC authorization
│   │   ├── schemas/             # Pydantic v2 request/response models
│   │   ├── services/            # Pricing, OTP, booking, Razorpay, ticketing, email, and admin services
│   │   ├── utils/               # HMAC-SHA256 QR signing & 6-digit ticket code generator
│   │   ├── config.py            # Environment-driven configuration
│   │   ├── db.py                # Pooled PostgreSQL (ThreadedConnectionPool) & SQLite (dev/test) database manager
│   │   └── __init__.py          # FastAPI app factory & security headers
│   ├── tests/                   # Pytest suite (22 automated tests)
│   ├── index.py                 # ASGI entry point (default port 8001, keep-alive 75s)
│   └── requirements.txt         # Python dependencies
├── frontend/
│   ├── app/                     # Next.js App Router pages (/, /tickets/[id], /admin, /scanner/gate, /scanner/food, /offline/sales, /auth/login, legal)
│   ├── components/              # SiteHeader, SiteFooter, StaffHeader (Rudvay Tech branding)
│   ├── lib/                     # API client, Supabase client, sound feedback, staff navigation, TypeScript types
│   ├── public/images/           # IGNITE.HYD & Rudvay Tech logos
│   ├── next.config.ts           # Dev API proxy & HTTP security headers
│   └── package.json             # Frontend dependencies
├── migrations/                  # Ordered PostgreSQL DDL, RLS & seed scripts (001–006)
├── docs/                        # Architecture, deployment & security documentation
├── .env.example                 # Backend environment template (no secrets committed)
├── vercel.json                  # Vercel monorepo routing (/api/* -> FastAPI, /* -> Next.js)
└── pytest.ini                   # Pytest configuration
```

---

## Local Development Setup

### 1. Environment Variables
Copy the templates and fill in your credentials (never commit `.env` or `.env.local`):
- Root: copy `.env.example` → `.env`
- Frontend: copy `frontend/.env.example` → `frontend/.env.local`

### 2. Database Migrations (Supabase PostgreSQL)
Apply `migrations/001_schema.sql` through `migrations/006_staff_operations.sql` in order to your Supabase database (or set `USE_SQLITE=true` in `.env` for local-only SQLite development).

### 3. Run Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn index:app --reload --port 8001 --timeout-keep-alive 75
```
*(Using `--timeout-keep-alive 75` prevents `ECONNRESET` socket races with the Next.js dev proxy.)*

### 4. Run Frontend (Next.js)
```powershell
cd frontend
npm install
npm run dev
```
*(On Windows PowerShell if `npm.ps1` is blocked by execution policy, use `npm.cmd install` and `npm.cmd run dev`.)*
Open `http://localhost:3000`.

---

## Running Tests & Production Build

```powershell
# Backend test suite
.\backend\.venv\Scripts\python.exe -m pytest -q

# Frontend lint & production build
cd frontend
npm run lint
npm run build
```

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Deployment Guide (Vercel & Dual-Domain)](docs/deployment.md)
- [Security & Access Control](docs/security.md)

---

<div align="center">

<img src="frontend/public/images/rudvay-tech-logo.png" alt="Rudvay Tech" width="110" />

**Built by Rudvay Tech** — *Powering Intelligent Security*

</div>
