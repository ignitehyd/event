import csv
import io
import json
import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import requests
from fastapi import HTTPException, status

from app.config import settings
from app.db import db
from app.schemas.admin import (
    AssignEventManagersRequest,
    AssignEventStaffRequest,
    ConvenienceFeeRequest,
    CreateEventRequest,
    CreateSettlementRequest,
    CreateStaffRequest,
    EarlyBirdGlobalRequest,
    EventSetupConfirmationRequest,
    UpdatePricingPhaseRequest,
    UpdateEventRequest,
    UpdateStaffRolesRequest,
    ReverseSettlementRequest,
)
from app.services.email_service import queue_and_send_ticket_email
from app.services.pricing_service import get_system_setting, invalidate_event_catalog_cache
from app.services.ticket_service import issue_master_ticket_for_booking
from app.utils.security import now_iso, sha256_hex


def update_pricing_phase(phase_id: str, req: UpdatePricingPhaseRequest, actor_id: str) -> Dict[str, Any]:
    phase = db.fetch_one("SELECT * FROM tier_pricing_phases WHERE id = %s", (phase_id,))
    if not phase:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pricing phase not found.")

    new_price = req.price if req.price is not None else float(phase["price"])
    new_enabled = req.is_enabled if req.is_enabled is not None else bool(phase["is_enabled"])
    new_quota = req.quota_limit if req.quota_limit is not None else phase["quota_limit"]
    new_starts = req.starts_at if req.starts_at is not None else phase["starts_at"]
    new_ends = req.ends_at if req.ends_at is not None else phase["ends_at"]

    access_code_hash = phase["access_code_hash"]
    if req.clear_access_code:
        access_code_hash = None
    elif req.access_code:
        access_code_hash = sha256_hex(req.access_code.strip())

    enabled_val = new_enabled if not db.use_sqlite else (1 if new_enabled else 0)
    db.execute(
        """
        UPDATE tier_pricing_phases
        SET price = %s, is_enabled = %s, quota_limit = %s, starts_at = %s, ends_at = %s,
            access_code_hash = %s, updated_by = %s, updated_at = %s
        WHERE id = %s
        """,
        (new_price, enabled_val, new_quota, new_starts, new_ends, access_code_hash, actor_id, now_iso(), phase_id),
    )

    old_enabled_val = phase["is_enabled"] if not db.use_sqlite else (1 if phase["is_enabled"] else 0)
    db.execute(
        """
        INSERT INTO price_change_audit (id, pricing_phase_id, changed_by, old_price, new_price, old_enabled, new_enabled, reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (str(uuid.uuid4()), phase_id, actor_id, phase["price"], new_price, old_enabled_val, enabled_val, req.reason),
    )
    invalidate_event_catalog_cache()
    return db.fetch_one("SELECT * FROM tier_pricing_phases WHERE id = %s", (phase_id,))


def set_early_bird_global(req: EarlyBirdGlobalRequest, actor_id: str) -> Dict[str, Any]:
    val = json.dumps({"enabled": req.enabled, "require_access_code": req.require_access_code})
    db.execute(
        """
        INSERT INTO system_settings (key, value, updated_by, updated_at)
        VALUES ('early_bird_global', %s, %s, %s)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = excluded.updated_at
        """,
        (val, actor_id, now_iso()),
    )
    invalidate_event_catalog_cache()
    return {"enabled": req.enabled, "require_access_code": req.require_access_code}


def set_convenience_fee(req: ConvenienceFeeRequest, actor_id: str) -> Dict[str, Any]:
    val = json.dumps({"enabled": req.enabled, "type": req.type, "value": req.value})
    db.execute(
        """
        INSERT INTO system_settings (key, value, updated_by, updated_at)
        VALUES ('convenience_fee', %s, %s, %s)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = excluded.updated_at
        """,
        (val, actor_id, now_iso()),
    )
    invalidate_event_catalog_cache()
    return {"enabled": req.enabled, "type": req.type, "value": req.value}


def get_admin_settings() -> Dict[str, Any]:
    return {
        "early_bird_global": get_system_setting("early_bird_global", {"enabled": True, "require_access_code": False}),
        "convenience_fee": get_system_setting("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5}),
    }


def set_event_setup_confirmation(req: EventSetupConfirmationRequest, event_id: str, actor_id: str) -> Dict[str, Any]:
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(
            db._adapt_sql("UPDATE events SET setup_confirmed = %s, updated_at = %s WHERE id = %s"),
            (req.confirmed if not db.use_sqlite else int(req.confirmed), now_iso(), event_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'EVENT_SETUP_CONFIRMATION_CHANGED', 'EVENT', %s, %s)
                """
            ),
            (str(uuid.uuid4()), actor_id, event_id, json.dumps({"confirmed": req.confirmed})),
        )
    invalidate_event_catalog_cache()
    return {"event_id": event_id, "confirmed": req.confirmed}


