import hmac
import uuid
from typing import Any, Dict, Optional
from fastapi import BackgroundTasks, HTTPException, status

from app.db import db
from app.services.email_service import (
    deliver_outbox_email,
    prepare_validation_email,
    queue_and_send_validation_email,
)
from app.services.pricing_service import invalidate_event_catalog_cache, resolve_venue_contact
from app.utils.security import generate_ticket_code, now_iso, sha256_hex, sign_qr_token, verify_qr_token


def issue_master_ticket_for_booking(booking_id: str) -> Dict[str, Any]:
    """Idempotently issues 1 Master QR + 6-digit ticket code for a paid booking."""
    existing = db.fetch_one("SELECT * FROM tickets WHERE booking_id = %s", (booking_id,))
    if existing:
        return existing

    booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking_id,))
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    items = db.fetch_all(
        """
        SELECT bi.*, tt.admits_count, tt.name AS tier_name
        FROM booking_items bi
        JOIN ticket_tiers tt ON tt.id = bi.tier_id
        WHERE bi.booking_id = %s
        """,
        (booking_id,),
    )
    if not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Booking has no items.")

    admits_total = sum(int(i["admits_count"]) * int(i["quantity"]) for i in items)
    primary_tier_id = items[0]["tier_id"]

    ticket_id = str(uuid.uuid4())
    ticket_code = generate_ticket_code()
    for _ in range(10):
        collision = db.fetch_one(
            "SELECT id FROM tickets WHERE event_id = %s AND ticket_code = %s",
            (booking["event_id"], ticket_code),
        )
        if not collision:
            break
        ticket_code = generate_ticket_code()

    qr_token = sign_qr_token(
        {
            "tid": ticket_id,
            "eid": booking["event_id"],
            "bid": booking_id,
            "code": ticket_code,
            "admits": admits_total,
        }
    )

    db.execute(
        """
        INSERT INTO tickets (
            id, event_id, booking_id, booking_item_id, tier_id,
            ticket_code, qr_token, admits_total, admits_used, status
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, 'ISSUED')
        """,
        (ticket_id, booking["event_id"], booking_id, items[0]["id"], primary_tier_id, ticket_code, qr_token, admits_total),
    )

    # Increment sold_count on pricing phases
    for i in items:
        db.execute(
            "UPDATE tier_pricing_phases SET sold_count = sold_count + %s WHERE id = %s",
            (int(i["quantity"]), i["pricing_phase_id"]),
        )
    invalidate_event_catalog_cache()

    return db.fetch_one("SELECT * FROM tickets WHERE id = %s", (ticket_id,))


