import os
import tempfile
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

os.environ["USE_SQLITE"] = "true"
os.environ["SQLITE_DB_PATH"] = os.path.join(tempfile.gettempdir(), "ignite_hyd_test.db")
if os.path.exists(os.environ["SQLITE_DB_PATH"]):
    os.remove(os.environ["SQLITE_DB_PATH"])

from app import create_app  # noqa: E402
from app.services import otp_service  # noqa: E402
from app.services import payment_service  # noqa: E402
from app.services import booking_service  # noqa: E402
from app.services import email_service  # noqa: E402
from app.services import admin_service  # noqa: E402
from app.services.ticket_service import issue_master_ticket_for_booking  # noqa: E402
from app.db import db  # noqa: E402
from app.config import Settings, settings  # noqa: E402

EVENT_ID = "11111111-1111-4111-8111-111111111111"
STD_SINGLE_TIER_ID = "33333333-3333-4333-8333-333333333201"
VIP_GROUP5_TIER_ID = "33333333-3333-4333-8333-333333333103"


def assign_test_staff(role_name: str) -> str:
    user_id = "00000000-0000-0000-0000-000000000001"
    role = db.fetch_one("SELECT id FROM roles WHERE name = %s", (role_name,))
    db.execute(
        """
        INSERT INTO staff_profiles (id, email, full_name, is_active)
        VALUES (%s, %s, %s, 1)
        ON CONFLICT(id) DO NOTHING
        """,
        (user_id, "test-staff@example.com", "Test Staff"),
    )
    db.execute(
        "INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (str(uuid.uuid4()), user_id, role["id"]),
    )
    db.execute(
        """
        INSERT INTO event_staff_assignments (id, event_id, user_id, role_name)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT(event_id, user_id, role_name) DO NOTHING
        """,
        (str(uuid.uuid4()), EVENT_ID, user_id, role_name),
    )
    return user_id


@pytest.fixture()
def client():
    db.execute(
        "UPDATE events SET setup_confirmed = 1 WHERE id = %s",
        (EVENT_ID,),
    )
    app = create_app(testing=True)
    return TestClient(app)


def test_health_and_event_catalog(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    ev = client.get("/api/v1/events/ignite-hyd-nye")
    assert ev.status_code == 200
    data = ev.json()
    assert len(data["categories"]) == 2
    cat_codes = {c["code"] for c in data["categories"]}
    assert cat_codes == {"VIP", "STANDARD"}


def test_otp_email_verification_and_edit_email_protection(client: TestClient, monkeypatch):
    captured = {}

    def fake_send(email: str, code: str):
        captured["email"] = email
        captured["code"] = code

    monkeypatch.setattr(otp_service, "send_otp_email", fake_send)

    r1 = client.post("/api/v1/otp/send", json={"email": "typo@example.com"})
    assert r1.status_code == 200
    r2 = client.post("/api/v1/otp/verify", json={"email": "typo@example.com", "otp": captured["code"]})
    assert r2.status_code == 200
    token_for_typo = r2.json()["email_verification_token"]

    # If user edits email to corrected@example.com without re-verifying, booking MUST fail
    bad_booking = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Harsha",
            "buyer_email": "corrected@example.com",
            "buyer_phone": "9876543210",
            "email_verification_token": token_for_typo,
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 2}],
        },
    )
    assert bad_booking.status_code == 400


def test_otp_send_is_rate_limited_per_email(client: TestClient, monkeypatch):
    monkeypatch.setattr(otp_service, "send_otp_email", lambda _email, _code: None)

    first = client.post("/api/v1/otp/send", json={"email": "rate-limit@example.com"})
    second = client.post("/api/v1/otp/send", json={"email": "rate-limit@example.com"})

    assert first.status_code == 200
    assert second.status_code == 429


def test_multi_ticket_booking_master_qr_and_group_headcount_gate_scan(client: TestClient, monkeypatch):
    captured = {}
    monkeypatch.setattr(otp_service, "send_otp_email", lambda e, c: captured.update({"code": c}))

    client.post("/api/v1/otp/send", json={"email": "guest@ignitehyd.in"})
    ver = client.post("/api/v1/otp/verify", json={"email": "guest@ignitehyd.in", "otp": captured["code"]})
    email_token = ver.json()["email_verification_token"]

    # Buy 1 VIP Group of 5 + 2 Standard Single = 7 total admits under 1 Master QR
    booking_res = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Aarav Rao",
            "buyer_email": "guest@ignitehyd.in",
            "buyer_phone": "9876543210",
            "email_verification_token": email_token,
            "items": [
                {"tier_id": VIP_GROUP5_TIER_ID, "quantity": 1},
                {"tier_id": STD_SINGLE_TIER_ID, "quantity": 2},
            ],
        },
    )
    assert booking_res.status_code == 200
    booking = booking_res.json()
    assert booking["total_admits"] == 7

    # Mark paid & issue Master QR
    db.execute("UPDATE bookings SET status = 'PAID' WHERE id = %s", (booking["booking_id"],))
    ticket = issue_master_ticket_for_booking(booking["booking_id"])
    assert ticket["admits_total"] == 7
    assert ticket["admits_used"] == 0

    # Gate Staff lookup
    gate_staff_id = assign_test_staff("GATE_STAFF")
    headers = {"X-Test-User-Roles": "GATE_STAFF"}
    lookup = client.post(
        "/api/v1/validation/gate/lookup",
        json={"event_id": EVENT_ID, "qr_token": ticket["qr_token"]},
        headers={**headers, "X-Test-User-Id": gate_staff_id},
    )
    assert lookup.status_code == 200
    assert lookup.json()["admits_remaining"] == 7

    # Admit 4 people first
    scan1 = client.post(
        "/api/v1/validation/gate/validate",
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "headcount_entered": 4, "method": "QR"},
        headers={**headers, "X-Test-User-Id": gate_staff_id},
    )
    assert scan1.status_code == 200
    assert scan1.json()["admits_remaining"] == 3
    assert scan1.json()["status"] == "PARTIALLY_USED"

    # Attempt to admit 4 more (only 3 remaining) -> must fail
    scan_over = client.post(
        "/api/v1/validation/gate/validate",
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "headcount_entered": 4, "method": "QR"},
        headers={**headers, "X-Test-User-Id": gate_staff_id},
    )
    assert scan_over.status_code == 400

    # Admit remaining 3 -> GATE_VALIDATED
    scan2 = client.post(
        "/api/v1/validation/gate/validate",
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "headcount_entered": 3, "method": "MANUAL"},
        headers={**headers, "X-Test-User-Id": gate_staff_id},
    )
    assert scan2.status_code == 200
    assert scan2.json()["admits_remaining"] == 0
    assert scan2.json()["status"] == "GATE_VALIDATED"