def create_event(req: CreateEventRequest, actor_id: str) -> Dict[str, Any]:
    if db.fetch_one("SELECT id FROM events WHERE slug = %s", (req.slug,)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An event with this slug already exists.")

    def parse_datetime(value: str) -> datetime:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed

    try:
        start = parse_datetime(req.start_time)
        end = parse_datetime(req.end_time)
        booking_open = parse_datetime(req.booking_open_at)
        booking_close = parse_datetime(req.booking_close_at)
        if start >= end or booking_open >= booking_close:
            raise ValueError("Event and booking end times must be after their start times.")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    template = db.fetch_one(
        "SELECT id, logo_url, banner_url FROM events WHERE id = %s",
        (req.template_event_id,),
    ) if req.template_event_id else db.fetch_one(
        "SELECT id, logo_url, banner_url FROM events ORDER BY created_at ASC LIMIT 1"
    )
    if not template:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An existing event catalog is required as a ticket template.")

    categories = db.fetch_all("SELECT * FROM ticket_categories WHERE event_id = %s ORDER BY display_order", (template["id"],))
    if not categories:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The selected ticket template has no categories.")
    for category in categories:
        category["tiers"] = db.fetch_all(
            "SELECT * FROM ticket_tiers WHERE category_id = %s ORDER BY display_order",
            (category["id"],),
        )
        for tier in category["tiers"]:
            tier["phases"] = db.fetch_all(
                "SELECT * FROM tier_pricing_phases WHERE tier_id = %s",
                (tier["id"],),
            )

    event_id = str(uuid.uuid4())
    now = now_iso()
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO events (
                    id, title, slug, subtitle, description, venue, venue_address,
                    start_time, end_time, booking_open_at, booking_close_at, total_capacity,
                    logo_url, banner_url, allow_online, allow_offline, setup_confirmed,
                    status, created_by, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'DRAFT', %s, %s, %s)
                ON CONFLICT(slug) DO NOTHING
                """
            ),
            (
                event_id, req.title, req.slug, req.subtitle or "", req.description or "", req.venue, req.venue_address or "",
                req.start_time, req.end_time, req.booking_open_at, req.booking_close_at, req.total_capacity,
                template.get("logo_url"), template.get("banner_url"),
                req.allow_online if not db.use_sqlite else int(req.allow_online),
                req.allow_offline if not db.use_sqlite else int(req.allow_offline),
                False if not db.use_sqlite else 0, actor_id, now, now,
            ),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An event with this slug already exists.")

        category_ids: Dict[str, str] = {}
        for category in categories:
            category_id = str(uuid.uuid4())
            category_ids[category["id"]] = category_id
            perks = category["perks"]
            if not isinstance(perks, str):
                perks = json.dumps(perks)
            cur.execute(
                db._adapt_sql(
                    """
                    INSERT INTO ticket_categories
                        (id, event_id, code, name, description, perks, display_order, is_active, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """
                ),
                (
                    category_id, event_id, category["code"], category["name"], category["description"], perks,
                    category["display_order"], category["is_active"], now,
                ),
            )

        tier_ids: Dict[str, str] = {}
        for category in categories:
            for tier in category["tiers"]:
                tier_id = str(uuid.uuid4())
                tier_ids[tier["id"]] = tier_id
                cur.execute(
                    db._adapt_sql(
                        """
                        INSERT INTO ticket_tiers
                            (id, category_id, code, name, description, admits_count, max_per_order, display_order, is_active, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """
                    ),
                    (
                        tier_id, category_ids[category["id"]], tier["code"], tier["name"], tier["description"],
                        tier["admits_count"], tier["max_per_order"], tier["display_order"], tier["is_active"], now,
                    ),
                )

        for category in categories:
            for tier in category["tiers"]:
                new_tier_id = tier_ids[tier["id"]]
                for phase in tier["phases"]:
                    cur.execute(
                        db._adapt_sql(
                            """
                            INSERT INTO tier_pricing_phases
                                (id, tier_id, phase_type, price, currency, is_enabled, quota_limit, sold_count, starts_at, ends_at, updated_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s, %s)
                            """
                        ),
                        (
                            str(uuid.uuid4()), new_tier_id, phase["phase_type"], phase["price"], phase["currency"],
                            phase["is_enabled"], phase["quota_limit"], phase["starts_at"], phase["ends_at"], now,
                        ),
                    )

        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'EVENT_CREATED', 'EVENT', %s, %s)
                """
            ),
            (str(uuid.uuid4()), actor_id, event_id, json.dumps({"slug": req.slug, "template_event_id": template["id"]})),
        )

    return db.fetch_one("SELECT * FROM events WHERE id = %s", (event_id,))


def update_event(event_id: str, req: UpdateEventRequest, actor_id: str) -> Dict[str, Any]:
    event = db.fetch_one("SELECT * FROM events WHERE id = %s", (event_id,))
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")

    fields = req.model_dump(exclude_unset=True)
    updates = {key: value for key, value in fields.items() if value is not None}
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide at least one event field to update.")

    start = updates.get("start_time", event["start_time"])
    end = updates.get("end_time", event["end_time"])
    booking_open = updates.get("booking_open_at", event["booking_open_at"])
    booking_close = updates.get("booking_close_at", event["booking_close_at"])

    def parse_datetime(value: Any) -> datetime:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed

    try:
        if parse_datetime(start) >= parse_datetime(end):
            raise ValueError("Event end time must be after its start time.")
        if parse_datetime(booking_open) >= parse_datetime(booking_close):
            raise ValueError("Booking close time must be after its opening time.")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    assignments = ", ".join(f"{key} = %s" for key in updates)
    values = list(updates.values())
    assignments += ", setup_confirmed = %s"
    values.append(False if not db.use_sqlite else 0)
    assignments += ", updated_at = %s"
    values.extend([now_iso(), event_id])
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(db._adapt_sql(f"UPDATE events SET {assignments} WHERE id = %s"), tuple(values))
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'EVENT_DETAILS_UPDATED', 'EVENT', %s, %s)
                """
            ),
            (str(uuid.uuid4()), actor_id, event_id, json.dumps({"fields": sorted(updates.keys())})),
        )
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'EVENT_SETUP_CONFIRMATION_CHANGED', 'EVENT', %s, %s)
                """
            ),
            (str(uuid.uuid4()), actor_id, event_id, json.dumps({"confirmed": False, "reason": "EVENT_DETAILS_UPDATED"})),
        )
    invalidate_event_catalog_cache()
    return db.fetch_one("SELECT * FROM events WHERE id = %s", (event_id,))


