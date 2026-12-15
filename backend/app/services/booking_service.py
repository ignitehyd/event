import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status

from app.db import db
from app.schemas.bookings import CreateBookingRequest, CreateOfflineBookingRequest
from app.config import settings
from app.services.email_service import queue_and_send_ticket_email
from app.services.otp_service import assert_email_verified_token
from app.services.pricing_service import resolve_active_pricing_phase_from_rows
from app.services.ticket_service import issue_master_ticket_for_booking
from app.utils.security import generate_booking_ref, now_iso, sha256_hex, sign_guest_token


def _parse_utc_dt(value: Any) -> datetime:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _create_booking(
    req: Any,
    *,
    channel: str,
    collect_via_gateway: bool,
    require_email_otp: bool,
    actor_id: Optional[str] = None,
) -> Dict[str, Any]:
    event = db.fetch_one("SELECT * FROM events WHERE id = %s", (req.event_id,))
    if not event or event["status"] not in ("PUBLISHED", "LIVE"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event is not open for booking.")
    if not event.get("setup_confirmed", False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ticket sales are paused until event details and pricing are confirmed by the organizer.",
        )

    now = datetime.now(timezone.utc)
    if event.get("booking_open_at") and now < _parse_utc_dt(event["booking_open_at"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ticket booking has not opened yet for this event.")
    if event.get("booking_close_at") and now > _parse_utc_dt(event["booking_close_at"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ticket booking has closed for this event.")

    allow_booking = event.get("allow_online") if channel == "ONLINE" else event.get("allow_offline")
    if not allow_booking:
        channel_label = "Online" if channel == "ONLINE" else "Offline"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{channel_label} booking is currently disabled for this event.")

    if require_email_otp:
        assert_email_verified_token(req.buyer_email, req.email_verification_token)

    requested_quantities: Dict[str, int] = {}
    for item in req.items:
        requested_quantities[item.tier_id] = requested_quantities.get(item.tier_id, 0) + item.quantity

    booking_id = str(uuid.uuid4())
    booking_ref = generate_booking_ref()
    raw_guest_token = sign_guest_token(booking_id, req.buyer_email)
    guest_token_hash = sha256_hex(raw_guest_token)

    booking_status = "PENDING_PAYMENT" if collect_via_gateway else "OFFLINE_PAID"
    payment_method = "ONLINE" if collect_via_gateway else "OFFLINE_CASH"
    email_verified_at = now_iso() if require_email_otp else None
    created_at = now_iso()
    reservation_cutoff_dt = datetime.now(timezone.utc) - timedelta(minutes=15)
    reservation_cutoff = reservation_cutoff_dt.isoformat() if db.use_sqlite else reservation_cutoff_dt

    resolved_items: List[Dict[str, Any]] = []
    subtotal = 0.0
    convenience_fee = 0.0
    total_amount = 0.0
    total_admits = 0

    tier_ids = list(requested_quantities.keys())
    tier_placeholders = ", ".join("%s" for _ in tier_ids)
    active_val = 1 if db.use_sqlite else True

    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()
        if not db.use_sqlite:
            cur.execute(db._adapt_sql("SELECT id FROM events WHERE id = %s FOR UPDATE"), (req.event_id,))

        cur.execute(
            db._adapt_sql(
                f"""
                SELECT tt.*, tc.event_id, tc.code AS category_code, tc.name AS category_name
                FROM ticket_tiers tt
                JOIN ticket_categories tc ON tc.id = tt.category_id
                WHERE tt.id IN ({tier_placeholders}) AND tc.event_id = %s AND tt.is_active = %s AND tc.is_active = %s
                """
            ),
            (*tier_ids, req.event_id, active_val, active_val),
        )
        tiers_by_id = {dict(row)["id"]: dict(row) for row in cur.fetchall()}

        cur.execute(
            db._adapt_sql(f"SELECT * FROM tier_pricing_phases WHERE tier_id IN ({tier_placeholders})"),
            tuple(tier_ids),
        )
        phases_by_tier: Dict[str, List[Dict[str, Any]]] = {}
        for row in cur.fetchall():
            phase_row = dict(row)
            phases_by_tier.setdefault(phase_row["tier_id"], []).append(phase_row)

        cur.execute(
            db._adapt_sql("SELECT key, value FROM system_settings WHERE key IN (%s, %s)"),
            ("early_bird_global", "convenience_fee"),
        )
        settings_by_key: Dict[str, Any] = {}
        for row in cur.fetchall():
            r = dict(row)
            val = r["value"]
            settings_by_key[r["key"]] = json.loads(val) if isinstance(val, str) else val
        global_eb = settings_by_key.get("early_bird_global", {"enabled": True, "require_access_code": False})
        conv_cfg = settings_by_key.get("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5})

        cur.execute(
            db._adapt_sql(
                """
                SELECT bi.pricing_phase_id, COALESCE(SUM(bi.quantity), 0) AS pending_qty
                FROM bookings b
                JOIN booking_items bi ON bi.booking_id = b.id
                WHERE b.event_id = %s AND b.status = 'PENDING_PAYMENT' AND b.created_at >= %s
                GROUP BY bi.pricing_phase_id
                """
            ),
            (req.event_id, reservation_cutoff),
        )
        pending_by_phase = {dict(row)["pricing_phase_id"]: int(dict(row)["pending_qty"]) for row in cur.fetchall()}

        for tier_id, quantity in requested_quantities.items():
            tier = tiers_by_id.get(tier_id)
            if not tier:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ticket tier {tier_id} not found.")

            if quantity > int(tier["max_per_order"]):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Maximum {tier['max_per_order']} passes allowed per order for {tier['name']}.",
                )

            phase = resolve_active_pricing_phase_from_rows(
                phases_by_tier.get(tier_id, []),
                global_eb,
                getattr(req, "early_bird_access_code", None),
                pending_counts_by_phase=pending_by_phase,
                requested_qty=quantity,
            )
            unit_price = round(float(phase["price"]), 2)
            line_total = round(unit_price * quantity, 2)
            subtotal = round(subtotal + line_total, 2)
            total_admits += int(tier["admits_count"]) * quantity

            resolved_items.append(
                {
                    "tier_id": tier["id"],
                    "tier_name": tier["name"],
                    "category_code": tier["category_code"],
                    "pricing_phase_id": phase["id"],
                    "phase_type": phase["phase_type"],
                    "unit_price": unit_price,
                    "quantity": quantity,
                    "admits_count": int(tier["admits_count"]),
                    "line_total": line_total,
                }
            )

        if collect_via_gateway and conv_cfg.get("enabled", False):
            fee_val = float(conv_cfg.get("value", 0.0))
            convenience_fee = round(fee_val, 2) if conv_cfg.get("type") == "FLAT" else round(subtotal * (fee_val / 100.0), 2)
        total_amount = round(subtotal + convenience_fee, 2)

        cur.execute(
            db._adapt_sql(
                """
                SELECT COALESCE(SUM(tt.admits_count * bi.quantity), 0) AS reserved_admits
                FROM bookings b
                JOIN booking_items bi ON bi.booking_id = b.id
                JOIN ticket_tiers tt ON tt.id = bi.tier_id
                WHERE b.event_id = %s
                  AND (
                    b.status IN ('PAID', 'OFFLINE_PAID')
                    OR (b.status = 'PENDING_PAYMENT' AND b.created_at >= %s)
                  )
                """
            ),
            (req.event_id, reservation_cutoff),
        )
        reserved_admits = int(cur.fetchone()["reserved_admits"])
        if reserved_admits + total_admits > int(event["total_capacity"]):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Not enough event capacity remains. {max(0, int(event['total_capacity']) - reserved_admits)} admit(s) are available.",
            )

        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO bookings (
                    id, booking_ref, event_id, buyer_name, buyer_email, buyer_phone,
                    email_verified_at, subtotal_amount, convenience_fee, total_amount,
                    status, payment_method, guest_token_hash, created_by_staff_id, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
            ),
            (
                booking_id,
                booking_ref,
                req.event_id,
                req.buyer_name.strip(),
                req.buyer_email.strip().lower(),
                req.buyer_phone.strip(),
                email_verified_at,
                subtotal,
                convenience_fee,
                total_amount,
                booking_status,
                payment_method,
                guest_token_hash,
                actor_id,
                created_at,
            ),
        )

        for ri in resolved_items:
            cur.execute(
                db._adapt_sql(
                    """
                    INSERT INTO booking_items (id, booking_id, tier_id, pricing_phase_id, unit_price, quantity, line_total)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """
                ),
                (str(uuid.uuid4()), booking_id, ri["tier_id"], ri["pricing_phase_id"], ri["unit_price"], ri["quantity"], ri["line_total"]),
            )

    return {
        "booking_id": booking_id,
        "booking_ref": booking_ref,
        "event_id": req.event_id,
        "buyer_name": req.buyer_name.strip(),
        "buyer_email": req.buyer_email.strip().lower(),
        "buyer_phone": req.buyer_phone.strip(),
        "subtotal_amount": subtotal,
        "convenience_fee": convenience_fee,
        "total_amount": total_amount,
        "total_admits": total_admits,
        "items": resolved_items,
        "guest_token": raw_guest_token,
        "status": booking_status,
    }


def create_guest_booking(req: CreateBookingRequest) -> Dict[str, Any]:
    return _create_booking(
        req,
        channel="ONLINE",
        collect_via_gateway=True,
        require_email_otp=True,
    )


def create_offline_booking(req: CreateOfflineBookingRequest, staff_id: str) -> Dict[str, Any]:
    if req.payment_mode == "ONLINE":
        booking = _create_booking(
            req,
            channel="OFFLINE",
            collect_via_gateway=True,
            require_email_otp=False,
            actor_id=staff_id,
        )
        db.execute(
            """
            INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
            VALUES (%s, %s, 'OFFLINE_ONLINE_BOOKING_CREATED', 'BOOKING', %s, %s)
            """,
            (
                str(uuid.uuid4()),
                staff_id,
                booking["booking_id"],
                json.dumps({"booking_ref": booking["booking_ref"], "total_amount": booking["total_amount"]}),
            ),
        )
        return {**booking, "payment_mode": "ONLINE"}

    booking = _create_booking(
        req,
        channel="OFFLINE",
        collect_via_gateway=False,
        require_email_otp=False,
        actor_id=staff_id,
    )
    ticket = issue_master_ticket_for_booking(booking["booking_id"])
    booking_record = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking["booking_id"],))
    booking_record["raw_guest_token"] = booking["guest_token"]
    queue_and_send_ticket_email(booking_record, ticket, settings.APP_URL)
    db.execute(
        """
        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
        VALUES (%s, %s, 'OFFLINE_CASH_BOOKING_CREATED', 'BOOKING', %s, %s)
        """,
        (
            str(uuid.uuid4()),
            staff_id,
            booking["booking_id"],
            json.dumps({"booking_ref": booking["booking_ref"], "total_amount": booking["total_amount"]}),
        ),
    )
    return {**booking, "payment_mode": "CASH", "ticket_id": ticket["id"], "ticket_code": ticket["ticket_code"]}