def test_super_admin_live_pricing_and_early_bird_toggle(client: TestClient):
    sa_headers = {"X-Test-User-Roles": "SUPER_ADMIN"}
    # Disable Early Bird globally
    r = client.put(
        "/api/v1/admin/settings/early-bird",
        json={"enabled": False, "require_access_code": False},
        headers=sa_headers,
    )
    assert r.status_code == 200

    ev = client.get("/api/v1/events/ignite-hyd-nye").json()
    std_cat = [c for c in ev["categories"] if c["code"] == "STANDARD"][0]
    single_tier = [t for t in std_cat["tiers"] if t["code"] == "SINGLE"][0]
    assert single_tier["active_phase"]["phase_type"] == "FIXED"
    assert single_tier["active_phase"]["price"] == 1499.0

    # Super Admin updates FIXED price in real time
    fixed_phase_id = single_tier["active_phase"]["id"]
    upd = client.patch(
        f"/api/v1/admin/pricing/{fixed_phase_id}",
        json={"price": 1799.0, "reason": "NYE surge pricing"},
        headers=sa_headers,
    )
    assert upd.status_code == 200
    assert float(upd.json()["price"]) == 1799.0


def test_payment_order_must_belong_to_booking_and_verification_is_idempotent(client: TestClient, monkeypatch):
    captured = {}
    email_origins = []
    monkeypatch.setattr(otp_service, "send_otp_email", lambda _email, code: captured.update({"code": code}))
    monkeypatch.setattr(payment_service, "queue_and_send_ticket_email", lambda *_args: email_origins.append(_args[2]))
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test-payment-secret")

    email = "payment-security@example.com"
    client.post("/api/v1/otp/send", json={"email": email})
    verification = client.post("/api/v1/otp/verify", json={"email": email, "otp": captured["code"]})
    booking_res = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Test Buyer",
            "buyer_email": email,
            "buyer_phone": "9876543210",
            "email_verification_token": verification.json()["email_verification_token"],
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    booking = booking_res.json()

    unrelated_order_id = "order_for_another_booking"
    payment_id = "pay_unrelated"
    signature = hmac.new(
        b"test-payment-secret",
        f"{unrelated_order_id}|{payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    rejected = client.post(
        "/api/v1/payments/verify",
        json={
            "booking_id": booking["booking_id"],
            "guest_token": booking["guest_token"],
            "razorpay_order_id": unrelated_order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        },
    )
    assert rejected.status_code == 400
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking["booking_id"],))["status"] == "PENDING_PAYMENT"

    order_id = "order_for_this_booking"
    db.execute(
        """
        INSERT INTO payments (id, booking_id, razorpay_order_id, amount, status, idempotency_key)
        VALUES (%s, %s, %s, %s, 'CREATED', %s)
        """,
        (str(uuid.uuid4()), booking["booking_id"], order_id, booking["total_amount"], f"test_{booking['booking_id']}"),
    )
    payment_id = "pay_valid"
    signature = hmac.new(
        b"test-payment-secret",
        f"{order_id}|{payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    request_body = {
        "booking_id": booking["booking_id"],
        "guest_token": booking["guest_token"],
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": signature,
    }

    first = client.post(
        "/api/v1/payments/verify",
        json=request_body,
        headers={"Origin": "https://attacker.example"},
    )
    retry = client.post("/api/v1/payments/verify", json=request_body)

    assert first.status_code == retry.status_code == 200
    assert first.json()["ticket_id"] == retry.json()["ticket_id"]
    assert email_origins == [settings.APP_URL]
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking["booking_id"],))["status"] == "PAID"
    assert len(db.fetch_all("SELECT id FROM tickets WHERE booking_id = %s", (booking["booking_id"],))) == 1


def test_api_responses_include_security_headers(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


def test_production_settings_require_separate_otp_secret(monkeypatch):
    production_config = {
        "APP_ENV": "prod",
        "DEBUG": "false",
        "USE_SQLITE": "false",
        "SECRET_KEY": "S" * 40,
        "TICKET_SECRET_KEY": "T" * 40,
        "DATABASE_URL": "postgresql://user:password@db.example.com:5432/postgres",
        "SUPABASE_URL": "https://project.supabase.co",
        "SUPABASE_SECRET_KEY": "service-secret",
        "RAZORPAY_KEY_ID": "rzp_live_key",
        "RAZORPAY_KEY_SECRET": "razorpay-secret",
        "RAZORPAY_WEBHOOK_SECRET": "webhook-secret",
        "SMTP_USERNAME": "tickets@example.com",
        "SMTP_PASSWORD": "smtp-secret",
        "SMTP_FROM_EMAIL": "tickets@example.com",
        "APP_URL": "https://ignitehyd.in",
        "ALLOWED_ORIGINS": "https://ignitehyd.in",
    }
    for key, value in production_config.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("OTP_SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="OTP_SECRET_KEY"):
        Settings()


def test_webhook_only_payment_issues_accessible_ticket_and_is_idempotent(client: TestClient, monkeypatch):
    sent = []
    otp = {}
    monkeypatch.setattr(otp_service, "send_otp_email", lambda _email, code: otp.update({"code": code}))
    monkeypatch.setattr(
        email_service,
        "_send_smtp",
        lambda _recipient, _subject, html: sent.append(html),
    )
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "test-webhook-secret")
    email = "webhook-payment@example.com"
    client.post("/api/v1/otp/send", json={"email": email})
    verification = client.post("/api/v1/otp/verify", json={"email": email, "otp": otp["code"]})
    booking = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Webhook Buyer",
            "buyer_email": email,
            "buyer_phone": "9876543210",
            "email_verification_token": verification.json()["email_verification_token"],
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    ).json()
    order_id = "order_webhook_only"
    db.execute(
        """
        INSERT INTO payments (id, booking_id, razorpay_order_id, amount, status, idempotency_key)
        VALUES (%s, %s, %s, %s, 'CREATED', %s)
        """,
        (str(uuid.uuid4()), booking["booking_id"], order_id, booking["total_amount"], f"test_{booking['booking_id']}"),
    )
    body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_webhook_only",
                        "order_id": order_id,
                        "amount": int(round(booking["total_amount"] * 100)),
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
    ).encode()
    signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()

    response = client.post("/api/v1/webhooks/razorpay", content=body, headers={"X-Razorpay-Signature": signature})
    ticket = db.fetch_one("SELECT id FROM tickets WHERE booking_id = %s", (booking["booking_id"],))
    ticket_link_token = sent[0].split("?token=", 1)[1].split('"', 1)[0]
    ticket_response = client.get(f"/api/v1/tickets/{ticket['id']}", params={"token": ticket_link_token})
    retry = client.post("/api/v1/webhooks/razorpay", content=body, headers={"X-Razorpay-Signature": signature})

    assert response.status_code == retry.status_code == 200
    assert ticket_response.status_code == 200
    assert ticket_response.json()["booking_ref"] == booking["booking_ref"]
    assert len(sent) == 1
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking["booking_id"],))["status"] == "PAID"