def get_dashboard_metrics(event_id: Optional[str] = None) -> Dict[str, Any]:
    b_event_cond = "AND event_id = %s" if event_id else ""
    pr_event_cond = "AND b.event_id = %s" if event_id else ""
    t_event_cond = "WHERE event_id = %s" if event_id else ""
    scalar_params = (event_id,) * 9 if event_id else ()

    summary = db.fetch_one(
        f"""
        SELECT
            (SELECT COUNT(*) FROM bookings WHERE status IN ('PAID', 'OFFLINE_PAID') {b_event_cond}) AS paid_bookings,
            (SELECT COALESCE(SUM(total_amount), 0) FROM bookings WHERE status IN ('PAID', 'OFFLINE_PAID') {b_event_cond}) AS total_revenue,
            (SELECT COUNT(*) FROM bookings WHERE status = 'OFFLINE_PAID' {b_event_cond}) AS offline_bookings,
            (SELECT COALESCE(SUM(total_amount), 0) FROM bookings WHERE status = 'OFFLINE_PAID' {b_event_cond}) AS offline_revenue,
            (SELECT COUNT(*) FROM payments p JOIN bookings b ON b.id = p.booking_id WHERE p.status = 'PAID_REVIEW' {pr_event_cond}) AS payment_review_count,
            (SELECT COUNT(*) FROM tickets {t_event_cond}) AS total_passes,
            (SELECT COALESCE(SUM(admits_total), 0) FROM tickets {t_event_cond}) AS total_admits_sold,
            (SELECT COALESCE(SUM(admits_used), 0) FROM tickets {t_event_cond}) AS total_checked_in,
            (SELECT COALESCE(SUM(quantity), 0) FROM food_checkins {t_event_cond}) AS total_food_claimed
        """,
        scalar_params,
    )
    tier_breakdown = db.fetch_all(
        """
        SELECT tc.code AS category_code, tt.code AS tier_code, tt.name AS tier_name,
               COALESCE(SUM(CASE WHEN b.status IN ('PAID', 'OFFLINE_PAID') THEN bi.quantity ELSE 0 END), 0) AS passes_sold,
               COALESCE(SUM(CASE WHEN b.status IN ('PAID', 'OFFLINE_PAID') THEN bi.line_total ELSE 0 END), 0) AS revenue
        FROM ticket_tiers tt
        JOIN ticket_categories tc ON tc.id = tt.category_id
        LEFT JOIN booking_items bi ON bi.tier_id = tt.id
        LEFT JOIN bookings b ON b.id = bi.booking_id AND b.status IN ('PAID', 'OFFLINE_PAID')
        {tier_where}
        GROUP BY tc.code, tt.code, tt.name, tc.display_order, tt.display_order
        ORDER BY tc.display_order, tt.display_order
        """
        .format(tier_where="WHERE tc.event_id = %s" if event_id else ""),
        (event_id,) if event_id else (),
    )
    return {
        "paid_bookings": int(summary["paid_bookings"] or 0),
        "payment_review_count": int(summary["payment_review_count"] or 0),
        "total_revenue": float(summary["total_revenue"] or 0.0),
        "offline_bookings": int(summary["offline_bookings"] or 0),
        "offline_revenue": float(summary["offline_revenue"] or 0.0),
        "total_passes": int(summary["total_passes"] or 0),
        "total_admits_sold": int(summary["total_admits_sold"] or 0),
        "total_checked_in": int(summary["total_checked_in"] or 0),
        "total_food_claimed": int(summary["total_food_claimed"] or 0),
        "tier_breakdown": tier_breakdown,
    }