def get_ticket_for_guest(ticket_id: str, guest_token: Optional[str]) -> Dict[str, Any]:
    ticket = db.fetch_one(
        """
        SELECT t.*, b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone,
               b.total_amount, b.guest_token_hash, b.email_guest_token_hash,
               e.title AS event_title,
               e.venue AS event_venue, e.venue_address AS event_venue_address,
               e.start_time AS event_start_time
        FROM tickets t
        JOIN bookings b ON b.id = t.booking_id
        JOIN events e ON e.id = t.event_id
        WHERE t.id = %s
        """,
        (ticket_id,),
    )
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    token_hash = sha256_hex(guest_token.strip()) if guest_token else ""
    if not guest_token or not (
        hmac.compare_digest(token_hash, ticket["guest_token_hash"])
        or (
            ticket["email_guest_token_hash"]
            and hmac.compare_digest(token_hash, ticket["email_guest_token_hash"])
        )
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing guest ticket token.")

    items = db.fetch_all(
        """
        SELECT bi.quantity, bi.unit_price, bi.line_total, tt.name AS tier_name,
               tt.admits_count, tc.code AS category_code, tpp.phase_type
        FROM booking_items bi
        JOIN ticket_tiers tt ON tt.id = bi.tier_id
        JOIN ticket_categories tc ON tc.id = tt.category_id
        JOIN tier_pricing_phases tpp ON tpp.id = bi.pricing_phase_id
        WHERE bi.booking_id = %s
        """,
        (ticket["booking_id"],),
    )
    checkins = db.fetch_all(
        "SELECT headcount_entered, method, gate_location, scanned_at FROM gate_checkins WHERE ticket_id = %s ORDER BY scanned_at DESC",
        (ticket_id,),
    )
    vc_rows = db.fetch_all(
        "SELECT key, value FROM system_settings WHERE key IN (%s, %s)",
        ("venue_contact", f"venue_contact:{ticket['event_id']}"),
    )
    vc_map = {row["key"]: row["value"] for row in vc_rows}
    ticket.pop("guest_token_hash", None)
    ticket.pop("email_guest_token_hash", None)
    ticket["items"] = items
    ticket["checkins"] = checkins
    ticket["venue_contact"] = resolve_venue_contact(vc_map, ticket["event_id"])
    return ticket


def _lookup_paid_ticket(event_id: str, qr_token: Optional[str] = None, ticket_code: Optional[str] = None) -> Dict[str, Any]:
    if qr_token:
        claims = verify_qr_token(qr_token)
        if not claims:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or tampered QR token.")
        if claims.get("eid") != event_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ticket does not belong to this event.")
        ticket = db.fetch_one("SELECT * FROM tickets WHERE id = %s AND event_id = %s", (claims["tid"], event_id))
    elif ticket_code:
        ticket = db.fetch_one("SELECT * FROM tickets WHERE ticket_code = %s AND event_id = %s", (ticket_code.strip(), event_id))
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide either qr_token or 6-digit ticket_code.")

    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    booking = db.fetch_one("SELECT booking_ref, buyer_name, buyer_email, buyer_phone, status FROM bookings WHERE id = %s", (ticket["booking_id"],))
    if not booking or booking["status"] not in ("PAID", "OFFLINE_PAID"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This booking has not been paid.")
    items = db.fetch_all(
        """
        SELECT bi.quantity, tt.name AS tier_name, tt.admits_count, tc.code AS category_code
        FROM booking_items bi
        JOIN ticket_tiers tt ON tt.id = bi.tier_id
        JOIN ticket_categories tc ON tc.id = tt.category_id
        WHERE bi.booking_id = %s
        """,
        (ticket["booking_id"],),
    )
    remaining = max(0, int(ticket["admits_total"]) - int(ticket["admits_used"]))
    return {
        "ticket_id": ticket["id"],
        "ticket_code": ticket["ticket_code"],
        "status": ticket["status"],
        "admits_total": int(ticket["admits_total"]),
        "admits_used": int(ticket["admits_used"]),
        "admits_remaining": remaining,
        "food_claimed": int(ticket.get("food_claimed", 0)),
        "buyer_name": booking["buyer_name"] if booking else "",
        "buyer_phone": booking["buyer_phone"] if booking else "",
        "booking_ref": booking["booking_ref"] if booking else "",
        "items": items,
    }


def lookup_gate_ticket(event_id: str, qr_token: Optional[str] = None, ticket_code: Optional[str] = None) -> Dict[str, Any]:
    event = db.fetch_one("SELECT gate_validation_enabled FROM events WHERE id = %s", (event_id,))
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    if not event.get("gate_validation_enabled", True):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Gate validation is disabled for this event.")
    return _lookup_paid_ticket(event_id, qr_token=qr_token, ticket_code=ticket_code)


def lookup_food_ticket(event_id: str, qr_token: Optional[str] = None, ticket_code: Optional[str] = None) -> Dict[str, Any]:
    event = db.fetch_one("SELECT food_validation_enabled FROM events WHERE id = %s", (event_id,))
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    if not event["food_validation_enabled"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Food redemption is disabled for this event.")

    lookup = _lookup_paid_ticket(event_id, qr_token=qr_token, ticket_code=ticket_code)
    lookup["food_remaining"] = max(0, lookup["admits_total"] - lookup["food_claimed"])
    return lookup


def validate_food_claim(
    event_id: str,
    ticket_id: str,
    quantity: int,
    staff_id: str,
    method: str,
    counter: str = "Main Counter",
    notes: Optional[str] = None,
    background_tasks: Optional[BackgroundTasks] = None,
) -> Dict[str, Any]:
    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")

        cur = conn.cursor()
        query = """
            SELECT t.*, e.food_validation_enabled, b.status AS booking_status
            FROM tickets t
            JOIN events e ON e.id = t.event_id
            JOIN bookings b ON b.id = t.booking_id
            WHERE t.id = %s AND t.event_id = %s
        """
        if not db.use_sqlite:
            query += " FOR UPDATE"
        cur.execute(db._adapt_sql(query), (ticket_id, event_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found for this event.")
        ticket = dict(row)

        if not ticket["food_validation_enabled"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Food redemption is disabled for this event.")
        if ticket["booking_status"] not in ("PAID", "OFFLINE_PAID"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This booking has not been paid.")
        if ticket["status"] == "CANCELLED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This ticket has been cancelled.")

        remaining = int(ticket["admits_total"]) - int(ticket["food_claimed"])
        if quantity > remaining:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot claim {quantity} meal(s). Only {remaining} eligible claim(s) remain.",
            )

        update = db._adapt_sql(
            """
            UPDATE tickets
            SET food_claimed = food_claimed + %s, updated_at = %s
            WHERE id = %s AND food_claimed + %s <= admits_total
            """
        )
        cur.execute(update, (quantity, now_iso(), ticket_id, quantity))
        if cur.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent food claim detected. Please re-scan.")

        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO food_checkins
                    (id, ticket_id, event_id, quantity, validated_by, method, counter, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """
            ),
            (str(uuid.uuid4()), ticket_id, event_id, quantity, staff_id, method, counter, notes),
        )

    new_claimed = int(ticket["food_claimed"]) + quantity
    result = {
        "validated": True,
        "ticket_id": ticket_id,
        "ticket_code": ticket["ticket_code"],
        "quantity_claimed": quantity,
        "food_claimed": new_claimed,
        "food_remaining": int(ticket["admits_total"]) - new_claimed,
    }
    if background_tasks is not None:
        prepared = prepare_validation_email(ticket_id, "FOOD", quantity, method, counter)
        background_tasks.add_task(
            deliver_outbox_email,
            prepared["outbox_id"],
            prepared["recipient"],
            prepared["subject"],
            prepared["html"],
        )
    else:
        queue_and_send_validation_email(ticket_id, "FOOD", quantity, method, counter)
    return result


def validate_gate_entry(
    event_id: str,
    ticket_id: str,
    headcount_entered: int,
    staff_id: str,
    method: str,
    gate_location: str = "Main Gate",
    notes: Optional[str] = None,
    background_tasks: Optional[BackgroundTasks] = None,
) -> Dict[str, Any]:
    """
    Atomically validates `headcount_entered` people out of `admits_total` for a Master QR pass.
    Supports full group entry or partial staggered arrivals.
    """
    with db.connection() as conn:
        if db.use_sqlite:
            conn.execute("BEGIN IMMEDIATE")

        cur = conn.cursor()
        q_select = """
            SELECT t.*, e.gate_validation_enabled, b.status AS booking_status
            FROM tickets t
            JOIN events e ON e.id = t.event_id
            JOIN bookings b ON b.id = t.booking_id
            WHERE t.id = %s AND t.event_id = %s
        """
        if not db.use_sqlite:
            q_select += " FOR UPDATE"
        cur.execute(db._adapt_sql(q_select), (ticket_id, event_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found for this event.")
        ticket = dict(row)

        if not ticket.get("gate_validation_enabled", True):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Gate validation is disabled for this event.")
        if ticket["booking_status"] not in ("PAID", "OFFLINE_PAID"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This booking has not been paid.")
        if ticket["status"] == "CANCELLED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This ticket has been cancelled.")

        admits_total = int(ticket["admits_total"])
        admits_used = int(ticket["admits_used"])
        remaining = admits_total - admits_used

        if remaining <= 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"All {admits_total} admits on this pass have already entered.")

        if headcount_entered > remaining:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot admit {headcount_entered} guests. Only {remaining} of {admits_total} admits remaining.",
            )

        new_used = admits_used + headcount_entered
        new_status = "GATE_VALIDATED" if new_used >= admits_total else "PARTIALLY_USED"

        q_update = db._adapt_sql(
            """
            UPDATE tickets
            SET admits_used = %s, status = %s, updated_at = %s
            WHERE id = %s AND admits_used = %s
            """
        )
        cur.execute(q_update, (new_used, new_status, now_iso(), ticket_id, admits_used))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent scan detected. Please re-scan.")

        checkin_id = str(uuid.uuid4())
        q_log = db._adapt_sql(
            """
            INSERT INTO gate_checkins (id, ticket_id, event_id, headcount_entered, validated_by, method, gate_location, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """
        )
        cur.execute(q_log, (checkin_id, ticket_id, event_id, headcount_entered, staff_id, method, gate_location, notes))

    result = {
        "validated": True,
        "ticket_id": ticket_id,
        "ticket_code": ticket["ticket_code"],
        "headcount_entered": headcount_entered,
        "admits_used": new_used,
        "admits_total": admits_total,
        "admits_remaining": admits_total - new_used,
        "status": new_status,
    }
    if background_tasks is not None:
        prepared = prepare_validation_email(ticket_id, "GATE", headcount_entered, method, gate_location)
        background_tasks.add_task(
            deliver_outbox_email,
            prepared["outbox_id"],
            prepared["recipient"],
            prepared["subject"],
            prepared["html"],
        )
    else:
        queue_and_send_validation_email(ticket_id, "GATE", headcount_entered, method, gate_location)
    return result