def test_expired_capture_without_capacity_is_flagged_for_reconciliation(client: TestClient, monkeypatch):
    otp = {}
    monkeypatch.setattr(otp_service, "send_otp_email", lambda _email, code: otp.update({"code": code}))
    monkeypatch.setattr(booking_service, "queue_and_send_ticket_email", lambda *_args: None)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "test-webhook-secret")
    email = "late-payment@example.com"
    client.post("/api/v1/otp/send", json={"email": email})
    verification = client.post("/api/v1/otp/verify", json={"email": email, "otp": otp["code"]})
    booking = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Late Buyer",
            "buyer_email": email,
            "buyer_phone": "9876543210",
            "email_verification_token": verification.json()["email_verification_token"],
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    ).json()
    order_id = "order_late_payment"
    db.execute(
        """
        INSERT INTO payments (id, booking_id, razorpay_order_id, amount, status, idempotency_key)
        VALUES (%s, %s, %s, %s, 'CREATED', %s)
        """,
        (str(uuid.uuid4()), booking["booking_id"], order_id, booking["total_amount"], f"test_{booking['booking_id']}"),
    )
    db.execute(
        "UPDATE bookings SET created_at = %s WHERE id = %s",
        ((datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(), booking["booking_id"]),
    )
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    reserved = db.fetch_one(
        """
        SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS reserved_admits
        FROM bookings b
        JOIN booking_items bi ON bi.booking_id = b.id
        JOIN ticket_tiers tt ON tt.id = bi.tier_id
        WHERE b.event_id = %s AND b.id <> %s
          AND (
            b.status IN ('PAID', 'OFFLINE_PAID')
            OR (b.status = 'PENDING_PAYMENT' AND b.created_at >= %s)
          )
        """,
        (EVENT_ID, booking["booking_id"], cutoff),
    )["reserved_admits"]
    db.execute("UPDATE events SET total_capacity = %s WHERE id = %s", (int(reserved) + 1, EVENT_ID))
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    sold = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Replacement Buyer",
            "buyer_email": "replacement@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    assert sold.status_code == 200
    body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_late_capture",
                        "order_id": order_id,
                        "amount": int(round(booking["total_amount"] * 100)),
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
    ).encode()
    signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    response = client.post("/api/v1/webhooks/razorpay", content=body, headers={"X-Razorpay-Signature": signature})

    assert response.status_code == 200
    assert response.json()["reconciliation_required"] is True
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking["booking_id"],))["status"] == "PAYMENT_REVIEW"
    assert db.fetch_one("SELECT status FROM payments WHERE razorpay_order_id = %s", (order_id,))["status"] == "PAID_REVIEW"
    assert admin_service.get_dashboard_metrics(EVENT_ID)["payment_review_count"] == 1
    assert db.fetch_one(
        "SELECT id FROM tickets WHERE booking_id = %s",
        (booking["booking_id"],),
    ) is None
    db.execute("UPDATE events SET total_capacity = 5000 WHERE id = %s", (EVENT_ID,))


def test_offline_collector_can_issue_cash_ticket(client: TestClient, monkeypatch):
    monkeypatch.setattr(booking_service, "queue_and_send_ticket_email", lambda *_args: None)
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    response = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Cash Buyer",
            "buyer_email": "cash-buyer@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "OFFLINE_PAID"
    assert data["ticket_code"].isdigit() and len(data["ticket_code"]) == 6
    assert db.fetch_one("SELECT payment_method FROM bookings WHERE id = %s", (data["booking_id"],))["payment_method"] == "OFFLINE_CASH"
    assert db.fetch_one(
        "SELECT action FROM audit_logs WHERE entity_id = %s",
        (data["booking_id"],),
    )["action"] == "OFFLINE_CASH_BOOKING_CREATED"


def test_offline_order_limit_cannot_be_bypassed_with_duplicate_tier_lines(client: TestClient):
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    response = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Limit Buyer",
            "buyer_email": "limit-buyer@example.com",
            "buyer_phone": "9876543210",
            "items": [
                {"tier_id": STD_SINGLE_TIER_ID, "quantity": 6},
                {"tier_id": STD_SINGLE_TIER_ID, "quantity": 5},
            ],
        },
    )
    assert response.status_code == 400


def test_food_claims_are_independent_and_cannot_exceed_group_size(client: TestClient, monkeypatch):
    monkeypatch.setattr(booking_service, "queue_and_send_ticket_email", lambda *_args: None)
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    booking = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Group Buyer",
            "buyer_email": "group-buyer@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": VIP_GROUP5_TIER_ID, "quantity": 1}],
        },
    ).json()
    ticket = db.fetch_one("SELECT id, qr_token FROM tickets WHERE booking_id = %s", (booking["booking_id"],))
    food_staff_id = assign_test_staff("FOOD_STAFF")
    headers = {"X-Test-User-Roles": "FOOD_STAFF", "X-Test-User-Id": food_staff_id}

    lookup = client.post(
        "/api/v1/validation/food/lookup",
        headers=headers,
        json={"event_id": EVENT_ID, "qr_token": ticket["qr_token"]},
    )
    assert lookup.status_code == 200
    assert lookup.json()["food_remaining"] == 5

    first = client.post(
        "/api/v1/validation/food/validate",
        headers=headers,
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "quantity": 3, "method": "QR"},
    )
    second = client.post(
        "/api/v1/validation/food/validate",
        headers=headers,
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "quantity": 2, "method": "MANUAL"},
    )
    over_claim = client.post(
        "/api/v1/validation/food/validate",
        headers=headers,
        json={"event_id": EVENT_ID, "ticket_id": ticket["id"], "quantity": 1, "method": "QR"},
    )

    assert first.status_code == second.status_code == 200
    assert first.json()["food_remaining"] == 2
    assert second.json()["food_remaining"] == 0
    assert over_claim.status_code == 400
    assert len(db.fetch_all("SELECT id FROM food_checkins WHERE ticket_id = %s", (ticket["id"],))) == 2


def test_event_manager_access_is_limited_to_assigned_event(client: TestClient):
    manager_id = str(uuid.uuid4())
    role = db.fetch_one("SELECT id FROM roles WHERE name = 'EVENT_MANAGER'")
    db.execute(
        "INSERT INTO staff_profiles (id, email, full_name, is_active) VALUES (%s, %s, %s, %s)",
        (manager_id, "manager@example.com", "Event Manager", 1),
    )
    db.execute(
        "INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s)",
        (str(uuid.uuid4()), manager_id, role["id"]),
    )

    assigned = client.put(
        f"/api/v1/admin/events/{EVENT_ID}/managers",
        headers={"X-Test-User-Roles": "SUPER_ADMIN"},
        json={"user_ids": [manager_id]},
    )
    assert assigned.status_code == 200

    headers = {"X-Test-User-Roles": "EVENT_MANAGER", "X-Test-User-Id": manager_id}
    assigned_events = client.get("/api/v1/auth/events", headers=headers)
    missing_scope = client.get("/api/v1/admin/dashboard", headers=headers)
    allowed = client.get(f"/api/v1/admin/dashboard?event_id={EVENT_ID}", headers=headers)
    denied = client.get("/api/v1/admin/dashboard?event_id=22222222-2222-4222-8222-222222222222", headers=headers)

    assert missing_scope.status_code == 400
    assert assigned_events.status_code == 200
    assert [event["id"] for event in assigned_events.json()["events"]] == [EVENT_ID]
    assert allowed.status_code == 200
    assert "offline_revenue" in allowed.json()
    assert denied.status_code == 403


def test_super_admin_can_read_event_staff_assignments(client: TestClient):
    manager_id = assign_test_staff("EVENT_MANAGER")
    response = client.get(
        f"/api/v1/admin/events/{EVENT_ID}/staff",
        headers={"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": "00000000-0000-0000-0000-000000000001"},
    )

    assert response.status_code == 200
    assert {"user_id": manager_id, "role_name": "EVENT_MANAGER"} in response.json()["assignments"]


