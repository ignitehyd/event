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
from app.middleware.auth import invalidate_event_scope_cache, invalidate_staff_cache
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
    VenueContactUpdateRequest,
)
from app.services.email_service import queue_and_send_ticket_email
from app.services.pricing_service import get_system_setting, invalidate_event_catalog_cache, resolve_venue_contact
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


def get_admin_settings(conn: Any = None) -> Dict[str, Any]:
    if conn is None:
        return {
            "early_bird_global": get_system_setting("early_bird_global", {"enabled": True, "require_access_code": False}),
            "convenience_fee": get_system_setting("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5}),
        }
    rows = db.query_all(
        conn,
        "SELECT key, value FROM system_settings WHERE key IN (%s, %s)",
        ("early_bird_global", "convenience_fee"),
    )
    by_key = {
        row["key"]: (json.loads(row["value"]) if isinstance(row["value"], str) else row["value"])
        for row in rows
    }
    return {
        "early_bird_global": by_key.get("early_bird_global", {"enabled": True, "require_access_code": False}),
        "convenience_fee": by_key.get("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5}),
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


def update_event_venue_contact(event_id: str, req: VenueContactUpdateRequest, actor_id: str) -> Dict[str, Any]:
    event = db.fetch_one("SELECT * FROM events WHERE id = %s", (event_id,))
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")

    venue_name = req.venue.strip()
    venue_address = req.venue_address.strip()
    venue_contact_payload = {
        "hosted_by": req.hosted_by.strip() or "IGNITE.HYD",
        "contact_phone": req.contact_phone.strip(),
        "contact_email": req.contact_email.strip(),
        "schedule_label": req.schedule_label.strip(),
        "map_query": req.map_query.strip(),
        "latitude": req.latitude.strip(),
        "longitude": req.longitude.strip(),
        "google_maps_url": req.google_maps_url.strip(),
    }
    setting_key = f"venue_contact:{event_id}"
    serialized = json.dumps(venue_contact_payload)
    now = now_iso()

    with db.connection() as conn:
        cur = conn.cursor()
        cur.execute(
            db._adapt_sql("UPDATE events SET venue = %s, venue_address = %s, updated_at = %s WHERE id = %s"),
            (venue_name, venue_address, now, event_id),
        )
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO system_settings (key, value, updated_by, updated_at)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT(key) DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = EXCLUDED.updated_at
                """
            ),
            (setting_key, serialized, actor_id, now),
        )
        cur.execute(
            db._adapt_sql(
                """
                INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
                VALUES (%s, %s, 'EVENT_VENUE_CONTACT_UPDATED', 'EVENT', %s, %s)
                """
            ),
            (
                str(uuid.uuid4()),
                actor_id,
                event_id,
                json.dumps({"venue": venue_name, "venue_address": venue_address, **venue_contact_payload}),
            ),
        )

    invalidate_event_catalog_cache()
    updated_event = db.fetch_one("SELECT * FROM events WHERE id = %s", (event_id,))
    return {"event": updated_event, "venue_contact": venue_contact_payload}


def get_dashboard_metrics(event_id: Optional[str] = None, conn: Any = None) -> Dict[str, Any]:
    b_event_cond = "AND event_id = %s" if event_id else ""
    pr_event_cond = "AND b.event_id = %s" if event_id else ""
    t_event_cond = "WHERE event_id = %s" if event_id else ""
    scalar_params = (event_id,) * 9 if event_id else ()

    summary_sql = f"""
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
    """
    tier_sql = """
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
    """.format(tier_where="WHERE tc.event_id = %s" if event_id else "")
    tier_params = (event_id,) if event_id else ()

    if conn is not None:
        summary = db.query_one(conn, summary_sql, scalar_params)
        tier_breakdown = db.query_all(conn, tier_sql, tier_params)
    else:
        with db.read_connection() as read_conn:
            summary = db.query_one(read_conn, summary_sql, scalar_params)
            tier_breakdown = db.query_all(read_conn, tier_sql, tier_params)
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


def attach_booking_tiers(bookings: List[Dict[str, Any]], conn: Any = None) -> List[Dict[str, Any]]:
    if not bookings:
        return bookings
    booking_ids = list(dict.fromkeys(b["id"] for b in bookings if b.get("id")))
    if not booking_ids:
        return bookings
    placeholders = ", ".join("%s" for _ in booking_ids)
    sql = f"""
        SELECT bi.booking_id, bi.quantity, tt.name AS tier_name, tc.code AS category_code
        FROM booking_items bi
        JOIN ticket_tiers tt ON tt.id = bi.tier_id
        JOIN ticket_categories tc ON tc.id = tt.category_id
        WHERE bi.booking_id IN ({placeholders})
        ORDER BY tc.display_order, tt.display_order
    """
    if conn is not None:
        item_rows = db.query_all(conn, sql, tuple(booking_ids))
    else:
        with db.read_connection() as read_conn:
            item_rows = db.query_all(read_conn, sql, tuple(booking_ids))

    by_booking: Dict[str, List[Dict[str, Any]]] = {}
    for row in item_rows:
        by_booking.setdefault(row["booking_id"], []).append(row)

    for b in bookings:
        items = by_booking.get(b.get("id"), [])
        b["tier_summary"] = ", ".join(f"{int(i['quantity'])}x {i['tier_name']}" for i in items)
        b["tier_names"] = list(dict.fromkeys(i["tier_name"] for i in items))
        b["category_codes"] = list(dict.fromkeys(i["category_code"] for i in items))
    return bookings


def _build_export_sql_filters(
    *,
    event_id: Optional[str] = None,
    event_col: str = "b.event_id",
    offline_only: bool = False,
    booking_status: Optional[str] = None,
    gate_status: Optional[str] = None,
    food_status: Optional[str] = None,
) -> tuple[str, tuple]:
    filters: list[str] = []
    params: list[Any] = []
    if event_id:
        filters.append(f"{event_col} = %s")
        params.append(event_id)
    if offline_only:
        filters.append("b.payment_method = 'OFFLINE_CASH'")
    status_val = (booking_status or "").strip()
    if status_val and status_val != "ALL":
        filters.append("b.status = %s")
        params.append(status_val)
    gate_val = (gate_status or "").strip().upper()
    if gate_val == "VALIDATED":
        filters.append("COALESCE(t.admits_used, 0) > 0")
    elif gate_val == "PENDING":
        filters.append("COALESCE(t.admits_used, 0) <= 0")
    food_val = (food_status or "").strip().upper()
    if food_val == "REDEEMED":
        filters.append("COALESCE(t.food_claimed, 0) > 0")
    elif food_val == "PENDING":
        filters.append("COALESCE(t.food_claimed, 0) <= 0")
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    return where, tuple(params)


def _filter_export_rows(
    rows: List[Dict[str, Any]],
    *,
    search: Optional[str] = None,
    tier_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    needle = (search or "").strip().lower()
    tier = (tier_filter or "").strip()
    if not needle and (not tier or tier == "ALL"):
        return rows
    filtered: List[Dict[str, Any]] = []
    for row in rows:
        if needle:
            haystack = (
                row.get("booking_ref"),
                row.get("buyer_name"),
                row.get("buyer_email"),
                row.get("buyer_phone"),
                row.get("ticket_code"),
                row.get("status"),
                row.get("tier_summary"),
            )
            if not any(needle in str(val or "").lower() for val in haystack):
                continue
        if tier and tier != "ALL":
            if tier.startswith("CAT:"):
                if tier[4:] not in (row.get("category_codes") or []):
                    continue
            elif tier.startswith("TIER:"):
                if tier[5:] not in (row.get("tier_names") or []):
                    continue
        filtered.append(row)
    return filtered


def export_bookings_csv(
    event_id: Optional[str] = None,
    offline_only: bool = False,
    search: Optional[str] = None,
    booking_status: Optional[str] = None,
    tier_filter: Optional[str] = None,
    gate_status: Optional[str] = None,
    food_status: Optional[str] = None,
) -> str:
    where, params = _build_export_sql_filters(
        event_id=event_id,
        event_col="b.event_id",
        offline_only=offline_only,
        booking_status=booking_status,
        gate_status=gate_status,
        food_status=food_status,
    )
    rows = db.fetch_all(
        f"""
        SELECT b.id, b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone,
               b.subtotal_amount, b.convenience_fee, b.total_amount, b.status,
               t.ticket_code, t.admits_total, t.admits_used, t.food_claimed, b.created_at
        FROM bookings b
        LEFT JOIN tickets t ON t.booking_id = b.id
        {where}
        ORDER BY b.created_at DESC
        """,
        params,
    )
    attach_booking_tiers(rows)
    rows = _filter_export_rows(rows, search=search, tier_filter=tier_filter)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Booking Ref", "Name", "Email", "Phone", "Pass Tiers", "Subtotal", "Fee", "Total", "Status",
        "Ticket Code", "Admits Total", "Admits Used", "Gate Validated", "Food Claimed", "Food Redeemed", "Created At",
    ])
    for r in rows:
        admits_used = int(r.get("admits_used") or 0)
        food_claimed = int(r.get("food_claimed") or 0)
        writer.writerow([
            _spreadsheet_safe(r["booking_ref"]), _spreadsheet_safe(r["buyer_name"]),
            _spreadsheet_safe(r["buyer_email"]), _spreadsheet_safe(r["buyer_phone"]),
            _spreadsheet_safe(r.get("tier_summary") or ""),
            r["subtotal_amount"], r["convenience_fee"], r["total_amount"], r["status"],
            r.get("ticket_code") or "", r.get("admits_total") or 0, admits_used,
            "YES" if admits_used > 0 else "NO", food_claimed, "YES" if food_claimed > 0 else "NO", r["created_at"],
        ])
    return output.getvalue()


def _spreadsheet_safe(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def export_food_checkins_csv(
    event_id: Optional[str] = None,
    search: Optional[str] = None,
    booking_status: Optional[str] = None,
    tier_filter: Optional[str] = None,
    gate_status: Optional[str] = None,
    food_status: Optional[str] = None,
) -> str:
    where, params = _build_export_sql_filters(
        event_id=event_id,
        event_col="fc.event_id",
        booking_status=booking_status,
        gate_status=gate_status,
        food_status=food_status,
    )
    rows = db.fetch_all(
        f"""
        SELECT b.id, b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone, b.status,
               t.ticket_code, fc.quantity, fc.method,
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
    attach_booking_tiers(rows)
    rows = _filter_export_rows(rows, search=search, tier_filter=tier_filter)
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


def _extract_window_total(rows: List[Dict[str, Any]], count_sql: str, count_params: tuple, offset: int, conn: Any) -> int:
    if rows:
        total = int(rows[0].get("total_count") or 0)
        for row in rows:
            row.pop("total_count", None)
        return total
    if offset == 0:
        return 0
    count_row = db.query_one(conn, count_sql, count_params)
    return int((count_row or {}).get("total") or 0)


def list_attendee_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    where += " AND b.status IN ('PAID', 'OFFLINE_PAID')"
    with db.read_connection() as conn:
        rows = db.query_all(
            conn,
            f"""
            SELECT b.id AS booking_id, b.booking_ref, b.buyer_name, b.buyer_email, b.buyer_phone,
                   b.status AS booking_status, b.payment_method, b.total_amount, b.created_at,
                   t.id AS ticket_id, t.ticket_code, t.admits_total, t.admits_used, t.food_claimed, t.status AS ticket_status,
                   COUNT(*) OVER() AS total_count
            FROM bookings b
            LEFT JOIN tickets t ON t.booking_id = b.id
            WHERE {where}
            ORDER BY b.created_at DESC, b.id
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        )
        total = _extract_window_total(rows, f"SELECT COUNT(*) AS total FROM bookings b WHERE {where}", params, offset, conn)
    return {"attendees": rows, "total": total, "limit": limit, "offset": offset}


def list_gate_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    with db.read_connection() as conn:
        rows = db.query_all(
            conn,
            f"""
            SELECT g.id, g.event_id, g.ticket_id, t.ticket_code, b.booking_ref,
                   b.buyer_name, b.buyer_email, g.headcount_entered, g.method,
                   g.gate_location, g.notes, g.scanned_at, sp.full_name AS staff_name,
                   COUNT(*) OVER() AS total_count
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
        total = _extract_window_total(
            rows,
            f"SELECT COUNT(*) AS total FROM gate_checkins g JOIN tickets t ON t.id = g.ticket_id JOIN bookings b ON b.id = t.booking_id WHERE {where}",
            params,
            offset,
            conn,
        )
    return {"gate_entries": rows, "total": total, "limit": limit, "offset": offset}


def list_food_report(event_id: str, limit: int, offset: int, search: Optional[str] = None) -> Dict[str, Any]:
    where, params = _report_filters(event_id, search)
    with db.read_connection() as conn:
        rows = db.query_all(
            conn,
            f"""
            SELECT fc.id, fc.event_id, fc.ticket_id, t.ticket_code, b.booking_ref,
                   b.buyer_name, b.buyer_email, fc.quantity, fc.method, fc.counter,
                   fc.notes, fc.claimed_at, sp.full_name AS staff_name,
                   COUNT(*) OVER() AS total_count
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
        total = _extract_window_total(
            rows,
            f"SELECT COUNT(*) AS total FROM food_checkins fc JOIN tickets t ON t.id = fc.ticket_id JOIN bookings b ON b.id = t.booking_id WHERE {where}",
            params,
            offset,
            conn,
        )
    return {"food_claims": rows, "total": total, "limit": limit, "offset": offset}


def get_finance_report(event_id: str, start_date: Optional[str], end_date: Optional[str], conn: Any = None) -> Dict[str, Any]:
    filters = ["event_id = %s", "status IN ('PAID', 'OFFLINE_PAID')"]
    params: list = [event_id]
    if start_date:
        filters.append("DATE(created_at) >= %s")
        params.append(start_date)
    if end_date:
        filters.append("DATE(created_at) <= %s")
        params.append(end_date)
    where = " AND ".join(filters)
    daily_sql = f"""
        SELECT DATE(created_at) AS report_date, payment_method,
               COUNT(*) AS booking_count, COALESCE(SUM(total_amount), 0) AS revenue
        FROM bookings
        WHERE {where}
        GROUP BY DATE(created_at), payment_method
        ORDER BY DATE(created_at) DESC, payment_method
    """
    collectors_sql = f"""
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
    """
    collectors_params = tuple([event_id] + ([start_date] if start_date else []) + ([end_date] if end_date else []))

    if conn is not None:
        daily = db.query_all(conn, daily_sql, tuple(params))
        collectors = db.query_all(conn, collectors_sql, collectors_params)
    else:
        with db.read_connection() as read_conn:
            daily = db.query_all(read_conn, daily_sql, tuple(params))
            collectors = db.query_all(read_conn, collectors_sql, collectors_params)

    total_bookings = sum(int(row["booking_count"] or 0) for row in daily)
    total_revenue = sum(float(row["revenue"] or 0) for row in daily)
    online_revenue = sum(float(row["revenue"] or 0) for row in daily if row.get("payment_method") == "ONLINE")
    offline_revenue = sum(float(row["revenue"] or 0) for row in daily if row.get("payment_method") == "OFFLINE_CASH")
    return {
        "bookings": total_bookings,
        "revenue": round(total_revenue, 2),
        "online_revenue": round(online_revenue, 2),
        "offline_revenue": round(offline_revenue, 2),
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
    invalidate_staff_cache(user_id)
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
    invalidate_staff_cache(user_id)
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
    invalidate_event_scope_cache()
    return {
        "event_id": event_id,
        "assignments": [{"user_id": user_id, "role_name": role_name} for user_id, role_name in unique_assignments],
    }


def _get_admin_bootstrap_pg(
    staff: Dict[str, Any],
    requested_event_id: Optional[str],
    is_admin: bool,
    is_super_admin: bool,
) -> Dict[str, Any]:
    validated_req_eid: Optional[str] = None
    if requested_event_id:
        try:
            validated_req_eid = str(uuid.UUID(requested_event_id))
        except ValueError:
            validated_req_eid = "00000000-0000-0000-0000-000000000000"

    sql = """
    WITH scoped_events AS (
        SELECT e.*
        FROM events e
        WHERE %s
           OR EXISTS (
               SELECT 1 FROM event_staff_assignments a
               WHERE a.event_id = e.id AND a.user_id = CAST(%s AS UUID) AND a.role_name = 'EVENT_MANAGER'
           )
           OR EXISTS (
               SELECT 1 FROM event_managers m
               WHERE m.event_id = e.id AND m.user_id = CAST(%s AS UUID)
           )
        ORDER BY e.start_time DESC
    ),
    active_ev AS (
        SELECT id
        FROM scoped_events
        WHERE (%s IS NOT NULL AND id = CAST(%s AS UUID))
           OR (%s IS NULL)
        ORDER BY (slug = 'ignite-hyd-nye') DESC, start_time DESC
        LIMIT 1
    )
    SELECT json_build_object(
        'events', COALESCE((SELECT json_agg(row_to_json(se)) FROM scoped_events se), '[]'::json),
        'active_event_id', (SELECT id::text FROM active_ev),
        'metrics', json_build_object(
            'paid_bookings', (SELECT COUNT(*) FROM bookings WHERE status IN ('PAID', 'OFFLINE_PAID') AND event_id = (SELECT id FROM active_ev)),
            'total_revenue', (SELECT COALESCE(SUM(total_amount), 0) FROM bookings WHERE status IN ('PAID', 'OFFLINE_PAID') AND event_id = (SELECT id FROM active_ev)),
            'offline_bookings', (SELECT COUNT(*) FROM bookings WHERE status = 'OFFLINE_PAID' AND event_id = (SELECT id FROM active_ev)),
            'offline_revenue', (SELECT COALESCE(SUM(total_amount), 0) FROM bookings WHERE status = 'OFFLINE_PAID' AND event_id = (SELECT id FROM active_ev)),
            'payment_review_count', (SELECT COUNT(*) FROM payments p JOIN bookings b ON b.id = p.booking_id WHERE p.status = 'PAID_REVIEW' AND b.event_id = (SELECT id FROM active_ev)),
            'total_passes', (SELECT COUNT(*) FROM tickets WHERE event_id = (SELECT id FROM active_ev)),
            'total_admits_sold', (SELECT COALESCE(SUM(admits_total), 0) FROM tickets WHERE event_id = (SELECT id FROM active_ev)),
            'total_checked_in', (SELECT COALESCE(SUM(admits_used), 0) FROM tickets WHERE event_id = (SELECT id FROM active_ev)),
            'total_food_claimed', (SELECT COALESCE(SUM(quantity), 0) FROM food_checkins WHERE event_id = (SELECT id FROM active_ev)),
            'tier_breakdown', COALESCE((
                SELECT json_agg(row_to_json(tb)) FROM (
                    SELECT tc.code AS category_code, tt.code AS tier_code, tt.name AS tier_name,
                           COALESCE(SUM(CASE WHEN b.status IN ('PAID', 'OFFLINE_PAID') THEN bi.quantity ELSE 0 END), 0) AS passes_sold,
                           COALESCE(SUM(CASE WHEN b.status IN ('PAID', 'OFFLINE_PAID') THEN bi.line_total ELSE 0 END), 0) AS revenue
                    FROM ticket_tiers tt
                    JOIN ticket_categories tc ON tc.id = tt.category_id
                    LEFT JOIN booking_items bi ON bi.tier_id = tt.id
                    LEFT JOIN bookings b ON b.id = bi.booking_id AND b.status IN ('PAID', 'OFFLINE_PAID')
                    WHERE tc.event_id = (SELECT id FROM active_ev)
                    GROUP BY tc.code, tt.code, tt.name, tc.display_order, tt.display_order
                    ORDER BY tc.display_order, tt.display_order
                ) tb
            ), '[]'::json)
        ),
        'pricing_phases', COALESCE((
            SELECT json_agg(row_to_json(p)) FROM (
                SELECT tpp.*, tt.code AS tier_code, tt.name AS tier_name, tt.admits_count,
                       tc.code AS category_code, tc.name AS category_name
                FROM tier_pricing_phases tpp
                JOIN ticket_tiers tt ON tt.id = tpp.tier_id
                JOIN ticket_categories tc ON tc.id = tt.category_id
                WHERE tc.event_id = (SELECT id FROM active_ev)
                ORDER BY tc.display_order, tt.display_order, tpp.phase_type
            ) p
        ), '[]'::json),
        'settings', COALESCE((
            SELECT json_object_agg(key, value)
            FROM system_settings
            WHERE key IN ('early_bird_global', 'convenience_fee', 'venue_contact', 'venue_contact:' || (SELECT id::text FROM active_ev))
        ), '{}'::json),
        'bookings', COALESCE((
            SELECT json_agg(row_to_json(bk)) FROM (
                SELECT b.id, b.booking_ref, b.event_id, b.buyer_name, b.buyer_email, b.buyer_phone,
                       b.email_verified_at, b.subtotal_amount, b.convenience_fee, b.total_amount,
                       b.status, b.payment_method, b.created_by_staff_id, b.created_at, b.updated_at,
                       t.id AS ticket_id, t.ticket_code, t.admits_total, t.admits_used, t.food_claimed, t.status AS ticket_status,
                       COALESCE((
                           SELECT STRING_AGG(bi.quantity || 'x ' || tt.name, ', ' ORDER BY tc.display_order, tt.display_order)
                           FROM booking_items bi
                           JOIN ticket_tiers tt ON tt.id = bi.tier_id
                           JOIN ticket_categories tc ON tc.id = tt.category_id
                           WHERE bi.booking_id = b.id
                       ), '') AS tier_summary,
                       COALESCE((
                           SELECT ARRAY_AGG(DISTINCT tt.name) FILTER (WHERE tt.name IS NOT NULL)
                           FROM booking_items bi
                           JOIN ticket_tiers tt ON tt.id = bi.tier_id
                           WHERE bi.booking_id = b.id
                       ), ARRAY[]::varchar[]) AS tier_names,
                       COALESCE((
                           SELECT ARRAY_AGG(DISTINCT tc.code) FILTER (WHERE tc.code IS NOT NULL)
                           FROM booking_items bi
                           JOIN ticket_tiers tt ON tt.id = bi.tier_id
                           JOIN ticket_categories tc ON tc.id = tt.category_id
                           WHERE bi.booking_id = b.id
                       ), ARRAY[]::varchar[]) AS category_codes
                FROM bookings b
                LEFT JOIN tickets t ON t.booking_id = b.id
                WHERE b.event_id = (SELECT id FROM active_ev)
                ORDER BY b.created_at DESC
                LIMIT 200
            ) bk
        ), '[]'::json),
        'audit_logs', COALESCE((
            SELECT json_agg(row_to_json(al_row)) FROM (
                SELECT al.id, al.action, al.entity_type, al.entity_id, al.metadata,
                       al.ip_address, al.created_at, sp.full_name AS actor_name
                FROM audit_logs al
                LEFT JOIN staff_profiles sp ON sp.id = al.actor_id
                WHERE al.entity_id IN (SELECT CAST(id AS TEXT) FROM bookings WHERE event_id = (SELECT id FROM active_ev))
                   OR al.entity_id IN (
                       SELECT CAST(tpp.id AS TEXT) FROM tier_pricing_phases tpp
                       JOIN ticket_tiers tt ON tt.id = tpp.tier_id
                       JOIN ticket_categories tc ON tc.id = tt.category_id
                       WHERE tc.event_id = (SELECT id FROM active_ev)
                   )
                   OR al.entity_id IN (
                       SELECT CAST(p.id AS TEXT) FROM payments p
                       JOIN bookings b ON b.id = p.booking_id
                       WHERE b.event_id = (SELECT id FROM active_ev)
                   )
                   OR al.entity_id IN (
                       SELECT CAST(fs.id AS TEXT) FROM finance_settlements fs WHERE fs.event_id = (SELECT id FROM active_ev)
                   )
                   OR al.entity_id = (SELECT id::text FROM active_ev)
                ORDER BY al.created_at DESC
                LIMIT 200
            ) al_row
        ), '[]'::json),
        'finance_daily', COALESCE((
            SELECT json_agg(row_to_json(fd)) FROM (
                SELECT DATE(created_at) AS report_date, payment_method,
                       COUNT(*) AS booking_count, COALESCE(SUM(total_amount), 0) AS revenue
                FROM bookings
                WHERE event_id = (SELECT id FROM active_ev) AND status IN ('PAID', 'OFFLINE_PAID')
                GROUP BY DATE(created_at), payment_method
                ORDER BY DATE(created_at) DESC, payment_method
            ) fd
        ), '[]'::json),
        'finance_collectors', COALESCE((
            SELECT json_agg(row_to_json(fc)) FROM (
                SELECT sp.id AS staff_id, sp.full_name AS staff_name, sp.email,
                       COUNT(b.id) AS booking_count, COALESCE(SUM(b.total_amount), 0) AS collected
                FROM bookings b
                LEFT JOIN staff_profiles sp ON sp.id = b.created_by_staff_id
                WHERE b.event_id = (SELECT id FROM active_ev) AND b.status = 'OFFLINE_PAID'
                  AND b.payment_method = 'OFFLINE_CASH'
                  AND b.created_by_staff_id IS NOT NULL
                GROUP BY sp.id, sp.full_name, sp.email
                ORDER BY collected DESC, sp.full_name
            ) fc
        ), '[]'::json),
        'payment_reviews', COALESCE((
            SELECT json_agg(row_to_json(pr)) FROM (
                SELECT p.id AS payment_id, p.razorpay_order_id, p.razorpay_payment_id,
                       p.amount, p.currency, p.status AS payment_status, p.updated_at,
                       b.id AS booking_id, b.booking_ref, b.buyer_name, b.buyer_email,
                       b.status AS booking_status, b.created_at, e.title AS event_title
                FROM payments p
                JOIN bookings b ON b.id = p.booking_id
                JOIN events e ON e.id = b.event_id
                WHERE p.status = 'PAID_REVIEW' AND b.event_id = (SELECT id FROM active_ev)
                ORDER BY p.updated_at DESC
                LIMIT 100
            ) pr
        ), '[]'::json),
        'settlements', CASE WHEN %s THEN COALESCE((
            SELECT json_agg(row_to_json(s_row)) FROM (
                SELECT fs.*, sp.full_name AS creator_name, rp.full_name AS reverser_name
                FROM finance_settlements fs
                LEFT JOIN staff_profiles sp ON sp.id = fs.created_by
                LEFT JOIN staff_profiles rp ON rp.id = fs.reversed_by
                WHERE fs.event_id = (SELECT id FROM active_ev)
                ORDER BY fs.settlement_date DESC, fs.created_at DESC
                LIMIT 200
            ) s_row
        ), '[]'::json) ELSE '[]'::json END,
        'staff', CASE WHEN %s THEN COALESCE((
            SELECT json_agg(row_to_json(st)) FROM (
                SELECT sp.id, sp.email, sp.full_name, sp.phone, sp.is_active, sp.created_at,
                       COALESCE(ARRAY_AGG(r.name) FILTER (WHERE r.name IS NOT NULL), ARRAY[]::varchar[]) AS roles
                FROM staff_profiles sp
                LEFT JOIN user_roles ur ON ur.user_id = sp.id
                LEFT JOIN roles r ON r.id = ur.role_id
                GROUP BY sp.id
                ORDER BY sp.created_at DESC
            ) st
        ), '[]'::json) ELSE '[]'::json END,
        'assignments', CASE WHEN %s THEN COALESCE((
            SELECT json_agg(row_to_json(asg)) FROM (
                SELECT user_id, role_name
                FROM event_staff_assignments
                WHERE event_id = (SELECT id FROM active_ev)
                UNION
                SELECT user_id, 'EVENT_MANAGER' AS role_name
                FROM event_managers
                WHERE event_id = (SELECT id FROM active_ev)
                ORDER BY role_name, user_id
            ) asg
        ), '[]'::json) ELSE '[]'::json END
    ) AS payload
    """
    row = db.fetch_one(
        sql,
        (
            is_admin,
            staff["id"],
            staff["id"],
            validated_req_eid,
            validated_req_eid,
            validated_req_eid,
            is_admin,
            is_super_admin,
            is_super_admin,
        ),
    )
    payload = row["payload"]
    events = payload.get("events") or []
    if not events:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No events are assigned to this staff account.")
    active_event_id = payload.get("active_event_id")
    if not active_event_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not assigned to this event.")

    daily = payload.pop("finance_daily", []) or []
    collectors = payload.pop("finance_collectors", []) or []
    total_bookings = sum(int(r.get("booking_count") or 0) for r in daily)
    total_revenue = sum(float(r.get("revenue") or 0) for r in daily)
    online_revenue = sum(float(r.get("revenue") or 0) for r in daily if r.get("payment_method") == "ONLINE")
    offline_revenue = sum(float(r.get("revenue") or 0) for r in daily if r.get("payment_method") == "OFFLINE_CASH")

    settings_obj = payload.get("settings") or {}
    settings_obj.setdefault("early_bird_global", {"enabled": True, "require_access_code": False})
    settings_obj.setdefault("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5})
    settings_obj["venue_contact"] = resolve_venue_contact(settings_obj, active_event_id)
    settings_obj.pop(f"venue_contact:{active_event_id}", None)

    return {
        "me": staff,
        "events": events,
        "active_event_id": active_event_id,
        "metrics": payload["metrics"],
        "pricing_phases": payload["pricing_phases"],
        "settings": settings_obj,
        "bookings": payload["bookings"],
        "audit_logs": payload["audit_logs"],
        "finance": {
            "bookings": total_bookings,
            "revenue": round(total_revenue, 2),
            "online_revenue": round(online_revenue, 2),
            "offline_revenue": round(offline_revenue, 2),
            "daily": daily,
            "collectors": collectors,
        },
        "payment_reviews": payload["payment_reviews"],
        "settlements": payload["settlements"],
        "staff": payload["staff"],
        "assignments": payload["assignments"],
    }


def get_admin_bootstrap(staff: Dict[str, Any], requested_event_id: Optional[str] = None) -> Dict[str, Any]:
    roles = set(staff.get("roles", []))
    is_super_admin = "SUPER_ADMIN" in roles
    is_admin = is_super_admin or "ADMIN" in roles

    if not db.use_sqlite:
        return _get_admin_bootstrap_pg(staff, requested_event_id, is_admin, is_super_admin)

    with db.read_connection() as conn:
        if is_admin:
            events = db.query_all(conn, "SELECT * FROM events ORDER BY start_time DESC")
        else:
            events = db.query_all(
                conn,
                """
                SELECT DISTINCT e.*
                FROM events e
                WHERE EXISTS (
                    SELECT 1 FROM event_staff_assignments a
                    WHERE a.event_id = e.id AND a.user_id = %s AND a.role_name = 'EVENT_MANAGER'
                ) OR EXISTS (
                    SELECT 1 FROM event_managers m WHERE m.event_id = e.id AND m.user_id = %s
                )
                ORDER BY e.start_time DESC
                """,
                (staff["id"], staff["id"]),
            )
        if not events:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No events are assigned to this staff account.")

        if requested_event_id:
            active_event = next((e for e in events if e["id"] == requested_event_id), None)
            if not active_event:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not assigned to this event.")
        else:
            active_event = next((e for e in events if e.get("slug") == "ignite-hyd-nye"), None) or events[0]

        eid = active_event["id"]
        metrics = get_dashboard_metrics(event_id=eid, conn=conn)
        pricing_phases = db.query_all(
            conn,
            """
            SELECT tpp.*, tt.code AS tier_code, tt.name AS tier_name, tt.admits_count,
                   tc.code AS category_code, tc.name AS category_name
            FROM tier_pricing_phases tpp
            JOIN ticket_tiers tt ON tt.id = tpp.tier_id
            JOIN ticket_categories tc ON tc.id = tt.category_id
            WHERE tc.event_id = %s
            ORDER BY tc.display_order, tt.display_order, tpp.phase_type
            """,
            (eid,),
        )
        admin_settings = get_admin_settings(conn=conn)
        vc_rows = db.query_all(
            conn,
            "SELECT key, value FROM system_settings WHERE key IN (%s, %s)",
            ("venue_contact", f"venue_contact:{eid}"),
        )
        vc_map = {r["key"]: r["value"] for r in vc_rows}
        admin_settings["venue_contact"] = resolve_venue_contact(vc_map, eid)
        bookings = db.query_all(
            conn,
            """
            SELECT b.*, t.id AS ticket_id, t.ticket_code, t.admits_total, t.admits_used, t.food_claimed, t.status AS ticket_status
            FROM bookings b
            LEFT JOIN tickets t ON t.booking_id = b.id
            WHERE b.event_id = %s
            ORDER BY b.created_at DESC
            LIMIT 200
            """,
            (eid,),
        )
        for r in bookings:
            r.pop("guest_token_hash", None)
            r.pop("email_guest_token_hash", None)
        attach_booking_tiers(bookings, conn=conn)

        audit_logs = db.query_all(
            conn,
            """
            SELECT al.id, al.action, al.entity_type, al.entity_id, al.metadata,
                   al.ip_address, al.created_at, sp.full_name AS actor_name
            FROM audit_logs al
            LEFT JOIN staff_profiles sp ON sp.id = al.actor_id
            WHERE al.entity_id IN (SELECT CAST(id AS TEXT) FROM bookings WHERE event_id = %s)
               OR al.entity_id IN (
                   SELECT CAST(tpp.id AS TEXT) FROM tier_pricing_phases tpp
                   JOIN ticket_tiers tt ON tt.id = tpp.tier_id
                   JOIN ticket_categories tc ON tc.id = tt.category_id
                   WHERE tc.event_id = %s
               )
               OR al.entity_id IN (
                   SELECT CAST(p.id AS TEXT) FROM payments p
                   JOIN bookings b ON b.id = p.booking_id
                   WHERE b.event_id = %s
               )
               OR al.entity_id IN (
                   SELECT CAST(fs.id AS TEXT) FROM finance_settlements fs WHERE fs.event_id = %s
               )
               OR al.entity_id = %s
            ORDER BY al.created_at DESC
            LIMIT 200
            """,
            (eid, eid, eid, eid, eid),
        )
        finance = get_finance_report(eid, None, None, conn=conn)
        payment_reviews = db.query_all(
            conn,
            """
            SELECT p.id AS payment_id, p.razorpay_order_id, p.razorpay_payment_id,
                   p.amount, p.currency, p.status AS payment_status, p.updated_at,
                   b.id AS booking_id, b.booking_ref, b.buyer_name, b.buyer_email,
                   b.status AS booking_status, b.created_at, e.title AS event_title
            FROM payments p
            JOIN bookings b ON b.id = p.booking_id
            JOIN events e ON e.id = b.event_id
            WHERE p.status = 'PAID_REVIEW' AND b.event_id = %s
            ORDER BY p.updated_at DESC
            LIMIT 100
            """,
            (eid,),
        )

        settlements: List[Dict[str, Any]] = []
        if is_admin:
            settlements = db.query_all(
                conn,
                """
                SELECT fs.*, sp.full_name AS creator_name, rp.full_name AS reverser_name
                FROM finance_settlements fs
                LEFT JOIN staff_profiles sp ON sp.id = fs.created_by
                LEFT JOIN staff_profiles rp ON rp.id = fs.reversed_by
                WHERE fs.event_id = %s
                ORDER BY fs.settlement_date DESC, fs.created_at DESC
                LIMIT 200
                """,
                (eid,),
            )

        staff_profiles: List[Dict[str, Any]] = []
        staff_assignments: List[Dict[str, Any]] = []
        if is_super_admin:
            staff_rows = db.query_all(
                conn,
                """
                SELECT sp.id, sp.email, sp.full_name, sp.phone, sp.is_active, sp.created_at,
                       r.name AS role_name
                FROM staff_profiles sp
                LEFT JOIN user_roles ur ON ur.user_id = sp.id
                LEFT JOIN roles r ON r.id = ur.role_id
                ORDER BY sp.created_at DESC
                """,
            )
            by_id: Dict[str, Dict[str, Any]] = {}
            for row in staff_rows:
                uid = row["id"]
                if uid not in by_id:
                    by_id[uid] = {
                        "id": uid,
                        "email": row["email"],
                        "full_name": row["full_name"],
                        "phone": row["phone"],
                        "is_active": row["is_active"],
                        "created_at": row["created_at"],
                        "roles": [],
                    }
                if row.get("role_name") and row["role_name"] not in by_id[uid]["roles"]:
                    by_id[uid]["roles"].append(row["role_name"])
            staff_profiles = list(by_id.values())
            staff_assignments = db.query_all(
                conn,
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
                (eid, eid),
            )

    return {
        "me": staff,
        "events": events,
        "active_event_id": eid,
        "metrics": metrics,
        "pricing_phases": pricing_phases,
        "settings": admin_settings,
        "bookings": bookings,
        "audit_logs": audit_logs,
        "finance": finance,
        "payment_reviews": payment_reviews,
        "settlements": settlements,
        "staff": staff_profiles,
        "assignments": staff_assignments,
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