def export_bookings_csv(event_id: Optional[str] = None, offline_only: bool = False) -> str:
    filters = []
    params: list = []
    if event_id:
        filters.append("b.event_id = %s")
        params.append(event_id)
    if offline_only:
        filters.append("b.payment_method = 'OFFLINE_CASH'")
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    rows = db.fetch_all(
        f"""
        SELECT b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone,
               b.subtotal_amount, b.convenience_fee, b.total_amount, b.status,
               t.ticket_code, t.admits_total, t.admits_used, b.created_at
        FROM bookings b
        LEFT JOIN tickets t ON t.booking_id = b.id
        {where}
        ORDER BY b.created_at DESC
        """,
        tuple(params),
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Booking Ref", "Name", "Email", "Phone", "Subtotal", "Fee", "Total", "Status", "Ticket Code", "Admits Total", "Admits Used", "Created At"])
    for r in rows:
        writer.writerow([
            _spreadsheet_safe(r["booking_ref"]), _spreadsheet_safe(r["buyer_name"]),
            _spreadsheet_safe(r["buyer_email"]), _spreadsheet_safe(r["buyer_phone"]),
            r["subtotal_amount"], r["convenience_fee"], r["total_amount"], r["status"],
            r.get("ticket_code") or "", r.get("admits_total") or 0, r.get("admits_used") or 0, r["created_at"],
        ])
    return output.getvalue()


def _spreadsheet_safe(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def export_food_checkins_csv(event_id: Optional[str] = None) -> str:
    where = "WHERE fc.event_id = %s" if event_id else ""
    params = (event_id,) if event_id else ()
    rows = db.fetch_all(
        f"""
        SELECT b.booking_ref, b.buyer_name, t.ticket_code, fc.quantity, fc.method,
               fc.counter, fc.claimed_at, sp.full_name AS staff_name
        FROM food_checkins fc
        JOIN tickets t ON t.id = fc.ticket_id
        JOIN bookings b ON b.id = t.booking_id
        LEFT JOIN staff_profiles sp ON sp.id = fc.validated_by
        {where}
        ORDER BY fc.claimed_at DESC
        """,
        params,
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Booking Ref", "Buyer", "Ticket Code", "Quantity", "Method", "Counter", "Claimed At", "Staff"])
    for row in rows:
        writer.writerow([_spreadsheet_safe(row.get(key)) for key in ("booking_ref", "buyer_name", "ticket_code", "quantity", "method", "counter", "claimed_at", "staff_name")])
    return output.getvalue()


def _report_filters(event_id: str, search: Optional[str] = None) -> tuple[str, tuple]:
    clauses = ["b.event_id = %s"]
    params: list = [event_id]
    if search and search.strip():
        clauses.append("(LOWER(b.booking_ref) LIKE LOWER(%s) OR LOWER(b.buyer_name) LIKE LOWER(%s) OR LOWER(b.buyer_email) LIKE LOWER(%s) OR b.buyer_phone LIKE %s)")
        value = f"%{search.strip()}%"
        params.extend([value, value, value, value])
    return " AND ".join(clauses), tuple(params)


def list_attendee_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    where += " AND b.status IN ('PAID', 'OFFLINE_PAID')"
    total = db.fetch_one(f"SELECT COUNT(*) AS total FROM bookings b WHERE {where}", params)
    rows = db.fetch_all(
        f"""
        SELECT b.id AS booking_id, b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone,
               b.status AS booking_status, b.payment_method, b.total_amount, b.created_at,
               t.id AS ticket_id, t.ticket_code, t.admits_total, t.admits_used, t.status AS ticket_status
        FROM bookings b
        LEFT JOIN tickets t ON t.booking_id = b.id
        WHERE {where}
        ORDER BY b.created_at DESC, b.id
        LIMIT %s OFFSET %s
        """,
        (*params, limit, offset),
    )
    return {"attendees": rows, "total": int(total["total"] or 0), "limit": limit, "offset": offset}


def list_gate_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    total = db.fetch_one(
        f"""
        SELECT COUNT(*) AS total FROM gate_checkins g
        JOIN tickets t ON t.id = g.ticket_id
        JOIN bookings b ON b.id = t.booking_id
        WHERE {where}
        """,
        params,
    )
    rows = db.fetch_all(
        f"""
        SELECT g.id, g.event_id, g.ticket_id, t.ticket_code, b.booking_ref,
               b.buyer_name, b.buyer_email, g.headcount_entered, g.method,
               g.gate_location, g.notes, g.scanned_at, sp.full_name AS staff_name
        FROM gate_checkins g
        JOIN tickets t ON t.id = g.ticket_id
        JOIN bookings b ON b.id = t.booking_id
        LEFT JOIN staff_profiles sp ON sp.id = g.validated_by
        WHERE {where}
        ORDER BY g.scanned_at DESC, g.id
        LIMIT %s OFFSET %s
        """,
        (*params, limit, offset),
    )
    return {"gate_entries": rows, "total": int(total["total"] or 0), "limit": limit, "offset": offset}


def list_food_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    total = db.fetch_one(
        f"""
        SELECT COUNT(*) AS total FROM food_checkins fc
        JOIN tickets t ON t.id = fc.ticket_id
        JOIN bookings b ON b.id = t.booking_id
        WHERE {where}
        """,
        params,
    )
    rows = db.fetch_all(
        f"""
        SELECT fc.id, fc.event_id, fc.ticket_id, t.ticket_code, b.booking_ref,
               b.buyer_name, b.buyer_email, fc.quantity, fc.method, fc.counter,
               fc.notes, fc.claimed_at, sp.full_name AS staff_name
        FROM food_checkins fc
        JOIN tickets t ON t.id = fc.ticket_id
        JOIN bookings b ON b.id = t.booking_id
        LEFT JOIN staff_profiles sp ON sp.id = fc.validated_by
        WHERE {where}
        ORDER BY fc.claimed_at DESC, fc.id
        LIMIT %s OFFSET %s
        """,
        (*params, limit, offset),
    )
    return {"food_claims": rows, "total": int(total["total"] or 0), "limit": limit, "offset": offset}


def get_finance_report(event_id: str, start_date: Optional[str], end_date: Optional[str]) -> Dict[str, Any]:
    filters = ["event_id = %s", "status IN ('PAID', 'OFFLINE_PAID')"]
    params: list = [event_id]
    if start_date:
        filters.append("DATE(created_at) >= %s")
        params.append(start_date)
    if end_date:
        filters.append("DATE(created_at) <= %s")
        params.append(end_date)
    where = " AND ".join(filters)
    daily = db.fetch_all(
        f"""
        SELECT DATE(created_at) AS report_date, payment_method,
               COUNT(*) AS booking_count, COALESCE(SUM(total_amount), 0) AS revenue
        FROM bookings
        WHERE {where}
        GROUP BY DATE(created_at), payment_method
        ORDER BY DATE(created_at) DESC, payment_method
        """,
        tuple(params),
    )
    collectors = db.fetch_all(
        f"""
        SELECT sp.id AS staff_id, sp.full_name AS staff_name, sp.email,
               COUNT(b.id) AS booking_count, COALESCE(SUM(b.total_amount), 0) AS collected
        FROM bookings b
        LEFT JOIN staff_profiles sp ON sp.id = b.created_by_staff_id
        WHERE b.event_id = %s AND b.status = 'OFFLINE_PAID'
          AND b.payment_method = 'OFFLINE_CASH'
          AND b.created_by_staff_id IS NOT NULL
          {("AND DATE(b.created_at) >= %s" if start_date else "")}
          {("AND DATE(b.created_at) <= %s" if end_date else "")}
        GROUP BY sp.id, sp.full_name, sp.email
        ORDER BY collected DESC, sp.full_name
        """,
        tuple([event_id] + ([start_date] if start_date else []) + ([end_date] if end_date else [])),
    )
    totals = db.fetch_one(
        f"""
        SELECT COUNT(*) AS bookings, COALESCE(SUM(total_amount), 0) AS revenue,
               COALESCE(SUM(CASE WHEN payment_method = 'ONLINE' THEN total_amount ELSE 0 END), 0) AS online_revenue,
               COALESCE(SUM(CASE WHEN payment_method = 'OFFLINE_CASH' THEN total_amount ELSE 0 END), 0) AS offline_revenue
        FROM bookings WHERE {where}
        """,
        tuple(params),
    )
    return {
        "bookings": int(totals["bookings"] or 0),
        "revenue": float(totals["revenue"] or 0),
        "online_revenue": float(totals["online_revenue"] or 0),
        "offline_revenue": float(totals["offline_revenue"] or 0),
        "daily": daily,
        "collectors": collectors,
    }


def list_settlements(event_id: str) -> Dict[str, Any]:
    rows = db.fetch_all(
        """
        SELECT fs.*, sp.full_name AS creator_name, rp.full_name AS reverser_name
        FROM finance_settlements fs
        LEFT JOIN staff_profiles sp ON sp.id = fs.created_by
        LEFT JOIN staff_profiles rp ON rp.id = fs.reversed_by
        WHERE fs.event_id = %s
        ORDER BY fs.settlement_date DESC, fs.created_at DESC
        LIMIT 200
        """,
        (event_id,),
    )
    return {"settlements": rows}


def create_settlement(event_id: str, req: CreateSettlementRequest, actor_id: str) -> Dict[str, Any]:
    if not math.isfinite(req.amount):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Settlement amount must be a finite number.")
    reference = req.reference.strip()
    if not reference:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A settlement reference is required.")
    if not db.fetch_one("SELECT id FROM events WHERE id = %s", (event_id,)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    settlement_id = str(uuid.uuid4())
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO finance_settlements (id, event_id, amount, settlement_date, reference, notes, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT(event_id, reference) DO NOTHING
                """
            ),
            (settlement_id, event_id, req.amount, req.settlement_date.isoformat(), reference, req.notes, actor_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This settlement reference already exists for the event.")
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'FINANCE_SETTLEMENT_RECORDED', 'FINANCE_SETTLEMENT', %s, %s)
                """
            ),
            (
                str(uuid.uuid4()), actor_id, settlement_id,
                json.dumps({"event_id": event_id, "amount": req.amount, "reference": reference}),
            ),
        )
    return db.fetch_one("SELECT * FROM finance_settlements WHERE id = %s", (settlement_id,))


def reverse_settlement(settlement_id: str, req: ReverseSettlementRequest, actor_id: str) -> Dict[str, Any]:
    reason = req.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A reversal reason is required.")
    now = now_iso()
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(
            db._adapt_sql("SELECT id, reversed_at, event_id FROM finance_settlements WHERE id = %s" + ("" if db.use_sqlite else " FOR UPDATE")),
            (settlement_id,),
        )
        settlement = cur.fetchone()
        if not settlement:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settlement not found.")
        settlement = dict(settlement)
        if settlement["reversed_at"]:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This settlement has already been reversed.")
        cur.execute(
            db._adapt_sql(
                """
                UPDATE finance_settlements
                SET reversed_at = %s, reversed_by = %s, reversal_reason = %s
                WHERE id = %s AND reversed_at IS NULL
                """
            ),
            (now, actor_id, reason, settlement_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Settlement status changed; refresh and try again.")
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'FINANCE_SETTLEMENT_REVERSED', 'FINANCE_SETTLEMENT', %s, %s)
                """
            ),
            (str(uuid.uuid4()), actor_id, settlement_id, json.dumps({"event_id": settlement["event_id"], "reason": reason})),
        )
    return db.fetch_one("SELECT * FROM finance_settlements WHERE id = %s", (settlement_id,))


def resend_ticket_email(booking_id: str, actor_id: str, origin_url: str) -> Dict[str, Any]:
    booking = db.fetch_one("SELECT * FROM bookings WHERE id = %s", (booking_id,))
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    if booking["status"] not in ("PAID", "OFFLINE_PAID"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only paid bookings can receive a ticket email.")
    recent_cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    recent_sends = db.fetch_one(
        """
        SELECT COUNT(*) AS attempts
        FROM email_outbox
        WHERE booking_id = %s AND template_name = 'TICKET_CONFIRMED' AND created_at >= %s
        """,
        (booking_id, recent_cutoff),
    )
    if int(recent_sends["attempts"] or 0) >= 3:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many ticket email attempts. Try again in 15 minutes.")

    ticket = issue_master_ticket_for_booking(booking_id)
    guest_token = secrets.token_urlsafe(32)
    db.execute(
        "UPDATE bookings SET email_guest_token_hash = %s, updated_at = %s WHERE id = %s",
        (sha256_hex(guest_token), now_iso(), booking_id),
    )
    booking["raw_guest_token"] = guest_token
    outbox_id = queue_and_send_ticket_email(booking, ticket, origin_url)
    outbox = db.fetch_one("SELECT status FROM email_outbox WHERE id = %s", (outbox_id,))
    if not outbox:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Ticket email status could not be confirmed.")

    db.execute(
        """
        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
        VALUES (%s, %s, 'TICKET_EMAIL_RESEND', 'BOOKING', %s, %s)
        """,
        (str(uuid.uuid4()), actor_id, booking_id, json.dumps({"outbox_id": outbox_id, "status": outbox["status"]})),
    )
    if outbox["status"] != "SENT":
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Ticket email delivery failed; try resending after checking email configuration.")
    return {"sent": True, "booking_id": booking_id, "ticket_id": ticket["id"]}


def create_staff_account(req: CreateStaffRequest) -> Dict[str, Any]:
    if not settings.SUPABASE_URL or not settings.SUPABASE_SECRET_KEY:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Admin API is not configured.")

    resp = requests.post(
        f"{settings.SUPABASE_URL}/auth/v1/admin/users",
        headers={
            "apikey": settings.SUPABASE_SECRET_KEY,
            "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "email": req.email.lower(),
            "password": req.password,
            "email_confirm": True,
            "user_metadata": {"full_name": req.full_name},
        },
        timeout=15,
    )
    if resp.status_code >= 400:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Supabase user creation failed: {resp.text}")

    user_id = resp.json()["id"]
    db.execute(
        "INSERT INTO staff_profiles (id, email, full_name, phone) VALUES (%s, %s, %s, %s) ON CONFLICT(id) DO NOTHING",
        (user_id, req.email.lower(), req.full_name, req.phone),
    )
    _assign_roles(user_id, req.roles)
    return {"id": user_id, "email": req.email.lower(), "full_name": req.full_name, "roles": req.roles}


def update_staff_roles(user_id: str, req: UpdateStaffRolesRequest, actor_id: str) -> Dict[str, Any]:
    profile = db.fetch_one("SELECT id, email, full_name FROM staff_profiles WHERE id = %s", (user_id,))
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff profile not found.")

    next_roles = list(dict.fromkeys(role.strip().upper() for role in req.roles if role.strip()))
    if not next_roles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one staff role is required.")

    available_roles = {row["name"]: row["id"] for row in db.fetch_all("SELECT id, name FROM roles")}
    unknown_roles = [role for role in next_roles if role not in available_roles]
    if unknown_roles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role: {unknown_roles[0]}")

    previous_roles = [
        row["name"]
        for row in db.fetch_all(
            "SELECT r.name FROM roles r JOIN user_roles ur ON ur.role_id = r.id WHERE ur.user_id = %s",
            (user_id,),
        )
    ]
    if user_id == actor_id and "SUPER_ADMIN" in previous_roles and "SUPER_ADMIN" not in next_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A Super Admin cannot remove their own Super Admin role.",
        )
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(db._adapt_sql("DELETE FROM user_roles WHERE user_id = %s"), (user_id,))
        for role_name in next_roles:
            cur.execute(
                db._adapt_sql("INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s)"),
                (str(uuid.uuid4()), user_id, available_roles[role_name]),
            )
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'STAFF_ROLES_UPDATED', 'STAFF', %s, %s)
                """
            ),
            (
                str(uuid.uuid4()),
                actor_id,
                user_id,
                json.dumps({"before": previous_roles, "after": next_roles}),
            ),
        )
    return {**profile, "roles": next_roles}


def assign_event_managers(event_id: str, req: AssignEventManagersRequest, actor_id: str) -> Dict[str, Any]:
    assignments = [
        {"user_id": user_id, "role_name": "EVENT_MANAGER"}
        for user_id in req.user_ids
    ]
    return assign_event_staff(event_id, AssignEventStaffRequest(assignments=assignments), actor_id)


def list_event_staff_assignments(event_id: str) -> Dict[str, Any]:
    if not db.fetch_one("SELECT id FROM events WHERE id = %s", (event_id,)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    assignments = db.fetch_all(
        """
        SELECT user_id, role_name
        FROM event_staff_assignments
        WHERE event_id = %s
        UNION
        SELECT user_id, 'EVENT_MANAGER' AS role_name
        FROM event_managers
        WHERE event_id = %s
        ORDER BY role_name, user_id
        """,
        (event_id, event_id),
    )
    return {"event_id": event_id, "assignments": assignments}


def assign_event_staff(event_id: str, req: AssignEventStaffRequest, actor_id: str) -> Dict[str, Any]:
    if not db.fetch_one("SELECT id FROM events WHERE id = %s", (event_id,)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")

    unique_assignments = list(dict.fromkeys(
        (assignment.user_id, assignment.role_name)
        for assignment in req.assignments
    ))
    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(db._adapt_sql("DELETE FROM event_staff_assignments WHERE event_id = %s"), (event_id,))
        cur.execute(db._adapt_sql("DELETE FROM event_managers WHERE event_id = %s"), (event_id,))
        for user_id, role_name in unique_assignments:
            manager = db.fetch_one(
                """
                SELECT sp.id FROM staff_profiles sp
                JOIN user_roles ur ON ur.user_id = sp.id
                JOIN roles r ON r.id = ur.role_id
                WHERE sp.id = %s AND r.name = %s AND sp.is_active = %s
                """,
                (user_id, role_name, 1 if db.use_sqlite else True),
            )
            if not manager:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Active {role_name.lower()} not found: {user_id}")
            cur.execute(
                db._adapt_sql(
                    "INSERT INTO event_staff_assignments (id, event_id, user_id, role_name) VALUES (%s, %s, %s, %s)"
                ),
                (str(uuid.uuid4()), event_id, user_id, role_name),
            )
            if role_name == "EVENT_MANAGER":
                cur.execute(
                    db._adapt_sql("INSERT INTO event_managers (id, event_id, user_id) VALUES (%s, %s, %s)"),
                    (str(uuid.uuid4()), event_id, user_id),
                )

    db.execute(
        """
        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
        VALUES (%s, %s, 'EVENT_STAFF_ASSIGNED', 'EVENT', %s, %s)
        """,
        (
            str(uuid.uuid4()),
            actor_id,
            event_id,
            json.dumps([{"user_id": user_id, "role_name": role_name} for user_id, role_name in unique_assignments]),
        ),
    )
    return {
        "event_id": event_id,
        "assignments": [{"user_id": user_id, "role_name": role_name} for user_id, role_name in unique_assignments],
    }


def _assign_roles(user_id: str, role_names: List[str]) -> None:
    for rname in role_names:
        role = db.fetch_one("SELECT id FROM roles WHERE name = %s", (rname.upper(),))
        if not role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role: {rname}")
        db.execute(
            "INSERT INTO user_roles (id, user_id, role_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (str(uuid.uuid4()), user_id, role["id"]),
        )