def test_super_admin_role_updates_are_atomic_and_audited(client: TestClient):
    actor_id = str(uuid.uuid4())
    target_id = str(uuid.uuid4())
    db.execute(
        "INSERT INTO staff_profiles (id, email, full_name, is_active) VALUES (%s, %s, %s, 1)",
        (actor_id, f"{actor_id}@example.com", "Role Admin"),
    )
    db.execute(
        "INSERT INTO staff_profiles (id, email, full_name, is_active) VALUES (%s, %s, %s, 1)",
        (target_id, f"{target_id}@example.com", "Role Target"),
    )
    gate_role = db.fetch_one("SELECT id FROM roles WHERE name = %s", ("GATE_STAFF",))
    db.execute(
        "INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s)",
        (str(uuid.uuid4()), target_id, gate_role["id"]),
    )

    headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": actor_id}
    updated = client.patch(
        f"/api/v1/admin/staff/{target_id}/roles",
        headers=headers,
        json={"roles": ["ADMIN", "FOOD_STAFF"]},
    )

    assert updated.status_code == 200
    assert updated.json()["roles"] == ["ADMIN", "FOOD_STAFF"]
    audit = db.fetch_one(
        "SELECT action, metadata FROM audit_logs WHERE action = %s AND entity_id = %s",
        ("STAFF_ROLES_UPDATED", target_id),
    )
    assert audit["action"] == "STAFF_ROLES_UPDATED"
    assert json.loads(audit["metadata"]) == {
        "before": ["GATE_STAFF"],
        "after": ["ADMIN", "FOOD_STAFF"],
    }

    invalid = client.patch(
        f"/api/v1/admin/staff/{target_id}/roles",
        headers=headers,
        json={"roles": ["UNKNOWN_ROLE"]},
    )
    current_roles = db.fetch_all(
        "SELECT r.name FROM roles r JOIN user_roles ur ON ur.role_id = r.id WHERE ur.user_id = %s ORDER BY r.name",
        (target_id,),
    )
    assert invalid.status_code == 400
    assert [row["name"] for row in current_roles] == ["ADMIN", "FOOD_STAFF"]


def test_sales_remain_paused_until_event_setup_is_confirmed(client: TestClient):
    db.execute(
        "UPDATE events SET setup_confirmed = 0 WHERE id = %s",
        (EVENT_ID,),
    )
    response = client.post(
        "/api/v1/offline/registrations",
        headers={
            "X-Test-User-Roles": "OFFLINE_COLLECTOR",
            "X-Test-User-Id": assign_test_staff("OFFLINE_COLLECTOR"),
        },
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Preview Buyer",
            "buyer_email": "preview@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    db.execute(
        "UPDATE events SET setup_confirmed = 1 WHERE id = %s",
        (EVENT_ID,),
    )

    assert response.status_code == 409


def test_event_edit_validates_time_windows_and_pauses_sales(client: TestClient):
    headers = {"X-Test-User-Roles": "ADMIN"}
    invalid = client.patch(
        f"/api/v1/admin/events/{EVENT_ID}",
        headers=headers,
        json={"start_time": "2027-01-02T00:00:00+00:00"},
    )
    assert invalid.status_code == 422

    updated = client.patch(
        f"/api/v1/admin/events/{EVENT_ID}",
        headers=headers,
        json={"venue": "Confirmed Test Venue"},
    )
    assert updated.status_code == 200
    catalog = client.get("/api/v1/events/ignite-hyd-nye").json()
    assert catalog["venue"] == "Confirmed Test Venue"
    assert catalog["event_setup_confirmed"] is False


def test_admin_can_create_draft_event_and_confirm_only_that_event(client: TestClient):
    headers = {"X-Test-User-Roles": "SUPER_ADMIN"}
    db.execute("UPDATE events SET setup_confirmed = 0 WHERE id = %s", (EVENT_ID,))
    created = client.post(
        "/api/v1/admin/events",
        headers=headers,
        json={
            "title": "New Year Afterparty",
            "slug": "new-year-afterparty",
            "venue": "Downtown Hall",
            "start_time": "2027-01-01T20:00:00+05:30",
            "end_time": "2027-01-02T01:00:00+05:30",
            "booking_open_at": "2026-12-01T00:00:00+05:30",
            "booking_close_at": "2027-01-01T22:00:00+05:30",
            "total_capacity": 800,
            "template_event_id": EVENT_ID,
        },
    )

    assert created.status_code == 201
    event = created.json()
    assert event["status"] == "DRAFT"
    assert event["setup_confirmed"] in (False, 0)
    assert db.fetch_one("SELECT COUNT(*) AS total FROM ticket_categories WHERE event_id = %s", (event["id"],))["total"] == 2
    assert client.get("/api/v1/events/new-year-afterparty").status_code == 404

    published = client.patch(
        f"/api/v1/admin/events/{event['id']}",
        headers=headers,
        json={"status": "PUBLISHED"},
    )
    confirmed = client.put(
        f"/api/v1/admin/events/{event['id']}/setup-confirmation",
        headers=headers,
        json={"confirmed": True},
    )

    assert published.status_code == 200
    assert confirmed.status_code == 200
    assert client.get("/api/v1/events/new-year-afterparty").json()["event_setup_confirmed"] is True
    assert db.fetch_one("SELECT setup_confirmed FROM events WHERE id = %s", (EVENT_ID,))["setup_confirmed"] == 0


def _insert_payment_review_booking():
    booking_id = str(uuid.uuid4())
    payment_id = str(uuid.uuid4())
    db.execute(
        """
        INSERT INTO bookings (
            id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
            subtotal_amount, convenience_fee, total_amount, status, payment_method, guest_token_hash
        ) VALUES (%s, %s, %s, %s, %s, %s, 1000, 0, 1000, 'PAYMENT_REVIEW', 'ONLINE', 'stored-token-hash')
        """,
        (booking_id, f"REV-{booking_id[:8]}", EVENT_ID, "Review Buyer", f"{booking_id}@example.com", "9876543210"),
    )
    db.execute(
        """
        INSERT INTO booking_items (id, booking_id, tier_id, pricing_phase_id, unit_price, quantity, line_total)
        VALUES (%s, %s, %s, %s, 1000, 1, 1000)
        """,
        (
            str(uuid.uuid4()),
            booking_id,
            STD_SINGLE_TIER_ID,
            "44444444-4444-4444-8444-444444440202",
        ),
    )
    db.execute(
        """
        INSERT INTO payments (id, booking_id, razorpay_order_id, razorpay_payment_id, amount, currency, status)
        VALUES (%s, %s, %s, %s, 1000, 'INR', 'PAID_REVIEW')
        """,
        (payment_id, booking_id, f"order_{booking_id}", f"pay_{booking_id}"),
    )
    return booking_id, payment_id


