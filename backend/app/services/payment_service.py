import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
import razorpay
from fastapi import HTTPException, status

from app.config import settings
from app.db import db
from app.services.email_service import queue_and_send_ticket_email
from app.services.otp_service import assert_email_verified_token
from app.services.ticket_service import issue_master_ticket_for_booking
from app.utils.security import now_iso, sha256_hex

BOOKING_RESERVATION_MINUTES = 15
logger = logging.getLogger(__name__)


def _reservation_expiry(booking: Dict[str, Any]) -> datetime:
    created_at = booking["created_at"]
    if not isinstance(created_at, datetime):
        created_at = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at + timedelta(minutes=BOOKING_RESERVATION_MINUTES)


def _expire_pending_booking(booking: Dict[str, Any]) -> None:
    db.execute(
        "UPDATE bookings SET status = 'CANCELLED', updated_at = %s WHERE id = %s AND status = 'PENDING_PAYMENT'",
        (now_iso(), booking["id"]),
    )
    db.execute(
        "UPDATE payments SET status = 'SUPERSEDED', updated_at = %s WHERE booking_id = %s AND status = 'CREATED'",
        (now_iso(), booking["id"]),
    )


def _get_razorpay_client() -> razorpay.Client:
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Razorpay is not configured.")
    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    if not settings.RAZORPAY_SSL_VERIFY and settings.APP_ENV not in ("production", "prod"):
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        client.session.verify = False
        client.cert_path = False
    return client