def test_payment_reconciliation_requires_gateway_match_then_issues_ticket(client: TestClient, monkeypatch):
    booking_id, payment_id = _insert_payment_review_booking()
    actor_id = assign_test_staff("SUPER_ADMIN")
    payment = {
        "id": f"pay_{booking_id}",
        "order_id": f"order_{booking_id}",
        "amount": 100000,
        "currency": "INR",
        "status": "captured",
    }

    class FakeGatewayPayment:
        def fetch(self, _payment_id):
            return payment

    class FakeGateway:
        payment = FakeGatewayPayment()

    monkeypatch.setattr(payment_service, "_get_razorpay_client", lambda: FakeGateway())
    email_payloads = []
    monkeypatch.setattr(payment_service, "queue_and_send_ticket_email", lambda *args: email_payloads.append(args))
    headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": actor_id}

    payment["amount"] = 99999
    mismatch = client.post(f"/api/v1/admin/payments/{payment_id}/reconcile", headers=headers)
    assert mismatch.status_code == 409
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking_id,))["status"] == "PAYMENT_REVIEW"

    payment["amount"] = 100000
    reconciled = client.post(f"/api/v1/admin/payments/{payment_id}/reconcile", headers=headers)

    assert reconciled.status_code == 200
    assert reconciled.json()["reconciled"] is True
    assert db.fetch_one("SELECT status FROM bookings WHERE id = %s", (booking_id,))["status"] == "PAID"
    assert db.fetch_one("SELECT status FROM payments WHERE id = %s", (payment_id,))["status"] == "PAID"
    assert db.fetch_one("SELECT id FROM tickets WHERE booking_id = %s", (booking_id,))
    assert email_payloads
    assert db.fetch_one("SELECT email_guest_token_hash FROM bookings WHERE id = %s", (booking_id,))["email_guest_token_hash"]


def test_finance_reports_and_settlement_ledger_are_event_scoped_and_audited(client: TestClient):
    booking_id = str(uuid.uuid4())
    ticket_id = str(uuid.uuid4())
    db.execute(
        """
        INSERT INTO bookings (
            id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
            subtotal_amount, convenience_fee, total_amount, status, payment_method, guest_token_hash
        ) VALUES (%s, %s, %s, 'Report Buyer', 'reports-only@example.com', '9876543210', 800, 0, 800, 'OFFLINE_PAID', 'OFFLINE_CASH', 'report-token-hash')
        """,
        (booking_id, f"RPT-{booking_id[:8]}", EVENT_ID),
    )
    db.execute(
        """
        INSERT INTO tickets (id, event_id, booking_id, tier_id, ticket_code, qr_token, admits_total)
        VALUES (%s, %s, %s, %s, %s, %s, 1)
        """,
        (ticket_id, EVENT_ID, booking_id, STD_SINGLE_TIER_ID, f"R{booking_id[:5]}", f"report-qr-{ticket_id}"),
    )
    db.execute(
        """
        INSERT INTO gate_checkins (id, ticket_id, event_id, headcount_entered, method, gate_location)
        VALUES (%s, %s, %s, 1, 'QR', 'North Gate')
        """,
        (str(uuid.uuid4()), ticket_id, EVENT_ID),
    )
    db.execute(
        """
        INSERT INTO food_checkins (id, ticket_id, event_id, quantity, method, counter)
        VALUES (%s, %s, %s, 2, 'QR', 'Food Court')
        """,
        (str(uuid.uuid4()), ticket_id, EVENT_ID),
    )

    headers = {"X-Test-User-Roles": "SUPER_ADMIN"}
    attendees = client.get(
        f"/api/v1/admin/reports/attendees?event_id={EVENT_ID}&search=reports-only%40example.com",
        headers=headers,
    )
    gate = client.get(
        f"/api/v1/admin/reports/gate-entries?event_id={EVENT_ID}&search=reports-only%40example.com",
        headers=headers,
    )
    food = client.get(
        f"/api/v1/admin/reports/food-claims?event_id={EVENT_ID}&search=reports-only%40example.com",
        headers=headers,
    )
    summary = client.get(f"/api/v1/admin/reports/finance?event_id={EVENT_ID}", headers=headers)

    assert attendees.status_code == gate.status_code == food.status_code == summary.status_code == 200
    assert attendees.json()["total"] == 1
    assert attendees.json()["attendees"][0]["buyer_email"] == "reports-only@example.com"
    assert "ticket_code" in attendees.json()["attendees"][0]
    assert "admits_used" in attendees.json()["attendees"][0]
    assert "food_claimed" in attendees.json()["attendees"][0]
    assert gate.json()["gate_entries"][0]["gate_location"] == "North Gate"
    assert food.json()["food_claims"][0]["quantity"] == 2
    assert summary.json()["offline_revenue"] >= 800

    actor_id = assign_test_staff("SUPER_ADMIN")
    settlement_headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": actor_id}
    created = client.post(
        f"/api/v1/admin/finance/events/{EVENT_ID}/settlements",
        headers=settlement_headers,
        json={"amount": 500, "settlement_date": "2026-12-31", "reference": "BANK-TRANSFER-001"},
    )
    assert created.status_code == 201
    settlement_id = created.json()["id"]
    duplicate = client.post(
        f"/api/v1/admin/finance/events/{EVENT_ID}/settlements",
        headers=settlement_headers,
        json={"amount": 500, "settlement_date": "2026-12-31", "reference": "BANK-TRANSFER-001"},
    )
    receipt = client.get(f"/api/v1/admin/finance/settlements/{settlement_id}/receipt", headers=settlement_headers)
    reversed_settlement = client.post(
        f"/api/v1/admin/finance/settlements/{settlement_id}/reverse",
        headers=settlement_headers,
        json={"reason": "Transfer reference was entered incorrectly"},
    )
    assert duplicate.status_code == 409
    assert receipt.status_code == 200 and "Settlement receipt" in receipt.text
    assert reversed_settlement.status_code == 200
    assert db.fetch_one(
        "SELECT action FROM audit_logs WHERE entity_type = 'FINANCE_SETTLEMENT' AND entity_id = %s AND action = 'FINANCE_SETTLEMENT_REVERSED'",
        (settlement_id,),
    )["action"] == "FINANCE_SETTLEMENT_REVERSED"


def test_gate_validation_disabled_and_admin_settings_and_booking_window(client: TestClient, monkeypatch):
    monkeypatch.setattr(booking_service, "queue_and_send_ticket_email", lambda *_args: None)
    sa_headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": assign_test_staff("SUPER_ADMIN")}

    settings_res = client.get("/api/v1/admin/settings", headers=sa_headers)
    assert settings_res.status_code == 200
    assert "early_bird_global" in settings_res.json()
    assert "convenience_fee" in settings_res.json()

    # Create offline ticket, then disable gate validation on the event
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    sold = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Gate Toggle Buyer",
            "buyer_email": "gate-toggle@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    ).json()
    gate_headers = {"X-Test-User-Roles": "GATE_STAFF", "X-Test-User-Id": assign_test_staff("GATE_STAFF")}
    db.execute("UPDATE events SET gate_validation_enabled = 0 WHERE id = %s", (EVENT_ID,))
    blocked_lookup = client.post(
        "/api/v1/validation/gate/lookup",
        headers=gate_headers,
        json={"event_id": EVENT_ID, "ticket_code": sold["ticket_code"]},
    )
    blocked_validate = client.post(
        "/api/v1/validation/gate/validate",
        headers=gate_headers,
        json={"event_id": EVENT_ID, "ticket_id": sold["ticket_id"], "headcount_entered": 1, "method": "MANUAL"},
    )
    db.execute("UPDATE events SET gate_validation_enabled = 1 WHERE id = %s", (EVENT_ID,))
    assert blocked_lookup.status_code == 400
    assert blocked_validate.status_code == 400

    # Booking close window enforcement
    db.execute(
        "UPDATE events SET booking_close_at = %s WHERE id = %s",
        ((datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), EVENT_ID),
    )
    closed_res = client.post(
        "/api/v1/offline/registrations",
        headers={"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id},
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Closed Window Buyer",
            "buyer_email": "closed-window@example.com",
            "buyer_phone": "9876543210",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    db.execute("UPDATE events SET booking_close_at = '2026-12-31T23:30:00+05:30' WHERE id = %s", (EVENT_ID,))
    assert closed_res.status_code == 409


def test_support_request_and_admin_resolution_email(client: TestClient, monkeypatch):
    from app.services import support_service

    sent_emails = []
    monkeypatch.setattr(support_service, "send_support_status_email", lambda **kw: sent_emails.append(kw))

    sub = client.post(
        "/api/v1/support",
        json={
            "requester_name": "Riya Sharma",
            "requester_email": "riya@example.com",
            "requester_phone": "9876543210",
            "booking_ref": "IGN-123456",
            "category": "TICKET_PASS",
            "subject": "Need pass link resent",
            "description": "I completed payment and need my Master QR pass link resent.",
        },
    )
    assert sub.status_code == 200
    req_id = sub.json()["id"]
    assert sub.json()["ticket_number"].startswith("SUP-")
    assert len(sent_emails) == 1

    admin_headers = {"X-Test-User-Roles": "ADMIN", "X-Test-User-Id": assign_test_staff("ADMIN")}
    listed = client.get("/api/v1/admin/support", headers=admin_headers)
    assert listed.status_code == 200
    assert any(r["id"] == req_id for r in listed.json()["requests"])

    in_prog = client.patch(
        f"/api/v1/admin/support/{req_id}",
        headers=admin_headers,
        json={"status": "UNDER_PROCESS", "admin_response": "Checking Razorpay ledger.", "send_email": True},
    )
    assert in_prog.status_code == 200
    assert in_prog.json()["status"] == "UNDER_PROCESS"
    assert in_prog.json()["email_sent"] is True

    resolved = client.patch(
        f"/api/v1/admin/support/{req_id}",
        headers=admin_headers,
        json={"status": "RESOLVED", "admin_response": "Ticket pass resent to your email.", "send_email": True},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "RESOLVED"
    assert len(sent_emails) == 3


def test_admin_bootstrap_returns_full_payload_and_respects_event_scope(client: TestClient):
    sa_headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": assign_test_staff("SUPER_ADMIN")}
    boot = client.get(f"/api/v1/admin/bootstrap?event_id={EVENT_ID}", headers=sa_headers)
    assert boot.status_code == 200
    payload = boot.json()
    assert payload["active_event_id"] == EVENT_ID
    assert "metrics" in payload
    assert "pricing_phases" in payload
    assert "settings" in payload
    assert "bookings" in payload
    if payload["bookings"]:
        first_booking = payload["bookings"][0]
        assert "tier_summary" in first_booking
        assert "tier_names" in first_booking
        assert "category_codes" in first_booking
        assert "ticket_code" in first_booking
        assert "admits_used" in first_booking
        assert "food_claimed" in first_booking
    bookings_res = client.get(f"/api/v1/admin/bookings?event_id={EVENT_ID}", headers=sa_headers)
    assert bookings_res.status_code == 200
    if bookings_res.json()["bookings"]:
        assert "food_claimed" in bookings_res.json()["bookings"][0]
    csv_res = client.get(f"/api/v1/admin/reports/bookings/csv?event_id={EVENT_ID}", headers=sa_headers)
    assert csv_res.status_code == 200
    csv_header = csv_res.text.splitlines()[0]
    assert "Pass Tiers" in csv_header
    assert "Gate Validated" in csv_header
    assert "Food Redeemed" in csv_header
    assert "finance" in payload
    assert "staff" in payload

    mgr_id = str(uuid.uuid4())
    role = db.fetch_one("SELECT id FROM roles WHERE name = 'EVENT_MANAGER'")
    db.execute("INSERT INTO staff_profiles (id, email, full_name, is_active) VALUES (%s, %s, %s, 1)", (mgr_id, "mgr-boot@example.com", "Mgr Boot"))
    db.execute("INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s)", (str(uuid.uuid4()), mgr_id, role["id"]))
    unassigned = client.get("/api/v1/admin/bootstrap", headers={"X-Test-User-Roles": "EVENT_MANAGER", "X-Test-User-Id": mgr_id})
    assert unassigned.status_code == 404


def test_self_service_payment_recovery_verifies_otp_and_issues_missing_ticket(client: TestClient, monkeypatch):
    captured_otp = {}
    sent_emails = []

    monkeypatch.setattr(otp_service, "send_otp_email", lambda email, code: captured_otp.update({"checkout": code}))
    monkeypatch.setattr(otp_service, "send_recovery_otp_email", lambda email, code: captured_otp.update({"recovery": code}))
    monkeypatch.setattr(
        payment_service,
        "queue_and_send_ticket_email",
        lambda booking, ticket, origin: sent_emails.append((booking["buyer_email"], ticket["id"])) or "outbox-1",
    )

    recovery_email = "recover-me@example.com"

    # Create booking normally using BOOKING_CHECKOUT OTP
    assert client.post("/api/v1/otp/send", json={"email": recovery_email}).status_code == 200
    checkout_ver = client.post(
        "/api/v1/otp/verify",
        json={"email": recovery_email, "otp": captured_otp["checkout"]},
    )
    assert checkout_ver.status_code == 200
    checkout_token = checkout_ver.json()["email_verification_token"]

    # Checkout OTP token must be rejected by PAYMENT_RECOVERY endpoint
    rejected = client.post(
        "/api/v1/payments/recover-by-email",
        json={"email": recovery_email, "email_verification_token": checkout_token},
    )
    assert rejected.status_code == 400

    booking_res = client.post(
        "/api/v1/bookings",
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Kavya Nair",
            "buyer_email": recovery_email,
            "buyer_phone": "9876543210",
            "email_verification_token": checkout_token,
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    assert booking_res.status_code == 200
    booking = booking_res.json()
    amount_paise = int(round(float(booking["total_amount"]) * 100))

    db.execute(
        """
        INSERT INTO payments (id, booking_id, gateway, razorpay_order_id, amount, currency, status, idempotency_key)
        VALUES (%s, %s, 'RAZORPAY', %s, %s, 'INR', 'CREATED', %s)
        """,
        (str(uuid.uuid4()), booking["booking_id"], "order_recover_123", booking["total_amount"], f"idem_{booking['booking_id']}"),
    )

    class FakeOrderApi:
        def payments(self, order_id: str):
            return {
                "entity": "collection",
                "count": 1,
                "items": [
                    {
                        "id": "pay_recover_999",
                        "order_id": order_id,
                        "status": "captured",
                        "amount": amount_paise,
                        "currency": "INR",
                    }
                ],
            }

    class FakePaymentApi:
        def fetch(self, payment_id: str):
            return {}

    class FakeRazorpayClient:
        order = FakeOrderApi()
        payment = FakePaymentApi()

    monkeypatch.setattr(payment_service, "_get_razorpay_client", lambda: FakeRazorpayClient())

    # Send & verify PAYMENT_RECOVERY OTP
    otp_send = client.post("/api/v1/otp/send", json={"email": recovery_email, "purpose": "PAYMENT_RECOVERY"})
    assert otp_send.status_code == 200
    otp_ver = client.post(
        "/api/v1/otp/verify",
        json={"email": recovery_email, "otp": captured_otp["recovery"], "purpose": "PAYMENT_RECOVERY"},
    )
    assert otp_ver.status_code == 200
    recovery_token = otp_ver.json()["email_verification_token"]

    recovered = client.post(
        "/api/v1/payments/recover-by-email",
        json={"email": recovery_email, "email_verification_token": recovery_token},
    )
    assert recovered.status_code == 200
    payload = recovered.json()
    assert payload["status"] == "SUCCESS"
    assert len(payload["tickets"]) == 1
    recovered_ticket = payload["tickets"][0]
    assert recovered_ticket["newly_issued"] is True
    assert recovered_ticket["booking_id"] == booking["booking_id"]
    assert len(sent_emails) == 1

    # Verify recovered guest ticket is immediately downloadable
    ticket_res = client.get(
        f"/api/v1/tickets/{recovered_ticket['ticket_id']}?token={recovered_ticket['guest_token']}"
    )
    assert ticket_res.status_code == 200
    assert ticket_res.json()["booking_ref"] == booking["booking_ref"]

    # Verified email with no bookings returns NOT_FOUND
    other_email = "nobody@example.com"
    assert client.post("/api/v1/otp/send", json={"email": other_email, "purpose": "PAYMENT_RECOVERY"}).status_code == 200
    other_ver = client.post(
        "/api/v1/otp/verify",
        json={"email": other_email, "otp": captured_otp["recovery"], "purpose": "PAYMENT_RECOVERY"},
    )
    missing = client.post(
        "/api/v1/payments/recover-by-email",
        json={"email": other_email, "email_verification_token": other_ver.json()["email_verification_token"]},
    )
    assert missing.status_code == 200
    assert missing.json()["status"] == "NOT_FOUND"


def test_offline_sales_supports_cash_and_online_razorpay_gateway(client: TestClient, monkeypatch):
    collector_id = assign_test_staff("OFFLINE_COLLECTOR")
    headers = {"X-Test-User-Roles": "OFFLINE_COLLECTOR", "X-Test-User-Id": collector_id}
    monkeypatch.setattr(payment_service, "queue_and_send_ticket_email", lambda *_args, **_kwargs: "outbox-ok")
    monkeypatch.setattr(booking_service, "queue_and_send_ticket_email", lambda *_args, **_kwargs: "outbox-cash")

    # 1. Cash mode -> direct OFFLINE_PAID booking + immediate ticket
    cash_res = client.post(
        "/api/v1/offline/registrations",
        headers=headers,
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Walkup Cash Buyer",
            "buyer_email": "cash-desk@example.com",
            "buyer_phone": "9876543210",
            "payment_mode": "CASH",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    assert cash_res.status_code == 200
    cash_data = cash_res.json()
    assert cash_data["status"] == "OFFLINE_PAID"
    assert cash_data["payment_mode"] == "CASH"
    assert cash_data["convenience_fee"] == 0.0
    assert "ticket_id" in cash_data

    # 2. Online mode -> PENDING_PAYMENT booking without ticket until Razorpay completes
    online_res = client.post(
        "/api/v1/offline/registrations",
        headers=headers,
        json={
            "event_id": EVENT_ID,
            "buyer_name": "Walkup UPI Buyer",
            "buyer_email": "upi-desk@example.com",
            "buyer_phone": "9876543211",
            "payment_mode": "ONLINE",
            "items": [{"tier_id": STD_SINGLE_TIER_ID, "quantity": 1}],
        },
    )
    assert online_res.status_code == 200
    online_data = online_res.json()
    assert online_data["status"] == "PENDING_PAYMENT"
    assert online_data["payment_mode"] == "ONLINE"
    assert "ticket_id" not in online_data

    class FakeOrderApi:
        def create(self, payload: dict):
            return {"id": "order_offline_online_1", "amount": payload["amount"], "currency": "INR"}

    class FakeGatewayClient:
        order = FakeOrderApi()

    monkeypatch.setattr(payment_service, "_get_razorpay_client", lambda: FakeGatewayClient())
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_offline")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "offline_secret")

    order_res = client.post(
        "/api/v1/payments/create-order",
        json={"booking_id": online_data["booking_id"], "guest_token": online_data["guest_token"]},
    )
    assert order_res.status_code == 200
    assert order_res.json()["order_id"] == "order_offline_online_1"

    payment_id = "pay_offline_online_1"
    sig = hmac.new(
        b"offline_secret",
        f"order_offline_online_1|{payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    verify_res = client.post(
        "/api/v1/payments/verify",
        json={
            "booking_id": online_data["booking_id"],
            "guest_token": online_data["guest_token"],
            "razorpay_order_id": "order_offline_online_1",
            "razorpay_payment_id": payment_id,
            "razorpay_signature": sig,
        },
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True
    assert "ticket_id" in verify_res.json()
    updated_booking = db.fetch_one("SELECT status FROM bookings WHERE id = %s", (online_data["booking_id"],))
    assert updated_booking["status"] == "PAID"


def test_admin_updates_venue_map_and_contact_details(client: TestClient):
    admin_headers = {"X-Test-User-Roles": "ADMIN", "X-Test-User-Id": assign_test_staff("ADMIN")}

    res = client.put(
        f"/api/v1/admin/events/{EVENT_ID}/venue-contact",
        headers=admin_headers,
        json={
            "venue": "Edulakanti Ram Reddy Gardens",
            "venue_address": "Near L.B Nagar, Hyderabad, Telangana",
            "hosted_by": "IGNITE.HYD × EESAREKKADA",
            "contact_phone": "+91 63052 77053",
            "contact_email": "help@ignitehyd.in",
            "schedule_label": "Dec 31st, 2026 (Thu) • 6:00 PM Golden Hour / 7:00 PM Onwards",
            "map_query": "Edulakanti Ram Reddy Gardens, LB Nagar, Hyderabad",
            "latitude": "17.3374",
            "longitude": "78.5435",
            "google_maps_url": "https://maps.google.com/?q=17.3374,78.5435",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["event"]["venue"] == "Edulakanti Ram Reddy Gardens"
    assert body["venue_contact"]["contact_phone"] == "+91 63052 77053"
    assert body["venue_contact"]["latitude"] == "17.3374"

    # Public catalog reflects updated venue, map, and contact details without pausing setup_confirmed
    catalog = client.get("/api/v1/events/ignite-hyd-nye").json()
    assert catalog["event_setup_confirmed"] is True
    assert catalog["venue"] == "Edulakanti Ram Reddy Gardens"
    assert catalog["venue_address"] == "Near L.B Nagar, Hyderabad, Telangana"
    assert catalog["venue_contact"]["contact_phone"] == "+91 63052 77053"
    assert catalog["venue_contact"]["longitude"] == "78.5435"

    # Staff bootstrap includes updated venue_contact under settings
    boot = client.get(f"/api/v1/admin/bootstrap?event_id={EVENT_ID}", headers=admin_headers)
    assert boot.status_code == 200
    assert boot.json()["settings"]["venue_contact"]["contact_email"] == "help@ignitehyd.in"


def test_csv_exports_respect_booking_filters(client: TestClient):
    sa_headers = {"X-Test-User-Roles": "SUPER_ADMIN", "X-Test-User-Id": assign_test_staff("SUPER_ADMIN")}
    vip_tier = db.fetch_one(
        """
        SELECT tt.id, tt.name, tpp.id AS phase_id
        FROM ticket_tiers tt
        JOIN ticket_categories tc ON tc.id = tt.category_id
        JOIN tier_pricing_phases tpp ON tpp.tier_id = tt.id
        WHERE tc.event_id = %s AND tc.code = 'VIP'
        LIMIT 1
        """,
        (EVENT_ID,),
    )
    std_tier = db.fetch_one(
        """
        SELECT tt.id, tt.name, tpp.id AS phase_id
        FROM ticket_tiers tt
        JOIN ticket_categories tc ON tc.id = tt.category_id
        JOIN tier_pricing_phases tpp ON tpp.tier_id = tt.id
        WHERE tc.event_id = %s AND tc.code = 'STANDARD'
        LIMIT 1
        """,
        (EVENT_ID,),
    )
    assert vip_tier and std_tier

    b_vip_cash = str(uuid.uuid4())
    b_std_online = str(uuid.uuid4())
    b_std_pending = str(uuid.uuid4())
    t_vip_cash = str(uuid.uuid4())
    t_std_online = str(uuid.uuid4())

    # 1) OFFLINE_PAID VIP booking: gate validated & food redeemed
    db.execute(
        """
        INSERT INTO bookings (
            id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
            subtotal_amount, convenience_fee, total_amount, status, payment_method, guest_token_hash
        ) VALUES (%s, %s, %s, 'Export VIP Cash', 'export-vip@example.com', '9000000001', 1500, 0, 1500, 'OFFLINE_PAID', 'OFFLINE_CASH', 'exp-tok-1')
        """,
        (b_vip_cash, "EXP-VIP-01", EVENT_ID),
    )
    db.execute(
        """
        INSERT INTO booking_items (id, booking_id, tier_id, pricing_phase_id, quantity, unit_price, line_total)
        VALUES (%s, %s, %s, %s, 1, 1500, 1500)
        """,
        (str(uuid.uuid4()), b_vip_cash, vip_tier["id"], vip_tier["phase_id"]),
    )
    db.execute(
        """
        INSERT INTO tickets (id, event_id, booking_id, tier_id, ticket_code, qr_token, admits_total, admits_used, food_claimed, status)
        VALUES (%s, %s, %s, %s, '910001', 'exp-qr-1', 1, 1, 1, 'GATE_VALIDATED')
        """,
        (t_vip_cash, EVENT_ID, b_vip_cash, vip_tier["id"]),
    )
    db.execute(
        """
        INSERT INTO food_checkins (id, ticket_id, event_id, quantity, method, counter)
        VALUES (%s, %s, %s, 1, 'CODE', 'Counter A')
        """,
        (str(uuid.uuid4()), t_vip_cash, EVENT_ID),
    )

    # 2) PAID STANDARD online booking: gate pending & food pending
    db.execute(
        """
        INSERT INTO bookings (
            id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
            subtotal_amount, convenience_fee, total_amount, status, payment_method, guest_token_hash
        ) VALUES (%s, %s, %s, 'Export Std Online', 'export-std@example.com', '9000000002', 800, 20, 820, 'PAID', 'ONLINE', 'exp-tok-2')
        """,
        (b_std_online, "EXP-STD-02", EVENT_ID),
    )
    db.execute(
        """
        INSERT INTO booking_items (id, booking_id, tier_id, pricing_phase_id, quantity, unit_price, line_total)
        VALUES (%s, %s, %s, %s, 1, 800, 800)
        """,
        (str(uuid.uuid4()), b_std_online, std_tier["id"], std_tier["phase_id"]),
    )
    db.execute(
        """
        INSERT INTO tickets (id, event_id, booking_id, tier_id, ticket_code, qr_token, admits_total, admits_used, food_claimed, status)
        VALUES (%s, %s, %s, %s, '910002', 'exp-qr-2', 1, 0, 0, 'ISSUED')
        """,
        (t_std_online, EVENT_ID, b_std_online, std_tier["id"]),
    )

    # 3) PENDING_PAYMENT STANDARD booking: no ticket yet
    db.execute(
        """
        INSERT INTO bookings (
            id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
            subtotal_amount, convenience_fee, total_amount, status, payment_method, guest_token_hash
        ) VALUES (%s, %s, %s, 'Export Pending Pay', 'export-pend@example.com', '9000000003', 800, 20, 820, 'PENDING_PAYMENT', 'ONLINE', 'exp-tok-3')
        """,
        (b_std_pending, "EXP-PND-03", EVENT_ID),
    )
    db.execute(
        """
        INSERT INTO booking_items (id, booking_id, tier_id, pricing_phase_id, quantity, unit_price, line_total)
        VALUES (%s, %s, %s, %s, 1, 800, 800)
        """,
        (str(uuid.uuid4()), b_std_pending, std_tier["id"], std_tier["phase_id"]),
    )

    # Filter bookings CSV by status + tier + gate + food + search
    r_vip = client.get(
        f"/api/v1/admin/reports/bookings/csv?event_id={EVENT_ID}&booking_status=OFFLINE_PAID&tier_filter=CAT:VIP&gate_status=VALIDATED&food_status=REDEEMED&search=910001",
        headers=sa_headers,
    )
    assert r_vip.status_code == 200
    vip_lines = r_vip.text.strip().splitlines()
    assert len(vip_lines) == 2
    assert "EXP-VIP-01" in vip_lines[1]

    # Filter bookings CSV by PENDING_PAYMENT + gate PENDING + food PENDING
    r_pending = client.get(
        f"/api/v1/admin/reports/bookings/csv?event_id={EVENT_ID}&booking_status=PENDING_PAYMENT&tier_filter=CAT:STANDARD&gate_status=PENDING&food_status=PENDING&search=EXP-PND-03",
        headers=sa_headers,
    )
    assert r_pending.status_code == 200
    pending_lines = r_pending.text.strip().splitlines()
    assert len(pending_lines) == 2
    assert "EXP-PND-03" in pending_lines[1]

    # Cash sales CSV respects tier/gate/food filters too
    r_cash_std = client.get(
        f"/api/v1/admin/reports/bookings/csv?event_id={EVENT_ID}&offline_only=true&tier_filter=CAT:VIP&search=EXP-VIP-01",
        headers=sa_headers,
    )
    assert r_cash_std.status_code == 200
    assert "EXP-VIP-01" in r_cash_std.text
    assert "EXP-STD-02" not in r_cash_std.text

    # Food claims CSV respects booking_status, tier_filter, gate_status, food_status, and search
    r_food_vip = client.get(
        f"/api/v1/admin/reports/food-checkins/csv?event_id={EVENT_ID}&booking_status=OFFLINE_PAID&tier_filter=CAT:VIP&gate_status=VALIDATED&food_status=REDEEMED&search=EXP-VIP-01",
        headers=sa_headers,
    )
    assert r_food_vip.status_code == 200
    food_lines = r_food_vip.text.strip().splitlines()
    assert len(food_lines) == 2
    assert "EXP-VIP-01" in food_lines[1]

    r_food_pending = client.get(
        f"/api/v1/admin/reports/food-checkins/csv?event_id={EVENT_ID}&food_status=PENDING&search=EXP-VIP-01",
        headers=sa_headers,
    )
    assert r_food_pending.status_code == 200
    assert len(r_food_pending.text.strip().splitlines()) == 1