def create_razorpay_order(booking_id: str, guest_token: str) -> Dict[str, Any]:
    booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking_id,))
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    if not hmac.compare_digest(sha256_hex(guest_token.strip()), booking["guest_token_hash"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid guest token.")

    if booking["status"] in ("PAID", "OFFLINE_PAID"):
        ticket = issue_master_ticket_for_booking(booking_id)
        return {"already_paid": True, "ticket_id": ticket["id"], "guest_token": guest_token}
    if booking["status"] != "PENDING_PAYMENT":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This booking is no longer payable.")
    if datetime.now(timezone.utc) >= _reservation_expiry(booking):
        _expire_pending_booking(booking)
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This booking reservation expired. Please start checkout again.")

    amount_paise = int(round(float(booking["total_amount"]) * 100))
    idempotency_key = f"order_{booking_id}_{amount_paise}"

    existing_payment = db.fetch_one(
        "SELECT * FROM payments WHERE booking_id = %s AND status = 'CREATED' ORDER BY created_at DESC LIMIT 1",
        (booking_id,),
    )
    if existing_payment and existing_payment.get("razorpay_order_id"):
        return {
            "already_paid": False,
            "razorpay_key_id": settings.RAZORPAY_KEY_ID,
            "order_id": existing_payment["razorpay_order_id"],
            "amount": amount_paise,
            "currency": "INR",
            "booking_ref": booking["booking_ref"],
        }

    client = _get_razorpay_client()
    order = client.order.create(
        {
            "amount": amount_paise,
            "currency": "INR",
            "receipt": booking["booking_ref"],
            "notes": {"booking_id": booking_id, "event_id": booking["event_id"]},
        }
    )

    db.execute(
        """
        INSERT INTO payments (id, booking_id, gateway, razorpay_order_id, amount, currency, status, idempotency_key, raw_response)
        VALUES (%s, %s, 'RAZORPAY', %s, %s, 'INR', 'CREATED', %s, %s)
        """,
        (str(uuid.uuid4()), booking_id, order["id"], booking["total_amount"], idempotency_key, json.dumps(order)),
    )

    return {
        "already_paid": False,
        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
        "order_id": order["id"],
        "amount": amount_paise,
        "currency": "INR",
        "booking_ref": booking["booking_ref"],
    }


def verify_razorpay_payment(
    booking_id: str,
    guest_token: str,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    origin_url: str,
) -> Dict[str, Any]:
    booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking_id,))
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    if not hmac.compare_digest(sha256_hex(guest_token.strip()), booking["guest_token_hash"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid guest token.")
    if booking["status"] not in ("PENDING_PAYMENT", "PAID"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This booking is no longer payable.")
    if booking["status"] == "PENDING_PAYMENT" and datetime.now(timezone.utc) >= _reservation_expiry(booking):
        _expire_pending_booking(booking)
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This booking reservation expired. Please contact support if your payment was charged.")

    payment = db.fetch_one(
        """
        SELECT * FROM payments
        WHERE booking_id = %s AND razorpay_order_id = %s
        """,
        (booking_id, razorpay_order_id),
    )
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Razorpay order does not belong to this booking.",
        )

    if not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Razorpay secret not configured.")

    payload = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected_sig = hmac.new(settings.RAZORPAY_KEY_SECRET.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, razorpay_signature):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Razorpay payment signature.")

    if payment["status"] == "PAID":
        if payment.get("razorpay_payment_id") != razorpay_payment_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order was already paid with a different payment.")
        ticket = issue_master_ticket_for_booking(booking_id)
        return {
            "verified": True,
            "booking_id": booking_id,
            "ticket_id": ticket["id"],
            "ticket_code": ticket["ticket_code"],
            "guest_token": guest_token,
        }

    if payment["status"] != "CREATED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This payment order is no longer payable.")

    updated = db.execute(
        """
        UPDATE payments
        SET razorpay_payment_id = %s, razorpay_signature = %s, status = 'PAID', updated_at = %s
        WHERE razorpay_order_id = %s AND booking_id = %s AND status = 'CREATED'
        """,
        (razorpay_payment_id, razorpay_signature, now_iso(), razorpay_order_id, booking_id),
    )
    if updated != 1:
        current_payment = db.fetch_one(
            "SELECT status, razorpay_payment_id FROM payments WHERE booking_id = %s AND razorpay_order_id = %s",
            (booking_id, razorpay_order_id),
        )
        if not current_payment or current_payment["status"] != "PAID" or current_payment["razorpay_payment_id"] != razorpay_payment_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment status changed; refresh and try again.")
        ticket = issue_master_ticket_for_booking(booking_id)
        return {
            "verified": True,
            "booking_id": booking_id,
            "ticket_id": ticket["id"],
            "ticket_code": ticket["ticket_code"],
            "guest_token": guest_token,
        }

    db.execute("UPDATE bookings SET status = 'PAID', updated_at = %s WHERE id = %s", (now_iso(), booking_id))

    ticket = issue_master_ticket_for_booking(booking_id)
    booking_with_token = {**booking, "raw_guest_token": guest_token}
    queue_and_send_ticket_email(booking_with_token, ticket, origin_url)

    return {
        "verified": True,
        "booking_id": booking_id,
        "ticket_id": ticket["id"],
        "ticket_code": ticket["ticket_code"],
        "guest_token": guest_token,
    }


def handle_razorpay_webhook(raw_body: bytes, signature: str, origin_url: str) -> Dict[str, Any]:
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Webhook secret not configured.")

    expected = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature or ""):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature.")

    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload.")

    if not isinstance(data, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload.")
    if data.get("event") not in ("payment.captured", "order.paid"):
        return {"received": True}

    payload = data.get("payload")
    payment_payload = payload.get("payment") if isinstance(payload, dict) else None
    entity = payment_payload.get("entity") if isinstance(payment_payload, dict) else None
    if not isinstance(entity, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Webhook payment data is incomplete.")
    order_id = entity.get("order_id")
    payment_id = entity.get("id")
    if (
        not isinstance(order_id, str)
        or not order_id
        or not isinstance(payment_id, str)
        or not payment_id
        or entity.get("status") != "captured"
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Webhook payment data is incomplete.")

    try:
        captured_amount = int(entity["amount"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Webhook payment amount is invalid.")
    currency = str(entity.get("currency", "")).upper()
    review_reason = None
    fulfilled = False

    payment_query = """
        SELECT p.*, b.status AS booking_status, b.created_at AS booking_created_at,
               b.event_id, e.total_capacity
        FROM payments p
        JOIN bookings b ON b.id = p.booking_id
        JOIN events e ON e.id = b.event_id
        WHERE p.razorpay_order_id = %s
    """
    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()

        def fetch_payment():
            cur.execute(db._adapt_sql(payment_query), (order_id,))
            row = cur.fetchone()
            return dict(row) if row else None

        payment = fetch_payment()
        if not payment:
            return {"received": True}

        if not db.use_sqlite:
            cur.execute(db._adapt_sql("SELECT id FROM events WHERE id = %s FOR UPDATE"), (payment["event_id"],))
            cur.fetchone()
            payment = fetch_payment()

        if captured_amount != int(round(float(payment["amount"]) * 100)) or currency != payment["currency"].upper():
            review_reason = "Captured amount or currency does not match the booking."
        elif payment["status"] == "PAID_REVIEW":
            return {"received": True, "reconciliation_required": True}
        elif payment["status"] == "PAID" and payment.get("razorpay_payment_id") != payment_id:
            review_reason = "A different payment was already recorded for this order."
        elif payment["booking_status"] in ("PAID", "OFFLINE_PAID"):
            if payment["status"] == "PAID" and payment.get("razorpay_payment_id") == payment_id:
                fulfilled = True
            else:
                review_reason = "The booking was already paid through another payment."
        elif payment["booking_status"] not in ("PENDING_PAYMENT", "CANCELLED"):
            review_reason = "The booking is not in a payable or recoverable state."
        elif payment["status"] not in ("CREATED", "SUPERSEDED", "PAID"):
            review_reason = "The payment order is not in a recoverable state."
        else:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=BOOKING_RESERVATION_MINUTES)
            cur.execute(
                db._adapt_sql(
                    """
                    SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS reserved_admits
                    FROM bookings b
                    JOIN booking_items bi ON bi.booking_id = b.id
                    JOIN ticket_tiers tt ON tt.id = bi.tier_id
                    WHERE b.event_id = %s AND b.id <> %s
                      AND (
                        b.status IN ('PAID', 'OFFLINE_PAID', 'PAYMENT_REVIEW')
                        OR (b.status = 'PENDING_PAYMENT' AND b.created_at >= %s)
                      )
                    """
                ),
                (payment["event_id"], payment["booking_id"], cutoff.isoformat()),
            )
            reserved_admits = int(cur.fetchone()["reserved_admits"])
            cur.execute(
                db._adapt_sql(
                    """
                    SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS booking_admits
                    FROM booking_items bi
                    JOIN ticket_tiers tt ON tt.id = bi.tier_id
                    WHERE bi.booking_id = %s
                    """
                ),
                (payment["booking_id"],),
            )
            booking_admits = int(cur.fetchone()["booking_admits"])
            if reserved_admits + booking_admits > int(payment["total_capacity"]):
                review_reason = "The expired reservation capacity has since been sold."
            else:
                if payment["status"] != "PAID":
                    cur.execute(
                        db._adapt_sql(
                            """
                            UPDATE payments SET razorpay_payment_id = %s, status = 'PAID', updated_at = %s
                            WHERE id = %s AND status IN ('CREATED', 'SUPERSEDED')
                            """
                        ),
                        (payment_id, now_iso(), payment["id"]),
                    )
                cur.execute(
                    db._adapt_sql(
                        "UPDATE bookings SET status = 'PAID', updated_at = %s WHERE id = %s"
                    ),
                    (now_iso(), payment["booking_id"]),
                )
                fulfilled = True

        if review_reason:
            cur.execute(
                db._adapt_sql(
                    """
                    UPDATE payments
                    SET razorpay_payment_id = %s, status = 'PAID_REVIEW', updated_at = %s
                    WHERE id = %s AND status <> 'PAID_REVIEW'
                    """
                ),
                (payment_id, now_iso(), payment["id"]),
            )
            if payment["booking_status"] not in ("PAID", "OFFLINE_PAID"):
                cur.execute(
                    db._adapt_sql(
                        "UPDATE bookings SET status = 'PAYMENT_REVIEW', updated_at = %s WHERE id = %s"
                    ),
                    (now_iso(), payment["booking_id"]),
                )
            cur.execute(
                db._adapt_sql(
                    """
                    INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata)
                    VALUES (%s, 'CAPTURED_PAYMENT_REQUIRES_RECONCILIATION', 'BOOKING', %s, %s)
                    """
                ),
                (
                    str(uuid.uuid4()),
                    payment["booking_id"],
                    json.dumps({"reason": review_reason, "order_id": order_id, "payment_id": payment_id}),
                ),
            )

    if review_reason:
        return {"received": True, "reconciliation_required": True}
    if not fulfilled:
        return {"received": True}

    ticket = issue_master_ticket_for_booking(payment["booking_id"])
    existing_email = db.fetch_one(
        """
        SELECT status FROM email_outbox
        WHERE booking_id = %s AND template_name = 'TICKET_CONFIRMED'
        ORDER BY created_at DESC LIMIT 1
        """,
        (payment["booking_id"],),
    )
    if not existing_email or existing_email["status"] != "SENT":
        guest_token = secrets.token_urlsafe(32)
        db.execute(
            "UPDATE bookings SET email_guest_token_hash = %s WHERE id = %s",
            (sha256_hex(guest_token), payment["booking_id"]),
        )
        booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (payment["booking_id"],))
        booking["raw_guest_token"] = guest_token
        queue_and_send_ticket_email(booking, ticket, origin_url)
    return {"received": True}


def reconcile_reviewed_payment(payment_id: str, actor_id: str, origin_url: str) -> Dict[str, Any]:
    review = db.fetch_one(
        """
        SELECT p.id, p.razorpay_payment_id, p.razorpay_order_id, p.amount, p.currency,
               p.status AS payment_status, b.id AS booking_id, b.event_id, b.status AS booking_status
        FROM payments p
        JOIN bookings b ON b.id = p.booking_id
        WHERE p.id = %s
        """,
        (payment_id,),
    )
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")
    if review["payment_status"] not in ("PAID_REVIEW", "PAID"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This payment is not awaiting reconciliation.")
    if not review.get("razorpay_payment_id") or not review.get("razorpay_order_id"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Gateway payment identifiers are missing.")

    try:
        gateway_payment = _get_razorpay_client().payment.fetch(review["razorpay_payment_id"])
    except HTTPException:
        raise
    except Exception:
        logger.exception("Razorpay reconciliation lookup failed for payment %s", payment_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify this payment with Razorpay. No booking state was changed.",
        )
    if not isinstance(gateway_payment, dict):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Razorpay returned an invalid payment response.")

    gateway_status = str(gateway_payment.get("status", "")).lower()
    gateway_order_id = gateway_payment.get("order_id")
    gateway_payment_id = gateway_payment.get("id")
    try:
        gateway_amount = int(gateway_payment.get("amount"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Razorpay returned an invalid payment amount.")
    expected_amount = int(round(float(review["amount"]) * 100))
    gateway_currency = str(gateway_payment.get("currency", "")).upper()
    if gateway_status != "captured":
        _audit_payment_reconciliation(actor_id, payment_id, {"gateway_status": gateway_status, "reconciled": False})
        return {
            "reconciled": False,
            "gateway_status": gateway_status or "unknown",
            "message": "Razorpay has not captured this payment; the booking remains under review.",
        }
    if (
        gateway_order_id != review["razorpay_order_id"]
        or gateway_payment_id != review["razorpay_payment_id"]
        or gateway_amount != expected_amount
        or gateway_currency != str(review["currency"]).upper()
    ):
        _audit_payment_reconciliation(
            actor_id,
            payment_id,
            {"gateway_status": gateway_status, "reconciled": False, "reason": "Gateway details did not match the stored order."},
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Razorpay payment details do not match the recorded order; the booking remains under review.",
        )

    payment_query = """
        SELECT p.*, b.status AS booking_status, b.event_id, e.total_capacity
        FROM payments p
        JOIN bookings b ON b.id = p.booking_id
        JOIN events e ON e.id = b.event_id
        WHERE p.id = %s
    """
    booking_id = review["booking_id"]
    already_paid = False
    capacity_error = False
    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()

        def load_payment():
            cur.execute(db._adapt_sql(payment_query), (payment_id,))
            row = cur.fetchone()
            return dict(row) if row else None

        payment = load_payment()
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")
        if not db.use_sqlite:
            cur.execute(db._adapt_sql("SELECT id FROM events WHERE id = %s FOR UPDATE"), (payment["event_id"],))
            cur.fetchone()
            payment = load_payment()

        if payment["status"] == "PAID" and payment["booking_status"] == "PAID":
            already_paid = True
        elif payment["status"] != "PAID_REVIEW" or payment["booking_status"] != "PAYMENT_REVIEW":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment or booking state changed; refresh and try again.")
        else:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=BOOKING_RESERVATION_MINUTES)
            cur.execute(
                db._adapt_sql(
                    """
                    SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS reserved_admits
                    FROM bookings b
                    JOIN booking_items bi ON bi.booking_id = b.id
                    JOIN ticket_tiers tt ON tt.id = bi.tier_id
                    WHERE b.event_id = %s AND b.id <> %s
                      AND (
                        b.status IN ('PAID', 'OFFLINE_PAID', 'PAYMENT_REVIEW')
                        OR (b.status = 'PENDING_PAYMENT' AND b.created_at >= %s)
                      )
                    """
                ),
                (payment["event_id"], booking_id, cutoff.isoformat()),
            )
            reserved_admits = int(cur.fetchone()["reserved_admits"])
            cur.execute(
                db._adapt_sql(
                    """
                    SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS booking_admits
                    FROM booking_items bi
                    JOIN ticket_tiers tt ON tt.id = bi.tier_id
                    WHERE bi.booking_id = %s
                    """
                ),
                (booking_id,),
            )
            booking_admits = int(cur.fetchone()["booking_admits"])
            if reserved_admits + booking_admits > int(payment["total_capacity"]):
                capacity_error = True
            else:
                cur.execute(
                    db._adapt_sql(
                        """
                        UPDATE payments SET status = 'PAID', updated_at = %s
                        WHERE id = %s AND status = 'PAID_REVIEW'
                        """
                    ),
                    (now_iso(), payment_id),
                )
                if cur.rowcount != 1:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment status changed; refresh and try again.")
                cur.execute(
                    db._adapt_sql(
                        "UPDATE bookings SET status = 'PAID', updated_at = %s WHERE id = %s AND status = 'PAYMENT_REVIEW'"
                    ),
                    (now_iso(), booking_id),
                )
                if cur.rowcount != 1:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Booking status changed; refresh and try again.")
                cur.execute(
                    db._adapt_sql(
                        """
                        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                        VALUES (%s, %s, 'PAYMENT_RECONCILED', 'PAYMENT', %s, %s)
                        """
                    ),
                    (
                        str(uuid.uuid4()), actor_id, payment_id,
                        json.dumps({"booking_id": booking_id, "payment_id": gateway_payment_id, "amount": gateway_amount}),
                    ),
                )

    if capacity_error:
        _audit_payment_reconciliation(
            actor_id,
            payment_id,
            {"gateway_status": gateway_status, "reconciled": False, "reason": "Event capacity is no longer available."},
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The event capacity has been filled since this booking expired; the payment remains under review.",
        )

    ticket = issue_master_ticket_for_booking(booking_id)
    latest_email = db.fetch_one(
        """
        SELECT status FROM email_outbox
        WHERE booking_id = %s AND template_name = 'TICKET_CONFIRMED'
        ORDER BY created_at DESC LIMIT 1
        """,
        (booking_id,),
    )
    if not latest_email or latest_email["status"] != "SENT":
        guest_token = secrets.token_urlsafe(32)
        db.execute(
            "UPDATE bookings SET email_guest_token_hash = %s WHERE id = %s",
            (sha256_hex(guest_token), booking_id),
        )
        booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking_id,))
        booking["raw_guest_token"] = guest_token
        queue_and_send_ticket_email(booking, ticket, origin_url)
    return {
        "reconciled": True,
        "already_reconciled": already_paid,
        "booking_id": booking_id,
        "ticket_id": ticket["id"],
        "ticket_code": ticket["ticket_code"],
    }


def _audit_payment_reconciliation(actor_id: str, payment_id: str, metadata: Dict[str, Any]) -> None:
    db.execute(
        """
        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
        VALUES (%s, %s, 'PAYMENT_RECONCILIATION_CHECKED', 'PAYMENT', %s, %s)
        """,
        (str(uuid.uuid4()), actor_id, payment_id, json.dumps(metadata)),
    )


def _find_captured_gateway_payment(
    client: razorpay.Client,
    payment: Dict[str, Any],
) -> tuple[Any, bool]:
    """
    Queries Razorpay for a captured payment matching the local order, amount, and currency.
    Returns (captured_entity_or_none, has_authorized_pending).
    """
    order_id = payment.get("razorpay_order_id")
    expected_amount = int(round(float(payment["amount"]) * 100))
    expected_currency = str(payment.get("currency", "INR")).upper()

    candidates = []
    if payment.get("razorpay_payment_id"):
        fetched = client.payment.fetch(payment["razorpay_payment_id"])
        if isinstance(fetched, dict):
            candidates.append(fetched)
    if not candidates and order_id:
        resp = client.order.payments(order_id)
        if isinstance(resp, dict) and isinstance(resp.get("items"), list):
            candidates.extend(item for item in resp["items"] if isinstance(item, dict))

    has_authorized = False
    for item in candidates:
        gw_status = str(item.get("status", "")).lower()
        if gw_status == "authorized":
            has_authorized = True
            continue
        if gw_status != "captured":
            continue
        try:
            gw_amount = int(item.get("amount"))
        except (TypeError, ValueError):
            continue
        gw_currency = str(item.get("currency", "")).upper()
        if (
            item.get("order_id") == order_id
            and gw_amount == expected_amount
            and gw_currency == expected_currency
            and item.get("id")
        ):
            return item, has_authorized
    return None, has_authorized


def _fulfill_recovered_payment_row(
    payment_id: str,
    gateway_payment_id: str,
    gateway_amount: int,
    email: str,
) -> tuple[bool, bool]:
    """
    Atomically promotes a recovered Razorpay payment + booking to PAID if capacity permits.
    Returns (fulfilled, capacity_exceeded).
    """
    payment_query = """
        SELECT p.*, b.status AS booking_status, b.event_id, e.total_capacity
        FROM payments p
        JOIN bookings b ON b.id = p.booking_id
        JOIN events e ON e.id = b.event_id
        WHERE p.id = %s
    """
    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()

        def load_payment():
            cur.execute(db._adapt_sql(payment_query), (payment_id,))
            row = cur.fetchone()
            return dict(row) if row else None

        payment = load_payment()
        if not payment:
            return False, False
        if not db.use_sqlite:
            cur.execute(db._adapt_sql("SELECT id FROM events WHERE id = %s FOR UPDATE"), (payment["event_id"],))
            cur.fetchone()
            payment = load_payment()
            if not payment:
                return False, False

        if payment["booking_status"] in ("PAID", "OFFLINE_PAID"):
            return True, False
        if payment["booking_status"] not in ("PENDING_PAYMENT", "CANCELLED", "PAYMENT_REVIEW"):
            return False, False

        cutoff = datetime.now(timezone.utc) - timedelta(minutes=BOOKING_RESERVATION_MINUTES)
        cur.execute(
            db._adapt_sql(
                """
                SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS reserved_admits
                FROM bookings b
                JOIN booking_items bi ON bi.booking_id = b.id
                JOIN ticket_tiers tt ON tt.id = bi.tier_id
                WHERE b.event_id = %s AND b.id <> %s
                  AND (
                    b.status IN ('PAID', 'OFFLINE_PAID', 'PAYMENT_REVIEW')
                    OR (b.status = 'PENDING_PAYMENT' AND b.created_at >= %s)
                  )
                """
            ),
            (payment["event_id"], payment["booking_id"], cutoff.isoformat()),
        )
        reserved_admits = int(cur.fetchone()["reserved_admits"])
        cur.execute(
            db._adapt_sql(
                """
                SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS booking_admits
                FROM booking_items bi
                JOIN ticket_tiers tt ON tt.id = bi.tier_id
                WHERE bi.booking_id = %s
                """
            ),
            (payment["booking_id"],),
        )
        booking_admits = int(cur.fetchone()["booking_admits"])
        if reserved_admits + booking_admits > int(payment["total_capacity"]):
            cur.execute(
                db._adapt_sql(
                    """
                    UPDATE payments SET razorpay_payment_id = %s, status = 'PAID_REVIEW', updated_at = %s
                    WHERE id = %s
                    """
                ),
                (gateway_payment_id, now_iso(), payment_id),
            )
            cur.execute(
                db._adapt_sql(
                    "UPDATE bookings SET status = 'PAYMENT_REVIEW', updated_at = %s WHERE id = %s"
                ),
                (now_iso(), payment["booking_id"]),
            )
            cur.execute(
                db._adapt_sql(
                    """
                    INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata)
                    VALUES (%s, 'SELF_SERVICE_RECOVERY_CAPACITY_EXCEEDED', 'BOOKING', %s, %s)
                    """
                ),
                (
                    str(uuid.uuid4()),
                    payment["booking_id"],
                    json.dumps({"payment_id": gateway_payment_id, "email": email, "amount": gateway_amount}),
                ),
            )
            return False, True

        cur.execute(
            db._adapt_sql(
                """
                UPDATE payments
                SET razorpay_payment_id = %s, status = 'PAID', updated_at = %s
                WHERE id = %s
                """
            ),
            (gateway_payment_id, now_iso(), payment_id),
        )
        cur.execute(
            db._adapt_sql(
                "UPDATE bookings SET status = 'PAID', updated_at = %s WHERE id = %s"
            ),
            (now_iso(), payment["booking_id"]),
        )
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata)
                VALUES (%s, 'PAYMENT_SELF_SERVICE_RECOVERED', 'BOOKING', %s, %s)
                """
            ),
            (
                str(uuid.uuid4()),
                payment["booking_id"],
                json.dumps(
                    {
                        "payment_row_id": payment_id,
                        "razorpay_payment_id": gateway_payment_id,
                        "amount": gateway_amount,
                        "email": email,
                    }
                ),
            ),
        )
        return True, False


def verify_payment_and_recover_tickets(
    email: str,
    email_verification_token: str,
    origin_url: str,
) -> Dict[str, Any]:
    """
    Guest self-service recovery: requires OTP-verified email ownership, then verifies any
    captured Razorpay payments for that email's bookings, issues missing tickets, emails
    confirmation links, and returns ticket credentials for immediate download.
    """
    assert_email_verified_token(
        email=email,
        raw_token=email_verification_token,
        purpose="PAYMENT_RECOVERY",
        max_age_minutes=30,
    )
    normalized_email = email.strip().lower()

    bookings = db.fetch_all(
        """
        SELECT b.*, e.title AS event_title, e.venue AS event_venue, e.start_time AS event_start_time
        FROM bookings b
        JOIN events e ON e.id = b.event_id
        WHERE LOWER(b.buyer_email) = %s
        ORDER BY b.created_at DESC
        LIMIT 10
        """,
        (normalized_email,),
    )
    if not bookings:
        return {
            "status": "NOT_FOUND",
            "email": normalized_email,
            "message": "No booking record was found for this email address. Please check if you used another email during checkout.",
            "tickets": [],
        }

    tickets_out = []
    review_bookings = []
    pending_bookings = []
    authorized_pending = False
    gateway_client = None
    gateway_error = False

    def _issue_and_dispatch(booking_row: Dict[str, Any], newly_issued: bool) -> Dict[str, Any]:
        ticket = issue_master_ticket_for_booking(booking_row["id"])
        guest_token = secrets.token_urlsafe(32)
        db.execute(
            "UPDATE bookings SET email_guest_token_hash = %s WHERE id = %s",
            (sha256_hex(guest_token), booking_row["id"]),
        )
        booking_payload = {**booking_row, "raw_guest_token": guest_token}
        queue_and_send_ticket_email(booking_payload, ticket, origin_url)
        return {
            "ticket_id": ticket["id"],
            "ticket_code": ticket["ticket_code"],
            "guest_token": guest_token,
            "booking_id": booking_row["id"],
            "booking_ref": booking_row["booking_ref"],
            "buyer_name": booking_row["buyer_name"],
            "event_title": booking_row["event_title"],
            "admits_total": int(ticket["admits_total"]),
            "admits_used": int(ticket["admits_used"]),
            "status": ticket["status"],
            "total_amount": float(booking_row["total_amount"]),
            "newly_issued": newly_issued,
        }

    for booking in bookings:
        if booking["status"] in ("PAID", "OFFLINE_PAID"):
            had_ticket = db.fetch_one("SELECT id FROM tickets WHERE booking_id = %s", (booking["id"],))
            tickets_out.append(_issue_and_dispatch(booking, newly_issued=not bool(had_ticket)))
            continue

        if booking["status"] not in ("PENDING_PAYMENT", "CANCELLED", "PAYMENT_REVIEW"):
            continue

        payments = db.fetch_all(
            """
            SELECT * FROM payments
            WHERE booking_id = %s AND gateway = 'RAZORPAY' AND razorpay_order_id IS NOT NULL
            ORDER BY created_at DESC
            """,
            (booking["id"],),
        )
        if not payments:
            if booking["status"] == "PAYMENT_REVIEW":
                review_bookings.append(booking["booking_ref"])
            continue

        recovered = False
        cap_exceeded = False
        for payment in payments:
            if payment["status"] == "PAID" and payment.get("razorpay_payment_id"):
                fulfilled, cap_exceeded = _fulfill_recovered_payment_row(
                    payment["id"],
                    payment["razorpay_payment_id"],
                    int(round(float(payment["amount"]) * 100)),
                    normalized_email,
                )
                if fulfilled:
                    recovered = True
                    break
                if cap_exceeded:
                    break
                continue

            try:
                if gateway_client is None:
                    gateway_client = _get_razorpay_client()
                captured, is_auth = _find_captured_gateway_payment(gateway_client, payment)
                if is_auth:
                    authorized_pending = True
                if captured:
                    fulfilled, cap_exceeded = _fulfill_recovered_payment_row(
                        payment["id"],
                        str(captured["id"]),
                        int(captured["amount"]),
                        normalized_email,
                    )
                    if fulfilled:
                        recovered = True
                        break
                    if cap_exceeded:
                        break
            except HTTPException:
                gateway_error = True
                break
            except Exception:
                logger.exception("Razorpay self-service recovery lookup failed for booking %s", booking["id"])
                gateway_error = True
                break

        if recovered:
            tickets_out.append(_issue_and_dispatch(booking, newly_issued=True))
        elif cap_exceeded or booking["status"] == "PAYMENT_REVIEW":
            review_bookings.append(booking["booking_ref"])
        elif booking["status"] == "PENDING_PAYMENT" or payments:
            pending_bookings.append(booking["booking_ref"])

    if tickets_out:
        newly_count = sum(1 for item in tickets_out if item["newly_issued"])
        message = (
            "Payment confirmed with Razorpay! Your ticket pass has been issued, emailed to your inbox, and unlocked below for immediate download."
            if newly_count > 0
            else "Your confirmed ticket pass is ready below and a fresh copy has been sent to your email."
        )
        return {
            "status": "SUCCESS",
            "email": normalized_email,
            "message": message,
            "tickets": tickets_out,
        }

    if review_bookings:
        return {
            "status": "REVIEW",
            "email": normalized_email,
            "message": (
                f"Your payment for booking {', '.join(review_bookings)} was captured after the 15-minute hold expired and the remaining capacity filled up. "
                "Our team has flagged your payment for priority review/refund — please contact event support with your booking reference."
            ),
            "tickets": [],
        }

    if gateway_error and not tickets_out:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Razorpay right now to verify your payment. Please try again in a moment.",
        )

    if pending_bookings:
        note = (
            "Your payment appears authorized at the bank and is awaiting final capture from Razorpay."
            if authorized_pending
            else "No captured payment was found yet with Razorpay for your booking."
        )
        return {
            "status": "PENDING",
            "email": normalized_email,
            "message": f"{note} If money was debited from your UPI app or bank, please wait 1-2 minutes and click check again.",
            "tickets": [],
        }

    return {
        "status": "NOT_FOUND",
        "email": normalized_email,
        "message": "No completed payment or active booking order was found for this email address.",
        "tickets": [],
    }
